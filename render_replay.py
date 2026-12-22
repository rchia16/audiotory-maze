"""Render a recorded pose sequence through the live encoder (no soundcard)."""
import argparse
import csv
import json
import math
from pathlib import Path
import wave
import numpy as np
from audio_engine import pcm24
from config import MODES, ROOT, load_config, save_json
from maze import Maze, Pose
from sound_design import Encoder

def render(data,cfg,maze,mode,seed,out,dt=.35,tail=.12):
    poses=[Pose(*[float(r[k]) for k in ("x_m","y_m","heading_rad")])
           for r in data]
    enc=Encoder(cfg,mode,seed)
    active=round(len(poses)*dt*enc.fs)
    total=active+round(tail*enc.fs)
    peak=0.
    clipped=0
    with wave.open(str(out),"wb") as w, open(
            out.with_suffix(".jsonl"),"w") as log:
        w.setnchannels(2)
        w.setsampwidth(3)
        w.setframerate(enc.fs)
        for i in range(math.ceil(total/enc.n)):
            index=i*enc.n
            pose_idx=min(len(poses)-1,int((index/enc.fs+1e-9)/dt))
            pose=poses[pose_idx]
            y,info=enc.render(lambda a:maze.raycast(pose,a),
                              generate=index<active)
            n=min(total-index,enc.n)
            w.writeframesraw(pcm24(y[:n]))
            info.update(pose=pose.json(),map_id=maze.id,pose_index=pose_idx,
                        frames=n)
            log.write(json.dumps(info,allow_nan=False)+"\n")
            peak=max(peak,info["raw_peak"])
            clipped+=info["clipped_samples"]
    return dict(mode=mode,seed=seed,samples=total,
                duration_s=total/enc.fs,peak=peak,clipped_samples=clipped)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config",default=None)
    p.add_argument("--map",default=ROOT/"examples/maze.json",type=Path)
    p.add_argument("--replay",default=ROOT/"examples/replay.csv",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--seed",type=int,default=20261217)
    p.add_argument("--mode",choices=(*MODES,"all"),default="all")
    args=p.parse_args()
    cfg=load_config(args.config)
    maze=Maze(json.loads(args.map.read_text()))
    with args.replay.open() as f:
        rows=list(csv.DictReader(f))
    if not rows:
        raise ValueError("No replay poses")
    args.out.mkdir(parents=True,exist_ok=True)
    modes=MODES if args.mode=="all" else [args.mode]
    info=[render(rows,cfg,maze,m,args.seed,args.out/(m+".wav"))
          for m in modes]
    save_json(args.out/"manifest.json",info)
    print(json.dumps(info,indent=2))
if __name__=="__main__":
    main()
