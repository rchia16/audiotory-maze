"""Longitudinal-only locks and attempt journal, isolated from pilot visits."""

import json
import re
import time
import uuid
from collections import Counter
from pathlib import Path

from acquisition import Acquisition
from config import ROOT, digest, file_hash
from dataset_export import rows
from study_config import atomic, read

from .plan import HERE, SCHEMA
from .playback import Keypad, Player, StopVisit
from .stimuli import digit_bank
from .tasks import administer


def external(path):
    path = path.expanduser().resolve()
    if path == ROOT or ROOT in path.parents:
        raise ValueError("Use external study storage")
    return path


def load(folder, verify_source=True):
    snapshot = read(folder / "longitudinal.json")
    data = snapshot["data"]
    if (
        data.get("schema_version") != SCHEMA
        or snapshot["hash"] != digest(data)
        or (folder / "lock.json").exists()
    ):
        raise ValueError("Wrong visit or damaged longitudinal lock")
    if verify_source:
        cfg = data["config"]
        for base, key in ((ROOT, "source"), (HERE, "longitudinal_source")):
            if any(file_hash(base / k) != h for k, h in cfg[key].items()):
                raise ValueError("Use the locked source release")
        if file_hash(ROOT / cfg["engine"]["audio"]["hrir"]) != cfg["hrir"]:
            raise ValueError("HRIR changed")
    return data


def create(
    folder, participant, plan, cfg, synthetic, bank_path=None, yoke=None
):
    folder = external(folder)
    body = dict(plan)
    if body.pop("manifest_hash") != digest(body) or plan[
        "study_hash"
    ] != digest(cfg):
        raise ValueError("Manifest or study changed")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", participant):
        raise ValueError("Use a pseudonymous code")
    if any(
        (p / "lock.json").exists() or (p / "longitudinal.json").exists()
        for p in [folder, *folder.parents]
    ):
        raise ValueError("Separate pilot and longitudinal data")
    bank_path = None if synthetic else bank_path.resolve()
    _, hashes = digit_bank(
        bank_path, cfg["settings"]["digit_slot_s"], synthetic
    )
    sources = {}
    if any(t["task"] == "timbre" for t in plan["trials"]):
        if not yoke:
            raise ValueError("Comparison practice needs --yoke SPATIAL_VISIT")
        donor_lock = load(external(yoke))
        if donor_lock["synthetic"] != synthetic:
            raise ValueError("Separate synthetic and supervised recordings")
        donor = donor_lock["plan"]
        if (
            donor["arm"] != "spatial"
            or donor["sequence"] // 2 != plan["sequence"] // 2
            or any(donor[k] != plan[k] for k in ("gain", "stage", "study_hash"))
        ):
            raise ValueError("Mismatched donor")
        for attempt in journal(yoke):
            i = attempt["planned_order"]
            if plan["trials"][i]["task"] == "timbre" and attempt["outcome"] in (
                "goal",
                "timeout",
            ):
                if any(
                    plan["trials"][i][k] != donor["trials"][i][k]
                    for k in ("duration_s", "mapping", "geometry")
                ):
                    raise ValueError("Unmatched recording")
                path = (
                    yoke
                    / "audio/segments"
                    / (attempt["spatial_segment"] + ".wav")
                )
                if file_hash(path) != attempt["spatial_sha256"]:
                    raise ValueError("Donor waveform differs from recording")
                sources[str(i)] = [str(path.resolve()), file_hash(path)]
        if any(
            str(t["planned_order"]) not in sources
            for t in plan["trials"]
            if t["task"] == "timbre"
        ):
            raise ValueError("Missing donor recordings")
    if not synthetic and (bank_path / "bank.json").exists():
        if read(bank_path / "bank.json")["hashes"] != hashes:
            raise ValueError("Digit bank does not match its manifest")
    data = dict(
        schema_version=SCHEMA,
        yokes=sources,
        participant=participant,
        visit_id="long-" + uuid.uuid4().hex,
        synthetic=synthetic,
        plan=plan,
        config=cfg,
        bank=str(bank_path),
        speech_hashes=hashes,
    )
    folder.mkdir(parents=True, exist_ok=False)
    atomic(folder / "longitudinal.json", dict(data=data, hash=digest(data)))


def journal(folder):
    attempts = {}
    for row in rows(folder / "attempts.jsonl"):
        attempts[row["attempt_id"]] = row
    return list(attempts.values())


def save_attempt(folder, record):
    with (folder / "attempts.jsonl").open("a") as f:
        f.write(json.dumps(record, allow_nan=False) + "\n")


