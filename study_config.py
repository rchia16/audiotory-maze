"""Study-wide settings and reproducible snapshots."""

import json
import math
import os

from config import ROOT, digest, file_hash, load_config


def read(path):
    return json.loads(path.read_text())


def atomic(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    os.replace(tmp, path)


def settings(directory=ROOT / "config"):
    cfg = load_config(
        directory / "default.json"
        if (directory / "default.json").exists()
        else None
    )
    study = read(directory / "pilot.json")
    p = read(directory / "psychophysics.json")
    if cfg["audio"]["depth_gamma"] != 1 or cfg["audio"]["output_gain"] != 1:
        raise ValueError("Use fixed standard mapping and master gain")
    if not cfg["audio"]["record_pcm"]:
        raise ValueError("Study visits require recording final audio")
    cfg["navigation"]["movement_mode"] = study["movement"]
    cfg["navigation"]["timeout_s"] = study["navigation_timeout_s"]
    from config import validate

    validate(cfg)
    if (
        type(p["repetitions"]) is not int
        or p["repetitions"] < 2
        or p["repetitions"] % 2
        or type(study["navigation_repetitions"]) is not int
        or study["navigation_repetitions"] < 1
    ):
        raise ValueError(
            "Use even perceptual repetitions and positive navigation count"
        )
    if (
        p["interval_s"] < 1.75
        or p["response_s"] <= 0
        or p["gap_s"] < 0
        or not 0 <= p["iti_s"][0] <= p["iti_s"][1]
        or not math.isclose(p["interval_s"] * 20, round(p["interval_s"] * 20))
        or len(set(p["qc_seeds"])) < 2
        or study["pause_s"] <= 0
    ):
        raise ValueError("Check timing, 50 ms interval increments and QC seeds")
    if any(
        type(study[k]) is not int or study[k] < 0
        for k in ("practice_retries", "max_replays")
    ):
        raise ValueError("Invalid replay or retry count")
    if any(not p[k] for k in ("width_centres_m", "depth_centres_m")):
        raise ValueError("Specify reference centres")
    if set(p["levels"]) != {"side", "width", "depth", "opening"}:
        raise ValueError("Expected four spatial tasks")
    for values in p["levels"].values():
        if not values or not all(math.isfinite(x) and x > 0 for x in values):
            raise ValueError("Difficulty values must be positive")
    from acquisition import validate_acquisition
    from speech_audio import DEFAULT_SPEECH, validate_speech

    speech = cfg.get("speech", DEFAULT_SPEECH.copy())
    validate_speech(speech)

    def extra(name):
        path = directory / name
        return read(path if path.exists() else ROOT / "config" / name)

    acq, lsl = extra("acquisition.json"), extra("lsl.json")
    validate_acquisition(acq, lsl)
    return dict(
        speech=speech,
        acquisition=acq,
        lsl=lsl,
        version=(ROOT / "VERSION").read_text().strip(),
        study=study,
        psych=p,
        engine=cfg,
        questions=read(directory / "questionnaire.json"),
        source={f.name: file_hash(f) for f in sorted(ROOT.glob("*.py"))},
        media={
            str(f.relative_to(ROOT)): file_hash(f)
            for f in sorted((ROOT / "demonstrations/media").rglob("*.wav"))
            if f.name == "brief.wav"
        },
        hrir=file_hash(ROOT / cfg["audio"]["hrir"]),
    )


def verify(folder):
    lock = read(folder / "lock.json")
    if lock["hash"] != digest(lock["data"]):
        raise ValueError("Study or visit snapshot changed")
    d = lock["data"]
    current = settings()
    for k in ("version", "source", "media"):
        if current[k] != d["config"][k]:
            raise ValueError("Resume with matching release")
    if (
        file_hash(ROOT / d["config"]["engine"]["audio"]["hrir"])
        != d["config"]["hrir"]
    ):
        raise ValueError("Locked HRIR changed")
    from speech_audio import BANKS, inspect_bank

    if "speech_bank" in d:
        inspect_bank(BANKS / d["speech_bank"], d["config"]["speech"])
    return d
