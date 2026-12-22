"""Deterministic software tests; no hardware or participant data."""
import collections
import csv
import json
from pathlib import Path
import tempfile
import unittest
import numpy as np
from config import ROOT, MODES, load_config
from maze import Maze, Pose, load_maps
from sound_design import Encoder, Spatializer
from behaviour import NavigationTrial
from session import make_plan, validate_plan, Session, aggregate
from audio_engine import BlockRecorder, AudioEngine
from replay import reproduce

CFG=load_config()
MAPS=load_maps()

class GeometryTests(unittest.TestCase):
    def test_all_maps_valid_endpoints(self):
        self.assertEqual(len(MAPS),67)
        for m in MAPS.values():
            p,g=m.endpoints(CFG["navigation"])
            self.assertTrue(m.valid([p.x,p.y],.15),m.id)
            self.assertTrue(m.valid(g,.15),m.id)
    def test_original_replay_geometry(self):
        m=MAPS["L_000"]
        with (ROOT/"examples/replay.csv").open() as f:
            for r in csv.DictReader(f):
                p=Pose(*[float(r[k]) for k in ("x_m","y_m","heading_rad")])
                d=m.raycast(p,[90,0,-90])
                for i,k in enumerate(("left","front","right")):
                    if not int(r[k+"_censored"]):
                        self.assertAlmostEqual(d[i],float(r[k+"_range_m"]),
                                               places=7)
    def test_obstacle_blocks_swept_motion(self):
        m=MAPS["corridor_obstacle"]
        self.assertFalse(m.swept_valid([4,0],[6,0],.15))
        self.assertTrue(m.swept_valid([4,.8],[6,.8],.15))
        self.assertAlmostEqual(m.raycast(Pose(4,0,0),[0])[0],.6)
    def test_signed_offset_and_turn(self):
        m=MAPS["corridor_uniform"]
        d=m.raycast(Pose(3,.4,0),[90,0,-90])
        self.assertAlmostEqual(d[0]+d[2],2)
        self.assertAlmostEqual((d[2]-d[0])/2,.4)
        p,hit=m.action(Pose(3,0,0),"left",CFG["navigation"])
        self.assertAlmostEqual(p.heading,np.pi/6)
        self.assertFalse(hit)
    def test_nav_metrics(self):
        t=NavigationTrial(MAPS["corridor_uniform"],CFG["navigation"],
                          start=[8.8,0,0],goal=[9.5,0])
        t.begin(1000000000)
        t.update("up",1500000000)
        t.update("up",2000000000)
        m=t.metrics()
        self.assertEqual(m["outcome"],"success")
        self.assertAlmostEqual(m["path_length_m"],.5)
        self.assertAlmostEqual(m["duration_s"],1)
        self.assertEqual(m["collision_attempts"],0)

class AudioTests(unittest.TestCase):
    def test_stereo_orientation(self):
        s=Spatializer(ROOT/CFG["audio"]["hrir"])
        l=np.sum(s.hrir(90)**2,axis=1)
        r=np.sum(s.hrir(-90)**2,axis=1)
        self.assertGreater(l[0],l[1])
        self.assertGreater(r[1],r[0])
    def test_determinism_and_events(self):
        for mode in MODES:
            x,y=Encoder(CFG,mode,1),Encoder(CFG,mode,1)
            fn=lambda a:np.full(len(a),1.)
            v,info=x.render(fn)
            w,other=y.render(fn)
            np.testing.assert_array_equal(v,w)
            self.assertEqual(info,other)
            self.assertEqual(v.shape,(2400,2))
            self.assertTrue(np.isfinite(v).all())
            self.assertEqual(info["clipped_samples"],0)
    def test_depth_reversal(self):
        a=Encoder(CFG,"A_probe",1)
        b=Encoder(CFG,"A_probe",1,"reverse_depth")
        _,x=a.render(lambda q:np.ones(len(q))*.4)
        _,y=b.render(lambda q:np.ones(len(q))*.4)
        self.assertGreater(x["events"][0]["cutoff_hz"],
                           y["events"][0]["cutoff_hz"])
        self.assertAlmostEqual(y["events"][0]["encoded_range_m"],3.5)
    def test_click_schedule(self):
        e=Encoder(CFG,"D_click_pop",1)
        _,info=e.render(lambda a:np.ones(len(a)))
        pops=[x for x in info["events"] if x["cue"]=="pop"]
        self.assertEqual(len(pops),900)
        self.assertTrue(all(p["onset_sample"]>=.45*48000 for p in pops))
    def test_probe_coverage(self):
        e=Encoder(CFG,"A_probe",1)
        angles=[]
        for _ in range(100):
            _,s=e.render(lambda a:np.ones(len(a)))
            angles.extend(x["azimuth_deg"] for x in s["events"])
        # 5s covers all peripheral and central directions.
        self.assertEqual(set(angles),{0,5,-5,10,-10,15,-15,30,-30,50,-50})

