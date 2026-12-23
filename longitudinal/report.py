"""Regenerable exports with separate study, arm and exposure denominators."""

from collections import Counter, defaultdict
from itertools import groupby
from operator import itemgetter

from config import digest, save_json
from dataset_export import export_journal, tsv
from event_schema import STREAMS

from .analysis import eligible, latency_curve, model, summarize, uncertainty
from .plan import visits
from .replay import qc, replay
from .score import difference, mean
from .session import journal, load


def groups(rows, *fields):
    key = itemgetter(*fields)
    for value, group in groupby(sorted(rows, key=key), key):
        yield value, list(group)


def records(folder, lock):
    plan = lock["plan"]
    attempts = defaultdict(list)
    report = qc(folder)
    for r in replay(folder, lock, journal(folder)):
        attempts[r["episode_id"]].append(r)
    for trial in plan["trials"]:
        header = {
            k: v
            for k, v in trial.items()
            if k not in ("geometry", "scoring", "digits", "dynamics", "sensory")
        }
        header.update(
            participant=lock["participant"],
            synthetic=lock["synthetic"],
            visit_id=lock["visit_id"],
            manifest_hash=plan["manifest_hash"],
            scoring_hash=plan["scoring_hash"],
            gain=plan["gain"],
            sample_rate_hz=48000,
            qc_pass=report["pass"],
            bank_hash=digest(lock["speech_hashes"]),
            audio_protocol="C",
            scan_spatialisation=trial["sensory"]["scan_spatialisation"],
        )
        missing = dict(
            outcome="withdrawal"
            if (folder / "withdrawn").exists()
            else "missing",
            attempt_id=None,
            timing_quality=None,
            delivered_order=None,
        )
        for r in attempts[trial["episode_id"]] or [missing]:
            yield header | r


def visit_summary(rows, settings):
    results = []
    for person, data in groups(rows, "participant"):
        cumulative = 0.0
        last = None
        schedule = visits(settings)
        for stage in schedule:
            block = [r for r in data if r["stage"] == stage]
            start = min(
                (r["started_utc_s"] for r in block if "started_utc_s" in r),
                default=None,
            )
            since = difference(start, last)
            for row in block:
                row.update(training_dose_s=cumulative, since_practice_s=since)
            active = sum(r.get("active_s", 0) for r in block)
            playback = sum(r.get("actual_interval_s", 0) for r in block)
            training = [r for r in block if r["phase"] == "relearning"]
            if training:
                field = (
                    "actual_interval_s"
                    if data[0]["arm"] == "comparison"
                    else "active_s"
                )
                cumulative += sum(r.get(field, 0) for r in training)
                last = max(
                    (
                        r["ended_utc_s"]
                        for r in training
                        if "actual_interval_s" in r
                    ),
                    default=last,
                )
            results.append(
                dict(
                    participant=person,
                    stage=stage,
                    study_hash=data[0]["study_hash"],
                    arm=data[0]["arm"],
                    missing_visit=not block,
                    active_s=active,
                    exposure_s=playback,
                    cumulative_dose_s=cumulative,
                    since_practice_s=since,
                    trials=len(block),
                    starts=sum(eligible(r) for r in block),
                    collisions=sum(r.get("collisions", 0) for r in block),
                    feedback=sum(
                        r.get("feedback_delivered", False) for r in block
                    ),
                    retries=sum(bool(r.get("retry_index")) for r in block),
                    outcomes=dict(Counter(r["outcome"] for r in block)),
                )
            )
    return results


def cue_precision(rows):
    """Inverse logistic scale per nominal degree. Suppress separated fits."""
    import numpy as np
    from scipy.optimize import minimize

    x = np.array([r["azimuth_deg"] for r in rows])
    y = np.array(
        [
            int(
                next(
                    k
                    for k, t in r["responses"]
                    if 0 <= t <= r["response_window_s"]
                )
                == 1
            )
            for r in rows
        ]
    )
    if (
        len(set(y)) != 2
        or min(x[y == 1]) >= max(x[y == 0])
        or min(x[y == 0]) >= max(x[y == 1])
    ):
        return None

    def loss(beta):
        z = beta[0] + beta[1] * x
        return np.sum(np.logaddexp(0, z) - z * y)

    fit = minimize(loss, [0.0, 0.0])
    return float(fit.x[1]) if fit.success and fit.x[1] > 0 else None


