"""Audio-only visit tasks. No scoring metadata passed into playback."""

import os
import time
import wave
from hashlib import sha256

from acquisition_qc import pcm24_values
from audio_engine import pcm24
from config import file_hash

from .geometry import course
from .motion import Motion
from .playback import StopVisit, static
from .score import recall, timing
from .stimuli import FS, N, Scanner, prelude, silence, stationary, tone

ARROWS = ("up", "down", "left", "right")


def marker(rec, tag, ns, **fields):
    rec.record(
        "events",
        tag,
        monotonic_ns=ns,
        timing_source="submitted_audio",
        **fields,
    )


def response(player, onset, window, late, simulated):
    keys = player.keys
    observed = []
    if keys:
        deadline = onset + round((window + late) * 1e9)
        while time.perf_counter_ns() < deadline:
            keys.poll()
            time.sleep(0.002)
        observed = [
            (ARROWS.index(k) - 1, (ns - onset) / 1e9)
            for ns, k, down in keys.events
            if down and k in ("left", "right") and ns <= deadline
        ]
    else:
        observed = [(simulated, 0.31)]
    for choice, t in observed:
        player.rec.record(
            "events",
            "response",
            monotonic_ns=onset + round(t * 1e9),
            choice=choice,
            relative_s=t,
        )
    if not observed:
        player.rec.record("events", "missed")
    return observed


def perception(player, trial, cfg):
    s = cfg["settings"]
    audio, trace, final_hash = stationary(trial, cfg)
    announced = set()

    def tick(parts, now):
        clip, delay, signal = parts
        if delay.first and "clip" not in announced:
            marker(player.rec, "clip_offset", clip.last)
            announced.add("clip")
        if signal.first and "signal" not in announced:
            marker(player.rec, "response_signal", signal.first)
            announced.add("signal")

    clip, _, signal = player.play(
        [
            static("clip", audio, trace),
            static("delay", silence(trial["delay_s"])),
            static("response_cue", tone()),
        ],
        tick,
    )
    observed = response(
        player,
        signal.first,
        s["response_window_s"],
        s["late_window_s"],
        1 + trial["seed"] % 2,
    )
    return dict(
        outcome="presented",
        clip_sha256=sha256(pcm24(audio)).hexdigest(),
        final_sha256=final_hash,
        keys=observed,
        actual_delay_s=(signal.first - clip.last) / 1e9,
    )


def memory_response(player, serial, onset, s):
    values, times = [], []
    for i, digit in enumerate(serial):
        if player.keys:
            key, ns = player.keys.wait(
                set("0123456789") | {"space", "return"},
                onset + round(s["recall_window_s"] * 1e9),
            )
            while ns and ns < onset:
                key, ns = player.keys.wait(
                    set("0123456789") | {"space", "return"},
                    onset + round(s["recall_window_s"] * 1e9),
                )
            if not key or key == "return":
                break
        else:
            key, ns = digit, onset + round((i + 1) * 0.4e9)
        values.append(None if key == "space" else key)
        times.append((ns - onset) / 1e9)
        player.rec.record(
            "events",
            "recall_response",
            monotonic_ns=ns,
            position=i,
            digit=values[-1],
        )
    return dict(recall_times_s=times, **recall(serial, values))


