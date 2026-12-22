"""Offline reconstruction of the software-delivered stream from block logs."""
import json
from pathlib import Path
import wave
import numpy as np
from config import ROOT, file_hash, digest, trial_config
from maze import Maze, Pose
from sound_design import Encoder
from audio_engine import pcm24
from collision_feedback import ContactMixer

def reproduce(trial_path,out):
    trial_path=Path(trial_path)
    folder=trial_path.parent
    cp=trial_path/"trial_config.json"
    cfg=json.loads((cp if cp.exists() else folder/"config.json").read_text())
    spec=json.loads((trial_path/"trial.json").read_text())
    if cp.exists():
        base=json.loads((folder/"config.json").read_text())
        if digest(cfg)!=digest(trial_config(base,spec)):
            raise ValueError("Trial configuration mismatch")
    maps={m.id:m for m in [Maze(s) for s in
          json.loads((folder/"maps.json").read_text())]}
    meta=json.loads((folder/"session.json").read_text())
    if file_hash(ROOT/cfg["audio"]["hrir"])!=meta["hrir_sha256"]:
        raise ValueError("HRIR file hash mismatch")
    enc=Encoder(cfg,spec["mode"],spec["seed"],spec["mapping"])
    count=0
    mixer=None
    with wave.open(str(out),"wb") as w:
        w.setnchannels(2)
        w.setsampwidth(3)
        w.setframerate(enc.fs)
        with (trial_path/"audio_blocks.jsonl").open() as f:
            for line in f:
                b=json.loads(line)
                if b["delivered_sample"]!=count:
                    raise ValueError("Non-contiguous delivered sample indices")
                if b["underflow"]:
                    audio=np.zeros((b["frames"],2),np.float32)
                else:
                    if enc.index!=b["sample"]:
                        raise ValueError("Non-contiguous source block indices")
                    pose=Pose(*b["pose"])
                    maze=maps[b["map_id"]]
                    audio,_=enc.render(lambda a:maze.raycast(pose,a))
                if b.get("contact_mix"):
                    if mixer is None:
                        mixer=ContactMixer(cfg["boundary_contact"],enc.fs,
                                           cfg["audio"]["output_gain"])
                    audio,_,_=mixer.mix(audio,b["contact_starts"])
                w.writeframesraw(pcm24(audio))
                count+=len(audio)
    original=trial_path/"presented.wav"
    match=None
    if original.exists():
        with wave.open(str(original),"rb") as a, wave.open(str(out),"rb") as b:
            match=(a.getparams()==b.getparams() and
                   a.readframes(a.getnframes())==b.readframes(b.getnframes()))
    return dict(samples=count,pcm_exact_match=match,output=str(out))
