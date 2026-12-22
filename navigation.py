"""Matched study geometries and event-based fluency outcomes."""
import math
from maze import Maze
from config import MODES

def nav_map(kind,index,sign):
    x=3.6+.2*index
    if kind=="door":
        c=sign*(.18+.02*index)
        poly=[[0,-1],[x-.1,-1],[x-.1,c-.5],[x+.1,c-.5],
              [x+.1,-1],[8,-1],[8,1],[x+.1,1],[x+.1,c+.5],
              [x-.1,c+.5],[x-.1,1],[0,1]]
        line=[[0,0],[8,0]]
    else:
        c=0
        poly=[[0,-1],[x+1,-1],[x+1,8-x],[x-1,8-x],[x-1,1],[0,1]]
        poly=[[u,v*sign] for u,v in poly]
        line=[[0,0],[x,0],[x,(8-x)*sign]]
    return dict(maze_id=f"pilot_{kind}_{index}_{sign}",centerline=line,
                polygon=poly,feature_x=x,door_centre=c,turn_sign=sign)

def nav_plan(cfg,seq):
    from screening import order
    steps=[]
    for mode in order((seq+3)%10):
        i=MODES.index(mode)
        for rep in range(cfg["study"]["navigation_repetitions"]):
            for j,kind in enumerate(("door","bend")):
                index=(i+2*seq+rep+j)%5
                sign=1 if (seq//5+i+rep+j)%2 else -1
                m=nav_map(kind,index,sign)
                Maze(m).endpoints(cfg["engine"]["navigation"])
                steps.append(dict(kind="navigation",mode=mode,map=m,
                    task=kind,seed=cfg["study"]["seed"]+seq*1000+len(steps)))
        steps.append(dict(kind="usability",mode=mode))
    return steps

def navigation_metrics(events,t,duration,pause_s):
    x=t["map"]["feature_x"]
    crossing=turn=None
    gaps=[]
    last=0.
    active=0.
    rotated=0.
    for e in events:
        if e["event"] not in ("action","movement_tick"):
            continue
        a,b=e["before_pose"],e["after_pose"]
        if crossing is None and a[0]<x<=b[0] and t["task"]=="door":
            y=a[1]+(b[1]-a[1])*(x-a[0])/(b[0]-a[0])
            crossing=y-t["map"]["door_centre"]
        if (turn is None and t["task"]=="bend" and
                b[2]*t["map"]["turn_sign"]>=math.radians(15)):
            turn=b[:2]
        rotated+=e["abs_rotation_rad"]
        dt=e.get("dt_s",0.)
        if e["step_m"] or e["abs_rotation_rad"]:
            gap=e["elapsed_s"]-dt-last
            if gap>=pause_s:
                gaps.append(gap)
            active+=dt
            last=e["elapsed_s"]
    if duration-last>=pause_s:
        gaps.append(duration-last)
    return dict(door_signed_error_m=crossing,
        door_absolute_error_m=abs(crossing) if crossing is not None else None,
        turn_initiation_xy_m=turn,pauses=len(gaps),pause_s=sum(gaps),
        excess_rotation_deg=max(0.,math.degrees(rotated)-
                                (90 if t["task"]=="bend" else 0)),
        movement_rest_ratio=active/(duration-active)
        if active and duration>active else None)
