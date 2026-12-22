"""Capture callback-submitted output, timing, and optional additive stems."""

import bisect
import queue
import threading
import time
import uuid
import wave
from pathlib import Path

import numpy as np

from config import file_hash


def clock_fields(clock, status):
    now = time.perf_counter_ns()
    current, dac = float(clock.currentTime), float(clock.outputBufferDacTime)
    valid = np.isfinite(current) and np.isfinite(dac)
    return dict(
        callback_monotonic_ns=now,
        portaudio_current_s=current if np.isfinite(current) else None,
        portaudio_dac_s=dac if np.isfinite(dac) else None,
        estimated_dac_monotonic_ns=(
            now + round((dac - current) * 1e9) if valid else None
        ),
        portaudio_status=str(status) if status else "",
    )


class AudioSegment:
    """Non-callback writer for a segment. Audio is PCM24 callback output."""

    def __init__(
        self,
        recorder,
        folder,
        kind,
        fs,
        source=None,
        source_hash=None,
        components=False,
        gain=None,
    ):
        self.recorder = recorder
        self.context = recorder.context.copy()
        self.id = uuid.uuid4().hex
        self.kind, self.fs = kind, fs
        self.folder = Path(folder)
        self.path = self.folder / "audio/segments" / (self.id + ".wav")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.wav = self.open_wave(self.path)
        self.stems = {}
        if components:
            for name in ("spatial", "feedback", "speech"):
                self.stems[name] = self.open_wave(
                    self.path.with_name(f"{self.id}_{name}.wav")
                )
        self.frames = 0
        self.pending_events = []
        self.static_trace = {}
        self.scan_state = {}
        self.closed = False
        self.first = None
        self.last = None
        self.status_count = 0
        self.underflow_count = 0
        self.request_ns = time.perf_counter_ns()
        self.source, self.source_hash = source, source_hash
        self.gain = gain
        self.emit(
            "segments",
            "segment_requested",
            self.request_ns,
            source=source,
            source_sha256=source_hash,
            gain=gain,
        )

    def open_wave(self, path):
        w = wave.open(str(path), "wb")
        w.setparams((2, 3, self.fs, 0, "NONE", "not compressed"))
        return w

    def emit(self, stream, event, ns=None, **fields):
        return self.recorder.record(
            stream,
            event,
            context=self.context,
            monotonic_ns=ns,
            segment_id=self.id,
            segment_kind=self.kind,
            **fields,
        )

    def write(self, audio, info, components=None):
        from audio_engine import pcm24

        if info["delivered_sample"] != self.frames:
            raise RuntimeError("Noncontiguous delivered sample index")
        self.wav.writeframesraw(pcm24(audio))
        for name, w in self.stems.items():
            x = (components or {}).get(name)
            if x is None:
                x = (
                    audio
                    if name == self.component_name()
                    else np.zeros_like(audio)
                )
            w.writeframesraw(pcm24(x))
        ns = info.get("estimated_dac_monotonic_ns")
        callback_ns = info["callback_monotonic_ns"]
        if self.frames == 0:
            self.first = ns
            tag = {
                "ready": "ready_onset",
                "goal_reached": "goal_onset",
                "speech": "speech_onset",
                "response_cue": "response_cue_onset",
                "feedback": "feedback_onset",
            }.get(self.kind, "spatial_onset")
            self.emit(
                "events",
                tag,
                ns or callback_ns,
                timing_source="estimated_dac" if ns else "callback",
            )
        self.last = (
            None if ns is None else ns + round(len(audio) / self.fs * 1e9)
        )
        info = dict(info)
        if self.static_trace:
            keys = sorted(self.static_trace)
            start = info["delivered_sample"]
            end = start + len(audio)
            info["sample"] = start
            info["events"] = []
            info["observations"] = []
            from observation_recorder import locate_rays

            for key in keys[
                bisect.bisect_left(keys, start) : bisect.bisect_left(keys, end)
            ]:
                trace = self.static_trace[key]
                src = trace["info"]
                offset = trace["interval_offset_samples"]
                info["events"].extend(
                    dict(
                        ev,
                        onset_sample=ev["onset_sample"] + offset,
                        observation_sample=(
                            ev["observation_sample"] + offset
                            if ev.get("observation_sample") is not None
                            else None
                        ),
                    )
                    for ev in src["events"]
                )
                if "rays" in src:
                    info["observations"].append(
                        dict(
                            observation_sample=trace["source_sample"],
                            rays=locate_rays(src["rays"], trace["pose"]),
                            pose=trace["pose"],
                            map_id=trace["map_id"],
                            scene_index=trace["scene_index"],
                        )
                    )
        clock_row = {
            k: v
            for k, v in info.items()
            if k not in ("events", "rays", "observations")
        }
        self.emit("audio_clock", "audio_block", callback_ns, **clock_row)
        for item in info.get("events", []):
            # Scheduled encoder onset can fall in a later output block.
            self.pending_events.append(dict(item))
            if item["cue"] == "scan":
                key = item["observation_sample"]
                state = self.scan_state.setdefault(key, [])
                state.append(item["onset_sample"])
            self.emit(
                "audio_events",
                "encoder_event",
                callback_ns,
                **item,
                source_block_sample=info.get("sample"),
                generating_delivered_sample=info["delivered_sample"],
            )
        for snapshot in info.get("observations", []):
            self.emit(
                "observations",
                "encoder_observation",
                callback_ns,
                **snapshot,
                source_block_sample=info.get("sample"),
                generating_delivered_sample=info["delivered_sample"],
            )
        if info.get("sample") is not None and not info.get("underflow"):
            source_start = info["sample"]
            source_end = source_start + info.get("stimulus_frames", len(audio))
            rest = []
            for event in self.pending_events:
                onset = event["onset_sample"]
                if source_start <= onset < source_end:
                    delivered = self.frames + onset - source_start
                    onset_ns = (
                        ns + round((onset - source_start) / self.fs * 1e9)
                        if ns is not None
                        else callback_ns
                    )
                    self.emit(
                        "audio_events",
                        "encoder_onset",
                        onset_ns,
                        **event,
                        delivered_onset_sample=delivered,
                        timing_source="estimated_dac"
                        if ns is not None
                        else "callback",
                    )
                    if event["cue"] == "scan":
                        key = event["observation_sample"]
                        scheduled = self.scan_state[key]
                        if onset == min(scheduled):
                            self.emit(
                                "events",
                                "scan_start",
                                onset_ns,
                                observation_sample=key,
                                delivered_onset_sample=delivered,
                                timing_source="estimated_dac"
                                if ns
                                else "callback",
                            )
                        if onset == max(scheduled):
                            self.emit(
                                "events",
                                "scan_end",
                                onset_ns,
                                observation_sample=key,
                                delivered_onset_sample=delivered,
                                timing_source="last_tone_onset",
                            )
                            del self.scan_state[key]
                elif onset >= source_end:
                    rest.append(event)
            self.pending_events = rest
        for start in info.get("contact_starts", []):
            self.emit(
                "events",
                "contact_onset",
                ns or callback_ns,
                contact=start,
                timing_source="estimated_dac" if ns else "callback",
            )
        self.frames += len(audio)
        self.status_count += bool(info["portaudio_status"])
        self.underflow_count += bool(info.get("underflow"))

    def component_name(self):
        if self.kind == "speech":
            return "speech"
        if self.kind in ("ready", "goal_reached", "response_cue", "feedback"):
            return "feedback"
        return "spatial"

    def close(self, interrupted=False, error=None):
        if self.closed:
            return
        self.closed = True
        self.wav.close()
        for w in self.stems.values():
            w.close()
        tag = {
            "speech": "speech_offset",
            "ready": "ready_offset",
            "goal_reached": "goal_offset",
            "feedback": "feedback_offset",
            "response_cue": "response_cue_offset",
        }.get(self.kind, "spatial_offset")
        self.emit(
            "events",
            tag,
            self.last,
            timing_source="estimated_dac_end" if self.last else "request",
            interrupted=interrupted,
        )
        self.emit(
            "segments",
            "segment_closed",
            frames=self.frames,
            sample_rate_hz=self.fs,
            file=self.path.relative_to(self.folder).as_posix(),
            sha256=file_hash(self.path),
            first_estimated_dac_ns=self.first,
            last_estimated_dac_end_ns=self.last,
            interrupted=interrupted,
            error=error,
            pending_scheduled_events=len(self.pending_events),
            portaudio_status_blocks=self.status_count,
            application_underflow_blocks=self.underflow_count,
            components={
                name: file_hash(self.path.with_name(f"{self.id}_{name}.wav"))
                for name in self.stems
            },
        )


