import unittest, tempfile
from collections import Counter
from run import *
from config import trial_config
from screening import order

class Screening(unittest.TestCase):
    def test_all_orders(self):
        cfg=settings()
        first=Counter()
        maps=Counter()
        for seq in range(10):
            steps=plan(cfg,seq)
            self.assertEqual(steps,plan(cfg,seq))
            first[steps[0]["mode"]]+=1
            scored=[t for t in steps if t["kind"]=="perception"]
            self.assertEqual(len(scored),108)
            self.assertEqual(len([t for t in scored if t["mode"]==MODES[4]]),12)
            self.assertEqual(len(set((t["task"],t["mode"],t["level"],t["answer"])
                                     for t in scored)),108)
            nav=[t for t in steps if t["kind"]=="navigation"]
            self.assertEqual(len(nav),10)
            for t in nav:
                maps[t["mode"],t["map"]["maze_id"]]+=1
        self.assertEqual(set(first.values()),{2})
        self.assertEqual(len(maps),100)

    def test_custom_settings(self):
        cfg=settings()
        cfg["psych"]["repetitions"]=4
        cfg["psych"]["levels"]["side"]=[.1,.25]
        cfg["study"]["navigation_repetitions"]=2
        counts=Counter(t["kind"] for t in plan(cfg,2))
        self.assertEqual(counts["perception"],200)
        self.assertEqual(counts["navigation"],20)

    def test_lock_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=SimpleNamespace(participant="TEST",cmd="pilot",sequence=4,
                gain=.5,device=None,video=False,output=Path(tmp))
            folder=create_visit(args,settings())
            d=verify(folder)
            i,t,path=next(pending(folder,d))
            atomic(path,{"synthetic":True})
            self.assertEqual(next(pending(folder,d))[0],1)
            lock=read(folder/"lock.json")
            lock["data"]["gain"]=1.
            atomic(folder/"lock.json",lock)
            with self.assertRaises(ValueError):
                verify(folder)

    def test_reject_preset(self):
        with self.assertRaises(ValueError):
            trial_config(settings()["engine"],dict(preset="high"))

    def test_smooth_stop(self):
        from behaviour import SmoothController,NavigationTrial
        from maze import load_maps
        tr=NavigationTrial(load_maps()["corridor_uniform"],settings()["engine"]["navigation"])
        tr.begin(0)
        c=SmoothController(tr,0)
        c.held={"up"}
        c.advance_to(50000000)
        self.assertAlmostEqual(tr.metrics()["path_length_m"],.03)
        c.advance_to(300000000)
        self.assertFalse(c.held)
