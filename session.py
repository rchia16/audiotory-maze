"""Session definitions, counterbalancing and append-only records."""
from pathlib import Path
import csv
import datetime as dt
import json
import platform
import re
import sys
import time
import uuid
from config import ROOT, MODES, digest, file_hash, save_json, trial_config
import numpy as np
import scipy

STAGES=("practice","screen_familiarisation","screening",
        "baseline","training","retention","transfer","post")
FORMAL_STAGES=("baseline","training","retention","transfer","post")

def make_plan(map_ids,stage,sequence,seed,task="navigation"):
    # For odd n, add reversed sequences to Williams rotations.
    modes=MODES if task=="navigation" else MODES[:4]
    n=len(modes)
    base=[0,1,4,2,3] if n==5 else [0,1,3,2]
    sequence=int(sequence)%(2*n if n%2 else n)
    order=[(x+sequence%n)%n for x in base]
    if sequence>=n:
        order.reverse()
    rng=np.random.default_rng(seed)
    return [dict(trial_id=f"t{i+1:03d}",map_id=map_ids[i%len(map_ids)],
                 mode=modes[m],stage=stage,task=task,mapping="identity",
                 seed=int(rng.integers(0,2**32-1)))
            for i,m in enumerate(order)]

def validate_plan(plan,maps,cfg):
    if not isinstance(plan,list) or not plan:
        raise ValueError("Plan must be a nonempty JSON list")
    ids=set()
    for t in plan:
        for key in ("trial_id","map_id","mode","stage","task","mapping","seed"):
            if key not in t:
                raise ValueError(f"Missing {key}")
        if not re.fullmatch(r"[A-Za-z0-9_-]+",t["trial_id"]):
            raise ValueError("Trial ID must be alphanumeric/_/-")
        if t["trial_id"] in ids:
            raise ValueError("Duplicate trial ID")
        ids.add(t["trial_id"])
        if t["map_id"] not in maps or t["mode"] not in MODES:
            raise ValueError("Unknown map or sound design")
        if t["stage"] not in STAGES or t["task"] not in (
                "navigation","lateral_span","lateral_offset","front_range"):
            raise ValueError("Unknown stage or task")
        if not isinstance(t["seed"],int) or t["seed"]<0:
            raise ValueError("Seed must be nonnegative integer")
        if t["mapping"] not in ("identity","reverse_depth"):
            raise ValueError("Unknown mapping")
        if t["mode"]=="E_path_control" and t["mapping"]!="identity":
            raise ValueError("Action-control does not support remapping")
        if t["mode"]=="E_path_control" and t["task"]!="navigation":
            raise ValueError("Action control does not encode lateral geometry")
        if "preset" in t:
            raise ValueError("Pilot uses a fixed mapping")
        timeout=t.get("timeout_s",cfg["navigation"]["timeout_s"])
        if not np.isfinite(timeout) or timeout<=0:
            raise ValueError("Invalid trial timeout")
        if "feedback" in t and not isinstance(t["feedback"],bool):
            raise ValueError("Feedback must be boolean")
        m=maps[t["map_id"]]
        m.endpoints(cfg["navigation"])
        if "start_pose" in t:
            p=t["start_pose"]
            if len(p)!=3 or not np.isfinite(p).all() or not m.valid(p[:2],
                    cfg["navigation"]["body_radius_m"]):
                raise ValueError("Invalid trial start")
        if "switch_to" in t:
            if (t["switch_to"] not in maps or not 0 < t.get("switch_after_s",0) <
                    t.get("timeout_s",cfg["navigation"]["timeout_s"])):
                raise ValueError("Invalid scheduled map switch")
            target=maps[t["switch_to"]]
            if not np.array_equal(m.center,target.center):
                raise ValueError("Dynamic map switches require identical centerlines")
        if "goal" in t and not m.valid(t["goal"],
                cfg["navigation"]["body_radius_m"]):
            raise ValueError("Invalid trial goal")

class Session:
    def __init__(self,root,participant,session_label,plan,cfg,maps,show_map,
                 provenance=None):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}",participant):
            raise ValueError("Use a pseudonymous participant ID (1–32 chars)")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}",session_label):
            raise ValueError("Use a simple session label")
        stamp=dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S")
        self.path=Path(root)/participant/(
            f"{session_label}_{stamp}_{uuid.uuid4().hex[:6]}")
        self.path.mkdir(parents=True,exist_ok=False)
        self.provenance=provenance or {}
        self.cfg=cfg
        save_json(self.path/"config.json",cfg)
        if provenance is not None:
            save_json(self.path/"personalisation.json",provenance)
        save_json(self.path/"plan.json",plan)
        map_ids={t["map_id"] for t in plan}
        map_ids.update(t["switch_to"] for t in plan if "switch_to" in t)
        save_json(self.path/"maps.json",[
            maps[m].spec for m in sorted(map_ids)])
        source_files=sorted(ROOT.glob("*.py"))
        save_json(self.path/"session.json",dict(
            participant=participant,session_label=session_label,
            created_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
            software_version=(ROOT/"VERSION").read_text().strip(),
            python=sys.version,platform=platform.platform(),
            numpy=np.__version__,scipy=scipy.__version__,
            source_sha256={p.name:file_hash(p) for p in source_files},
            config_sha256=digest(cfg),plan_sha256=digest(plan),
            hrir_sha256=file_hash(ROOT/cfg["audio"]["hrir"]),
            maps_sha256=digest([maps[m].spec for m in sorted(map_ids)]),
            show_map=show_map,monotonic_start_ns=time.perf_counter_ns()))
        self.participant=participant
        self.label=session_label
        self.rows=[]

    def begin_trial(self,spec):
        p=self.path/spec["trial_id"]
        p.mkdir()
        save_json(p/"trial.json",spec)
        save_json(p/"trial_config.json",trial_config(self.cfg,spec))
        return p,open(p/"events.jsonl","w",buffering=1)

    def finish_trial(self,path,spec,result):
        row=dict(participant=self.participant,session_label=self.label,
                 **spec,**result)
        row["profile_sha256"]=self.provenance.get("profile",{}).get("sha256")
        row["exposure_sha256"]=self.provenance.get(
            "familiarisation",{}).get("exposure_sha256")
        row["workflow"]=self.provenance.get("status")
        row["trial_config_sha256"]=digest(json.loads(
            (path/"trial_config.json").read_text()))
        save_json(path/"summary.json",row)
        self.rows.append(row)
        write_csv(self.path/"summary.csv",self.rows)

def write_csv(path,rows):
    cols=list(dict.fromkeys(k for row in rows for k in row))
    with open(path,"w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=cols)
        w.writeheader()
        for row in rows:
            w.writerow({k:json.dumps(v) if isinstance(v,(dict,list))
                        else v for k,v in row.items()})

def aggregate(folder,out):
    rows=[json.loads(p.read_text()) for p in
          sorted(Path(folder).rglob("summary.json"))]
    if not rows:
        raise ValueError("No completed trials found")
    write_csv(out,rows)
    return len(rows)
