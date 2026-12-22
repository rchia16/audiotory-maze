"""Keyboard-driven tkinter experiment. All visual cues opt-in."""

import json
import math
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np

from audio_engine import AudioEngine
from behaviour import NavigationTrial, SmoothController
from collision_feedback import ContactTracker
from config import trial_config
from trial_cues import CuePlayer


class ExperimentApp:
    def __init__(
        self,
        root,
        cfg,
        maps,
        plan,
        session,
        show_map,
        device,
        recorder=None,
        acquisition=None,
        visit_folder=None,
    ):
        self.root = root
        self.recorder = recorder
        self.acquisition = acquisition
        self.visit_folder = visit_folder
        self.geometry_revision = 0
        self.trajectory = None
        self.cfg = cfg
        self.maps = maps
        self.plan = plan
        self.session = session
        self.show_map = show_map
        self.device = device
        self.i = 0
        self.trial = None
        self.engine = None
        self.active = False
        self.pressed = set()
        self.pending_releases = {}
        self.movement = None
        self.last_draw_ns = 0
        self.keymap = {
            "up": "up",
            "down": "down",
            "left": "left",
            "right": "right",
            "kp_up": "up",
            "kp_down": "down",
            "kp_left": "left",
            "kp_right": "right",
        }
        self.closing = False
        self.ready_to_start = False
        self.cue_failed = False
        self.cue_remaining = []
        self.cue_thread = None
        self.cue_cancel = threading.Event()
        self.cue_results = queue.Queue()
        self.cue_player = CuePlayer(
            cfg,
            session.path,
            device,
            recorder=recorder,
            acquisition=acquisition,
            visit_folder=visit_folder,
        )
        self.ready_status = ""
        self.root.title("Auditory Maze Lab")
        self.root.geometry("1040x700" if show_map else "760x400")
        self.root.configure(bg="#edf1f3")
        root.protocol("WM_DELETE_WINDOW", self.quit)
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TButton", font=("Arial", 15), padding=10)
        self.frame = ttk.Frame(root, padding=20)
        self.frame.pack(fill="both", expand=True)
        ttk.Label(
            self.frame, text="Auditory Maze Lab", font=("Arial", 24, "bold")
        ).pack(anchor="w")
        self.status = tk.StringVar()
        ttk.Label(
            self.frame,
            textvariable=self.status,
            font=("Arial", 16),
            wraplength=710,
        ).pack(anchor="w", pady=(12, 8))
        self.control = ttk.Frame(self.frame)
        self.control.pack(fill="x", pady=8)
        self.start_button = ttk.Button(
            self.control, text="Start (Space)", command=self.start
        )
        self.start_button.pack(side="left", padx=4)
        self.stop_button = ttk.Button(
            self.control,
            text="Stop (Esc)",
            command=lambda: self.finish("aborted"),
        )
        self.stop_button.pack(side="left", padx=4)
        ttk.Button(self.control, text="Quit", command=self.quit).pack(
            side="right"
        )
        self.answer = tk.StringVar()
        self.answer_frame = ttk.Frame(self.frame)
        ttk.Label(self.answer_frame, text="Estimate in metres:").pack(
            side="left"
        )
        self.entry = ttk.Entry(
            self.answer_frame, textvariable=self.answer, width=12
        )
        self.entry.pack(side="left", padx=8)
        ttk.Button(
            self.answer_frame, text="Submit (Enter)", command=self.submit
        ).pack(side="left")
        self.canvas = None
        if show_map:
            self.canvas = tk.Canvas(
                self.frame, bg="white", highlightthickness=0
            )
            self.canvas.pack(fill="both", expand=True)
            self.canvas.bind("<Configure>", lambda e: self.draw())
            self.pad = ttk.Frame(self.frame)
            self.pad.pack(pady=8)
            for name, row, col, label in [
                ("up", 0, 1, "↑ Forward"),
                ("left", 1, 0, "← Turn left"),
                ("down", 1, 1, "↓ Back"),
                ("right", 1, 2, "Turn right →"),
            ]:
                button = ttk.Button(self.pad, text=label)
                button.grid(row=row, column=col, padx=4, pady=2)
                button.bind(
                    "<ButtonPress-1>",
                    lambda e, n=name: self.direction_down(n, "mouse"),
                )
                button.bind(
                    "<ButtonRelease-1>",
                    lambda e, n=name: self.direction_up(n, "mouse"),
                )
        root.bind("<KeyPress>", self.press)
        root.bind("<KeyRelease>", self.release)
        root.bind("<FocusOut>", self.focus_out)
        root.after(10, self.poll)
        self.prepare()

    def prepare(self, prefix=(), message=""):
        self.active = False
        self.ready_to_start = False
        self.cue_failed = False
        self.start_button.configure(text="Start (Space)")
        self.start_button.state(["disabled"])
        self.answer_frame.pack_forget()
        self.stop_button.state(["disabled"])
        if self.i >= len(self.plan):
            self.ready_status = "Session complete. Thank you."
            self.status.set(message + self.ready_status)
            if prefix:
                self.launch_cues(list(prefix))
            return
        self.spec = self.plan[self.i]
        self.trial_cfg = trial_config(self.cfg, self.spec)
        self.maze = self.maps[self.spec["map_id"]]
        self.switched = False
        self.revision = 0
        self.trial = NavigationTrial(
            self.maze,
            self.cfg["navigation"],
            self.spec.get("start_pose"),
            self.spec.get("goal"),
        )
        self.answer.set("")
        task = self.spec["task"]
        instructions = {
            "navigation": "Use arrow keys: up moves forward, down moves back, "
            "left/right turn. Find the end of the maze.",
            "lateral_span": "Estimate the total left-to-right span at your "
            "current position, in metres.",
            "lateral_offset": "Estimate signed lateral offset from the "
            "midpoint, in metres (positive = toward left).",
            "front_range": "Estimate distance to the surface ahead, in metres.",
        }
        self.ready_status = (
            message
            + f"Trial {self.i + 1} of {len(self.plan)}\n"
            + instructions[task]
            + "\nPress Space to begin."
        )
        self.draw()
        self.launch_cues([*prefix, ("ready", self.spec["trial_id"])])

    def launch_cues(self, sequence):
        if self.closing or (self.cue_thread and self.cue_thread.is_alive()):
            return
        self.ready_to_start = False
        self.cue_failed = False
        self.cue_remaining = list(sequence)
        self.start_button.configure(text="Start (Space)")
        self.start_button.state(["disabled"])
        self.status.set("Playing procedural audio cue(s). Please wait.")
        self.cue_cancel.clear()

        def worker():
            try:
                remaining, error = self.cue_player.run(
                    sequence, self.cue_cancel
                )
            except Exception as exc:
                remaining, error = list(sequence), repr(exc)
            self.cue_results.put((remaining, error))

        self.cue_thread = threading.Thread(target=worker, daemon=True)
        self.cue_thread.start()

    def poll_cues(self):
        try:
            remaining, error = self.cue_results.get_nowait()
        except queue.Empty:
            return
        self.cue_remaining = remaining
        if error:
            self.cue_failed = True
            self.status.set(
                "Procedural audio cue failed. Check audio output, "
                "then retry the cue.\n" + error
            )
            self.start_button.configure(text="Retry audio cue")
            self.start_button.state(["!disabled"])
        else:
            self.cue_failed = False
            self.ready_to_start = self.i < len(self.plan)
            self.status.set(self.ready_status)
            if self.ready_to_start:
                self.start_button.state(["!disabled"])

    def acquired(self, stream, event, **fields):
        if getattr(self, "recorder", None):
            self.recorder.record(stream, event, **fields)

    def record_pose(self, force=False):
        if self.trajectory is not None:
            held = self.movement.held if self.movement else ()
            self.trajectory.sample(
                self.trial.pose,
                self.maze,
                time.perf_counter_ns(),
                self.revision,
                self.geometry_revision,
                held,
                force,
                self.cfg["navigation"]["movement_mode"],
            )

    def log(self, event, **kw):
        self.acquired("events", event, **kw)
        self.events.write(
            json.dumps(
                dict(event=event, monotonic_ns=time.perf_counter_ns(), **kw),
                allow_nan=False,
            )
            + "\n"
        )

    def start(self):
        if self.cue_failed:
            self.launch_cues(self.cue_remaining)
            return
        if self.active or not self.ready_to_start or self.i >= len(self.plan):
            return
        self.ready_to_start = False
        self.start_button.state(["disabled"])
        self.path, self.events = self.session.begin_trial(self.spec)
        self.log(
            "trial_start_requested",
            pose=self.trial.pose.json(),
            goal=self.trial.goal.tolist(),
        )
        self.engine = None
        try:
            self.engine = AudioEngine(
                self.trial_cfg,
                self.spec["mode"],
                self.spec["seed"],
                self.spec["mapping"],
                self.maze,
                self.trial.pose,
                self.path,
                self.device,
                contact_enabled=self.spec["task"] == "navigation",
                recorder=self.recorder,
                acquisition=self.acquisition,
                visit_folder=self.visit_folder,
            )
            self.device_info = self.engine.start()
        except Exception as exc:
            self.log("audio_start_failed", error=repr(exc))
            if self.engine:
                self.engine.error = repr(exc)
                self.engine.stop()
            self.events.close()
            self.session.finish_trial(
                self.path,
                self.spec,
                dict(
                    outcome="audio_start_failed",
                    success=False,
                    audio_qc_pass=False,
                    error=repr(exc),
                ),
            )
            messagebox.showerror("Audio unavailable", str(exc))
            self.i += 1
            self.prepare()
            return
        self.trial.begin()
        self.contact = (
            ContactTracker(self.trial_cfg["boundary_contact"])
            if (
                self.spec["task"] == "navigation"
                and "boundary_contact" in self.trial_cfg
            )
            else None
        )
        self.movement = None
        self.direction_inputs = {}
        if (
            self.spec["task"] == "navigation"
            and self.cfg["navigation"]["movement_mode"] == "smooth"
        ):
            self.movement = SmoothController(self.trial, self.trial.started_ns)
        self.active = True
        if self.recorder:
            from trajectory_recorder import TrajectoryRecorder

            self.trajectory = TrajectoryRecorder(
                self.recorder, self.acquisition
            )
            self.record_pose(force=True)
        self.log(
            "trial_started",
            device=self.device_info,
            start_ns=self.trial.started_ns,
        )
        self.start_button.state(["disabled"])
        self.stop_button.state(["!disabled"])
        controls = (
            "Hold arrows to move/turn; release to stop."
            if self.movement
            else "Tap arrows to move/turn."
        )
        self.status.set(
            "Trial in progress. Press Esc to stop. "
            + (controls if self.spec["task"] == "navigation" else "")
        )
        if self.spec["task"] != "navigation":
            self.answer_frame.pack(fill="x", pady=8)
            self.entry.focus_set()
        else:
            self.root.focus_set()
        self.draw()

    def press(self, e):
        key = e.keysym.lower()
        # Coalesce adjacent synthetic release/press pairs from OS repeat.
        if key in self.pending_releases:
            self.root.after_cancel(self.pending_releases.pop(key))
            return "break"
        if key in self.pressed:
            return "break" if key in self.keymap else None
        self.pressed.add(key)
        if key == "escape":
            self.finish("aborted")
        elif key == "space" and not self.active:
            self.start()
        elif key == "return" and self.active:
            self.submit()
        elif (
            key in self.keymap
            and self.active
            and self.spec["task"] == "navigation"
        ):
            self.direction_down(self.keymap[key], key)
            return "break"

    def release(self, e):
        key = e.keysym.lower()
        now = time.perf_counter_ns()

        def commit():
            self.pending_releases.pop(key, None)
            self.pressed.discard(key)
            if key in self.keymap:
                self.direction_up(self.keymap[key], key, now)

        if key in self.pending_releases:
            self.root.after_cancel(self.pending_releases.pop(key))
        self.pending_releases[key] = self.root.after_idle(commit)

    def focus_out(self, e):
        if e.widget is self.root:
            if self.active and self.movement:
                self.advance_movement()
                if self.active:
                    self.movement.held.clear()
                    self.direction_inputs.clear()
                    self.contact_release(time.perf_counter_ns(), "focus_lost")
                    self.log("movement_focus_lost")
            self.pressed.clear()

    def direction_down(self, key, source):
        if not self.active or self.spec["task"] != "navigation":
            return
        if not self.movement:
            self.input_record("key_down", key, source, time.perf_counter_ns())
            self.action(key)
            return
        now = time.perf_counter_ns()
        self.advance_movement(now)
        if not self.active:
            return
        self.direction_inputs[source] = key
        self.movement.held = set(self.direction_inputs.values())
        self.input_record("key_down", key, source, now)
        self.contact_command_changed(now)

    def direction_up(self, key, source, now=None):
        if not self.active:
            return
        if not self.movement:
            self.input_record(
                "key_up",
                key,
                source,
                now if now is not None else time.perf_counter_ns(),
            )
            return
        if source not in self.direction_inputs:
            return
        now = time.perf_counter_ns() if now is None else now
        self.advance_movement(now)
        if not self.active:
            return
        self.direction_inputs.pop(source, None)
        self.movement.held = set(self.direction_inputs.values())
        self.input_record("key_up", key, source, now)
        self.contact_command_changed(now)

    def input_record(self, kind, key, source, now):
        e = dict(
            event=kind,
            key=key,
            source=source,
            monotonic_ns=now,
            elapsed_s=self.trial.elapsed_s(now),
        )
        self.acquired("input", kind, key=key, source=source, monotonic_ns=now)
        self.acquired(
            "events",
            "movement_start" if kind == "key_down" else "movement_stop",
            key=key,
            monotonic_ns=now,
        )
        self.trial.input_events.append(e)
        self.events.write(json.dumps(e, allow_nan=False) + "\n")

    def contact_records(self, records):
        for record in records:
            self.acquired(
                "events",
                **{
                    **record,
                    "event": (
                        "contact_start"
                        if record["event"] == "contact_onset"
                        else record["event"]
                    ),
                },
            )
            self.events.write(json.dumps(record, allow_nan=False) + "\n")
            if record["event"] == "contact_cue_request" and record["requested"]:
                self.engine.request_contact(record)

    def contact_release(self, now, reason):
        if self.contact is not None:
            self.contact_records(self.contact.release(now, reason))

    def contact_command_changed(self, now):
        if self.contact is not None and self.contact.bout is not None:
            held = self.movement.held
            cmd = int("up" in held) - int("down" in held)
            if cmd != self.contact.held:
                self.contact_release(now, "translation_input_changed")

    def advance_movement(self, now=None):
        if not self.active or not self.movement:
            return
        now = time.perf_counter_ns() if now is None else now
        records = self.movement.advance_to(now)
        for e in records:
            e["map_id"] = self.maze.id
            e["processed_ns"] = now
            self.acquired("events", **e)
            self.events.write(json.dumps(e, allow_nan=False) + "\n")
            if e["event"] == "movement_timing_gap":
                self.direction_inputs.clear()
                self.contact_release(now, "timing_gap")
                continue
            if self.contact is not None:
                self.contact_records(self.contact.observe(e, request_ns=now))
            self.revision += 1
        if records:
            self.engine.set_pose(self.maze, self.trial.pose, self.revision)
            if now - self.last_draw_ns >= 50_000_000:
                self.draw()
                self.last_draw_ns = now
        if self.trial.outcome == "success":
            self.finish("success")

    def action(self, key):
        if not self.active or self.spec["task"] != "navigation":
            return
        e = self.trial.update(key)
        e["map_id"] = self.maze.id
        self.acquired("events", **e)
        self.events.write(json.dumps(e, allow_nan=False) + "\n")
        if self.contact is not None:
            self.contact_records(self.contact.observe(e, discrete=True))
        self.revision += 1
        self.engine.set_pose(self.maze, self.trial.pose, self.revision)
        self.record_pose(force=True)
        self.draw()
        if self.trial.outcome == "success":
            self.finish("success")

    def submit(self):
        if not self.active or self.spec["task"] == "navigation":
            return
        try:
            response = float(self.answer.get())
            if not math.isfinite(response):
                raise ValueError
        except ValueError:
            self.status.set("Enter a finite number in metres, then Enter.")
            return
        left, front, right = self.maze.raycast(self.trial.pose, [90, 0, -90])
        target = {
            "lateral_span": left + right,
            "lateral_offset": (right - left) / 2,
            "front_range": front,
        }[self.spec["task"]]
        self.response = dict(
            response_m=response,
            target_m=float(target),
            signed_error_m=response - float(target),
            absolute_error_m=abs(response - float(target)),
            response_monotonic_ns=time.perf_counter_ns(),
        )
        self.log("perceptual_response", **self.response)
        self.finish("responded")

    def poll(self):
        self.poll_cues()
        if self.active:
            self.advance_movement()
            if not self.active:
                self.root.after(10, self.poll)
                return
            self.record_pose()
            self.engine.poll()
            if (
                "switch_to" in self.spec
                and not self.switched
                and self.trial.elapsed_s() >= self.spec["switch_after_s"]
            ):
                new = self.maps[self.spec["switch_to"]]
                p = self.trial.pose
                radius = self.cfg["navigation"]["body_radius_m"]
                if not new.valid([p.x, p.y], radius) or not new.valid(
                    self.trial.goal, radius
                ):
                    self.log("map_switch_invalid", target_map=new.id)
                    self.finish("perturbation_invalid_pose")
                else:
                    self.log(
                        "map_switch",
                        old_map=self.maze.id,
                        new_map=new.id,
                        pose=p.json(),
                        elapsed_s=self.trial.elapsed_s(),
                    )
                    self.maze = new
                    self.trial.maze = new
                    self.switched = True
                    self.geometry_revision += 1
                    self.revision += 1
                    self.engine.set_pose(new, p, self.revision)
                    self.draw()
            if not self.active:
                self.root.after(10, self.poll)
                return
            if self.engine.error:
                self.finish("audio_error")
            elif self.trial.elapsed_s() >= self.spec.get(
                "timeout_s", self.cfg["navigation"]["timeout_s"]
            ):
                self.finish("timeout")
        self.root.after(10, self.poll)

    def finish(self, outcome):
        if not self.active:
            return
        self.record_pose(force=True)
        self.active = False
        if self.movement:
            self.movement.held.clear()
            self.direction_inputs.clear()
        self.trial.finish(outcome)
        if self.contact is not None:
            self.contact_records(
                self.contact.finish(self.trial.ended_ns, self.trial.pose.json())
            )
        if self.trial.outcome == "success":
            self.acquired("events", "goal", monotonic_ns=self.trial.ended_ns)
        self.log("trial_end_requested", outcome=self.trial.outcome)
        audio = self.engine.stop(
            interrupted=outcome in ("aborted", "audio_error")
        )
        result = (
            self.trial.metrics()
            if self.spec["task"] == "navigation"
            else dict(
                outcome=self.trial.outcome, duration_s=self.trial.elapsed_s()
            )
        )
        result.update(audio)
        if self.contact is not None:
            result.update(self.contact.metrics())
            result["boundary_contact_enabled"] = self.contact.spec["enabled"]
        result["scan_spatialisation"] = self.trial_cfg["C_scan"].get(
            "spatialisation", "centre"
        )
        result["movement_mode"] = self.cfg["navigation"]["movement_mode"]
        result["depth_gamma"] = self.trial_cfg["audio"]["depth_gamma"]
        result["output_gain"] = self.trial_cfg["audio"]["output_gain"]
        result["final_map_id"] = self.maze.id
        result["map_switched"] = self.switched
        result["audio_qc_pass"] = not any(
            (
                audio["application_underflow_blocks"],
                audio["portaudio_status_blocks"],
                audio["clipped_samples"],
                audio["audio_error"],
                audio["producer_still_alive"],
                not audio["delivered_samples"],
            )
        )
        dac = audio["first_estimated_dac_monotonic_ns"]
        first = self.trial.input_events if self.movement else self.trial.events
        if first and dac is not None:
            result["first_action_from_estimated_dac_s"] = (
                first[0]["monotonic_ns"] - dac
            ) / 1e9
        if outcome == "responded":
            result.update(self.response)
            result["response_from_estimated_dac_s"] = (
                (self.response["response_monotonic_ns"] - dac) / 1e9
                if dac
                else None
            )
        self.log(
            "trial_finished",
            outcome=result["outcome"],
            audio_qc_pass=result["audio_qc_pass"],
        )
        self.events.close()
        self.session.finish_trial(self.path, self.spec, result)
        feedback = self.spec.get("feedback", self.cfg["navigation"]["feedback"])
        self.i += 1
        if self.closing:
            return
        next_text = "Trial recorded."
        if feedback:
            next_text = f"Outcome: {result['outcome']}"
            if outcome == "responded":
                next_text += f"; target {result['target_m']:.2f} m"
        # Complete the trial and stop its audio stream BEFORE the goal cue.
        prefix = []
        if (
            self.spec["task"] == "navigation"
            and self.trial.outcome == "success"
        ):
            prefix.append(("goal_reached", self.spec["trial_id"]))
        self.prepare(prefix, next_text + "\n")

    def draw(self):
        if self.canvas is None or self.trial is None:
            return
        c = self.canvas
        c.delete("all")
        p = self.maze.poly
        lo, hi = p.min(0), p.max(0)
        w, h = max(c.winfo_width(), 100), max(c.winfo_height(), 100)
        mid = (hi + lo) / 2
        scale = min(
            (w - 80) / max(hi[0] - lo[0], 0.1),
            (h - 80) / max(hi[1] - lo[1], 0.1),
        )

        def xy(v):
            z = (np.asarray(v) - mid) * scale
            return float(w / 2 + z[0]), float(h / 2 - z[1])

        def flat(ring):
            return [a for p in ring for a in xy(p)]

        c.create_polygon(*flat(p), fill="#e2ecee", outline="#17384b", width=3)
        for o in self.maze.obstacles:
            c.create_polygon(
                *flat(o), fill="#647883", outline="#17384b", width=2
            )
        goal = xy(self.trial.goal)
        r = self.cfg["navigation"]["goal_radius_m"] * scale
        c.create_oval(
            goal[0] - r,
            goal[1] - r,
            goal[0] + r,
            goal[1] + r,
            outline="#28765c",
            width=2,
            dash=(4, 4),
        )
        positions = [self.trial.start_pose.json()[:2]] + [
            e["after_pose"][:2]
            for e in self.trial.events[
                :: max(1, len(self.trial.events) // 1000)
            ]
        ]
        if len(positions) > 1:
            c.create_line(*flat(positions), fill="#71949d", width=2)
        pose = self.trial.pose
        x, y = xy([pose.x, pose.y])
        r = max(5, self.cfg["navigation"]["body_radius_m"] * scale)
        c.create_oval(x - r, y - r, x + r, y + r, fill="#007b82", outline="")
        c.create_line(
            x,
            y,
            x + 22 * math.cos(pose.heading),
            y - 22 * math.sin(pose.heading),
            arrow="last",
            fill="#17384b",
            width=3,
        )
        c.create_text(
            12,
            12,
            text=f"INVESTIGATOR VIEW | {self.maze.id} | {self.spec['mode']}",
            anchor="nw",
            fill="#52646c",
        )

    def quit(self):
        self.closing = True
        self.cue_cancel.set()
        if self.active:
            self.finish("aborted")
        if self.cue_thread and self.cue_thread.is_alive():
            self.cue_thread.join(timeout=15)
        self.root.destroy()
