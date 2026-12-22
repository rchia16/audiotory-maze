"""Deterministic streaming sonification. No goal or map ID in encoders."""

import numpy as np
from scipy.signal import butter, fftconvolve, lfilter, sosfilt

from config import MODES, ROOT


def envelope(n, ramp, fs):
    env = np.ones(n)
    m = min(round(ramp * fs), n // 2)
    if m:
        e = 0.5 - 0.5 * np.cos(np.pi * np.arange(m) / m)
        env[:m] = e
        env[-m:] = e[::-1]
    return env


class Spatializer:
    def __init__(self, path):
        data = np.load(path)
        self.az = data["azimuth"]
        self.h = data["hrir"]
        self.cache = {}

    def hrir(self, angle):
        a = float(angle) % 360
        if a not in self.cache:
            j = int(np.searchsorted(self.az, a, side="right")) % len(self.az)
            i = (j - 1) % len(self.az)
            f = (a - self.az[i]) % 360 / ((self.az[j] - self.az[i]) % 360)
            self.cache[a] = (1 - f) * self.h[i] + f * self.h[j]
        return self.cache[a]

    def spatialize(self, signal, angle=None, pan_limit=None):
        if angle is None:
            return np.repeat(signal[:, None], 2, axis=1) / np.sqrt(2)
        if pan_limit is not None:
            p = np.clip(angle / pan_limit, -1, 1)
            return signal[:, None] * np.sqrt([(1 + p) / 2, (1 - p) / 2])
        return np.column_stack(
            [fftconvolve(signal, h) for h in self.hrir(angle)]
        )


def lowpass(y, fc, q, fs, max_fraction):
    w = 2 * np.pi * min(fc, max_fraction * fs) / fs
    c = np.cos(w)
    a = np.sin(w) / (2 * q)
    return lfilter([(1 - c) / 2, 1 - c, (1 - c) / 2], [1 + a, -2 * c, 1 - a], y)


class Encoder:
    """One deterministic sample-clock stream. render() returns one block.

    ray_source(angles) returns uncensored depths for a single held pose.
    All event times are sample indices relative to this stream start.
    """

    def __init__(self, cfg, mode, seed, mapping="identity"):
        if mode not in MODES:
            raise ValueError(mode)
        if mapping not in ("identity", "reverse_depth"):
            raise ValueError(mapping)
        if mode == "E_path_control" and mapping != "identity":
            raise ValueError("Depth remapping unavailable for action control")
        self.cfg = cfg
        self.p = cfg[mode]
        self.mode = mode
        self.mapping = mapping
        self.seed = int(seed)
        a = cfg["audio"]
        self.fs = a["sample_rate_hz"]
        self.n = round(a["block_s"] * self.fs)
        self.index = 0
        self.rng = np.random.default_rng(seed)
        self.gain = a["gain"][mode] * a["output_gain"]
        self.ceiling = a["peak_ceiling"]
        self.space = Spatializer(ROOT / a["hrir"])
        self.pending = np.zeros((self.fs * 3, 2), dtype=float)
        self.sector = []
        self.phase = 1.0
        self.oscillator = 0.0
        self.info = []
        if mode == "A_probe":
            p = self.p
            x = self.rng.standard_normal(self.samples(p["pulse_s"]))
            x = sosfilt(
                butter(
                    p["bandpass_order"],
                    p["bandpass_hz"],
                    btype="bandpass",
                    fs=self.fs,
                    output="sos",
                ),
                x,
            )
            self.carrier = (
                x / np.max(abs(x)) * envelope(len(x), p["ramp_s"], self.fs)
            )
        if mode == "D_click_pop":
            p = self.p
            t = np.arange(self.samples(p["pop_s"])) / self.fs
            self.pop = (
                np.sin(
                    2
                    * np.pi
                    * (
                        p["pop_frequency_hz"] * t
                        + p["pop_chirp_coefficient"] * t * t
                    )
                )
                * np.exp(-t / p["pop_decay_s"])
                * envelope(len(t), p["pop_ramp_s"], self.fs)
            )

    def samples(self, t):
        return round(t * self.fs)

    def due(self, period):
        return self.index % self.samples(period) == 0

    def depth(self, d, lo, hi):
        x = np.clip(d, lo, hi)
        gamma = self.cfg["audio"].get("depth_gamma", 1.0)
        # Preserve reference arithmetic exactly for the standard preset.
        if gamma != 1.0:
            x = lo + (hi - lo) * ((x - lo) / (hi - lo)) ** gamma
        return lo + hi - x if self.mapping == "reverse_depth" else x

    def add(self, offset, stereo):
        offset = int(offset)
        end = offset + len(stereo)
        if end > len(self.pending):
            self.pending = np.pad(
                self.pending, ((0, end - len(self.pending)), (0, 0))
            )
        self.pending[offset:end] += stereo

    def play(self, offset, signal, angle=None, gain=1.0, pan=None):
        self.add(offset, self.space.spatialize(signal, angle, pan) * gain)

    def note(self, cue, offset=0, **kw):
        self.info.append(
            dict(cue=cue, onset_sample=self.index + int(offset), **kw)
        )

    def probe(self, ray):
        p = self.p
        if not self.due(p["slot_s"]):
            return
        slot = self.index // self.samples(p["slot_s"])
        k, j = divmod(slot, 3)
        inner, outer = p["inner_angles_deg"], p["outer_angles_deg"]
        az = (
            0
            if j == 0
            else inner[k % len(inner)]
            if j == 1
            else outer[(k // 2) % len(outer)]
            if k % 2 == 0
            else inner[(k + 3) % len(inner)]
        )
        d = float(ray([az])[0])
        da = p["distance_anchors_m"]
        x = self.depth(d, da[0], da[-1])
        fc = float(np.exp(np.interp(x, da, np.log(p["cutoff_anchors_hz"]))))
        q = float(np.interp(x, da, p["q_anchors"]))
        gain = p["inverse_gain_numerator_m"] / x
        y = lowpass(self.carrier, fc, q, self.fs, p["nyquist_fraction"])
        self.play(0, y, az, gain)
        self.note(
            "probe",
            azimuth_deg=az,
            range_m=d,
            encoded_range_m=x,
            cutoff_hz=fc,
            q=q,
            gain=gain,
        )

    def liquid(self, ray):
        p = self.p
        if self.due(p["snapshot_s"]):
            self.sector = []
            for lo, hi in zip(p["edges_deg"][:-1], p["edges_deg"][1:]):
                spacing = p["ray_spacing_deg"]
                d = ray(np.arange(lo + spacing / 2, hi, spacing))
                hit = d <= p["range_m"]
                rho = float(hit.mean())
                avg = float(d[hit].mean()) if rho else p["range_m"]
                self.sector.append((lo, hi, rho, avg))
        for lo, hi, rho, avg in self.sector:
            if not rho:
                continue
            x = self.depth(avg, 0, p["range_m"])
            rate = p["max_rate_hz"] * rho ** p["density_exponent"]
            dm = (1 - x / p["range_m"]) ** p["depth_exponent"]
            offsets = np.flatnonzero(self.rng.random(self.n) < rate / self.fs)
            count = len(offsets)
            # Linearity: sum all bubbles at one bearing before HRIR
            # convolution; same physics as convolving each individually.
            if count:
                r0, r1 = p["radius_m"]
                r = r0 + (r1 - r0) * self.rng.random(count) ** p["radius_gamma"]
                D = dm * self.rng.random(count) ** p["depth_gamma"]
                z = p["damping_a"] / r + p["damping_b"] / r**1.5
                f = p["resonance_constant"] / r
                s = np.where(
                    D > p["rise_threshold"], p["rise_damping_factor"] * z, 0
                )
                lengths = np.minimum(
                    self.samples(p["max_duration_s"]),
                    np.ceil(p["decay_constants"] / z * self.fs).astype(int),
                )
                maxn = int(max(lengths))
                t = np.arange(maxn) / self.fs
                y = (
                    np.sin(
                        2 * np.pi * f[:, None] * (t + 0.5 * s[:, None] * t * t)
                    )
                    * np.exp(-z[:, None] * t)
                    * (D * r ** p["amplitude_radius_exponent"])[:, None]
                )
                y *= np.arange(maxn)[None, :] < lengths[:, None]
                mono = np.zeros(self.n + maxn)
                for off, bubble in zip(offsets, y):
                    mono[off : off + maxn] += bubble
                self.play(0, mono, (lo + hi) / 2)
            self.note(
                "bubble_block",
                sector_deg=[lo, hi],
                density=rho,
                mean_range_m=avg,
                encoded_range_m=x,
                rate_hz=rate,
                bubble_count=count,
                **(
                    dict(
                        offsets=offsets.tolist(),
                        **(
                            dict(
                                radius_m=r.tolist(),
                                depth_factor=D.tolist(),
                                damping_per_s=z.tolist(),
                                frequency_hz=f.tolist(),
                                chirp_per_s=s.tolist(),
                                duration_samples=lengths.tolist(),
                            )
                            if count
                            else {}
                        ),
                    )
                    if getattr(self, "trace_bubbles", False)
                    else {}
                ),
            )

    def scan(self, ray):
        p = self.p
        if not self.due(p["scan_s"]):
            return
        angles = p["angles_deg"]
        depths = ray(angles)
        lo, hi = p["distance_m"]
        for az, d in zip(angles, depths):
            x = self.depth(d, lo, hi)
            f0, f1 = p["pitch_hz"]
            f = f0 * (f1 / f0) ** (1 - (x - lo) / (hi - lo))
            offset = self.samples(
                np.interp(
                    az,
                    [min(angles), max(angles)],
                    [p["last_onset_s"], p["first_onset_s"]],
                )
            )
            t = np.arange(self.samples(p["tone_s"])) / self.fs
            y = np.sin(2 * np.pi * f * t) * envelope(
                len(t), p["ramp_s"], self.fs
            )
            spatial = p.get("spatialisation", "centre")
            if spatial == "centre":
                self.play(offset, y)
            elif spatial == "pan":
                self.play(offset, y, az, pan=max(map(abs, angles)))
            elif spatial == "hrtf":
                self.play(offset, y, az)
            else:
                raise ValueError("Unknown scan spatialisation")
            self.note(
                "scan",
                offset,
                azimuth_deg=az,
                range_m=float(d),
                encoded_range_m=x,
                pitch_hz=f,
                spatialisation=spatial,
            )

    def click_pop(self, ray):
        p = self.p
        if not self.due(p["cadence_s"]):
            return
        n = self.samples(p["click_s"])
        click = self.rng.standard_normal(n) * np.hanning(n)
        self.play(0, click, gain=p["click_gain"])
        self.note("click")
        count = p["ray_count_per_axis"]
        step = p["fov_deg"] / count
        angles = np.linspace(
            -p["fov_deg"] / 2 + step / 2, p["fov_deg"] / 2 - step / 2, count
        )
        for az, hor in zip(angles, ray(angles)):
            for el in angles:
                depth = hor / np.cos(np.deg2rad(el))
                if depth > p["range_m"]:
                    continue
                x = self.depth(depth, 0, p["range_m"])
                offset = self.samples(p["delay_s_per_m"] * x)
                gain = p["return_gain_floor"] + p["return_gain_span"] * (
                    1 - x / p["range_m"]
                )
                self.play(offset, self.pop, az, gain, p["pan_limit_deg"])
                self.note(
                    "pop",
                    offset,
                    azimuth_deg=az,
                    elevation_deg=el,
                    range_m=depth,
                    encoded_range_m=x,
                    gain=gain,
                )

    def path_control(self, ray):
        p = self.p
        if not self.due(p["snapshot_s"]):
            return
        lo, hi = p["angles_deg"]
        a = np.arange(lo, hi + 0.01, p["step_deg"])
        d = np.minimum(ray(a), p["range_m"])
        k = p["smoothing_rays"]
        smooth = np.convolve(
            np.pad(d, k // 2, mode="edge"), np.ones(k) / k, "valid"
        )
        cand = np.where(np.isclose(smooth, smooth.max()))[0]
        az = float(a[cand[np.argmin(abs(a[cand]))]])
        f = p["flute_base_hz"] * 2 ** (abs(az) / p["flute_octave_at_deg"])
        gain = 10 ** (
            np.interp(az, p["flute_gain_angle_deg"], p["flute_gain_db"]) / 20
        )
        n = self.samples(p["snapshot_s"])
        t = np.arange(n) / self.fs
        phase = self.oscillator + 2 * np.pi * f * t
        y = sum(
            amp * np.sin((i + 1) * phase)
            for i, amp in enumerate(p["flute_harmonics"])
        )
        y *= envelope(n, p["flute_ramp_s"], self.fs)
        self.oscillator = (self.oscillator + 2 * np.pi * f * n / self.fs) % (
            2 * np.pi
        )
        self.play(0, y, az * p["azimuth_multiplier"], gain, p["pan_limit_deg"])
        front = float(d[np.argmin(abs(a))])
        interval = float(
            np.interp(front, p["drop_depth_m"], p["drop_interval_s"])
        )
        self.note(
            "flute",
            path_angle_deg=az,
            front_range_m=front,
            local_clearance_m=float(smooth.max()),
            pitch_hz=f,
            gain=gain,
            drop_interval_s=interval,
        )
        if abs(az) < p["drop_max_abs_angle_deg"]:
            dg = 10 ** (
                np.interp(az, p["drop_gain_angle_deg"], p["drop_gain_db"]) / 20
            )
            total = self.phase + p["snapshot_s"] / interval
            for k in range(1, int(total) + 1):
                offset = max(0, self.samples((k - self.phase) * interval))
                t = np.arange(self.samples(p["drop_s"])) / self.fs
                y = (
                    np.sin(
                        2
                        * np.pi
                        * (
                            p["drop_frequency_hz"] * t
                            + p["drop_chirp_coefficient"] * t * t
                        )
                    )
                    * np.exp(-t / p["drop_decay_s"])
                    * envelope(len(t), p["drop_ramp_s"], self.fs)
                )
                self.play(offset, y, gain=dg)
                self.note("drop", offset, range_m=front, gain=dg)
            self.phase = total % 1
        else:
            self.phase = 1.0

    def render(self, ray, generate=True):
        self.info = []
        trace = None
        if getattr(self, "trace_observations", False):
            from observation_recorder import RayTrace

            trace = RayTrace(ray, self.index)
            ray = trace
        fn = {
            "A_probe": self.probe,
            "B_liquid": self.liquid,
            "C_scan": self.scan,
            "D_click_pop": self.click_pop,
            "E_path_control": self.path_control,
        }[self.mode]
        if generate:
            fn(ray)
        raw = self.pending[: self.n] * self.gain
        peak = float(abs(raw).max())
        clipped = int(np.count_nonzero(abs(raw) > self.ceiling))
        # Fail-safe cap only; flag for exclusion, never silent AGC.
        y = np.clip(raw, -self.ceiling, self.ceiling).astype(np.float32)
        self.pending[: -self.n] = self.pending[self.n :]
        self.pending[-self.n :] = 0
        info = dict(
            sample=self.index,
            events=self.info,
            raw_peak=peak,
            clipped_samples=clipped,
        )
        if trace is not None:
            if trace.rows:
                self.last_observation_sample = self.index
                info["rays"] = trace.rows
            for event in self.info:
                event["observation_sample"] = getattr(
                    self, "last_observation_sample", None
                )
        self.index += self.n
        return y, info
