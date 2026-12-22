"""Synthetic geometry, timing and peak checks independent of a sound card."""
import time
import numpy as np
from config import MODES
from sound_design import Encoder

def benchmark(cfg,maps,seconds=4):
    report={"map_count":len(maps),"endpoints":{},"audio":{}}
    for m in maps.values():
        try:
            p,g=m.endpoints(cfg["navigation"])
            report["endpoints"][m.id]="ok"
        except ValueError as e:
            report["endpoints"][m.id]=str(e)
    m=maps.get("L_000",next(iter(maps.values())))
    for mode in MODES:
        p,_=m.endpoints(cfg["navigation"])
        enc=Encoder(cfg,mode,20261217)
        peaks,rt,clipped=[],[],0
        energy=0.
        frames=0
        for i in range(round(seconds*enc.fs/enc.n)):
            t=time.perf_counter()
            y,info=enc.render(lambda a:m.raycast(p,a))
            rt.append((time.perf_counter()-t)*1000)
            peaks.append(float(abs(y).max()))
            clipped+=info["clipped_samples"]
            energy+=float(np.sum(y*y))
            frames+=len(y)
            if i%7==0:
                p,_=m.action(p,"up",cfg["navigation"])
        report["audio"][mode]=dict(peak=max(peaks),rms=float(
            np.sqrt(energy/(frames*2))),clipped_samples=clipped,
            median_compute_ms=float(np.median(rt)),
            p95_compute_ms=float(np.percentile(rt,95)),
            max_compute_ms=max(rt),
            block_budget_ms=1000*enc.n/enc.fs,
            blocks_over_budget=sum(t>1000*enc.n/enc.fs for t in rt))
    return report
