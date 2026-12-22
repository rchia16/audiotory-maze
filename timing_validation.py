"""Software clock/LSL diagnostics. Physical latency requires loopback hardware."""

import statistics
import time
import uuid

from experiment_clock import ExperimentClock


def check():
    import pylsl

    return dict(
        pylsl=pylsl.__version__,
        liblsl=pylsl.library_version(),
        local_clock_s=pylsl.local_clock(),
        hardware_timing_validated=False,
    )


def clock_test():
    import pylsl

    clock = ExperimentClock(pylsl.local_clock)
    pairs = [clock.sample() for _ in range(100)]
    brackets = [
        (r["bracket_end_ns"] - r["bracket_start_ns"]) / 1e6 for r in pairs
    ]
    return dict(
        anchor_count=len(pairs),
        median_bracket_ms=statistics.median(brackets),
        maximum_bracket_ms=max(brackets),
        hardware_timing_validated=False,
    )


def loopback(duration=30):
    import pylsl

    if not 0 < duration <= 3600:
        raise ValueError("Duration must be between 0 and 3600 s")
    uid = uuid.uuid4().hex
    info = pylsl.StreamInfo("AML_Validation", "Markers", 1, 0, "string", uid)
    outlet = pylsl.StreamOutlet(info)
    streams = pylsl.resolve_byprop("source_id", uid, timeout=5)
    if not streams:
        raise RuntimeError("Local LSL outlet not discoverable")
    inlet = pylsl.StreamInlet(streams[0])
    inlet.open_stream(timeout=5)
    sent, received, errors = 0, 0, []
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline:
        stamp = pylsl.local_clock()
        outlet.push_sample([str(sent)], timestamp=stamp, pushthrough=True)
        sent += 1
        sample, timestamp = inlet.pull_sample(timeout=1)
        if sample is not None:
            received += 1
            if sample[0] != str(sent - 1):
                raise RuntimeError("LSL sample mismatch")
            errors.append(abs(timestamp - stamp) * 1000)
        time.sleep(0.01)
    inlet.close_stream()
    result = dict(
        sent=sent,
        received=received,
        max_timestamp_error_ms=max(errors, default=None),
        hardware_timing_validated=False,
    )
    if sent != received:
        raise RuntimeError(str(result))
    return result
