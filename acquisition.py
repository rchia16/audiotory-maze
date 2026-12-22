"""Session-level append-only acquisition, with bounded IPC and native logs."""

import json
import queue
import threading
import time
import uuid
from pathlib import Path

from config import save_json
from event_schema import CODES, STREAMS
from experiment_clock import ExperimentClock


def validate_acquisition(acq, lsl):
    if acq["schema_version"] != 1 or lsl["schema_version"] != 1:
        raise ValueError("Unknown acquisition schema")
    if (
        not 0 < acq["pose_rate_hz"] <= 200
        or acq["queue_records"] < 128
        or acq["audio_queue_blocks"] < 16
        or acq["clock_anchor_interval_s"] <= 0
        or acq["maximum_pose_gap_s"] <= 0
    ):
        raise ValueError("Invalid acquisition settings")
    if not acq["record_final_audio"]:
        raise ValueError("Final audio recording is mandatory for study visits")
    if lsl["required"] and not lsl["markers"]:
        raise ValueError("Required LSL needs the marker stream")
    if lsl["required"] and not lsl["enabled"]:
        raise ValueError("Required LSL must be enabled")
    if lsl["waveform"]:
        raise ValueError("Raw waveform LSL is unsupported; use native WAV")


class Recorder:
    """Producer interface; every record receives a source-side unique ID."""

    def __init__(self, visit_id, recording_id, sink, context=None):
        self.visit_id = visit_id
        self.recording_id = recording_id
        self.sink = sink
        self.context = context or {}
        self.failed = None
        self.attempt_counter = 0

    def context_for(self, index, attempt=None):
        self.attempt_counter += 1
        self.context = dict(
            trial_id=f"{self.visit_id}:trial-{index:04d}",
            attempt_id=attempt or uuid.uuid4().hex,
            attempt_sequence=self.attempt_counter,
            trial_index=index,
        )
        return self.context.copy()

    def record(
        self, stream, event, *, context=None, monotonic_ns=None, **fields
    ):
        ns = time.perf_counter_ns() if monotonic_ns is None else monotonic_ns
        row = dict(
            schema_version=1,
            visit_id=self.visit_id,
            recording_id=self.recording_id,
            **(self.context if context is None else context),
        )
        row.update(fields)
        row.update(
            stream=stream,
            event=event,
            code=CODES.get(event, 0),
            event_id=uuid.uuid4().hex,
            monotonic_ns=int(ns),
        )
        self.sink(row)
        return row["event_id"]


