"""Polygon maps, egocentric ray casting, and swept-disc movement."""
from dataclasses import dataclass
from pathlib import Path
import json
import math
import numpy as np
from config import ROOT

def close_ring(points):
    p = np.asarray(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 2 or len(p) < 3:
        raise ValueError("A polygon requires at least three x,y vertices")
    if not np.isfinite(p).all():
        raise ValueError("Non-finite vertex")
    if not np.allclose(p[0], p[-1]):
        p = np.vstack((p, p[0]))
    if np.any(np.linalg.norm(np.diff(p, axis=0), axis=1) < 1e-9):
        raise ValueError("Zero-length polygon edge")
    return p

def cross(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]

def point_in_ring(p, ring):
    x,y = p
    a,b = ring[:-1],ring[1:]
    hit = (a[:,1]>y) != (b[:,1]>y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xs = a[:,0]+(y-a[:,1])*(b[:,0]-a[:,0])/(b[:,1]-a[:,1])
    return bool(np.count_nonzero(hit & (x<xs)) % 2)

def point_segment_distance(p,a,b):
    w=b-a
    t=np.clip(np.sum((p-a)*w,axis=-1)/np.sum(w*w,axis=-1),0,1)
    return np.linalg.norm(p-(a+t[...,None]*w),axis=-1)

@dataclass(frozen=True)
class Pose:
    x: float
    y: float
    heading: float
    def array(self):
        return np.array((self.x,self.y,self.heading))
    def json(self):
        return [float(self.x),float(self.y),float(self.heading)]

class Maze:
    def __init__(self, spec):
        self.spec = spec
        self.id = spec.get("maze_id",spec.get("parent"))
        if not self.id:
            raise ValueError("Map needs maze_id or parent")
        self.poly = close_ring(spec["polygon"])
        self.obstacles = [close_ring(x) for x in spec.get("obstacles",[])]
        rings=[self.poly,*self.obstacles]
        self.a=np.concatenate([p[:-1] for p in rings])
        self.b=np.concatenate([p[1:] for p in rings])
        self.center=np.asarray(spec["centerline"],float)
        if len(self.center)<2:
            raise ValueError("Centerline requires at least two positions")
    def raycast(self, pose, angles_deg):
        th=pose.heading+np.deg2rad(np.asarray(angles_deg,float))
        v=np.stack([np.cos(th),np.sin(th)],axis=-1)
        w=self.b-self.a
        den=cross(v[:,None,:],w[None,:,:])
        delta=self.a-[pose.x,pose.y]
        with np.errstate(divide="ignore",invalid="ignore"):
            t=cross(delta,w)[None,:]/den
            u=cross(delta[None,:,:],v[:,None,:])/den
        valid=(t>1e-8)&(u>=-1e-9)&(u<=1+1e-9)&(abs(den)>1e-10)
        return np.min(np.where(valid,t,np.inf),axis=1)
    def clearance(self, p):
        p=np.asarray(p,float)
        return float(point_segment_distance(p,self.a,self.b).min())
    def valid(self,p,radius):
        return (point_in_ring(p,self.poly) and
                not any(point_in_ring(p,o) for o in self.obstacles) and
                self.clearance(p)>=radius-1e-9)
    def swept_valid(self,p,q,radius):
        # Min distance of movement segment to every wall; also test
        # intersections, avoiding tunnelling through thin obstacles.
        p,q=np.asarray(p,float),np.asarray(q,float)
        if not self.valid(p,radius) or not self.valid(q,radius):
            return False
        w=q-p
        if np.linalg.norm(w)<1e-12:
            return True
        edges=self.b-self.a
        den=cross(w,edges)
        with np.errstate(divide="ignore",invalid="ignore"):
            t=cross(self.a-p,edges)/den
            u=cross(self.a-p,w)/den
        intersects=(abs(den)>1e-12)&(t>=0)&(t<=1)&(u>=0)&(u<=1)
        if np.any(intersects):
            return False
        d=min(float(point_segment_distance(p,self.a,self.b).min()),
              float(point_segment_distance(q,self.a,self.b).min()),
              float(point_segment_distance(self.a,p,q).min()),
              float(point_segment_distance(self.b,p,q).min()))
        return d>=radius-1e-9
    def endpoints(self,nav):
        c=self.center
        direction=c[1]-c[0]; direction/=np.linalg.norm(direction)
        final=c[-2]-c[-1]; final/=np.linalg.norm(final)
        inset=nav["endpoint_inset_m"]
        start=np.asarray(self.spec.get("start",c[0]+inset*direction))
        goal=np.asarray(self.spec.get("goal",c[-1]+inset*final))
        if not all(self.valid(p,nav["body_radius_m"]) for p in (start,goal)):
            raise ValueError(f"Invalid start/goal in {self.id}")
        heading=float(self.spec.get("heading_rad",
                      math.atan2(direction[1],direction[0])))
        return Pose(*start,heading),goal
    def action(self,pose,key,nav):
        if key in ("left","right"):
            delta=math.radians(nav["turn_deg"])*(1 if key=="left" else -1)
            h=(pose.heading+delta+math.pi)%(2*math.pi)-math.pi
            return Pose(pose.x,pose.y,h),False
        if key not in ("up","down"):
            raise ValueError(key)
        p=np.array([pose.x,pose.y])
        q=p+(1 if key=="up" else -1)*nav["step_m"]*np.array(
            [math.cos(pose.heading),math.sin(pose.heading)])
        if not self.swept_valid(p,q,nav["body_radius_m"]):
            return pose,True
        return Pose(*q,pose.heading),False
    def reference_length(self):
        return float(np.linalg.norm(np.diff(self.center,axis=0),axis=1).sum())

def load_maps(paths=None):
    paths=paths or [ROOT/"maps/mazes.json",ROOT/"maps/width_variants.json",
                   ROOT/"maps/perturbations.json"]
    maps={}
    for path in paths:
        raw=json.loads(Path(path).read_text())
        for spec in raw if isinstance(raw,list) else [raw]:
            m=Maze(spec)
            if m.id in maps:
                raise ValueError(f"Duplicate maze ID: {m.id}")
            maps[m.id]=m
    return maps
