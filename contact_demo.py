"""Deterministic simulated contact in the original L maze, all protocols."""
import json
import math
import subprocess as sp
import wave
import numpy as np
from config import ROOT, MODES, load_config, file_hash, save_json
from maze import load_maps
from behaviour import NavigationTrial
from collision_feedback import ContactTracker, ContactMixer, knock_waveform
from sound_design import Encoder
from audio_engine import pcm24
from demo_render import render_demo_frames
from demonstrations import BASE, MEDIA, SCENES
from concurrent.futures import ProcessPoolExecutor


FOLDER = MEDIA/"boundary_contact"


def demo_path(cfg):
    m = load_maps()["L_000"]
    a,b = m.center[:2]
    u = (b-a)/np.linalg.norm(b-a)
    p = b-1.15*u
    heading = math.atan2(u[1],u[0])
    trial = NavigationTrial(m,cfg["navigation"],[*p,heading])
    trial.begin(0)
    tracker = ContactTracker(cfg["boundary_contact"])
    rows, events = [], {}
    # 3.6 s forward (stop at outer wall), release, deliberately retry,
    # turn right and continue. 50 ms audio blocks / 10 ms motion steps.
    schedule = [(72,{"up"}),(12,set()),(12,{"up"}),(12,set()),
                (30,{"right"}),(64,{"up"}),(12,set())]
    last = set()
    for n, held in schedule:
        for _ in range(n):
            j=len(rows)
            now=j*50_000_000
            records=[]
            if (last & {"up","down"}) != (held & {"up","down"}):
                records += tracker.release(now,"translation_input_changed")
            rows.append((m,trial.pose))
            if held:
                for k in range(5):
                    e=trial.advance(held,.01,now+(k+1)*10_000_000)
                    records += tracker.observe(e,request_ns=now+50_000_000)
            events[j]=records
            last=held
    events[len(rows)]=tracker.finish(len(rows)*50_000_000,
                                     trial.pose.json())
    assert tracker.requested==2, tracker.metrics()
    assert tracker.recoveries and not tracker.recoveries[0]["censored"]
    return rows,events


def render_contact(mode):
    cfg=load_config()
    rows,records=demo_path(cfg)
    folder=FOLDER/mode
    folder.mkdir(parents=True,exist_ok=True)
    scene="L_maze"
    enc=Encoder(cfg,mode,4101)
    enc.trace_bubbles=True
    mixer=ContactMixer(cfg["boundary_contact"],enc.fs,1.)
    peak=0.
    previous=[]
    with wave.open(str(folder/(scene+".wav")),"wb") as w, (
            folder/(scene+"_events.jsonl")).open("w") as log:
        w.setparams((2,3,48000,0,"NONE","NONE"))
        for j,(m,p) in enumerate(rows):
            raw,info=enc.render(lambda a:m.raycast(p,a))
            if info["clipped_samples"]:
                raise ValueError("Encoder clipped")
            y,starts,drops=mixer.mix(raw,previous)
            previous=[r for r in records[j] if
                      r["event"]=="contact_cue_request" and r["requested"]]
            peak=max(peak,float(np.abs(y).max()))
            if peak>cfg["audio"]["peak_ceiling"] or drops:
                raise ValueError("Unexpected mix peak or dropped cue")
            w.writeframesraw(pcm24(y))
            for e in info["events"]:
                sample=info["sample"]
                if e["cue"]=="bubble_block":
                    sample-=sample%enc.samples(cfg[mode]["snapshot_s"])
                e.update(snapshot_sample=sample)
                log.write(json.dumps(e)+"\n")
            for e in starts:
                log.write(json.dumps(dict(cue="contact",
                    onset_sample=j*enc.n,snapshot_sample=j*enc.n,
                    contact_id=e["contact_id"]))+"\n")
    save_json(folder/"contact_log.json",records)
    save_json(folder/"trajectory.json",[dict(sample=i*enc.n,
        map=m.id,pose=p.json()) for i,(m,p) in enumerate(rows)])
    prefix=str(folder/scene)
    cmd=["ffmpeg","-y","-loglevel","error","-f","rawvideo","-pix_fmt",
         "bgr24","-s","1280x720","-r","60","-i","-","-i",prefix+".wav",
         "-c:v","libx264","-threads","2","-preset","ultrafast","-crf","19",
         "-pix_fmt","yuv420p","-c:a","aac","-b:a","256k","-movflags",
         "+faststart",prefix+".mp4"]
    with sp.Popen(cmd,stdin=sp.PIPE) as proc:
        for frame in render_demo_frames(mode,scene,"pan",rows,folder,True):
            proc.stdin.write(frame)
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError(prefix)
    meta=json.loads(sp.check_output(["ffprobe","-v","error",
        "-show_streams","-of","json",prefix+".mp4"]))
    v,a=meta["streams"]
    assert int(v["nb_frames"])*800==len(rows)*enc.n
    assert int(a["channels"])==2
    assert abs(float(a["duration"])-len(rows)*.05)<1/60
    files=list(folder.glob("*"))+[ROOT/"contact_demo.py",
         ROOT/"collision_feedback.py",ROOT/"sound_design.py",
         ROOT/"config/default.json",ROOT/"assets/hrtf/kemar.npz"]
    save_json(BASE/"manifests"/("contact_"+mode+".json"),dict(
        mode=mode,source_release="0.4.1",scene="L_maze_contact",
        samples=len(rows)*enc.n,frames=len(rows)*3,seed=4101,
        contact_cues=2,max_mixed_peak=peak,
        files={str(p.relative_to(ROOT)):file_hash(p) for p in files}))
    print(mode,"contact verified",peak,flush=True)


def render_contacts():
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(render_contact,MODES))
    cfg=load_config()
    with wave.open(str(FOLDER/"knock.wav"),"wb") as w:
        w.setparams((2,3,48000,0,"NONE","NONE"))
        w.writeframesraw(pcm24(knock_waveform(cfg["boundary_contact"],48000)))
    print("Standalone knock rendered")


if __name__=="__main__":
    render_contacts()
