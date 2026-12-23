"""Input integration, independent of rendering and offline scoring."""

from behaviour import NavigationTrial
from maze import Maze


class Motion:
    def __init__(self, geometry, dynamics, recorder, settings):
        self.trial = NavigationTrial(
            Maze(geometry["after"]),
            dynamics,
            geometry["start_pose"],
            geometry["goal_m"],
        )
        self.nav = dynamics
        self.anchor = geometry["anchor_x_m"]
        self.rec = recorder
        self.s = settings
        self.keys = set()
        self.knock = False
        self.blocked_at = None
        self.last_knock = -1
        self.t = 0.0
        self.samples = []
        self.gaps = 0

    def begin(self, ns):
        self.start = ns
        self.trial.begin(ns)
        self.rec.record("events", "layout_change", monotonic_ns=ns)
        self.sample(0.0, False)

    def sample(self, t, blocked):
        pose = self.trial.pose.json()
        ns = self.start + round(t * 1e9)
        if self.samples and self.anchor is not None:
            if self.samples[-1][1][0] < self.anchor <= pose[0]:
                self.rec.record("events", "probe_anchor", monotonic_ns=ns)
                self.anchor = None
        if blocked:
            if self.blocked_at is None:
                self.rec.record("events", "contact_start", monotonic_ns=ns)
                if t - self.last_knock >= self.s["cooldown_s"]:
                    self.knock = True
                    self.last_knock = t
            self.blocked_at = t
        elif self.blocked_at is not None and (
            t - self.blocked_at >= self.s["debounce_s"]
        ):
            self.rec.record("events", "contact_end", monotonic_ns=ns)
            self.blocked_at = None
        self.rec.record(
            "pose",
            "pose",
            monotonic_ns=ns,
            elapsed_s=t,
            x_m=pose[0],
            y_m=pose[1],
            heading_rad=pose[2],
            blocked=blocked,
            pose_revision=len(self.samples),
            held=sorted(self.keys),
            translation_command=int("up" in self.keys)
            - int("down" in self.keys),
            turn_command=int("left" in self.keys) - int("right" in self.keys),
        )
        self.samples.append((t, pose, blocked))

    def advance(self, target, edges):
        end = min(target, self.nav["timeout_s"])
        if end < self.t or self.trial.outcome != "running":
            return
        gap = end - self.t > self.nav["max_gap_s"] + 1e-8
        if gap:
            self.gaps += 1
            self.keys.clear()
            self.rec.record("events", "scheduler_gap", gap_s=end - self.t)
        for at, key, down in edges + [(end, None, False)]:
            at = max(self.t, min(at, end))
            while self.t < at - 1e-9 and self.trial.outcome == "running":
                dt = min(self.nav["max_step_s"], at - self.t)
                self.t = round(self.t + dt, 9)
                ns = self.start + round(self.t * 1e9)
                blocked = False
                if self.keys and self.nav["movement_mode"] == "smooth":
                    blocked = self.trial.advance(self.keys, dt, ns)["collision"]
                self.sample(self.t, blocked)
            if key and not gap and self.trial.outcome == "running":
                if down and key not in self.keys:
                    self.keys.add(key)
                    if self.nav["movement_mode"] == "discrete":
                        ns = self.start + round(self.t * 1e9)
                        self.sample(
                            self.t, self.trial.update(key, ns)["collision"]
                        )
                elif not down:
                    self.keys.discard(key)
        if self.t >= self.nav["timeout_s"] - 1e-9:
            self.trial.finish("timeout", self.start + round(self.t * 1e9))
        if self.trial.outcome != "running":
            ns = self.trial.ended_ns
            if self.blocked_at is not None:
                self.rec.record("events", "contact_end", monotonic_ns=ns)
            self.rec.record("events", self.outcome, monotonic_ns=ns)

    @property
    def outcome(self):
        return "goal" if self.trial.outcome == "success" else self.trial.outcome