class StaticPlayer:
    """PortAudio callback playback, bounded handoff to a disk writer."""

    def __init__(self, audio, fs, device, segment, queue_blocks=256):
        self.audio = np.asarray(audio, dtype=np.float32)
        if (
            self.audio.ndim != 2
            or self.audio.shape[1] != 2
            or not len(self.audio)
            or not np.isfinite(self.audio).all()
            or np.max(np.abs(self.audio)) > 1
        ):
            raise ValueError("Invalid static stereo waveform")
        self.fs, self.device = fs, device
        self.segment = segment
        self.queue = queue.Queue(maxsize=queue_blocks)
        self.index = 0
        self.error = None
        self.stream = None
        self.thread = None
        self.done = threading.Event()
        self.first_dac_ns = None

    def callback(self, outdata, frames, clock, status):
        import sounddevice as sd

        count = min(frames, len(self.audio) - self.index)
        outdata.fill(0)
        outdata[:count] = self.audio[self.index : self.index + count]
        info = clock_fields(clock, status)
        if self.index == 0:
            self.first_dac_ns = info["estimated_dac_monotonic_ns"]
        info.update(
            delivered_sample=self.index,
            frames=frames,
            stimulus_frames=count,
            underflow=False,
        )
        if status:
            self.error = str(status)
        try:
            self.queue.put_nowait((outdata.copy(), info))
        except queue.Full:
            self.error = "Static audio writer queue overflow"
            raise sd.CallbackAbort
        self.index += frames
        if self.index >= len(self.audio):
            raise sd.CallbackStop

    def _write(self):
        try:
            while not self.done.is_set() or not self.queue.empty():
                try:
                    y, info = self.queue.get(timeout=0.05)
                except queue.Empty:
                    continue
                if self.segment:
                    self.segment.write(y, info)
        except Exception as exc:
            self.error = repr(exc)

    def start(self):
        import sounddevice as sd

        self.thread = threading.Thread(target=self._write, daemon=True)
        self.thread.start()
        try:
            self.stream = sd.OutputStream(
                samplerate=self.fs,
                channels=2,
                dtype="float32",
                blocksize=2400,
                device=self.device,
                callback=self.callback,
            )
            self.stream.start()
            if self.segment:
                self.segment.emit(
                    "segments",
                    "device_opened",
                    device=str(self.stream.device),
                    sample_rate_hz=float(self.stream.samplerate),
                    blocksize=int(self.stream.blocksize),
                    latency_s=float(self.stream.latency),
                    portaudio_version=list(sd.get_portaudio_version()),
                    sounddevice_version=sd.__version__,
                )
        except Exception as exc:
            self.error = "Audio start failed: " + repr(exc)
            raise

    @property
    def active(self):
        return self.stream is not None and self.stream.active

    def close(self, interrupted=False):
        try:
            if self.stream:
                if interrupted or self.error:
                    self.stream.abort()
                else:
                    self.stream.stop()
                self.stream.close()
        except Exception as exc:
            self.error = self.error or repr(exc)
        finally:
            self.done.set()
            if self.thread:
                self.thread.join(timeout=15)
                if self.thread.is_alive():
                    self.error = "Static audio writer did not stop"
            if not interrupted and self.index < len(self.audio):
                self.error = self.error or "Static playback incomplete"
            if self.segment:
                self.segment.close(interrupted, self.error)
        if self.error:
            raise RuntimeError(self.error)
