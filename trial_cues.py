"""Non-spatial procedural cues, played outside experimental trials."""

import json
import time
import wave
from pathlib import Path

import numpy as np

from audio_engine import pcm24
from config import file_hash


def cue_waveform(settings, kind, fs, output_gain=1.0):
    """Deterministic diotic sine sequences, 48-kHz float32 stereo."""
    spec = settings[kind]
    parts = [np.zeros(round(settings["leading_silence_s"] * fs))]
    for i, (freq, dur) in enumerate(
        zip(spec["frequencies_hz"], spec["durations_s"])
    ):
        n = round(dur * fs)
        t = np.arange(n) / fs
        tone = np.sin(2 * np.pi * float(freq) * t)
        ramp = min(n // 2, round(settings["ramp_s"] * fs))
        if ramp:
            fade = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, ramp))
            tone[:ramp] *= fade
            tone[-ramp:] *= fade[::-1]
        parts.append(tone)
        if i + 1 < len(spec["frequencies_hz"]):
            parts.append(np.zeros(round(spec["gap_s"] * fs)))
    parts.append(np.zeros(round(settings["trailing_silence_s"] * fs)))
    mono = np.concatenate(parts) * settings["peak"] * output_gain
    return np.repeat(mono[:, None], 2, axis=1).astype(np.float32)


def write_cue_wav(path, audio, fs):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(3)
        w.setframerate(fs)
        w.writeframes(pcm24(audio))


def playback(audio, fs, device, on_started):
    """Blocking playback outside trial streams; drains before returning."""
    import sounddevice as sd

    with sd.OutputStream(
        samplerate=fs, channels=2, dtype="float32", device=device
    ) as stream:
        on_started()
        underflow = stream.write(audio)
    if underflow:
        raise RuntimeError("PortAudio reported a cue output underflow")


class CuePlayer:
    """Sequential playback and append-only session-level provenance.

    A test playback implementation can be injected; no GUI calls here.
    Each entry is (kind, associated trial_id). Ready precedes that trial;
    goal_reached follows the successful navigation trial.
    """

    def __init__(
        self,
        cfg,
        folder,
        device=None,
        play=playback,
        recorder=None,
        acquisition=None,
        visit_folder=None,
    ):
        self.cfg = cfg
        self.settings = cfg["trial_cues"]
        self.fs = cfg["audio"]["sample_rate_hz"]
        self.folder = Path(folder)
        self.device = device
        self.play = play
        self.recorder = recorder
        self.acquisition = acquisition
        self.visit_folder = visit_folder
        self.asset_dir = self.folder / "procedural_cues"
        self.asset_dir.mkdir(exist_ok=True)
        self.log_path = self.folder / "procedural_cues.jsonl"
        self.assets = {}
        for kind in ("ready", "goal_reached"):
            audio = cue_waveform(
                self.settings, kind, self.fs, cfg["audio"]["output_gain"]
            )
            path = self.asset_dir / (kind + ".wav")
            write_cue_wav(path, audio, self.fs)
            self.assets[kind] = (audio, path, file_hash(path))

    def record(self, event, kind, trial_id, **extra):
        row = dict(
            event=event,
            cue=kind,
            trial_id=trial_id,
            monotonic_ns=time.perf_counter_ns(),
            **extra,
        )
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, allow_nan=False) + "\n")

    def run(self, sequence, cancelled):
        """Return remaining entries and error; None error on success."""
        for i, (kind, trial_id) in enumerate(sequence):
            if cancelled.is_set():
                return list(sequence[i:]), "cancelled"
            if not self.settings["enabled"]:
                self.record("cue_disabled", kind, trial_id)
                continue
            audio, path, checksum = self.assets[kind]
            self.record(
                "cue_requested",
                kind,
                trial_id,
                frames=len(audio),
                sample_rate_hz=self.fs,
                waveform=path.relative_to(self.folder).as_posix(),
                sha256=checksum,
            )
            try:
                if self.recorder is None:
                    self.play(
                        audio,
                        self.fs,
                        self.device,
                        lambda: self.record(
                            "cue_stream_started", kind, trial_id
                        ),
                    )
                else:
                    from audio_recorder import AudioSegment, StaticPlayer

                    segment = AudioSegment(
                        self.recorder,
                        self.visit_folder,
                        kind,
                        self.fs,
                        source=str(path.name),
                        source_hash=checksum,
                        components=self.acquisition["record_components"],
                        gain=self.cfg["audio"]["output_gain"],
                    )
                    player = StaticPlayer(
                        audio,
                        self.fs,
                        self.device,
                        segment,
                        queue_blocks=self.acquisition["audio_queue_blocks"],
                    )
                    try:
                        player.start()
                        self.record("cue_stream_started", kind, trial_id)
                        while player.active and not cancelled.is_set():
                            cancelled.wait(0.01)
                    finally:
                        player.close(interrupted=cancelled.is_set())
                    if cancelled.is_set():
                        return list(sequence[i:]), "cancelled"
                self.record("cue_stream_drained", kind, trial_id)
            except Exception as exc:
                self.record("cue_failed", kind, trial_id, error=repr(exc))
                return list(sequence[i:]), repr(exc)
            if i + 1 < len(sequence):
                if cancelled.wait(self.settings["between_cues_s"]):
                    return list(sequence[i + 1 :]), "cancelled"
        return [], None


def response_tone():
    """A separate 100 ms diotic tone after forced-choice stimuli."""
    t = np.arange(4800) / 48000
    x = 0.06 * np.sin(2 * np.pi * 880 * t) * np.hanning(len(t))
    return np.repeat(x[:, None], 2, axis=1).astype(np.float32)
