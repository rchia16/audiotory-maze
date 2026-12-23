"""Separate study schedule. Pilot hashes include every root *.py file."""

from collections import Counter
from itertools import product
from pathlib import Path
from random import Random

from config import GAIN_LEVELS, ROOT, digest, file_hash
from maze import load_maps
from study_config import read, settings

from .geometry import NAMES, decision, full_geometry, ribbon

HERE = Path(__file__).parent
STAGES = ("baseline", "early", "week1", "late", "retention")
LOADS = ("NAV", "DUAL_HIGH", "DUAL_LOW")
SCHEMA = "AudioMaze-longitudinal-1.0"


def configuration(directory=ROOT / "config"):
    cfg = settings(directory)
    s = read(directory / "longitudinal.json")
    if (
        s["schema_version"] != SCHEMA
        or s["design"] not in ("pilot", "full")
        or not 0 < s["low_digits"] < s["high_digits"] <= 10
        or type(s["adaptation_repeats"]) != int
        or s["adaptation_repeats"] < 0
        or len(s["signal_delays_s"]) != 2
        or not 0 < s["signal_delays_s"][0] < s["signal_delays_s"][1]
        or not 0 < s["minimum_success"] < s["ceiling"] <= 1
        or not 1 <= round(48000 * s["evidence_window_s"]) <= 2400
        or 2400 % round(48000 * s["evidence_window_s"])
        or any(
            type(s[k]) != int
            for k in (
                "low_digits",
                "high_digits",
                "sessions_per_week",
                "home_weeks",
                "practice_repeats",
                "bootstrap_reps",
                "break_every",
                "seed",
            )
        )
        or any(
            v <= 0
            for k, v in s.items()
            if type(v) in (float, int)
            and k not in ("seed", "adaptation_repeats")
        )
        or any(
            s[k] * 20 % 1
            for k in (
                "segment_s",
                "full_route_s",
                "digit_slot_s",
                "clip_s",
                "gap_s",
                "home_target_s",
            )
        )
        or any(d * 20 % 1 for d in s["signal_delays_s"])
    ):
        raise ValueError("Invalid longitudinal settings or 50 ms alignment")
    if cfg["acquisition"]["record_components"]:
        raise ValueError("Longitudinal v1 records only final PCM")
    cfg.update(
        settings=s,
        longitudinal_source={
            p.name: file_hash(p) for p in sorted(HERE.glob("*.py"))
        },
        maps=file_hash(ROOT / "maps/mazes.json"),
    )
    cfg["psych"].update(interval_s=s["clip_s"], gap_s=s["gap_s"])
    return cfg


def visits(s):
    result = ["familiarisation", "screening", "baseline", "practice", "early"]
    for week in range(1, s["home_weeks"] + 1):
        result.extend(
            f"home-{week}-{i + 1}" for i in range(s["sessions_per_week"])
        )
        if week == 1:
            result.append("week1")
    return result + ["late", "retention"]


