"""Same-seed comparisons isolate the effect of changing geometry."""
import numpy as np
from psychophysics import render,trial
from config import MODES

def validate_stimuli(cfg,mode):
    p=cfg["psych"]
    report=[]
    for task,levels in p["levels"].items():
        if mode==MODES[-1] and task not in ("opening","depth"):
            continue
        for level in range(len(levels)):
            for rep in range(0,p["repetitions"],2):
                a,b=[trial(mode,task,level,rep,i,cfg,0) for i in (1,2)]
                scenes=[a["scenes"][0],b["scenes"][0]]
                stats=[]
                for seed in p["qc_seeds"]:
                    x,y=[render(s,mode,seed,cfg) for s in scenes]
                    rms=lambda v:float(np.sqrt(np.mean(v**2)))
                    stats.append(dict(seed=seed,difference_rms=rms(x-y),
                        rms=[rms(x),rms(y)],peak=float(max(abs(x).max(),
                        abs(y).max())),equal=bool(np.array_equal(x,y))))
                report.append(dict(mode=mode,task=task,level=level+1,
                    values=a["values"],stats=stats,
                    flagged=any(s["equal"] or min(s["rms"])==0 for s in stats)))
    return report