def secondary(rows):
    signal = []
    tests = [
        r
        for r in rows
        if r.get("delay_s") and "compliant" in r and r["first_exposure"]
    ]
    for key, block in groups(tests, "stage", "task", "delay_s"):
        signal.append(
            dict(
                stage=key[0],
                task=key[1],
                delay_s=key[2],
                n=len(block),
                compliance=mean(r["compliant"] for r in block),
                on_time=mean(r["correct_on_time"] for r in block),
                valid=mean(r["valid_correct"] for r in block if r["compliant"]),
            )
        )
    cues = []
    for key, block in groups(
        [r for r in tests if r["task"] == "cue"], "participant", "stage"
    ):
        scores = {
            cue: mean(
                r["valid_correct"]
                for r in block
                if r["cue"] == cue and r["compliant"]
            )
            for cue in ("learned", "centre", "both", "conflict")
        }
        best = (
            max(scores["centre"], scores["learned"])
            if None not in (scores["centre"], scores["learned"])
            else None
        )
        precision = {
            cue: cue_precision(
                [r for r in block if r["cue"] == cue and r["compliant"]]
            )
            for cue in scores
        }
        singles = [precision[k] for k in ("learned", "centre")]
        cues.append(
            dict(
                participant=key[0],
                stage=key[1],
                **scores,
                precision_per_deg=precision,
                precision_gain=difference(
                    precision["both"],
                    max(singles) if None not in singles else None,
                ),
                accuracy_gain=difference(scores["both"], best),
            )
        )
    curves = []
    for key, block in groups(
        [r for r in rows if eligible(r)], "stage", "probe_id", "human_load"
    ):
        curves.append(
            dict(
                stage=key[0],
                probe_id=key[1],
                human_load=key[2],
                adaptation=latency_curve(block, "adaptation"),
                decision=latency_curve(block, "decision"),
            )
        )
    recovery = []
    for key, block in groups(
        [
            r
            for r in rows
            if r["stage"] == "retention"
            and r["task"] in ("segment", "adaptation")
            and r["human_load"] == "NAV"
            and r["probe_id"] != "FLEX0"
            and r.get("retry_index") == 0
            and "success" in r
        ],
        "probe_id",
        "exposure_index",
    ):
        recovery.append(
            dict(
                probe_id=key[0],
                exposure_index=key[1],
                n=len(block),
                goal_probability=mean(r["success"] for r in block),
                feedback=sum(r.get("feedback_delivered", False) for r in block),
            )
        )
    return dict(
        timing=signal,
        cue_accuracy=cues,
        latency_curves=curves,
        recovery=recovery,
    )


def export(data, out, figures):
    paths = sorted(p.parent for p in data.rglob("longitudinal.json"))
    if not paths:
        raise ValueError("No longitudinal visits")
    rows = []
    hashes = set()
    identities = {}
    seen = set()
    for path in paths:
        lock = load(path)
        plan = lock["plan"]
        cfg = lock["config"]
        hashes.add(
            (
                plan["study_hash"],
                lock["synthetic"],
                digest(lock["speech_hashes"]),
            )
        )
        person = lock["participant"]
        assignment = plan["sequence"], plan["gain"]
        if (
            identities.setdefault(person, assignment) != assignment
            or (person, plan["stage"]) in seen
            or len(hashes) != 1
        ):
            raise ValueError(
                "Separate incompatible locks, lists or duplicate visits"
            )
        seen.add((person, plan["stage"]))
        rows.extend(records(path, lock))
        if not figures:
            for rel in STREAMS.values():
                if (path / rel).exists():
                    export_journal(path / rel)
    out.mkdir(parents=True, exist_ok=True)
    s = cfg["settings"]
    tsv(out / "visits.tsv", visit_summary(rows, s))
    tsv(out / "trials.tsv", rows)
    save_json(out / "trials.json", rows)
    summary = {}
    individuals = []
    cells = []
    for arm, group in groups(rows, "arm"):
        result = summarize(group, s)
        result.update(
            secondary(group),
            uncertainty=uncertainty(group, s),
            mixed=model(group, s),
            participants=len({r["participant"] for r in group}),
        )
        summary[arm] = result
        if figures:
            from .figures import draw

            draw(out, arm, group, result)
        for participant, block in groups(group, "participant"):
            individuals.append(
                dict(participant=participant, arm=arm, **summarize(block, s))
            )
        for key, block in groups(
            [r for r in group if r["task"] == "segment"],
            "stage",
            "human_load",
            "probe_id",
            "template",
        ):
            valid = [r for r in block if eligible(r)]
            cells.append(
                dict(
                    arm=arm,
                    stage=key[0],
                    human_load=key[1],
                    probe_id=key[2],
                    template=key[3],
                    assigned=sum(r["first_exposure"] for r in block),
                    valid=len(valid),
                    successes=sum(r["success"] for r in valid),
                    outcomes=dict(Counter(r["outcome"] for r in block)),
                    study_hash=plan["study_hash"],
                )
            )
    if len(summary) == 2:
        summary["spatial_minus_comparison_pp"] = {
            k: difference(
                summary["spatial"]["primary_pp"][k],
                summary["comparison"]["primary_pp"][k],
            )
            for k in ("A", "F")
        }
    tsv(out / "group.tsv", cells)
    save_json(out / "individuals.json", individuals)
    save_json(
        out / "summary.json",
        dict(
            study_hash=plan["study_hash"],
            synthetic=lock["synthetic"],
            **summary,
        ),
    )
