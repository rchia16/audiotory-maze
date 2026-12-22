"""Hardware-free integration paths with synthetic keyboard and audio."""
from unittest.mock import MagicMock,patch
import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from run import *
from analysis import report

class Workflow(unittest.TestCase):
    def test_response_timing(self):
        from familiarisation import Tutorial
        ui=Tutorial.__new__(Tutorial)
        ui.cfg=settings()["engine"]
        ui.say=ui.wait=ui.log=ui.pump=MagicMock()
        ui.text=MagicMock()
        ui.keys=[]
        times=iter([1,2,3])
        def play(y):
            ui.play_start=next(times)*1000000000
            if ui.play_start==3000000000:
                ui.keys.extend([(2900000000,"left"),(3050000000,"right")])
        ui.play=play
        with patch("time.perf_counter_ns",return_value=3100000000):
            r=ui.judge(dict(task="depth",answer=2),[0],dict(response_s=5))
        self.assertTrue(r["correct"] and r["premature_response"])
        self.assertEqual(r["response_time_ms"],50.)

    def test_complete_simulated_visit(self):
        with TemporaryDirectory() as tmp:
            args=SimpleNamespace(participant="SYNTH",cmd="pilot",sequence=0,
                gain=.5,device=None,video=False,output=Path(tmp))
            folder=create_visit(args,settings())
            atomic(folder/"masters.json",{})
            ui=MagicMock()
            ui.present_brief.return_value={"replays":0}
            ui.judge.return_value=dict(correct=True,premature_response=False,
                choice=1,response_time_ms=400,omission=False)
            ui.rate.return_value=dict(ease=4,usability=5)
            ui.wait.return_value="1"
            with patch("run.Tutorial",return_value=ui),patch(
                "run.save_inputs",return_value=([0],"test")),patch(
                "run.navigation",return_value=dict(success=True,
                    duration_s=30,path_length_m=7)),patch(
                "tkinter.simpledialog.askstring",return_value="test"),patch(
                "time.perf_counter",side_effect=range(0,20000,5)):
                execute(folder)
            self.assertEqual(list(pending(folder,verify(folder))),[])
            self.assertEqual(len(list(folder.glob("result_*.json"))),140)
            self.assertTrue((folder/"reports/visits.csv").exists())
