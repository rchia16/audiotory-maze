"""Fixed-level stimuli and isolated counterfactual C-scan rendering."""

import subprocess
import wave
from copy import deepcopy
from hashlib import sha256

import numpy as np

from audio_engine import pcm24
from collision_feedback import ContactMixer
from config import ROOT, file_hash
from maze import Maze, Pose
from observation_recorder import locate_rays
from psychophysics import geometry, render
from sound_design import Encoder, Spatializer, envelope

FS = 48000
N = 2400


def silence(seconds):
    return np.zeros((round(seconds * FS), 2), np.float32)


def tone(freq=880, seconds=0.1):
    t = np.arange(round(seconds * FS)) / FS
    y = 0.06 * np.sin(2 * np.pi * freq * t) * envelope(len(t), 0.01, FS)
    return np.repeat(y[:, None], 2, axis=1).astype(np.float32)


def digit_bank(folder, slot_s, synthetic=False):
    bank, hashes = {}, {}
    for digit in "0123456789":
        if synthetic:
            audio = tone(300 + int(digit) * 55, 0.25)
        else:
            path = folder / f"{digit}.wav"
            with wave.open(str(path)) as f:
                if f.getparams()[:3] != (1, 2, FS):
                    raise ValueError("Use mono PCM16, 48000 Hz digits")
                samples = np.frombuffer(f.readframes(f.getnframes()), "<i2")
            if not samples.size or not samples.any():
                raise ValueError("Empty digit")
            audio = np.repeat(samples[:, None], 2, axis=1).astype("f") / 65536
            hashes[digit] = file_hash(path)
        slot = silence(slot_s)
        if len(audio) > len(slot):
            raise ValueError("Speech exceeds fixed digit slot")
        slot[-len(audio) :] = audio
        bank[digit] = slot
        hashes.setdefault(digit, sha256(pcm24(slot)).hexdigest())
    return bank, hashes


def render_bank(folder, voice):
    """One-time offline macOS voice preparation, never called in a visit."""
    folder.mkdir(parents=True, exist_ok=False)
    for i, word in enumerate(
        "zero one two three four five six seven eight nine".split()
    ):
        subprocess.run(
            [
                "say",
                "-v",
                voice,
                "--file-format=WAVE",
                "--data-format=LEI16@48000",
                "-o",
                str(folder / f"{i}.wav"),
                word,
            ],
            check=True,
        )


def prelude(digits, bank, s):
    parts = [silence((s["high_digits"] - len(digits)) * s["digit_slot_s"])]
    return np.concatenate(parts + [bank[d] for d in digits])


def stationary(trial, cfg):
    """The scene builder consumes design factors. No answers enter Encoder."""
    task, level = trial["task"], trial["level"]
    side = trial["direction"]
    delta = level * 0.006
    trace = []
    pieces = []
    gap = silence(cfg["settings"]["gap_s"])

    def add(scene):
        offset = sum(map(len, pieces))
        pieces.append(
            render(
                scene, "C_scan", trial["seed"], cfg, trace, offset, len(pieces)
            )
        )

    if task in ("side", "width"):
        for i in (side, -side) if task == "width" else (0,):
            if pieces:
                pieces.append(gap)
            scene = geometry("width", 2.03 + delta + 0.22 * i)
            shift = (
                trial["offset_m"] if task == "width" else -side * (0.21 + delta)
            )
            for point in scene["polygon"]:
                point[1] += shift
            add(scene)
    elif task == "depth":
        add(geometry("depth", 2.18 + delta - 0.23 * side))
        pieces.append(gap)
        add(geometry("depth", 2.18 + delta + 0.23 * side))
    elif task == "opening":
        add(geometry("opening", 17 + level * 0.3, side))
    elif task.startswith("history"):
        # Remember the side of the approach wall, or judge the final wall.
        free = task == "history_free"
        scene = geometry("width", 2.1 + delta)
        maze = Maze(scene)
        enc = Encoder(cfg["engine"], "C_scan", trial["seed"])
        enc.trace_observations = True
        n = round(cfg["settings"]["clip_s"] * FS / N)
        for i in range(n):
            fraction = i / n
            y = (1 if free else side) * (0.45 + delta) * (1 - fraction)
            pose = Pose(fraction, y, 0)
            audio, info = enc.render(lambda angles: maze.raycast(pose, angles))
            if info["clipped_samples"]:
                raise ValueError("Clipped approach")
            trace.append(
                dict(
                    source_sample=i * N,
                    scene_index=0,
                    map_id=maze.id,
                    pose=pose.json(),
                    info=info,
                    interval_offset_samples=0,
                )
            )
            pieces.append(audio)
        pieces.append(gap)
        add(geometry("side", 0.16 + delta if free else 0.0, side))
    elif task == "cue":
        angle = trial["azimuth_deg"]
        cue = trial["cue"]
        if cue != "centre":
            add(geometry("side", abs(angle) * 0.024 + delta, side))
        else:
            pieces.append(silence(cfg["settings"]["clip_s"]))
        if cue != "learned":
            source = tone(720, 0.3)[:, 0]
            space = Spatializer(ROOT / cfg["engine"]["audio"]["hrir"])
            ref = space.spatialize(
                source, angle - (side * 4 if cue == "conflict" else 0)
            )
            pieces[0][: len(ref)] += ref
    else:
        raise ValueError(task)
    return np.concatenate(pieces), trace, sha256(pcm24(pieces[-1])).hexdigest()


class Scanner:
    def __init__(self, cfg, sensory, spec, seed, mapping):
        engine = deepcopy(cfg["engine"])
        if mapping == "timbre":
            # Change the envelope, retaining pitch and onset.
            engine["C_scan"]["ramp_s"] /= cfg["settings"]["timbre_factor"]
            mapping = "identity"
        self.encoder = Encoder(engine, "C_scan", seed, mapping)
        self.encoder.trace_observations = True
        self.maze = Maze(spec)
        self.mixer = ContactMixer(sensory["contact"], FS, 1.0)

    def block(self, pose, knock=False):
        audio, info = self.encoder.render(
            lambda angles: self.maze.raycast(Pose(*pose), angles)
        )
        if info["clipped_samples"]:
            raise ValueError("Clipped scan")
        if "rays" in info:
            info["observations"] = [
                dict(
                    observation_sample=info["sample"],
                    pose=pose,
                    map_id=self.maze.id,
                    rays=locate_rays(info.pop("rays"), pose),
                )
            ]
        mixed, starts, _ = self.mixer.mix(audio, [{}] if knock else [])
        info.update(contact_starts=starts, render_pose=pose, knock=knock)
        return mixed, info, audio * self.mixer.spatial_gain


def evidence_sample(delta, s):
    """First non-overlapping sustained RMS window on submitted samples."""
    n = round(s["evidence_window_s"] * FS)
    windows = delta[: len(delta) // n * n].reshape(-1, n, 2)
    rms = np.sqrt(np.mean(windows**2, axis=(1, 2)))
    indices = np.flatnonzero(rms >= s["evidence_rms"])
    return int(indices[0] * n) if len(indices) else None