def navigation(player, trial, cfg, bank, source=None):
    s = cfg["settings"]
    sensory = trial["sensory"]
    rec, keys = player.rec, player.keys
    memory = trial["task"] == "memory"
    passive = trial["task"] in ("memory", "timbre")
    spec = course(0, 1, 0, False) if memory else trial["geometry"]["after"]
    scanner = Scanner(cfg, sensory, spec, trial["seed"], trial["mapping"])
    motion = None
    if not passive:
        motion = Motion(
            trial["geometry"],
            trial["dynamics"],
            rec,
            dict(s, cooldown_s=sensory["contact"]["cooldown_s"]),
        )
    serial = trial["digits"]
    before = prelude(serial, bank, s)
    recording = None
    if source:
        with wave.open(str(source)) as f:
            if f.getparams()[:4] != (2, 3, FS, round(trial["duration_s"] * FS)):
                raise ValueError("Wrong yoke format")
            recording = pcm24_values(f.readframes(f.getnframes())).reshape(
                -1, N, 2
            )
        # The matched digital gain is already in the submitted PCM.
        recording = recording.astype("f") / (8388607 * player.gain)
    cursor = 0
    announced = set()

    def block(i):
        knock = False
        if recording is not None:
            return recording[i], dict(yoked=True)
        if memory:
            pose = [min(i * 0.03, 3.42), 0.0, 0.0]
            if i >= 114:
                return silence(0.05), dict(silent=True)
        elif passive:
            raise ValueError("Missing recording")
        else:
            if motion.outcome == "goal":
                return silence(0.05), dict(silent=True)
            pose = motion.trial.pose.json()
            knock, motion.knock = motion.knock, False
        audio, info, _ = scanner.block(pose, knock)
        return audio, info

    def tick(parts, now):
        nonlocal cursor
        speech, spatial, signal = parts
        if serial and speech.first and "digits" not in announced:
            onset = speech.first + round(
                (s["high_digits"] - len(serial)) * s["digit_slot_s"] * 1e9
            )
            marker(rec, "memory_present", onset, list_id=trial["list_id"])
            announced.add("digits")
        if signal.first and "cue" not in announced:
            marker(
                rec, "recall_cue" if serial else "response_signal", signal.first
            )
            announced.add("cue")
        if not motion or not spatial.first or now < spatial.first:
            return
        if not motion.samples:
            motion.begin(spatial.first)
        t = (now - spatial.first) / 1e9
        if keys and t < trial["duration_s"] and t - motion.t < 0.01:
            return
        edges = []
        if keys:
            for ns, key, down in keys.events[cursor:]:
                if key == "focus_loss":
                    raise StopVisit()
                if (
                    key in ARROWS
                    and spatial.first
                    <= ns
                    < spatial.first + round(trial["duration_s"] * 1e9)
                ):
                    edges.append(((ns - spatial.first) / 1e9, key, down))
            cursor = len(keys.events)
        elif motion.nav["movement_mode"] == "discrete":
            if round(t * 20) % 8 == 0:
                edges = [(t, "up", True), (t, "up", False)]
        elif not motion.keys:
            edges = [(0.0, "up", True)]
        motion.advance(t, edges)

    speech, spatial, cue = player.play(
        [
            static("speech" if serial else "ready", before),
            ("navigation", round(trial["duration_s"] * 20), block, None),
            static("response_cue", tone()),
        ],
        tick,
    )
    result = dict(
        outcome=motion.outcome if motion else "presented",
        spatial_segment=spatial.id,
        onset_ns=spatial.first,
        yoke_sha256=file_hash(source) if source else None,
        spatial_sha256=file_hash(spatial.path),
        actual_interval_s=(cue.first - speech.last) / 1e9,
        scheduler_gaps=motion.gaps if motion else 0,
    )
    if motion and motion.outcome == "running":
        raise RuntimeError("Missing terminal movement clock")
    if serial:
        result.update(memory_response(player, serial, cue.first, s))
    if trial["task"] == "timbre":
        result["keys"] = response(
            player, cue.first, s["response_window_s"], s["late_window_s"], 1
        )
    return result


def experience(player):
    from tkinter.simpledialog import askstring

    if not player.keys:
        return dict(outcome="simulated")
    rec = player.rec
    directory = player.folder / "restricted"
    directory.mkdir(mode=0o700, exist_ok=True)
    path = directory / (rec.context["attempt_id"] + ".txt")
    result = {}
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
    ) as f:
        for prompt in ("What did you notice?", "How did you decide?"):
            answer = askstring(
                "Read aloud and transcribe", prompt, parent=player.keys.root
            )
            if answer is None:
                raise StopVisit()
            f.write(prompt + "\n" + answer + "\n")
    for label in ("effort", "deliberate_translation", "external_opening"):
        print("Ask for 1–7 rating of", label, flush=True)
        player.keys.events.clear()
        result[label] = int(player.keys.wait("1234567")[0])
    return dict(outcome="reported", **result)


def administer(player, trial, cfg, bank, source=None):
    public = {k: v for k, v in trial.items() if k != "scoring"}
    if trial["task"] == "experience":
        return experience(player)
    if "geometry" in trial or trial["task"] == "memory":
        result = navigation(player, public, cfg, bank, source)
    else:
        result = perception(player, public, cfg)
    if "keys" in result:
        result.update(
            timing(
                trial["scoring"]["answer"],
                result.pop("keys"),
                trial["response_window_s"],
            )
        )
    if trial["feedback"]:
        success = result.get("correct_on_time", result["outcome"] == "goal")
        player.play([static("feedback", tone(660 if success else 330, 0.2))])
        result["feedback_delivered"] = True
    return result
