"""Replicated balanced answers, shared target values and Williams orders."""
import random
from config import MODES
from session import make_plan
from psychophysics import trial

def block(mode,cfg,rng):
    p=cfg["psych"]
    tasks=list(p["levels"]) if mode!=MODES[-1] else ["depth","opening"]
    trials=[]
    for task in tasks:
        for level in range(len(p["levels"][task])):
            for rep in range(p["repetitions"]):
                t=trial(mode,task,level,rep,rep%2+1,cfg,rng.randrange(2**31))
                t.update(kind="perception",iti_s=rng.uniform(*p["iti_s"]))
                trials.append(t)
    rng.shuffle(trials)
    return trials

def order(seq):
    return [t["mode"] for t in make_plan(["L_000"],"practice",seq,1)]

def plan(cfg,seq,stage="pilot"):
    from navigation import nav_plan
    rng=random.Random(cfg["study"]["seed"]+seq)
    steps=[]
    if stage!="navigate":
        for mode in order(seq):
            if stage!="screen":
                steps.append(dict(kind="brief",mode=mode))
                import copy
                familiar=copy.deepcopy(cfg)
                familiar["psych"]["levels"]["opening"]=[24]
                practice=trial(mode,"opening",0,0,rng.choice([1,2]),familiar,812)
                steps.append(dict(kind="practice",**practice))
            if stage!="familiarise":
                steps.extend(block(mode,cfg,rng))
                steps.append(dict(kind="ratings",mode=mode))
    if stage in ("pilot","navigate"):
        steps.append(dict(kind="break",mode=""))
        steps.extend(nav_plan(cfg,seq))
        steps.append(dict(kind="final",mode=""))
    return steps