def playback_source(folder, lock, trial):
    if trial["task"] == "timbre":
        path, expected = lock["yokes"][str(trial["planned_order"])]
        if file_hash(path) != expected:
            raise ValueError("Donor recording changed")
        return Path(path)
    if trial.get("yoke") not in (None, "straight-v1"):
        for r in reversed(journal(folder)):
            source = lock["plan"]["trials"][r["planned_order"]]
            if (
                source["pair_id"] == trial["yoke"]
                and source["probe_id"] == "FLEX0"
                and r["outcome"] in ("goal", "timeout")
            ):
                path = (
                    folder / "audio/segments" / (r["spatial_segment"] + ".wav")
                )
                if file_hash(path) != r["spatial_sha256"]:
                    raise ValueError("Memory yoke changed")
                return path
        return None
    return None


def run(folder, device=None, limit=None):
    lock = load(external(folder))
    if (folder / "withdrawn").exists():
        raise ValueError("Withdrawn visit")
    synthetic = lock["synthetic"]
    cfg, plan = lock["config"], lock["plan"]
    s = cfg["settings"]
    bank, hashes = digit_bank(Path(lock["bank"]), s["digit_slot_s"], synthetic)
    if hashes != lock["speech_hashes"]:
        raise ValueError("Digit bank changed")
    previous = journal(folder)
    done = {
        r["episode_id"]
        for r in previous
        if r["outcome"] not in ("interrupted", "abort", "technical_failure")
    }
    exposures = Counter(r["episode_id"] for r in previous)
    rec = Acquisition(
        folder,
        lock["visit_id"],
        cfg["acquisition"],
        cfg["lsl"]
        if not synthetic
        else dict(cfg["lsl"], enabled=False, required=False),
    )
    keys = None
    try:
        keys = None if synthetic else Keypad(rec)
        player = Player(rec, folder, plan["gain"], keys, device)
        delivered = len(previous)
        for trial in plan["trials"]:
            episode = trial["episode_id"]
            if episode in done:
                continue
            if limit is not None and delivered - len(previous) >= limit:
                break
            i = trial["planned_order"]
            rec.context = {}
            if keys:
                if i and i % s["break_every"] == 0:
                    print("Offer a break. Space when ready.", flush=True)
                    rec.record("events", "break", context={})
                print(
                    i + 1,
                    trial["task"],
                    trial["human_load"],
                    "Space starts, F8 skips, F9 withdraws, Escape stops.",
                    flush=True,
                )
                keys.events.clear()
                key, _ = keys.wait(("space", "f8", "f9"))
                if key == "f9":
                    rec.record("events", "withdrawal", context={})
                    (folder / "withdrawn").touch()
                    raise StopVisit()
                keys.events.clear()
            context = rec.context_for(i)
            count = trial["exposure_index"] + exposures[episode]
            result = dict(
                episode_id=episode,
                planned_order=i,
                recording_id=rec.recording_id,
                delivered_order=delivered,
                retry_index=exposures[episode],
                device=device,
                attempt_id=context["attempt_id"],
                exposure_index=count,
                first_exposure=count == 0,
                started_utc_s=time.time(),
                outcome="interrupted",
                timing_quality=("simulated" if synthetic else "estimated_dac"),
            )
            save_attempt(folder, result)
            rec.record(
                "events",
                "trial_start",
                episode_id=episode,
                probe_id=trial["probe_id"],
                exposure_index=count,
            )
            try:
                if keys and key == "f8":
                    result.update(outcome="skipped")
                else:
                    if trial["task"] == "adaptation":
                        prior = [
                            r
                            for r in journal(folder)
                            if plan["trials"][r["planned_order"]]["variant_id"]
                            == trial["variant_id"]
                            and r["outcome"] in ("goal", "timeout")
                        ]
                        if len(prior) < trial["exposure_index"]:
                            result.update(
                                outcome="skipped",
                                reason="missing prior exposure",
                            )
                            delivered += 1
                            continue
                    source = playback_source(folder, lock, trial)
                    if (
                        trial["task"] == "memory"
                        and trial["yoke"] != "straight-v1"
                        and not source
                    ):
                        result.update(outcome="skipped", reason="missing yoke")
                    else:
                        result.update(
                            administer(player, trial, cfg, bank, source)
                        )
            except StopVisit:
                result.update(outcome="abort")
                rec.record("events", "abort")
                raise
            except Exception:
                result.update(
                    outcome="technical_failure", timing_quality="failed"
                )
                rec.record("events", "audio_error")
                raise
            finally:
                if result.get("scheduler_gaps"):
                    result["timing_quality"] = "scheduler_gap"
                result.update(ended_utc_s=time.time())
                save_attempt(folder, result)
                rec.record("events", "trial_end", outcome=result["outcome"])
            delivered += 1
    except StopVisit:
        rec.record("events", "interrupted")
    finally:
        if keys:
            keys.root.destroy()
        rec.close()
