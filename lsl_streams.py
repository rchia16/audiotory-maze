"""Optional session-owned LSL outlets; native data are authoritative."""

import json
import time

POSE_FIELDS = (
    "sequence",
    "attempt_sequence",
    "x_m",
    "y_m",
    "heading_rad",
    "translation_command",
    "turn_command",
    "pose_revision",
    "geometry_revision",
)


class LSLOutlets:
    def __init__(self, config, visit_id, recording_id, rate_hz):
        import pylsl

        self.lib = pylsl
        self.outlets = {}
        names = {
            "events": ("Markers", "markers"),
            "pose": ("Pose", "pose"),
            "input": ("Input", "input"),
            "audio_events": ("AudioEvents", "audio_events"),
            "audio_clock": ("AudioClock", "audio_clock"),
            "observations": ("SpatialObservations", "spatial_observations"),
        }
        for kind, (suffix, key) in names.items():
            if not config[key]:
                continue
            pose = kind == "pose"
            info = pylsl.StreamInfo(
                config["prefix"] + "_" + suffix,
                "Position" if pose else "Markers",
                len(POSE_FIELDS) if pose else 1,
                rate_hz if pose else 0,
                "double64" if pose else "string",
                f"{visit_id}:{recording_id}:{kind}",
            )
            desc = info.desc()
            desc.append_child_value("schema_version", "1")
            desc.append_child_value("recording_id", recording_id)
            desc.append_child_value("visit_id", visit_id)
            if pose:
                channels = desc.append_child("channels")
                for name in POSE_FIELDS:
                    channels.append_child("channel").append_child_value(
                        "label", name
                    )
            self.outlets[kind] = pylsl.StreamOutlet(info)

    def has_consumers(self):
        return all(o.have_consumers() for o in self.outlets.values())

    def wait_for_consumers(self, timeout_s):
        deadline = time.monotonic() + timeout_s
        while not self.has_consumers():
            if time.monotonic() >= deadline:
                raise RuntimeError("LSL consumers not connected before timeout")
            time.sleep(0.1)

    def push(self, row):
        outlet = self.outlets.get(row["stream"])
        if outlet is None:
            return
        if row["stream"] == "pose":
            sample = [float(row.get(k, 0)) for k in POSE_FIELDS]
        else:
            sample = [json.dumps(row, allow_nan=False)]
        outlet.push_sample(sample, timestamp=row["lsl_time_s"])
