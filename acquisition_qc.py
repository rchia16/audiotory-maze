"""Native acquisition integrity and coverage checks; never signal EEG quality."""

import json
import wave
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

import numpy as np

from config import digest, file_hash
from dataset_export import rows
from event_schema import STREAMS


def pcm24_values(raw):
    """Decode interleaved signed little-endian PCM24 without float error."""
    octets = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
    values = (
        octets[:, 0].astype(np.int32)
        | (octets[:, 1].astype(np.int32) << 8)
        | (octets[:, 2].astype(np.int32) << 16)
    )
    return (values ^ 0x800000) - 0x800000


def component_residual(path, stems):
    """Return maximum integer-sample additive residual, chunked."""
    from contextlib import ExitStack

    peak = 0
    with ExitStack() as stack:
        final = stack.enter_context(wave.open(str(path)))
        parts = [stack.enter_context(wave.open(str(p))) for p in stems]
        if any(p.getparams() != final.getparams() for p in parts):
            raise ValueError("Component formats or lengths differ")
        while raw := final.readframes(48000):
            ref = pcm24_values(raw)
            summed = sum(pcm24_values(p.readframes(48000)) for p in parts)
            peak = max(peak, int(np.max(np.abs(ref - summed))))
    return peak


def inspect_visit(folder):
    folder = Path(folder)
    errors, warnings = [], []
    ids, records = set(), defaultdict(list)
    for stream, rel in STREAMS.items():
        if stream == "anchors":
            continue
        try:
            for row in rows(folder / rel):
                if row["event_id"] in ids:
                    errors.append("Duplicate event ID")
                ids.add(row["event_id"])
                records[stream].append(row)
                if stream != row["stream"]:
                    errors.append("Wrong stream")
        except (ValueError, KeyError) as exc:
            errors.append(f"Invalid {rel}: {exc}")
    blocks = defaultdict(list)
    for row in records["audio_clock"]:
        blocks[row["segment_id"]].append(row)
    closed = {}
    requested = set()
    legacy = {}
    residuals = {}
    for row in records["segments"]:
        sid = row["segment_id"]
        if row["event"] == "legacy_waveform":
            legacy[sid] = row
        if row["event"] == "segment_requested":
            if sid in requested:
                errors.append("Duplicate segment request: " + sid)
            requested.add(sid)
        if row["event"] != "segment_closed":
            continue
        if sid in closed:
            errors.append("Duplicate segment close: " + sid)
        closed[sid] = row
        path = folder / row["file"]
        try:
            if file_hash(path) != row["sha256"]:
                errors.append("Waveform digest mismatch: " + sid)
            with wave.open(str(path)) as w:
                if w.getnframes() != row["frames"] or w.getparams()[:3] != (
                    2,
                    3,
                    row["sample_rate_hz"],
                ):
                    errors.append("Waveform frame or format mismatch: " + sid)
            n = 0
            for block in blocks[sid]:
                if block["delivered_sample"] != n:
                    errors.append("Audio sample gap: " + sid)
                n += block["frames"]
            if n != row["frames"]:
                errors.append("Audio block count mismatch: " + sid)
            if (
                not row["frames"]
                or row["error"]
                or row["portaudio_status_blocks"]
                or row["application_underflow_blocks"]
            ):
                errors.append("Audio playback failure: " + sid)
            if row["interrupted"]:
                warnings.append("Audio segment aborted: " + sid)
            stems = []
            for name, sha in row.get("components", {}).items():
                stem = path.with_name(f"{sid}_{name}.wav")
                stems.append(stem)
                if file_hash(stem) != sha:
                    errors.append("Component digest mismatch: " + sid)
            if stems:
                residuals[sid] = component_residual(path, stems)
                if residuals[sid] > 2:
                    errors.append("Component sum mismatch: " + sid)
        except (OSError, ValueError, wave.Error) as exc:
            errors.append(f"Missing or invalid WAV {sid}: {exc}")
    for sid, row in legacy.items():
        try:
            if (
                file_hash(folder / row["legacy_file"]) != row["legacy_sha256"]
                or sid not in closed
                or row["legacy_sha256"] != closed[sid]["sha256"]
            ):
                errors.append("Legacy/canonical WAV mismatch: " + sid)
        except OSError as exc:
            errors.append(f"Legacy WAV unavailable: {exc}")
    for sid in set(closed) - requested:
        errors.append("Unrequested segment: " + sid)
    for sid in set(blocks) - set(closed):
        errors.append("Audio blocks lack closed segment: " + sid)
    observations = {
        (r["segment_id"], r["observation_sample"])
        for r in records["observations"]
    }
    for row in records["audio_events"]:
        sid = row["segment_id"]
        sample = row.get("observation_sample")
        if sample is not None and (sid, sample) not in observations:
            errors.append("Missing encoder observation: " + sid)
        if row["event"] == "encoder_onset" and (
            sid not in closed
            or not 0 <= row["delivered_onset_sample"] < closed[sid]["frames"]
        ):
            errors.append("Encoder onset outside waveform: " + sid)
    for sid in requested - set(closed):
        errors.append("Unclosed audio segment: " + sid)
    grouped = defaultdict(list)
    for row in records["pose"]:
        grouped[row["attempt_id"]].append(row["monotonic_ns"])
    largest = max(
        (
            (b - a) / 1e9
            for times in grouped.values()
            for a, b in pairwise(times)
        ),
        default=0,
    )
    for attempt, times in grouped.items():
        if any(b < a for a, b in pairwise(times)):
            errors.append("Nonmonotonic pose timestamps: " + attempt)
    limit = 0.1
    lock = folder / "lock.json"
    if lock.exists():
        locked = json.loads(lock.read_text())
        if digest(locked["data"]) != locked["hash"]:
            errors.append("Visit lock digest mismatch")
        limit = locked["data"]["config"]["acquisition"]["maximum_pose_gap_s"]
        for name, pattern in (
            ("masters.json", "stim_{:04d}.wav"),
            ("master_traces.json", "stim_{:04d}_trace.jsonl"),
        ):
            index = folder / name
            if index.exists():
                for key, sha in json.loads(index.read_text()).items():
                    path = folder / pattern.format(int(key))
                    if not path.exists() or file_hash(path) != sha:
                        errors.append(
                            "Locked master missing/changed: " + path.name
                        )
        segment_attempts = {r.get("attempt_id") for r in closed.values()}
        for path in folder.glob("result_*.json"):
            result = json.loads(path.read_text())
            attempt = result.get("attempt_id")
            if attempt not in segment_attempts:
                errors.append(
                    "Completed step lacks recorded audio: " + path.name
                )
            if result["kind"] == "navigation" and attempt not in grouped:
                errors.append("Completed navigation lacks pose: " + path.name)
    if largest > limit:
        warnings.append(f"Pose gap {largest:.3f} s exceeds {limit:g} s")
    counts = defaultdict(Counter)
    sequences = defaultdict(list)
    anchors = {
        (r["recording_id"], r.get("anchor_id"))
        for r in rows(folder / STREAMS["anchors"])
    }
    for stream, entries in records.items():
        for row in entries:
            rid = row["recording_id"]
            counts[rid][stream] += 1
            sequences[rid].append(row["sequence"])
            if (rid, row.get("clock_anchor_id")) not in anchors:
                errors.append("Missing clock anchor: " + rid)
    finished = set()
    for path in (folder / "provenance").glob("recording-*.json"):
        d = json.loads(path.read_text())
        rid = d["recording_id"]
        finished.add(rid)
        if dict(counts[rid]) != d["counts"]:
            errors.append("Recording count mismatch: " + rid)
        if sorted(sequences[rid]) != list(range(1, len(sequences[rid]) + 1)):
            errors.append("Missing or duplicate recording sequence: " + rid)
        if d["native_error"]:
            errors.append(d["native_error"])
        (errors if d["lsl_required"] else warnings).extend(d["errors"])
    for rid in set(counts) - finished:
        errors.append("Recording has no final provenance: " + rid)
    if not records["events"]:
        errors.append("No event records")
    if not records["segments"]:
        warnings.append("No audio segments recorded")
    return dict(
        pass_=not errors,
        errors=errors,
        warnings=warnings,
        counts={k: len(v) for k, v in records.items()},
        largest_pose_gap_s=largest,
        audio_segments=len(closed),
        max_component_residual_pcm24_lsb=max(residuals.values(), default=None),
        **{"pass": not errors},
    )
