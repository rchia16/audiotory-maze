"""PortAudio playback, logged sample clock, bounded producer queue."""

import json
import queue
import threading
import time
import wave
from pathlib import Path

import numpy as np

from collision_feedback import ContactMixer
from sound_design import Encoder


def pcm24(y):
    """Little-endian signed PCM24; audio output itself is float32."""
    x = np.rint(np.clip(y, -1, 1) * 8388607).astype(np.int32).ravel()
    return (
        np.column_stack((x & 255, (x >> 8) & 255, (x >> 16) & 255))
        .astype(np.uint8)
        .tobytes()
    )


class BlockRecorder:
    def __init__(self, folder, fs, record=True):
        self.path = Path(folder)
        self.log = open(self.path / "audio_blocks.jsonl", "w", buffering=1)
        self.wav = None
        if record:
            self.wav = wave.open(str(self.path / "presented.wav"), "wb")
            self.wav.setnchannels(2)
            self.wav.setsampwidth(3)
            self.wav.setframerate(fs)
        self.count = 0
        self.underflows = 0
        self.status_count = 0
        self.clipped = 0
        self.max_peak = 0.0
        self.max_render_ms = 0.0
        self.first_dac_ns = None
        self.contact_latencies = []
        self.max_mixed_peak = 0.0
        self.contact_started = 0
        self.contact_dropped = 0

    def record(self, y, info):
        self.log.write(json.dumps(info, allow_nan=False) + "\n")
        if self.wav:
            self.wav.writeframesraw(pcm24(y))
        self.count += len(y)
        self.max_mixed_peak = max(
            self.max_mixed_peak, info.get("mixed_peak", 0.0)
        )
        self.contact_started += len(info.get("contact_starts", []))
        self.contact_dropped += len(info.get("contact_dropped", []))
        for start in info.get("contact_starts", []):
            if start["estimated_dac_monotonic_ns"] is not None:
                self.contact_latencies.append(
                    (
                        start["estimated_dac_monotonic_ns"]
                        - start["monotonic_ns"]
                    )
                    / 1e6
                )
        self.underflows += int(info["underflow"])
        self.status_count += int(bool(info["portaudio_status"]))
        self.clipped += info.get("clipped_samples", 0)
        self.max_peak = max(self.max_peak, info.get("raw_peak", 0))
        self.max_render_ms = max(self.max_render_ms, info.get("render_ms", 0))
        if self.first_dac_ns is None and not info["underflow"]:
            self.first_dac_ns = info.get("estimated_dac_monotonic_ns")

    def close(self):
        self.log.close()
        if self.wav:
            self.wav.close()
        return dict(
            delivered_samples=self.count,
            application_underflow_blocks=self.underflows,
            portaudio_status_blocks=self.status_count,
            clipped_samples=self.clipped,
            raw_peak=self.max_peak,
            max_render_ms=self.max_render_ms,
            contact_cues_callback_started=self.contact_started,
            contact_cues_callback_dropped=self.contact_dropped,
            contact_request_to_estimated_dac_ms=self.contact_latencies,
            max_mixed_peak=self.max_mixed_peak,
            first_estimated_dac_monotonic_ns=self.first_dac_ns,
        )


