"""Descriptive visit and pooled reports. Keep omissions in denominators."""
from collections import defaultdict
from statistics import median,mean
import math,json
from session import write_csv
from study_config import read,atomic

def groups(rows,fields):
    out=defaultdict(list)
    for r in rows:
        out[tuple(r[k] for k in fields)].append(r)
    for keys,subset in out.items():
        yield dict(zip(fields,keys)),subset

def discrimination(rows):
    for fields in (["mode","task"],["mode","task","level"]):
        for key,sub in groups(rows,fields):
            n=len(sub)
            p=sum(r["correct"] for r in sub)/n
            z=1.96
            mid=(p+z*z/(2*n))/(1+z*z/n)
            half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
            rt=[r["response_time_ms"] for r in sub if r["correct"]]
            yield dict(**key,n=n,accuracy=p,wilson_low=mid-half,
                wilson_high=mid+half,omitted=sum(r["omission"] for r in sub),
                premature=sum(r["premature_response"] for r in sub),
                correct_median_ms=median(rt) if rt else None,
                first_or_left=sum(r["choice"]==1 for r in sub))

def summarise(rows,out):
    out.mkdir(exist_ok=True,parents=True)
    if rows:
        write_csv(out/"trials.csv",rows)
    for key,sub in groups(rows,["kind"]):
        kind=key["kind"]
        write_csv(out/(kind+".csv"),sub)
        if kind=="perception":
            write_csv(out/"accuracy.csv",list(discrimination(sub)))
        if kind=="navigation":
            nav=[]
            for group,part in groups(sub,["mode","task"]):
                nav.append(dict(**group,n=len(part),
                    completions=sum(r["success"] for r in part),
                    median_duration_s=median(r["duration_s"] for r in part),
                    mean_path_m=mean(r["path_length_m"] for r in part),
                    timing_flags=sum(r.get("timing_gap_s",0)>0 for r in part),
                    contact_attempts=sum(r.get("contact_attempts",0) for r in part)
                        if all("contact_attempts" in r for r in part) else None,
                    contact_cues_callback_started=sum(
                        r.get("contact_cues_callback_started",0) for r in part)
                        if all("contact_cues_callback_started" in r for r in part)
                        else None))
            write_csv(out/"navigation_summary.csv",nav)
        if kind in ("ratings","usability"):
            ratings=[]
            for group,part in groups(sub,["mode"]):
                ratings.append(dict(**group,**{k:median(r[k] for r in part)
                    for k in ("ease","confidence","effort","comfort","fatigue",
                              "usability") if k in part[0]}))
            write_csv(out/(kind+"_summary.csv"),ratings)

def report(folder,out):
    visits=[]
    pooled=defaultdict(list)
    for lock in sorted(folder.rglob("lock.json")):
        record=read(lock)
        if "data" not in record or "steps" not in record["data"]:
            continue
        d=record["data"]
        root=lock.parent
        rows=[dict(read(p),visit=root.name) for p in sorted(root.glob("result_*.json"))]
        logs=root/"exposure.jsonl"
        events=[json.loads(line) for line in logs.read_text().splitlines()] if logs.exists() else []
        visits.append(dict(participant=d["participant"],visit=root.name,
            stage=d["stage"],planned=len(d["steps"]),completed=len(rows),
            replays=sum(e["event"]=="replay" for e in events),
            interruptions=sum(e["event"] in ("error","interrupted") for e in events),
            playback_s=sum(e.get("elapsed_s",0) for e in events if e["event"]=="play_end"),
            study_hash=d["study_hash"]))
        summarise(rows,out/"visits"/d["participant"]/root.name)
        pooled[d["study_hash"]].extend(rows)
    if not visits:
        raise ValueError("No pilot visits")
    write_csv(out/"visits.csv",visits)
    for h,rows in pooled.items():
        summarise(rows,out/"pooled"/h[:12])
    print("Reports:",out)