def arm_for(s, sequence):
    if not s["randomise_arm"]:
        return "spatial"
    flip = Random(s["seed"] + sequence // 2).randrange(2)
    return ("spatial", "comparison")[(sequence + flip) % 2]


def approach(sequence):
    return ("corridor", "recess", "inset")[(sequence // 2) % 3]


def segments(cfg, stage, sequence, rng):
    s = cfg["settings"]
    full = s["design"] == "full"
    index = STAGES.index(stage)
    loads = list(LOADS if full else LOADS[:2])
    rotate = (sequence + index) % len(loads)
    loads = loads[rotate:] + loads[:rotate]
    for load in loads:
        j = LOADS.index(load)
        bank = (sequence + j + 3 * index) % 15
        offset = round(0.0025 * (bank + 1), 5)
        controls = range(1, 9) if full else (2, 6, 7, 8)
        block = []
        for kind in range(1, 9):
            # Matched opportunities share the same reflection and approach.
            side = 1 if (sequence + j + index + min(kind, 7)) % 2 else -1
            pair = f"{stage}-{load}-{kind}"
            for changed in [False, True] if kind in controls else [True]:
                probe = kind if changed else 0
                family = (
                    "corridor"
                    if kind < 6
                    else "fork"
                    if kind == 6
                    else "branch"
                )
                if kind == 2:
                    family = approach(sequence)
                geom, scoring = decision(
                    kind, side, offset, changed, cfg, family
                )
                block.append(
                    dict(
                        task="segment",
                        human_load=load,
                        probe_id=f"FLEX{probe}",
                        subtype=NAMES[probe],
                        template=f"FLEX{kind}",
                        parent_id=f"{family}-{side}",
                        family=family,
                        pair_id=pair,
                        opportunity_id=f"{stage}-{load}-{side}",
                        geometry=geom,
                        scoring=scoring,
                        variant_id=digest(geom["after"])[:16],
                        duration_s=s["segment_s"],
                    )
                )
        rng.shuffle(block)
        yield from block
        if load != "NAV":
            yield dict(
                task="memory",
                human_load=load.replace("DUAL", "MEM"),
                duration_s=s["segment_s"],
                yoke=f"{stage}-{load}-2",
            )


def stationary(s, stage, rng):
    number = 0 if stage == "screening" else STAGES.index(stage) + 1
    trials = []
    for task, answer in product(
        ("side", "width", "depth", "opening", "history", "history_free"), (1, 2)
    ):
        offsets = (-0.13, 0.13) if task == "width" else (0.0,)
        for offset in offsets:
            for delay in s["signal_delays_s"]:
                trials.append(
                    dict(
                        task=task,
                        delay_s=delay,
                        scoring=dict(answer=answer),
                        direction=3 - 2 * answer,
                        level=number,
                        offset_m=offset,
                    )
                )
    rng.shuffle(trials)
    yield from trials
    if s["cue_combination"] and stage != "screening":
        trials = [
            dict(
                task="cue",
                cue=cue,
                azimuth_deg=angle,
                direction=1 if angle > 0 else -1,
                level=number,
                delay_s=s["signal_delays_s"][1],
                scoring=dict(answer=1 if angle > 0 else 2),
            )
            for cue, angle in product(
                ("learned", "centre", "both", "conflict"),
                (-12, -6, -3, 3, 6, 12),
            )
        ]
        rng.shuffle(trials)
        yield from trials


def routes(cfg, stage, arm, rng, sequence):
    nav = cfg["engine"]["navigation"]
    s = cfg["settings"]
    maps = load_maps([ROOT / "maps/mazes.json"])
    bank = [maps[x + "_000"].spec for x in "LSU"]
    if any(m["split"] != "train" for m in bank):
        raise ValueError("Reserved parent")
    bank += [
        ribbon("study_M", [2, -2, 2, -2]),
        ribbon("study_W", [-2, 2, -2, 2]),
    ]
    practice = stage == "practice" or stage.startswith("home-")
    if practice:
        rng = Random(s["seed"] + sequence // 2 * 10000 + visits(s).index(stage))
    if stage == "familiarisation":
        bank = [ribbon("introduction", [0, 1, 0])]
    if stage == "late":
        novel = [[0, 2, 0, -2, 0], [1, 1, -2, -2, 1], [0, -2, 1, 0, 1]]
        mappings = ["identity", "reverse_depth", "timbre"]
        order = list(range(3))
        rng.shuffle(order)
        for i in order:
            mapping = mappings[(i + sequence) % 3]
            m = ribbon(f"transfer{i}", novel[i])
            m["split"] = "study_test_family"
            for spec in (bank[i], m) if sequence % 2 else (m, bank[i]):
                yield dict(
                    task="transfer",
                    phase="transfer",
                    mapping=mapping,
                    split=spec["split"],
                    family=spec["family"],
                    parent_id=spec.get("parent") or spec.get("maze_id"),
                    geometry=full_geometry(spec, nav),
                    duration_s=s["full_route_s"],
                )
        return
    # Repeat stable local approaches, including both reflected forks.
    if stage != "familiarisation":
        for k, sign in product((2, 6, 7), (-1, 1)):
            g, _ = decision(k, sign, 0.0, False, cfg, approach(sequence))
            bank.append(
                g["before"]
                | {
                    "maze_id": f"reference-{k}-{sign}",
                    "family": "local",
                    "split": "study_train",
                }
            )
    repeats = s["practice_repeats"] if practice else 1
    if stage.startswith("home-"):
        repeats = int(s["home_target_s"] // (len(bank) * s["segment_s"])) + 1
    remaining = s["home_target_s"]
    for rep in range(repeats):
        rng.shuffle(bank)
        for spec in bank:
            local = spec["family"] == "local"
            duration = s["segment_s"] if local else s["full_route_s"]
            if stage.startswith("home-"):
                duration = min(remaining, duration)
                if duration <= 0:
                    return
                remaining -= duration
            timbre = practice and bool(rng.randrange(2))
            yield dict(
                task="timbre" if practice and arm == "comparison" else "route",
                mapping="timbre" if timbre else "identity",
                family=spec["family"],
                split=spec["split"],
                parent_id=spec.get("parent") or spec.get("maze_id"),
                duration_s=duration,
                feedback=practice,
                scoring=dict(answer=2 if timbre else 1) if practice else {},
                geometry=full_geometry(spec, nav),
            )


def schedule(cfg, stage, sequence, arm, rng):
    s = cfg["settings"]
    if stage == "screening":
        yield from stationary(s, stage, rng)
        for load in ("MEM_LOW", "MEM_HIGH"):
            yield dict(
                task="memory",
                human_load=load,
                yoke="straight-v1",
                duration_s=s["segment_s"],
            )
        return
    if stage not in STAGES:
        yield from routes(cfg, stage, arm, rng, sequence)
        return
    if stage == "baseline":
        yield from routes(cfg, stage, arm, rng, sequence)
    yield from stationary(s, stage, rng)
    probes = list(segments(cfg, stage, sequence, rng))
    yield from probes
    if stage in ("early", "week1", "retention"):
        yield from routes(cfg, stage, arm, rng, sequence)
    if stage == "late":
        yield from routes(cfg, "early", arm, rng, sequence)
        yield from routes(cfg, stage, arm, rng, sequence)
    yield dict(task="experience")
    if stage == "retention":
        # After all uncoached measurements, replay the exact NAV changes.
        changed = [
            r
            for r in probes
            if r["human_load"] == "NAV" and r["probe_id"] != "FLEX0"
        ]
        for repeat in range(s["adaptation_repeats"]):
            rng.shuffle(changed)
            for row in changed:
                yield dict(
                    row,
                    task="adaptation",
                    phase="relearning",
                    exposure_index=repeat + 1,
                    first_exposure=False,
                    feedback=True,
                )
    if stage in ("week1", "late"):
        # Refresher uses stable parents only and always follows assessment.
        for row in routes(cfg, "practice", arm, rng, sequence):
            yield dict(row, phase="relearning")


def manifest(cfg, stage, sequence=0, gain=0.5):
    s = cfg["settings"]
    if stage not in visits(s) or sequence < 0 or gain not in GAIN_LEVELS:
        raise ValueError("Unknown visit, sequence or gain")
    study_hash = digest(cfg)
    seed = s["seed"] + sequence * 10000 + visits(s).index(stage)
    rng = Random(seed)
    arm = arm_for(s, sequence)
    engine = cfg["engine"]
    scan = engine["C_scan"]
    fields = dict(
        audio_protocol="C",
        scan_spatialisation=scan["spatialisation"],
        range_m=scan["distance_m"],
        scan_s=scan["scan_s"],
        sample_rate_hz=48000,
        gain=gain,
        guidance=False,
        goal_cue=False,
        renderer_version=cfg["version"],
        contact=engine["boundary_contact"],
    )
    phase = {
        "baseline": "acquisition",
        "retention": "retention",
        "practice": "relearning",
    }.get(stage, "first_exposure")
    if stage.startswith("home-"):
        phase = "relearning"
    digits = list("0123456789")
    Random(seed).shuffle(digits)
    counts = Counter()
    repeats = Counter()
    trials = []
    for i, row in enumerate(schedule(cfg, stage, sequence, arm, rng)):
        load = row.get("human_load", "NAV" if "geometry" in row else None)
        length = (
            s["high_digits"]
            if load and load.endswith("HIGH")
            else (s["low_digits"] if load and load.endswith("LOW") else 0)
        )
        pos = counts[length]
        counts[length] += 1
        # Each cycle uses all digits in every position. Reverse the
        # permutation in cycle two to avoid repeating the same lists.
        stride = 1 if pos < 10 else -1
        serial = "".join(digits[(pos + stride * k) % 10] for k in range(length))
        episode = f"list{sequence}-{stage}-{i:03d}"
        trial = dict(
            schema_version=SCHEMA,
            study_hash=study_hash,
            episode_id=episode,
            planned_order=i,
            visit=stage,
            stage=stage,
            seed=seed * 1000 + i,
            arm=arm,
            phase=phase,
            resource_role={"NAV": "R", "DUAL_HIGH": "H"}.get(load)
            if row["task"] == "segment"
            else None,
            human_load=load,
            model_budget=None,
            training_dose_s=None,
            digits=serial,
            list_seed=seed if length else None,
            list_id=digest(serial)[:16] if length else None,
            response_window_s=s["response_window_s"],
            recall_window_s=s["recall_window_s"] if length else None,
            parent_id=None,
            family=None,
            variant_id=None,
            pair_id=None,
            probe_id=None,
            subtype=None,
            split="study_test",
            feedback=False,
            mapping="identity",
            duration_s=None,
            scoring={},
            sensory=fields,
            exposure_index=0,
            first_exposure=True,
        )
        trial.update(row)
        if trial["task"] in ("segment", "adaptation"):
            trial["scoring"]["thresholds"] = {
                k: s[k]
                for k in (
                    "scan_rad",
                    "pause_s",
                    "correction_m",
                    "sustain_s",
                    "debounce_s",
                    "margin_m",
                )
            }
        if trial["task"] == "memory":
            trial["response_window_s"] = s["recall_window_s"]
        if trial["task"] in ("route", "timbre"):
            if trial["phase"] == "first_exposure" and stage in STAGES:
                trial["phase"] = "assessment"
            key = trial["parent_id"]
            trial["exposure_index"] = repeats[key]
            trial["first_exposure"] = not repeats[key]
            repeats[key] += 1
        if "geometry" in row:
            trial["dynamics"] = engine["navigation"] | dict(
                timeout_s=trial["duration_s"],
                collision="reject swept disc",
                clock="monotonic_ns",
                events=[],
            )
        trials.append(trial)
    data = dict(
        schema_version=SCHEMA,
        study_hash=study_hash,
        scoring_hash=cfg["longitudinal_source"]["score.py"],
        seed=seed,
        sequence=sequence,
        arm=arm,
        stage=stage,
        gain=gain,
        trials=trials,
    )
    return data | {"manifest_hash": digest(data)}
