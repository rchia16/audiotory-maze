import unittest
import numpy as np
from sound_design import Encoder
from demonstrations import *
from config import load_config
from demo_events import resolve_sampled_pose

class Events(unittest.TestCase):
    def test_logging_is_transparent(self):
        for m in MODES:
            a,b=[Encoder(load_config(),m,82) for _ in range(2)]
            b.trace_bubbles=True
            ray=lambda angles:np.full(len(angles),1.5)
            for _ in range(12):
                y,_=a.render(ray)
                z,info=b.render(ray)
                np.testing.assert_array_equal(y,z)
                for e in info["events"]:
                    if "offsets" in e:
                        self.assertEqual(len(e["offsets"]),e["bubble_count"])

    def test_delayed_pose(self):
        self.assertEqual(resolve_sampled_pose(
            dict(snapshot_sample=2400,onset_sample=48000),list(range(21))),1)

    def test_scan_timing(self):
        cfg=load_config()
        cfg["C_scan"]["spatialisation"]="centre"
        a=Encoder(cfg,MODES[2],42)
        y,b=a.render(lambda angles:np.linspace(.4,3.5,len(angles)))
        self.assertEqual(len(b["events"]),11)
        self.assertEqual(b["events"][0]["onset_sample"],480)
        self.assertEqual(b["events"][-1]["onset_sample"],23520)
        self.assertEqual(b["events"][5]["azimuth_deg"],0)
        np.testing.assert_array_equal(y[:,0],y[:,1])
