"""Offline reconstruction. No retrospective markers sent to LSL."""

import wave
from collections import defaultdict

from acquisition_qc import inspect_visit
from audio_engine import pcm24
from dataset_export import rows

from .score import movement
from .stimuli import FS, Scanner, evidence_sample, silence


def reconstruct(folder, cfg, trial, result, blocks, samples):
    g, sensory = trial["geometry"], trial["sensory"]

    def stream(key):
        return Scanner(cfg, sensory, g[key], trial["seed"], trial["mapping"])

    actual = stream("after")
    changed = trial["probe_id"] not in (None, "FLEX0")
    original = stream("before") if changed else None
    evidence = index = None
    path = folder / "audio/segments" / (result["spatial_segment"] + ".wav")
    with wave.open(str(path)) as f:
        for row in blocks:
            if row.get("underflow") or row["portaudio_status"]:
                raise ValueError("Audio dropout")
            if row.get("silent"):
                audio = silence(0.05)
            else:
                pose = row["render_pose"]
                audio, _, spatial = actual.block(pose, row["knock"])
                if original and evidence is None:
                    reference = original.block(pose)[2]
                    delta = (spatial - reference) * sensory["gain"]
                    offset = evidence_sample(delta, cfg["settings"])
                    if offset is not None:
                        index = row["delivered_sample"] + offset
                        ns = row["estimated_dac_monotonic_ns"]
                        evidence = (ns - result["onset_ns"]) / 1e9 + offset / FS
            if f.readframes(len(audio)) != pcm24(audio * sensory["gain"]):
                raise ValueError("Replayed PCM differs from submitted waveform")
        if not blocks or f.readframes(1):
            raise ValueError("Missing sample mapping")
    metrics = movement(
        trial, samples, result["outcome"], evidence, cfg["settings"]
    )
    return dict(
        metrics,
        evidence_sample=index,
        evidence_method="offline paired C-scan RMS estimate",
        criterion_rms=cfg["settings"]["evidence_rms"],
        criterion_s=cfg["settings"]["evidence_window_s"],
    )


def replay(folder, lock, results):
    blocks = defaultdict(list)
    for row in rows(folder / "audio/audio_clock.jsonl"):
        if row["segment_kind"] == "navigation":
            blocks[row["segment_id"]].append(row)
    poses = defaultdict(list)
    for row in rows(folder / "beh/trajectory.jsonl"):
        p = [row["x_m"], row["y_m"], row["heading_rad"]]
        poses[row["attempt_id"]].append((row["elapsed_s"], p, row["blocked"]))
    scored = []
    for result in results:
        trial = lock["plan"]["trials"][result["planned_order"]]
        if result["outcome"] in ("timeout", "goal"):
            metrics = reconstruct(
                folder,
                lock["config"],
                trial,
                result,
                blocks[result["spatial_segment"]],
                poses[result["attempt_id"]],
            )
            result = dict(result, **metrics)
        scored.append(result)
    return scored


def qc(folder):
    report = inspect_visit(folder)
    clocks = {}
    drift = []
    for row in rows(folder / "audio/audio_clock.jsonl"):
        ns = row["estimated_dac_monotonic_ns"]
        if ns is None:
            report["errors"].append("Missing DAC estimate")
        else:
            start = clocks.setdefault(row["segment_id"], ns)
            drift.append((ns - start) / 1e9 - row["delivered_sample"] / FS)
    report["max_abs_clock_residual_s"] = max(map(abs, drift), default=None)
    report["pass"] = report["pass_"] = not report["errors"]
    return report
