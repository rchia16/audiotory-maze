"""Contact mechanics and new scan modes, hardware-free."""
import json
import tempfile
import types
from pathlib import Path
import numpy as np
import pytest
from config import ROOT, load_config, validate
from sound_design import Encoder
from collision_feedback import ContactTracker, ContactMixer, knock_waveform
from audio_engine import AudioEngine
from maze import load_maps
from behaviour import NavigationTrial
from replay import reproduce
from session import Session


def move(seq, ns, blocked=True, step=0., cmd=1, turn=0.):
    return dict(sequence=seq, monotonic_ns=ns, collision=blocked,
                translation_command=cmd, step_m=step, key="up",
                abs_rotation_rad=turn, before_pose=[0,0,0],
                after_pose=[step,0,turn])


def test_contact_latch_cooldown_and_recovery():
    t=ContactTracker(load_config()["boundary_contact"])
    for i in range(1,21):
        t.observe(move(i,i*10_000_000))
    assert t.attempts==t.requested==1
    t.release(210_000_000)
    t.observe(move(21,220_000_000))
    assert t.attempts==2 and t.suppressed==1
    t.release(230_000_000)
    t.observe(move(22,350_000_000))
    assert t.attempts==3 and t.requested==2
    t.observe(move(23,400_000_000,False,cmd=0,turn=.3))
    t.observe(move(24,500_000_000,False,.1))
    r=t.recoveries[0]
    assert r["duration_s"]==.49 and not r["censored"]
    assert r["rotation_deg"]==pytest.approx(np.degrees(.3))


def test_contact_discrete_disabled_and_censored():
    c=load_config()["boundary_contact"]
    t=ContactTracker(c)
    t.observe(move(1,0),discrete=True)
    t.observe(move(2,300_000_000),discrete=True)
    assert t.attempts==t.requested==2
    t.finish(500_000_000,[0,0,0])
    assert t.recoveries[0]["censored"]
    c["enabled"]=False
    t=ContactTracker(c)
    t.observe(move(1,0))
    assert t.requested==0 and t.attempts==1


def test_waveform_headroom_and_cross_block():
    cfg=load_config()
    c=cfg["boundary_contact"]
    k=knock_waveform(c,48000,.5)
    assert len(k)==4800
    np.testing.assert_array_equal(k[:,0],k[:,1])
    assert np.max(abs(k))==pytest.approx(.09)
    mixer=ContactMixer(c,48000,.5)
    x=np.full((2400,2),.95,np.float32)
    a,st,dr=mixer.mix(x,[dict(contact_id=1)])
    b,st2,dr2=mixer.mix(x,[dict(contact_id=2)])
    assert len(st)==1 and not dr and not st2 and len(dr2)==1
    np.testing.assert_array_equal(np.concatenate([a,b]),
        np.tile(x,(2,1))*np.float32(.75)+k)
    assert np.max(abs(a))<.95
    c["peak"]=.5
    with pytest.raises(ValueError):
        validate(cfg)


def test_scan_preserves_schedule_and_original_centre():
    cfg=load_config()
    original=types.ModuleType("original")
    exec((ROOT/"reference/v0.4.0/sound_design.py").read_text(),
         original.__dict__)
    cfg["C_scan"]["spatialisation"]="centre"
    old=original.Encoder(cfg,"C_scan",17)
    variants={}
    for mode in ("centre","pan","hrtf"):
        cfg=load_config()
        cfg["C_scan"]["spatialisation"]=mode
        e=Encoder(cfg,"C_scan",17)
        ys=[]; events=[]
        for _ in range(12):
            ray=lambda a:np.linspace(.4,3.5,len(a))
            y,b=e.render(ray)
            ys.append(y)
            events.extend({k:v for k,v in ev.items()
                           if k!="spatialisation"} for ev in b["events"])
            if mode=="centre":
                np.testing.assert_array_equal(y,old.render(ray)[0])
        variants[mode]=(np.concatenate(ys),events)
    for mode in ("pan","hrtf"):
        assert variants[mode][1]==variants["centre"][1]
    y=variants["pan"][0]
    assert (y[480:1440,0]**2).sum()>0
    assert not y[480:1440,1].any()
    assert (y[23520:24480,1]**2).sum()>0
    assert not y[23520:24480,0].any()
    assert not np.array_equal(variants["hrtf"][0],y)


def test_callback_contact_underflow_replay_exact():
    cfg=load_config()
    m=load_maps()["L_000"]
    p,_=m.endpoints(cfg["navigation"])
    spec=dict(trial_id="t001",task="navigation",stage="practice",
              mode="C_scan",seed=100,map_id=m.id,mapping="identity")
    with tempfile.TemporaryDirectory() as tmp:
        s=Session(tmp,"TEST","practice",[spec],cfg,{m.id:m},False)
        folder,events=s.begin_trial(spec)
        events.close()
        a=AudioEngine(cfg,"C_scan",100,"identity",m,p,folder,
                      contact_enabled=True)
        clock=types.SimpleNamespace(currentTime=1.,outputBufferDacTime=1.05)
        out=np.zeros((2400,2),np.float32)
        a.request_contact(dict(contact_id=1,monotonic_ns=0))
        for i in range(4):
            if i!=1:
                y,info=a.encoder.render(lambda q:m.raycast(p,q))
                info.update(map_id=m.id,pose=p.json())
                a.ready.put((y,info))
            a._callback(out,len(out),clock,False)
            if i==1:
                assert np.any(out)  # knock tail on spatial underrun
        summary=a.stop()
        assert summary["contact_cues_callback_started"]==1
        assert summary["application_underflow_blocks"]==1
        assert summary["clipped_samples"]==0
        assert reproduce(folder,folder/"replay.wav")["pcm_exact_match"]


def test_contact_demo_actual_geometry():
    from contact_demo import demo_path
    rows,events=demo_path(load_config())
    on=[r for rs in events.values() for r in rs if
        r["event"]=="contact_onset"]
    assert len(on)==2
    assert on[0]["pose"]==on[1]["pose"]
    assert all(m.valid([p.x,p.y],.15) for m,p in rows)
