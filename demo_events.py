"""Capture sample times and original measurement poses without resynthesis."""
import json
import wave
from config import load_config, MODES
from demonstrations import MEDIA, SCENES, build_demo_scenario, demo_key
from sound_design import Encoder
from audio_engine import pcm24

def extract_cue_events(mode,scene,encoder=Encoder,spatialisation="pan"):
    cfg=load_config()
    cfg["C_scan"]["spatialisation"]=spatialisation
    seed=3110+SCENES.index(scene)
    enc=encoder(cfg,mode,seed)
    enc.trace_bubbles=True
    folder=MEDIA/demo_key(mode,spatialisation)
    folder.mkdir(parents=True,exist_ok=True)
    with wave.open(str(folder/(scene+".wav")),"wb") as out, (
            folder/(scene+"_events.jsonl")).open("w") as log:
        out.setparams((2,3,48000,0,"NONE","NONE"))
        for m,p in build_demo_scenario(scene):
            y,b=enc.render(lambda a:m.raycast(p,a))
            if b["clipped_samples"]:
                raise ValueError("Clipping "+mode+scene)
            out.writeframesraw(pcm24(y))
            for e in b["events"]:
                sample=b["sample"]
                if e["cue"]=="bubble_block":
                    sample-=sample%enc.samples(cfg[mode]["snapshot_s"])
                e.update(snapshot_sample=sample)
                log.write(json.dumps(e)+"\n")

def resolve_sampled_pose(event,rows):
    return rows[event["snapshot_sample"]//2400]

if __name__=="__main__":
    for mode in MODES:
        for scene in SCENES:
            print(mode,scene,flush=True)
            extract_cue_events(mode,scene)