class AudioEngine:
    """A producer renders ahead; callback copies, stamps and queues logs.

    Pose updates are atomic snapshots. Callback mixes a precomputed cue;
    no synthesis or file I/O in callback.
    Output underruns are logged, not silently reconstructed as stimuli.
    """

    def __init__(
        self,
        cfg,
        mode,
        seed,
        mapping,
        maze,
        pose,
        folder,
        device=None,
        contact_enabled=False,
        recorder=None,
        acquisition=None,
        visit_folder=None,
    ):
        self.cfg = cfg
        self.encoder = Encoder(cfg, mode, seed, mapping)
        self.snapshot = (maze, pose, 0, time.perf_counter_ns())
        self.ready = queue.Queue(maxsize=int(cfg["audio"]["queue_blocks"]))
        self.delivered = queue.Queue(
            maxsize=(acquisition["audio_queue_blocks"] if acquisition else 256)
        )
        self.segment = None
        self.writer = None
        self.writer_done = threading.Event()
        self.record_components = bool(
            acquisition and acquisition["record_components"]
        )
        if recorder is not None:
            from audio_recorder import AudioSegment

            self.segment = AudioSegment(
                recorder,
                visit_folder,
                "navigation",
                self.encoder.fs,
                components=self.record_components,
                gain=cfg["audio"]["output_gain"],
            )
            self.encoder.trace_observations = True
            self.encoder.trace_bubbles = True
        self.done = threading.Event()
        self.error = None
        self.device = device
        self.output_index = 0
        self.stream = None
        self.thread = None
        self.rec = BlockRecorder(
            folder, self.encoder.fs, cfg["audio"]["record_pcm"]
        )
        self.zero = np.zeros((self.encoder.n, 2), np.float32)
        self.closed = False
        self.contact_requests = queue.SimpleQueue()
        self.mixer = None
        contact = cfg.get("boundary_contact", {})
        if contact_enabled and contact.get("enabled"):
            self.mixer = ContactMixer(
                contact, self.encoder.fs, cfg["audio"]["output_gain"]
            )

    def request_contact(self, record):
        if self.mixer is not None:
            self.contact_requests.put(dict(record))

    def set_pose(self, maze, pose, revision):
        self.snapshot = (maze, pose, revision, time.perf_counter_ns())

    def _produce(self):
        try:
            while not self.done.is_set():
                if self.ready.full():
                    self.done.wait(0.001)
                    continue
                maze, pose, revision, pose_ns = self.snapshot
                start = time.perf_counter_ns()
                y, info = self.encoder.render(lambda a: maze.raycast(pose, a))
                if "rays" in info:
                    from observation_recorder import locate_rays

                    info["observations"] = [
                        dict(
                            rays=locate_rays(info.pop("rays"), pose.json()),
                            observation_sample=info["sample"],
                            pose=pose.json(),
                            map_id=maze.id,
                            pose_revision=revision,
                            pose_set_ns=pose_ns,
                        )
                    ]
                info.update(
                    pose=pose.json(),
                    map_id=maze.id,
                    pose_revision=revision,
                    pose_set_ns=pose_ns,
                    render_start_ns=start,
                    render_ms=(time.perf_counter_ns() - start) / 1e6,
                )
                self.ready.put((y, info), timeout=0.2)
        except Exception as exc:
            self.error = repr(exc)
            self.done.set()

    def _callback(self, outdata, frames, clock, status):
        now = time.perf_counter_ns()
        under = False
        if frames != self.encoder.n:
            outdata.fill(0)
            self.error = "Unexpected callback block size"
            y = outdata.copy()
            info = {}
            under = True
        else:
            try:
                y, info = self.ready.get_nowait()
            except queue.Empty:
                y, info = self.zero, {}
                under = True

        # Paired PortAudio and monotonic clocks. Estimated DAC time only.
        current = float(clock.currentTime)
        output = float(clock.outputBufferDacTime)
        delta = output - current
        dac = now + round(delta * 1e9) if np.isfinite(delta) else None
        spatial = y if self.record_components else None
        if self.mixer is not None:
            requests = []
            # Keep callback work bounded. Requests are already rate-limited.
            for _ in range(16):
                try:
                    requests.append(self.contact_requests.get_nowait())
                except queue.Empty:
                    break
            y, starts, drops = self.mixer.mix(y, requests)
            starts = [
                dict(
                    r, sample=self.output_index, estimated_dac_monotonic_ns=dac
                )
                for r in starts
            ]
            peak = float(np.max(np.abs(y)))
            info = dict(
                info,
                contact_starts=starts,
                contact_dropped=drops,
                contact_mix=True,
                spatial_gain=self.mixer.spatial_gain,
                mixed_peak=peak,
                clipped_samples=info.get("clipped_samples", 0)
                + int(
                    np.count_nonzero(
                        np.abs(y) > self.cfg["audio"]["peak_ceiling"]
                    )
                ),
                raw_peak=max(info.get("raw_peak", 0.0), peak),
            )
        outdata[:] = y
        info = dict(
            info,
            delivered_sample=self.output_index,
            frames=frames,
            callback_monotonic_ns=now,
            portaudio_current_s=current if np.isfinite(current) else None,
            portaudio_dac_s=output if np.isfinite(output) else None,
            estimated_dac_monotonic_ns=dac,
            underflow=under,
            portaudio_status=str(status) if status else "",
        )
        self.output_index += frames
        components = None
        if spatial is not None:
            spatial = spatial * (self.mixer.spatial_gain if self.mixer else 1)
            components = dict(spatial=spatial, feedback=y - spatial)
        try:
            self.delivered.put_nowait((y, info, components))
        except queue.Full:
            self.error = "Audio recording queue overflow"
            self.done.set()

    def start(self):
        try:
            import sounddevice as sd
        except ImportError as exc:
            raise RuntimeError(
                "Install sounddevice for interactive audio"
            ) from exc
        self.thread = threading.Thread(target=self._produce, daemon=True)
        self.thread.start()
        until = time.monotonic() + 10
        while not self.ready.full():
            if self.error or time.monotonic() > until:
                raise RuntimeError(self.error or "Audio prefill timeout")
            time.sleep(0.001)
        self.stream = sd.OutputStream(
            samplerate=self.encoder.fs,
            blocksize=self.encoder.n,
            channels=2,
            dtype="float32",
            device=self.device,
            callback=self._callback,
        )
        self.writer = threading.Thread(target=self._write, daemon=True)
        self.writer.start()
        self.stream.start()
        return dict(
            device=str(self.stream.device),
            device_info=dict(sd.query_devices(self.stream.device)),
            portaudio_version=list(sd.get_portaudio_version()),
            sounddevice_version=sd.__version__,
            latency_s=float(self.stream.latency),
            sample_rate_hz=float(self.stream.samplerate),
            blocksize=int(self.stream.blocksize),
        )

    def _record(self, y, info, components):
        self.rec.record(y, info)
        if self.segment:
            self.segment.write(y, info, components)

    def _write(self):
        try:
            while not self.writer_done.is_set() or not self.delivered.empty():
                try:
                    self._record(*self.delivered.get(timeout=0.05))
                except queue.Empty:
                    continue
        except Exception as exc:
            self.error = repr(exc)
            self.done.set()

    def poll(self):
        if self.writer is not None:
            return
        while True:
            try:
                self._record(*self.delivered.get_nowait())
            except queue.Empty:
                break

    def stop(self, interrupted=True):
        if self.closed:
            return self.summary
        self.done.set()
        try:
            if self.stream:
                # Abort discards queued hardware buffers promptly; log
                # scheduled DAC time, not guaranteed acoustic completion.
                try:
                    self.stream.abort()
                finally:
                    self.stream.close()
        except Exception as exc:
            self.error = self.error or repr(exc)
        finally:
            if self.thread:
                self.thread.join(timeout=2)
            self.writer_done.set()
            if self.writer:
                self.writer.join(timeout=15)
                if self.writer.is_alive():
                    self.error = "Audio writer did not stop"
            else:
                self.poll()
            self.summary = self.rec.close()
            if self.segment:
                from config import file_hash

                legacy = self.rec.path / "presented.wav"
                if legacy.exists():
                    self.segment.emit(
                        "segments",
                        "legacy_waveform",
                        legacy_file=str(
                            legacy.relative_to(self.segment.folder)
                        ),
                        legacy_sha256=file_hash(legacy),
                    )
                self.segment.close(interrupted=interrupted, error=self.error)
            self.summary["audio_error"] = self.error
            self.summary["producer_still_alive"] = bool(
                self.thread and self.thread.is_alive()
            )
            self.summary["undelivered_rendered_blocks"] = self.ready.qsize()
            pending = 0
            while True:
                try:
                    self.contact_requests.get_nowait()
                    pending += 1
                except queue.Empty:
                    break
            self.summary["contact_cues_not_started_at_stop"] = pending
            self.summary["contact_cue_tail_unfinished"] = bool(
                self.mixer is not None and self.mixer.active is not None
            )
            self.closed = True
        return self.summary
