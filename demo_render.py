"""Render frame n from audio samples [800n,800n+799]."""
import math
import json
import subprocess as sp
import wave
from functools import partial
from concurrent.futures import ProcessPoolExecutor
import cv2 as cv
import numpy as np
from config import file_hash, digest, load_config, save_json
from demonstrations import *
from demo_events import extract_cue_events, resolve_sampled_pose

INK=(58,43,19)
GREEN=(110,117,0)
GREY=(126,107,82)
WHITE=(255,255,255)
cv.setNumThreads(1)

def color(d):
    v=min(1,max(0,(d-.4)/3.1))
    return (int(40+144*v),int(97+27*v),int(214-177*v))

def label(im,x,y,s,size=.65,c=INK,b=1):
    cv.putText(im,str(s),(x,y),cv.FONT_HERSHEY_SIMPLEX,size,c,b,cv.LINE_AA)

def timeline(path,n):
    bins=[[] for _ in range(n)]
    for line in path.open():
        e=json.loads(line)
        if "offsets" in e:
            for i,count in enumerate(np.histogram(e.pop("offsets"),
                                                  [0,800,1600,2400])[0]):
                if count:
                    bins[e["onset_sample"]//800+i].append(dict(e,count=count))
        elif e["onset_sample"]//800<n:
            bins[e["onset_sample"]//800].append(e)
    return bins

def render_demo_frames(mode,scene,spatialisation="pan",rows=None,folder=None,contact=False):
    idx=MODES.index(mode)
    folder=folder or MEDIA/demo_key(mode,spatialisation)
    rows=rows or build_demo_scenario(scene)
    n=len(rows)*3
    bins=timeline(folder/(scene+"_events.jsonl"),n)
    h=rows[0][1].heading
    mat=np.array([[math.sin(h),-math.cos(h)],[-math.cos(h),-math.sin(h)]])
    xy=np.vstack([m.poly for m,p in rows[::70]])@mat.T
    mid=(xy.max(0)+xy.min(0))/2
    scale=min(np.array([620,423])/np.ptp(xy,axis=0))
    def pt(x,y):
        return (int(385+scale*(mat[0,0]*x+mat[0,1]*y-mid[0])),
                int(353+scale*(mat[1,0]*x+mat[1,1]*y-mid[1])))
    def tip(p,a,r):
        t=p.heading+math.radians(a)
        return pt(p.x+r*math.cos(t),p.y+r*math.sin(t))
    base=np.full((720,1280,3),(244,247,245),np.uint8)
    cv.rectangle(base,(32,97),(736,607),WHITE,-1)
    cv.rectangle(base,(752,97),(1247,607),INK,-1)
    label(base,36,55,mode[0]+"   /   "+TITLES[idx],1,INK,2)
    label(base,775,54,"Boundary contact" if contact else scene.replace("_"," ").capitalize(),.86,GREEN,2)
    label(base,783,148,"SOUND MAPPING",.59,(201,219,157),2)
    if mode=="C_scan":
        label(base,786,485,{"centre":"C0: identical channels",
            "pan":"C1: stereo pan","hrtf":"C2: generic KEMAR HRTF"}[spatialisation],
            .65,WHITE,1)
    label(base,783,202,["Pulse brightness","Bubble activity","Tone pitch",
                              "Return delay","Steering cue"][idx],.93,WHITE,2)
    if idx==4:
        label(base,783,359,"Green arrow = local opening",.62,WHITE)
    for j in range(420):
        cv.line(base,(786+j,523),(786+j,533),color(.4+3.1*j/419))
    label(base,786,565,"Near",.63,WHITE)
    label(base,1160,565,"Far",.63,WHITE)
    label(base,38,647,CAPTIONS[idx],.74,INK,2)
    label(base,38,687,"Red ring = blocked movement; release, turn and continue." if contact else SCENE_TEXT[SCENES.index(scene)],.62,GREY)
    current=None
    active=[]
    trail=[]
    for f,events in enumerate(bins):
        m,p=rows[f//3]
        if m.id!=current:
            current=m.id
            bg=base.copy()
            for poly,c in [(m.poly,(239,245,241))]+[(o,GREY) for o in m.obstacles]:
                poly=np.array([pt(*v) for v in poly],np.int32)
                cv.fillPoly(bg,[poly],c)
                cv.polylines(bg,[poly],True,INK,4,cv.LINE_AA)
            trail=[]
        im=bg.copy()
        if f%6==0:
            trail.append(pt(p.x,p.y))
        cv.polylines(im,[np.array(trail)],False,(179,169,136),2,cv.LINE_AA)
        active=[(end,e) for end,e in active if end>f]
        for e in events:
            active.append((f+dict(probe=6,scan=2,bubble_block=1,
                     click=3,pop=3,flute=21,drop=5,contact=6)[e["cue"]],e))
        lines=["Listening between cues",""]
        if idx==2:
            for j,a in enumerate(load_config_cached["C_scan"]["angles_deg"]):
                x=792+40*j
                cv.circle(im,(x,395),5,(124,116,100),-1)
            for x,t in [(782,"Left"),(966,"Ahead"),(1160,"Right")]:
                label(im,x,440,t,.6,WHITE)
        if idx==1:
            lines=["Surface coverage and depth","Activity per 16.7 ms frame"]
        drawn=set()
        for _,e in active:
            if e["cue"]=="contact":
                cv.circle(im,pt(p.x,p.y),24,(45,45,230),5)
                label(im,780,590,"BLOCKED: KNOCK",.72,(100,135,255),2)
                continue
            sampled,q=resolve_sampled_pose(e,rows)
            origin=pt(q.x,q.y)
            cue=e["cue"]
            if cue=="click":
                cv.circle(im,origin,22,GREEN,3)
                lines=["Click","New measurement"]
                continue
            a=e.get("azimuth_deg",0)
            d=e.get("range_m",0)
            r=d
            if cue=="bubble_block":
                lo,hi=e["sector_deg"]
                a=(lo+hi)/2
                d=r=e["mean_range_m"]
                j=load_config_cached[mode]["edges_deg"].index(lo)
                x=1190-j*48
                cv.rectangle(im,(x,430),(x+26,430-min(87,9*e["count"])),color(d),-1)
                for angle in (lo,hi):
                    cv.line(im,origin,tip(q,angle,d),color(d),1,cv.LINE_AA)
            if cue=="flute":
                a=e["path_angle_deg"]
                d=e["local_clearance_m"]
                r=min(3.5,float(sampled.raycast(q,[a])[0]))
                lines=[f'{abs(a):.0f} deg '+("left" if a>0 else "right" if a<0 else "ahead"),
                       "Flute "+str(round(e["pitch_hz"]))+" Hz"]
                label(im,783,400,f'Front    {e["front_range_m"]:.2f} m (capped)',.65,WHITE)
                if abs(a)<10:
                    label(im,783,488,f'Drop interval   {e["drop_interval_s"]:.2f} s',.62,WHITE)
                cv.arrowedLine(im,origin,tip(q,a,r),GREEN,6,cv.LINE_AA,tipLength=.14)
                continue
            if cue=="drop":
                label(im,783,450,"Water drop",.68,color(d),2)
            if cue=="pop":
                r=d*math.cos(math.radians(e["elevation_deg"]))
                lines=[f'{(e["onset_sample"]-e["snapshot_sample"])/48:.0f} ms after click',
                       f'{d:.2f} m   /   latest return']
                if a in drawn:
                    continue
                drawn.add(a)
            if cue in ("scan","probe"):
                lines=[f'{abs(a):.0f} deg '+("left" if a>0 else "right" if a<0 else "ahead"),
                       f'{d:.2f} m   /   '+(f'{e["pitch_hz"]:.0f} Hz' if idx==2
                       else f'gain {e["gain"]:.2f}')]
                if idx==2:
                    j=load_config_cached[mode]["angles_deg"].index(a)
                    cv.circle(im,(792+j*40,395),10,color(d),-1)
            end=tip(q,a,r)
            cv.line(im,origin,end,color(d),2 if idx in (1,3) else 5,cv.LINE_AA)
            cv.circle(im,end,4 if idx in (1,3) else 8,color(d),-1,cv.LINE_AA)
        for j,s in enumerate(lines):
            label(im,783,273+j*43,s,.75,WHITE,1)
        cv.circle(im,pt(p.x,p.y),10,GREEN,-1,cv.LINE_AA)
        cv.arrowedLine(im,pt(p.x,p.y),tip(p,0,31/scale),INK,3,cv.LINE_AA,tipLength=.35)
        label(im,52,130,f'{f/60:05.2f} s',.55,GREY)
        cv.line(im,(32,609),(32+int(1215*(f+1)/n),609),GREEN,3)
        yield im

load_config_cached=load_config()

def verify_demo_media(mode,scene,spatialisation="pan"):
    key=demo_key(mode,spatialisation)
    folder=MEDIA/key
    with wave.open(str(folder/(scene+".wav"))) as w:
        samples=w.getnframes()
        assert (w.getframerate(),w.getnchannels())==(48000,2)
    meta=json.loads(sp.check_output(["ffprobe","-v","error","-show_streams",
                  "-of","json",str(folder/(scene+".mp4"))]))
    video,audio=meta["streams"]
    assert int(video["nb_frames"])*800==samples
    assert int(audio["channels"])==2 and int(audio["sample_rate"])==48000
    assert abs(float(audio["duration"])-samples/48000)<1/60
    assert all(abs(float(s["start_time"]))<1/60 for s in (audio,video))
    paths=[folder/(scene+s) for s in (".mp4",".wav","_events.jsonl")]
    paths+=[BASE/"trajectories"/(scene+".csv"),MAP,ROOT/"sound_design.py",
            ROOT/"config/default.json",ROOT/"assets/hrtf/kemar.npz"]
    save_json(BASE/"manifests"/(key+"_"+scene+".json"),dict(
        mode=mode,scene=scene,samples=samples,frames=samples//800,
        source_release="0.4.1",spatialisation=spatialisation if mode=="C_scan" else None,
        seed=3110+SCENES.index(scene),fps=60,
        files={str(p.relative_to(ROOT)):file_hash(p) for p in paths}))

def combine_audio_video(pair,regenerate=True):
    mode,scene,*variant=pair
    spatialisation=variant[0] if variant else "pan"
    if regenerate:
        extract_cue_events(mode,scene,spatialisation=spatialisation)
    prefix=str(MEDIA/demo_key(mode,spatialisation)/scene)
    cmd=["ffmpeg","-y","-loglevel","error","-f","rawvideo","-pix_fmt","bgr24",
         "-s","1280x720","-r","60","-i","-","-i",prefix+".wav",
         "-c:v","libx264","-threads","2","-preset","ultrafast","-crf","19",
         "-pix_fmt","yuv420p","-c:a","aac","-b:a","256k","-movflags",
         "+faststart",prefix+".mp4"]
    with sp.Popen(cmd,stdin=sp.PIPE) as proc:
        for im in render_demo_frames(mode,scene,spatialisation):
            proc.stdin.write(im)
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError(prefix)
    verify_demo_media(mode,scene,spatialisation)
    print("Verified",pair,flush=True)

def render_all(modes=MODES,regenerate=True):
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(partial(combine_audio_video,regenerate=regenerate),
                      [(m,s,v) for m in modes for s in SCENES
                       for v in (SCAN_MODES if m=="C_scan" else ("pan",))]))
