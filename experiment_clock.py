"""Raw monotonic timestamps and bracketed LSL clock anchors."""

import time


class ExperimentClock:
    def __init__(self, local_clock=None):
        self.local_clock = local_clock
        self.start_ns = time.perf_counter_ns()
        self.anchor = None

    def sample(self):
        before = time.perf_counter_ns()
        lsl = self.local_clock() if self.local_clock else None
        after = time.perf_counter_ns()
        self.anchor = dict(
            monotonic_ns=(before + after) // 2,
            bracket_start_ns=before,
            bracket_end_ns=after,
            lsl_time_s=lsl,
        )
        return self.anchor.copy()

    def map(self, ns):
        if self.anchor is None or self.anchor["lsl_time_s"] is None:
            return None
        return (
            self.anchor["lsl_time_s"] + (ns - self.anchor["monotonic_ns"]) / 1e9
        )