class SessionTests(unittest.TestCase):
    def test_williams(self):
        p=[make_plan(["L_000"],"baseline",i,i) for i in range(10)]
        order=[[t["mode"] for t in s] for s in p]
        first=collections.Counter(x[0] for x in order)
        pairs=collections.Counter((a,b) for s in order for a,b in zip(s,s[1:]))
        self.assertEqual(set(first.values()),{2})
        self.assertEqual(len(pairs),20)
        self.assertEqual(set(pairs.values()),{2})
        for plan in p:
            validate_plan(plan,MAPS,CFG)
        q=make_plan(["corridor_uniform"],"baseline",0,1,"lateral_span")
        self.assertEqual(len(q),4)
        validate_plan(q,MAPS,CFG)
    def test_dynamic_map_plan_and_record(self):
        plan=json.loads((ROOT/"examples/perturbation_plan.json").read_text())
        validate_plan(plan,MAPS,CFG)
        with tempfile.TemporaryDirectory() as tmp:
            s=Session(tmp,"SYNTH","switch",plan,CFG,MAPS,False)
            maps=json.loads((s.path/"maps.json").read_text())
            self.assertEqual({m["maze_id"] for m in maps},{
                "corridor_obstacle","corridor_obstacle_removed"})

    def test_callback_simulated_clock_and_underrun(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            m=MAPS["corridor_uniform"]
            pose,_=m.endpoints(CFG["navigation"])
            a=AudioEngine(CFG,"A_probe",11,"identity",m,pose,tmp)
            y,info=a.encoder.render(lambda q:m.raycast(pose,q))
            info.update(map_id=m.id,pose=pose.json())
            a.ready.put((y,info))
            clock=SimpleNamespace(currentTime=1.,outputBufferDacTime=1.1)
            output=np.empty_like(y)
            a._callback(output,len(y),clock,False)
            np.testing.assert_array_equal(output,y)
            a._callback(output,len(y),clock,False)
            self.assertFalse(output.any())
            summary=a.stop()
            self.assertEqual(summary["application_underflow_blocks"],1)
            self.assertEqual(summary["delivered_samples"],len(y)*2)
            self.assertIsNotNone(summary["first_estimated_dac_monotonic_ns"])

    def test_session_pcm_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan=make_plan(["L_000"],"practice",0,10)
            s=Session(tmp,"SYNTH","test",plan,CFG,MAPS,False)
            for spec in plan:
                folder,log=s.begin_trial(spec)
                log.close()
                m=MAPS[spec["map_id"]]
                pose,_=m.endpoints(CFG["navigation"])
                rec=BlockRecorder(folder,48000)
                enc=Encoder(CFG,spec["mode"],spec["seed"],spec["mapping"])
                index=0
                # Deliberately insert a silent queue underrun.
                for i in range(8):
                    if i==2:
                        y=np.zeros((enc.n,2),np.float32)
                        info={}
                    else:
                        y,info=enc.render(lambda a:m.raycast(pose,a))
                    info.update(delivered_sample=index,frames=enc.n,
                      underflow=i==2,portaudio_status="",pose=pose.json(),
                      map_id=m.id,estimated_dac_monotonic_ns=100)
                    rec.record(y,info)
                    index+=enc.n
                    pose,_=m.action(pose,"up",CFG["navigation"])
                summary=rec.close()
                self.assertEqual(summary["application_underflow_blocks"],1)
                s.finish_trial(folder,spec,dict(outcome="synthetic",**summary))
                res=reproduce(folder,folder/"rebuilt.wav")
                self.assertTrue(res["pcm_exact_match"],spec["mode"])
            self.assertEqual(aggregate(tmp,Path(tmp)/"all.csv"),5)

if __name__=="__main__":
    unittest.main()