class Acquisition(Recorder):
    """One writer owns native journals, clock mapping and optional LSL."""

    def __init__(self, folder, visit_id, acq, lsl):
        validate_acquisition(acq, lsl)
        self.folder = Path(folder)
        self.settings = acq
        self.lsl_settings = lsl
        self.outlets = None
        self.errors = []
        self.recording_id = uuid.uuid4().hex
        self.queue = queue.Queue(maxsize=int(acq["queue_records"]))
        self.closed = False
        self.counts = {}
        self.sequence = 0
        if lsl["enabled"]:
            try:
                from lsl_streams import LSLOutlets

                self.outlets = LSLOutlets(
                    lsl, visit_id, self.recording_id, acq["pose_rate_hz"]
                )
                if lsl["required"]:
                    print(
                        "Start LabRecorder and select AML outlets now.",
                        flush=True,
                    )
                    self.outlets.wait_for_consumers(
                        lsl.get("consumer_timeout_s", 120)
                    )
            except Exception as exc:
                if lsl["required"]:
                    raise RuntimeError("Required LSL unavailable") from exc
                self.errors.append("LSL unavailable: " + repr(exc))
        self.clock = ExperimentClock(
            self.outlets.lib.local_clock if self.outlets else None
        )
        super().__init__(visit_id, self.recording_id, self.submit)
        for relative in STREAMS.values():
            path = self.folder / relative
            path.parent.mkdir(parents=True, exist_ok=True)
        (self.folder / "eeg").mkdir(exist_ok=True)
        self.thread = threading.Thread(target=self._write, daemon=True)
        self.thread.start()
        self.record("events", "session_start", context={})

    def submit(self, row):
        if self.closed or self.failed:
            raise RuntimeError(self.failed or "Acquisition already closed")
        try:
            self.queue.put_nowait(row)
        except queue.Full:
            self.failed = "Acquisition queue overflow"
            raise RuntimeError(self.failed)

    def _write(self):
        files = {}
        next_anchor = 0
        anchor_id = 0
        interval_ns = round(self.settings["clock_anchor_interval_s"] * 1e9)
        disconnected = False
        try:
            while True:
                try:
                    row = self.queue.get(timeout=min(1, interval_ns / 1e9))
                except queue.Empty:
                    row = {}
                if row is None:
                    break
                now = time.perf_counter_ns()
                if now >= next_anchor:
                    anchor = self.clock.sample()
                    anchor_id += 1
                    anchor.update(
                        recording_id=self.recording_id,
                        visit_id=self.visit_id,
                        anchor_id=anchor_id,
                    )
                    with (self.folder / STREAMS["anchors"]).open("a") as f:
                        f.write(json.dumps(anchor) + "\n")
                    next_anchor = now + interval_ns
                    if (
                        self.outlets
                        and self.lsl_settings["required"]
                        and not self.outlets.has_consumers()
                        and not disconnected
                    ):
                        self.errors.append("Required LSL consumer disconnected")
                        disconnected = True
                if not row:
                    continue
                self.sequence += 1
                row["sequence"] = self.sequence
                row["recording_elapsed_s"] = (
                    row["monotonic_ns"] - self.clock.start_ns
                ) / 1e9
                row["clock_anchor_id"] = anchor_id
                row["lsl_time_s"] = self.clock.map(row["monotonic_ns"])
                kind = row["stream"]
                if kind not in files:
                    files[kind] = (self.folder / STREAMS[kind]).open(
                        "a", buffering=1, encoding="utf-8"
                    )
                files[kind].write(json.dumps(row, allow_nan=False) + "\n")
                self.counts[kind] = self.counts.get(kind, 0) + 1
                if self.outlets:
                    try:
                        self.outlets.push(row)
                    except Exception as exc:
                        self.errors.append("LSL push failed: " + repr(exc))
                        self.outlets = None
        except Exception as exc:
            self.failed = repr(exc)
        finally:
            for f in files.values():
                f.close()

    def close(self):
        if self.closed:
            return
        if self.thread.is_alive():
            try:
                self.record("events", "session_end", context={})
            except RuntimeError:
                pass
            while self.thread.is_alive():
                try:
                    self.queue.put(None, timeout=0.1)
                    break
                except queue.Full:
                    continue
            self.thread.join(timeout=15)
        self.closed = True
        if self.thread.is_alive():
            self.failed = "Acquisition writer did not stop"
        info = dict(
            recording_id=self.recording_id,
            visit_id=self.visit_id,
            counts=self.counts,
            errors=self.errors,
            native_error=self.failed,
            lsl_requested=self.lsl_settings["enabled"],
            lsl_required=self.lsl_settings["required"],
        )
        save_json(
            self.folder / "provenance" / f"recording-{self.recording_id}.json",
            info,
        )
        if self.failed or (self.lsl_settings["required"] and self.errors):
            raise RuntimeError(self.failed or "; ".join(self.errors))


class PipeRecorder(Recorder):
    """Bounded child-side writer; serialises pipe writes in one thread."""

    def __init__(self, visit_id, recording_id, connection, context, capacity):
        self.connection = connection
        self.queue = queue.Queue(maxsize=capacity)
        super().__init__(visit_id, recording_id, self.submit, context)
        self.thread = threading.Thread(target=self._send, daemon=True)
        self.thread.start()

    def submit(self, row):
        if self.failed:
            raise RuntimeError(self.failed)
        try:
            self.queue.put_nowait(row)
        except queue.Full:
            self.failed = "Navigation acquisition queue overflow"
            raise RuntimeError(self.failed)

    def _send(self):
        try:
            while True:
                row = self.queue.get()
                if row is None:
                    break
                self.connection.send(row)
        except Exception as exc:
            self.failed = repr(exc)
        finally:
            self.connection.close()

    def close(self):
        while self.thread.is_alive():
            try:
                self.queue.put(None, timeout=0.1)
                break
            except queue.Full:
                continue
        self.thread.join(timeout=15)
        if self.failed or self.thread.is_alive():
            raise RuntimeError(self.failed or "Navigation writer did not stop")
