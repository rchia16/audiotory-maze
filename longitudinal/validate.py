"""Preflight checks with no playback or participant data."""

from collections import Counter, defaultdict
from hashlib import sha256

from audio_engine import pcm24
from config import digest

from .plan import STAGES, manifest
from .stimuli import stationary


def check_plan(plan):
    body = dict(plan)
    if body.pop("manifest_hash") != digest(body):
        raise ValueError("Changed plan")
    trials = plan["trials"]
    if len(set(t["episode_id"] for t in trials)) != len(trials):
        raise ValueError("Duplicate episode")
    if plan["stage"] not in STAGES:
        return
    for load in ("NAV", "DUAL_HIGH"):
        group = [
            t
            for t in trials
            if t["task"] == "segment" and t["human_load"] == load
        ]
        counts = Counter(t["probe_id"] for t in group)
        if set(counts) != {f"FLEX{i}" for i in range(9)} or counts[
            "FLEX0"
        ] not in (4, 8):
            raise ValueError("Incomplete comparison")
        for t in group:
            if t["probe_id"] != "FLEX0":
                continue
            g = t["geometry"]
            matches = [
                u
                for u in group
                if u["pair_id"] == t["pair_id"]
                and u["probe_id"] == t["template"]
            ]
            if (
                len(matches) != 1
                or g["before"] != g["after"]
                or g != dict(matches[0]["geometry"], after=g["before"])
                or any(
                    t[k] != matches[0][k]
                    for k in ("parent_id", "duration_s", "dynamics", "sensory")
                )
            ):
                raise ValueError("Unmatched control")
        if not any(
            t["template"] == "FLEX2" and t["probe_id"] == "FLEX0" for t in group
        ):
            raise ValueError("Missing dedicated control")


def validate(cfg, sequence):
    seen = set()
    hashes = {}
    for stage in STAGES:
        plan = manifest(cfg, stage, sequence)
        check_plan(plan)
        hashes[stage] = plan["manifest_hash"]
        history = set()
        clips = defaultdict(set)
        for t in plan["trials"]:
            if t["task"] == "adaptation":
                if t["variant_id"] not in seen or t["first_exposure"]:
                    raise ValueError("Adaptation lacks prior planned exposure")
                continue
            if t["probe_id"] not in (None, "FLEX0"):
                if t["variant_id"] in seen:
                    raise ValueError("Reused surprise")
                seen.add(t["variant_id"])
            if "delay_s" in t:
                audio, _, final = stationary(t, cfg)
                if abs(audio).max() > 0.95:
                    raise ValueError("Unsafe clip level")
                if t["task"] == "history":
                    history.add(final)
                key = (
                    t["task"],
                    t.get("offset_m"),
                    t["direction"],
                    t.get("cue"),
                    t.get("azimuth_deg"),
                )
                clips[key].add(sha256(pcm24(audio)).hexdigest())
        if len(history) != 1 or any(len(v) != 1 for v in clips.values()):
            raise ValueError("History or delay mismatch")
    return dict(
        study_hash=digest(cfg),
        manifests=hashes,
        fresh_variants=len(seen),
        parity="pending",
    )
