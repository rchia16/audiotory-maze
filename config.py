"""Versioned configuration and hashing. All units are explicit."""

import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODES = ("A_probe", "B_liquid", "C_scan", "D_click_pop", "E_path_control")

MOVEMENT = {
    "movement_mode": "smooth",
    "speed_m_s": 0.6,
    "rotation_deg_s": 60.0,
    "max_step_s": 0.01,
    "max_gap_s": 0.1,
}
GAIN_LEVELS = (0.5, 0.75, 1.0)

DEFAULT_CUES = {
    "enabled": True,
    "peak": 0.06,
    "ramp_s": 0.012,
    "leading_silence_s": 0.025,
    "trailing_silence_s": 0.050,
    "between_cues_s": 0.25,
    "ready": {
        "frequencies_hz": [660, 660],
        "durations_s": [0.12, 0.12],
        "gap_s": 0.08,
    },
    "goal_reached": {
        "frequencies_hz": [523.25, 659.25, 783.99],
        "durations_s": [0.12, 0.12, 0.32],
        "gap_s": 0.07,
    },
}


def load_config(path=None):
    p = Path(path) if path else ROOT / "config/default.json"
    c = json.loads(p.read_text())
    c.setdefault("trial_cues", copy.deepcopy(DEFAULT_CUES))
    for key, value in MOVEMENT.items():
        c["navigation"].setdefault(key, value)
    c["audio"].setdefault("depth_gamma", 1.0)
    validate(c)
    return c


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def save_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def validate(c):
    if c["schema_version"] != 1:
        raise ValueError("Unsupported configuration schema")
    a = c["audio"]
    if a["sample_rate_hz"] != 48000:
        raise ValueError("Included HRIRs require 48000 Hz.")
    if not 0 < a["peak_ceiling"] <= 1 or not 0 < a["output_gain"] <= 1:
        raise ValueError("Invalid output gain or ceiling")
    b = a["block_s"]
    if not 0.01 <= b <= 0.1 or int(a["queue_blocks"]) < 1:
        raise ValueError("Invalid audio block or queue")
    for mode, key in zip(
        MODES, ("slot_s", "snapshot_s", "scan_s", "cadence_s", "snapshot_s")
    ):
        if abs(c[mode][key] / b - round(c[mode][key] / b)) > 1e-8:
            raise ValueError(f"{mode} {key} must be a multiple of block_s")
        if a["gain"][mode] <= 0:
            raise ValueError("Gains must be positive")
    n = c["navigation"]
    if (
        min(
            n[k]
            for k in (
                "step_m",
                "turn_deg",
                "body_radius_m",
                "goal_radius_m",
                "timeout_s",
            )
        )
        <= 0
    ):
        raise ValueError("Invalid navigation parameters")
    movement = {**MOVEMENT, **n}
    if movement["movement_mode"] not in ("smooth", "discrete"):
        raise ValueError("Unknown movement mode")
    import math

    if not all(
        math.isfinite(movement[k]) and movement[k] > 0
        for k in ("speed_m_s", "rotation_deg_s", "max_step_s", "max_gap_s")
    ):
        raise ValueError("Invalid smooth movement settings")
    if not (
        movement["max_step_s"] <= 0.02
        and movement["max_step_s"] <= movement["max_gap_s"] <= 0.25
    ):
        raise ValueError("Invalid integration step/gap")
    if a.get("depth_gamma", 1.0) != 1.0:
        raise ValueError("Pilot depth gamma is fixed at 1")
    if c["B_liquid"]["range_m"] <= 0 or c["D_click_pop"]["range_m"] <= 0:
        raise ValueError("Invalid depth range")
    import numpy as np

    bc = c["B_liquid"]
    if (
        np.any(np.diff(bc["edges_deg"]) <= 0)
        or min(np.diff(bc["edges_deg"])) < bc["ray_spacing_deg"]
        or bc["ray_spacing_deg"] <= 0
        or bc["max_rate_hz"] > a["sample_rate_hz"]
    ):
        raise ValueError("Invalid liquid sector or rate parameters")
    ec = c["E_path_control"]
    if ec["smoothing_rays"] < 1 or ec["smoothing_rays"] % 2 != 1:
        raise ValueError("Path smoothing count must be positive and odd")
    ac = c["A_probe"]
    if (
        not ac["inner_angles_deg"]
        or not ac["outer_angles_deg"]
        or min(ac["distance_anchors_m"]) <= 0
        or np.any(np.diff(ac["distance_anchors_m"]) <= 0)
    ):
        raise ValueError("Invalid probe angles or depth anchors")
    cc = c["C_scan"]
    if cc.get("spatialisation", "centre") not in ("centre", "pan", "hrtf"):
        raise ValueError("Unknown C scan spatialisation")
    contact = c.get("boundary_contact")
    if contact is not None:
        if (
            type(contact["enabled"]) is not bool
            or not all(
                math.isfinite(contact[k]) and contact[k] > 0
                for k in (
                    "duration_s",
                    "peak",
                    "cooldown_s",
                    "attack_s",
                    "decay_s",
                    "noise_decay_s",
                )
            )
            or not 0 <= contact["spatial_gain"] <= 1
            or not 0 <= contact["noise_gain"] <= 1
            or not contact["attack_s"] <= contact["duration_s"] / 2
            or not contact["duration_s"] <= contact["cooldown_s"] <= 5
            or contact["spatial_gain"] * a["peak_ceiling"] + contact["peak"]
            > a["peak_ceiling"]
            or len(contact["frequencies_hz"]) != len(contact["amplitudes"])
            or not contact["amplitudes"]
            or not any(contact["amplitudes"])
            or not all(
                math.isfinite(v) and 0 <= v <= 1 for v in contact["amplitudes"]
            )
            or not all(
                math.isfinite(v) and 0 < v < 24000
                for v in contact["frequencies_hz"]
            )
            or type(contact["seed"]) is not int
            or contact["seed"] < 0
        ):
            raise ValueError("Invalid boundary contact or headroom settings")
    if (
        len(cc["angles_deg"]) < 2
        or not 0 <= cc["first_onset_s"] < cc["last_onset_s"] < cc["scan_s"]
        or cc["pitch_hz"][0] <= 0
        or cc["pitch_hz"][1] >= 24000
    ):
        raise ValueError("Invalid scan parameters")

    cues = c.get("trial_cues", DEFAULT_CUES)
    if not isinstance(cues["enabled"], bool):
        raise ValueError("trial_cues.enabled must be boolean")
    if not 0 < cues["peak"] <= a["peak_ceiling"]:
        raise ValueError("Invalid procedural cue peak")
    for name in (
        "ramp_s",
        "leading_silence_s",
        "trailing_silence_s",
        "between_cues_s",
    ):
        if not np.isfinite(cues[name]) or not 0 <= cues[name] <= 5:
            raise ValueError("Invalid procedural cue timing")
    for kind in ("ready", "goal_reached"):
        spec = cues[kind]
        f, d = spec["frequencies_hz"], spec["durations_s"]
        if (
            not f
            or len(f) != len(d)
            or len(f) > 12
            or not all(
                np.isfinite(v) and 0 < v < a["sample_rate_hz"] / 2 for v in f
            )
            or not all(np.isfinite(v) and 0.001 <= v <= 2 for v in d)
            or not np.isfinite(spec["gap_s"])
            or not 0 <= spec["gap_s"] <= 2
        ):
            raise ValueError("Invalid procedural cue pattern")


def trial_config(cfg, spec):
    if "preset" in spec:
        raise ValueError("Pilot uses a fixed mapping")
    validate(cfg)
    return copy.deepcopy(cfg)
