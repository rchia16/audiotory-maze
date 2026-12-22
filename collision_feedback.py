"""Deterministic blocked-translation cue, event state and sample-clock mix."""
import math
import numpy as np


def knock_waveform(spec, fs, output_gain=1.0):
    """Synthetic damped wooden knock, identical channels, fixed peak."""
    t = np.arange(round(spec["duration_s"] * fs)) / fs
    rng = np.random.default_rng(spec["seed"])
    y = sum(a * np.sin(2*np.pi*f*t) for a, f in zip(
        spec["amplitudes"], spec["frequencies_hz"]))
    y *= np.exp(-t/spec["decay_s"])
    y += spec["noise_gain"] * rng.standard_normal(len(t)) * np.exp(
        -t/spec["noise_decay_s"])
    ramp = min(round(spec["attack_s"]*fs), len(y)//2)
    if ramp:
        e = np.linspace(0, 1, ramp)
        y[:ramp] *= e
        y[-ramp:] *= e[::-1]
    y *= spec["peak"]*output_gain/np.max(np.abs(y))
    return np.repeat(y[:, None], 2, axis=1).astype(np.float32)


class ContactTracker:
    """Logical blocked-command bouts; not physical wall-contact sensing."""
    def __init__(self, spec):
        self.spec = spec
        self.held = None
        self.bout = None
        self.recovery = None
        self.last_request_ns = None
        self.attempts = 0
        self.requested = 0
        self.suppressed = 0
        self.recoveries = []
        self.blocked_ticks = 0

    def release(self, now, reason="release"):
        if self.bout is None:
            return []
        out = [dict(event="contact_end", contact_id=self.bout["contact_id"],
                    monotonic_ns=now, reason=reason,
                    duration_s=max(0, now-self.bout["monotonic_ns"])/1e9)]
        self.held = self.bout = None
        return out

    def observe(self, e, discrete=False, request_ns=None):
        now = e["monotonic_ns"]
        cmd = e.get("translation_command", {"up": 1, "down": -1}.get(
            e["key"], 0))
        accepted = e["step_m"] > 0
        blocked = bool(cmd and e["collision"])
        out = []
        if not blocked or discrete or cmd != self.held:
            out += self.release(now, "command_changed" if blocked else
                                "accepted_translation" if accepted else
                                "no_blocked_translation")
        if self.recovery is not None:
            self.recovery["rotation_deg"] += math.degrees(
                e["abs_rotation_rad"])
            if accepted:
                out += self._recover(now, False, e["after_pose"])
        if not blocked:
            return out
        self.blocked_ticks += 1
        if self.bout is not None:
            return out
        self.attempts += 1
        self.held = cmd
        self.bout = dict(event="contact_onset", contact_id=self.attempts,
                         monotonic_ns=now, pose=e["before_pose"],
                         translation_command=cmd,
                         movement_sequence=e["sequence"])
        out.append(self.bout)
        if self.recovery is None:
            self.recovery = dict(contact_id=self.attempts, start_ns=now,
                                 rotation_deg=0.)
        request_ns = now if request_ns is None else request_ns
        ready = (self.last_request_ns is None or request_ns -
                 self.last_request_ns >= round(self.spec["cooldown_s"]*1e9))
        requested = self.spec["enabled"] and ready
        if requested:
            self.last_request_ns = request_ns
            self.requested += 1
        elif self.spec["enabled"]:
            self.suppressed += 1
        out.append(dict(event="contact_cue_request", contact_id=self.attempts,
                        monotonic_ns=request_ns, requested=requested,
                        reason="scheduled" if requested else
                        "cooldown" if self.spec["enabled"] else "disabled"))
        if discrete:
            out += self.release(now, "discrete_attempt")
        return out

    def _recover(self, now, censored, pose):
        r = self.recovery
        self.recovery = None
        result = dict(event="contact_recovery", contact_id=r["contact_id"],
                      monotonic_ns=now, censored=censored,
                      duration_s=max(0, now-r["start_ns"])/1e9,
                      rotation_deg=r["rotation_deg"], pose=pose)
        self.recoveries.append(result)
        return [result]

    def finish(self, now, pose):
        out = self.release(now, "trial_end")
        if self.recovery is not None:
            out += self._recover(now, True, pose)
        return out

    def metrics(self):
        return dict(contact_attempts=self.attempts,
                    contact_blocked_ticks=self.blocked_ticks,
                    contact_cues_requested=self.requested,
                    contact_cues_cooldown_suppressed=self.suppressed,
                    contact_recoveries=self.recoveries)


class ContactMixer:
    """Callback-only mixing. Replay uses exactly the logged start samples."""
    def __init__(self, spec, fs, gain):
        self.spec = spec
        self.enabled = spec["enabled"]
        self.spatial_gain = spec["spatial_gain"] if self.enabled else 1.
        self.wave = knock_waveform(spec, fs, gain)
        self.active = None
        self.index = 0

    def mix(self, spatial, requests=()):
        y = spatial * np.float32(self.spatial_gain)
        starts, dropped = [], []
        for r in requests:
            if not self.enabled or self.active is not None:
                dropped.append(dict(r, reason="disabled_or_active"))
            else:
                self.active = r
                self.index = 0
                starts.append(r)
        if self.active is not None:
            n = min(len(y), len(self.wave)-self.index)
            y[:n] += self.wave[self.index:self.index+n]
            self.index += n
            if self.index == len(self.wave):
                self.active = None
        return y, starts, dropped
