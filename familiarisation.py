"""Keyboard tutorial. WAV drives playback and muted video follows output time."""

import json
import re
import time
from pathlib import Path

from config import ROOT, digest, file_hash
from demonstrations import (
    BASE,
    MEDIA,
    demo_key,
    demo_spatialisation,
)
from trial_cues import cue_waveform

SETTINGS = json.loads((ROOT / "config/familiarisation.json").read_text())


def check_assets(mode, scene, spatialisation="pan"):
    key = demo_key(mode, spatialisation)
    record = json.loads(
        (BASE / "manifests" / (key + "_" + scene + ".json")).read_text()
    )
    for name, h in record["files"].items():
        if file_hash(ROOT / name) != h:
            raise ValueError("Changed demonstration input or media: " + name)
    return digest(record)


class Tutorial:
    def __init__(self, args, cfg):
        import tkinter as tk

        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", args.participant):
            raise ValueError("Use a pseudonymous participant ID")
        self.cfg = cfg
        self.recorder = None
        self.play_kind = "spatial"
        self.args = args
        self.audio_only = args.audio_only
        self.folder = args.folder
        self.device = (
            int(args.device)
            if args.device and args.device.isdigit()
            else args.device
        )
        self.gain = args.gain
        self.last = ""
        self.stop = False
        self.root = tk.Tk()
        self.root.title("Auditory Maze Lab  /  Learn the sounds")
        self.root.focus_force()
        self.root.configure(bg="#10293a")
        self.text = tk.Label(
            self.root,
            wraplength=840,
            font=("Arial", 16),
            padx=24,
            pady=18,
            bg="#10293a",
            fg="white",
            justify="left",
        )
        self.text.pack()
        self.frame = tk.Label(self.root, bg="#10293a")
        self.frame.pack()
        self.held = set()
        self.keys = []
        self.root.bind("<KeyPress>", self.on_key)
        self.root.bind("<KeyRelease>", self.on_release)
        self.root.bind("<FocusOut>", lambda e: self.held.clear())
        self.root.protocol("WM_DELETE_WINDOW", self.cancel)
        print("Exposure folder", self.folder, flush=True)

    def cancel(self):
        self.stop = True

    def on_release(self, event):
        key = event.keysym.lower()
        self.held.discard(key)
        if self.recorder:
            self.recorder.record("input", "key_up", key=key)

    def on_key(self, event):
        key = event.keysym.lower()
        now = time.perf_counter_ns()
        if key in self.held:
            return
        self.held.add(key)
        if self.recorder:
            self.recorder.record("input", "key_down", key=key, monotonic_ns=now)
        if key in ("left", "right"):
            self.keys.append([now, key])
        self.last = key
        if self.last == "escape":
            self.cancel()

    def pump(self):
        self.root.update()
        if self.stop:
            raise InterruptedError
        time.sleep(0.004)

    def wait(self, keys):
        self.last = ""
        while self.last not in keys:
            self.pump()
        return self.last

    def log(self, event, **fields):
        row = dict(
            event=event,
            monotonic_ns=fields.pop("monotonic_ns", time.perf_counter_ns()),
            trial=self.i,
            protocol=self.mode,
            scenario=self.scene,
            repetition=self.repeat,
            audio_only=self.audio_only,
            gain=self.gain,
            **fields,
        )
        if getattr(self, "recorder", None):
            extra = {k: v for k, v in row.items() if k != "event"}
            self.recorder.record("events", event, **extra)
        with (self.folder / "exposure.jsonl").open("a") as f:
            f.write(json.dumps(row) + "\n")

    def play(self, source, video=None):
        from scipy.io import wavfile

        from audio_recorder import AudioSegment, StaticPlayer

        cap = None
        if isinstance(source, Path):
            fs, data = wavfile.read(source)
            if data.dtype.kind == "i":
                data = data.astype("float32") / (
                    2 ** (data.dtype.itemsize * 8 - 1)
                )
            else:
                data = data.astype("float32")
        else:
            fs, data = 48000, source
        if video and not self.audio_only:
            import cv2
            from PIL import Image, ImageTk

            cap = cv2.VideoCapture(str(video))
            if not cap.isOpened():
                raise RuntimeError("Could not open " + str(video))
        self.play_start = time.perf_counter_ns()
        self.log(
            "play",
            sha256=file_hash(source) if isinstance(source, Path) else None,
            asset=str(source.name)
            if isinstance(source, Path)
            else "procedural",
            samples=len(data),
        )
        start = time.perf_counter()
        shown = -1
        segment = None
        if self.recorder:
            segment = AudioSegment(
                self.recorder,
                self.folder,
                self.play_kind,
                fs,
                source=str(source.name) if isinstance(source, Path) else None,
                source_hash=file_hash(source)
                if isinstance(source, Path)
                else None,
                gain=self.gain,
                components=self.args.config["acquisition"]["record_components"],
            )
        if (
            segment
            and self.play_kind == "perception"
            and getattr(self, "static_trace_path", None)
        ):
            segment.static_trace = {
                row["source_sample"]: row
                for row in (
                    json.loads(line)
                    for line in self.static_trace_path.read_text().splitlines()
                )
            }
        self.play_segment_id = segment.id if segment else None
        capacity = (
            self.args.config["acquisition"]["audio_queue_blocks"]
            if self.recorder
            else 256
        )
        player = StaticPlayer(
            data * self.gain, fs, self.device, segment, queue_blocks=capacity
        )
        try:
            player.start()
            stream = player.stream
            start = time.perf_counter()
            while stream.active:
                elapsed = time.perf_counter() - start - stream.latency
                target = max(0, int(elapsed * 60))
                if cap and target > shown:
                    while shown < target - 1 and cap.grab():
                        shown += 1
                    ok, frame = cap.read()
                    if ok:
                        shown += 1
                        rgb = cv2.cvtColor(
                            cv2.resize(frame, (896, 504)), cv2.COLOR_BGR2RGB
                        )
                        self.photo = ImageTk.PhotoImage(Image.fromarray(rgb))
                        self.frame.configure(image=self.photo)
                self.pump()
            self.play_dac_ns = player.first_dac_ns
        finally:
            try:
                player.close(interrupted=self.stop)
            finally:
                if cap:
                    cap.release()
                    self.frame.configure(image="")
            self.play_dac_ns = player.first_dac_ns
            self.play_kind = "spatial"
            self.log(
                "play_end",
                elapsed_s=time.perf_counter() - start,
                interrupted=self.stop,
                last_video_frame=shown,
            )

    def say(self, key):
        from questionnaire import PROMPTS
        from speech_audio import BANKS

        if key == "C_scan":
            key = "C_scan_" + demo_spatialisation(self.cfg)
        self.text.configure(text=PROMPTS[key])
        self.play_kind = "speech"
        self.play(BANKS / self.args.speech_bank / "pilot" / (key + ".wav"))

    def present_brief(self):
        m = self.mode
        spatial = demo_spatialisation(self.cfg)
        self.log("manifest", sha256=check_assets(m, "brief", spatial))
        key = demo_key(m, spatial)
        self.say(m)
        self.say("intro")
        self.play(MEDIA / key / "brief.wav", MEDIA / key / "brief.mp4")
        for _ in range(self.args.config["study"]["max_replays"]):
            self.say("replay")
            if self.wait(("space", "r")) == "space":
                break
            self.repeat += 1
            self.log("replay")
            self.play(MEDIA / key / "brief.wav", MEDIA / key / "brief.mp4")
        return dict(replays=self.repeat)

    def rate(self, keys):
        self.say("scale")
        result = {}
        for k in keys:
            self.say(k)
            result[k] = int(self.wait(list("1234567")))
            self.log("rating", question=k, value=result[k])
        return result

    def judge(self, t, y, p):
        from psychophysics import score
        from trial_cues import response_tone

        self.say(t["task"])
        self.play_kind = "ready"
        self.play(cue_waveform(self.cfg["trial_cues"], "ready", 48000))
        self.text.configure(text="Space to begin")
        self.wait(("space",))
        self.text.configure(text="Listen")
        self.keys.clear()
        self.play_kind = "perception"
        self.play(y)
        start = self.play_start
        stimulus_dac = getattr(self, "play_dac_ns", None)
        stimulus_segment = getattr(self, "play_segment_id", None)
        self.play_kind = "response_cue"
        self.play(response_tone())
        request = self.play_start
        cue = getattr(self, "play_dac_ns", None) or request
        if getattr(self, "recorder", None):
            self.recorder.record(
                "events",
                "response_window",
                monotonic_ns=cue,
                timing_source="estimated_dac"
                if getattr(self, "play_dac_ns", None)
                else "request",
            )
        self.text.configure(text="Left / Right")
        deadline = cue + round(p["response_s"] * 1e9)
        while time.perf_counter_ns() < deadline and not any(
            ns >= cue for ns, key in self.keys
        ):
            self.pump()
        early = [(ns, key) for ns, key in self.keys if ns < cue]
        response = next(
            ((ns, key) for ns, key in self.keys if cue <= ns <= deadline), None
        )
        choice = rt = None
        if response:
            ns, key = response
            choice = 1 if key == "left" else 2
            rt = (ns - cue) / 1e6
        result = score(t, choice, rt, early)
        result.update(
            stimulus_request_ns=start,
            response_cue_request_ns=request,
            stimulus_estimated_dac_ns=stimulus_dac,
            stimulus_segment_id=stimulus_segment,
            response_cue_segment_id=getattr(self, "play_segment_id", None),
            response_monotonic_ns=response[0] if response else None,
            response_cue_estimated_dac_ns=getattr(self, "play_dac_ns", None),
            stimulus_samples=len(y),
        )
        self.log(
            "response",
            monotonic_ns=response[0] if response else time.perf_counter_ns(),
            **result,
        )
        return result
