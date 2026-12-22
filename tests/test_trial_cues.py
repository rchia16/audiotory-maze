"""Headless tests for procedural cue waveforms, ordering and UI gating."""
import copy
import json
from pathlib import Path
import queue
import tempfile
import threading
import unittest
from unittest.mock import MagicMock

import numpy as np

from app import ExperimentApp
from config import load_config, validate
from maze import load_maps
from trial_cues import CuePlayer, cue_waveform


class CueTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.cfg["trial_cues"]["between_cues_s"] = 0

    def test_waveforms(self):
        cfg = self.cfg
        settings = cfg["trial_cues"]
        fs = cfg["audio"]["sample_rate_hz"]
        ready = cue_waveform(settings, "ready", fs)
        goal = cue_waveform(settings, "goal_reached", fs)
        self.assertEqual(ready.shape, (18960, 2))
        self.assertEqual(goal.shape, (37200, 2))
        for y in (ready, goal):
            np.testing.assert_array_equal(y[:, 0], y[:, 1])
            self.assertLessEqual(float(abs(y).max()),
                                 settings["peak"] + 1e-7)
            self.assertEqual(float(y[0, 0]), 0.)
            self.assertEqual(float(y[-1, 0]), 0.)

    def test_success_and_ready_order(self):
        seen = []
        def play(y, fs, device, started):
            started()
            seen.append(len(y))
        with tempfile.TemporaryDirectory() as tmp:
            p = CuePlayer(self.cfg, tmp, play=play)
            entries = [("goal_reached", "t001"), ("ready", "t002")]
            left, error = p.run(entries, threading.Event())
            self.assertEqual((left, error), ([], None))
            self.assertEqual(seen, [37200, 18960])
            rows = [json.loads(l) for l in p.log_path.read_text().splitlines()]
            self.assertEqual([r["event"] for r in rows],
                             ["cue_requested", "cue_stream_started",
                              "cue_stream_drained"]*2)
            self.assertEqual(rows[0]["trial_id"], "t001")
            self.assertEqual(rows[3]["trial_id"], "t002")
            self.assertTrue((Path(tmp)/rows[0]["waveform"]).is_file())

    def test_retry_does_not_repeat_completed_goal(self):
        seen = []
        def play(y, fs, device, started):
            started()
            seen.append(len(y))
            if len(seen) == 2:
                raise RuntimeError("mock failure")
        with tempfile.TemporaryDirectory() as tmp:
            p = CuePlayer(self.cfg, tmp, play=play)
            entries = [("goal_reached", "t001"), ("ready", "t002")]
            left, error = p.run(entries, threading.Event())
            self.assertEqual(left, [("ready", "t002")])
            self.assertIn("mock failure", error)
            self.assertEqual(p.run(left, threading.Event()), ([], None))
            self.assertEqual(seen, [37200, 18960, 18960])

    def test_disabled(self):
        self.cfg["trial_cues"]["enabled"] = False
        with tempfile.TemporaryDirectory() as tmp:
            play = MagicMock()
            p = CuePlayer(self.cfg, tmp, play=play)
            self.assertEqual(p.run([("ready", "t001")],
                                  threading.Event()), ([], None))
            play.assert_not_called()
            self.assertIn("cue_disabled", p.log_path.read_text())

    def test_invalid_config(self):
        cfg = copy.deepcopy(self.cfg)
        cfg["trial_cues"]["peak"] = 1
        with self.assertRaises(ValueError):
            validate(cfg)


class AppCueTests(unittest.TestCase):
    def fake_app(self):
        a = ExperimentApp.__new__(ExperimentApp)
        a.cfg = load_config()
        a.maps = load_maps()
        a.plan = [{"trial_id": "t001", "map_id": "L_000",
                   "task": "navigation", "mode": "A_probe"}]
        a.i = 0
        a.answer_frame = MagicMock()
        a.start_button = MagicMock()
        a.stop_button = MagicMock()
        a.status = MagicMock()
        a.answer = MagicMock()
        a.draw = MagicMock()
        a.launch_cues = MagicMock()
        a.ready_to_start = True
        a.cue_failed = False
        a.active = False
        return a

    def test_initial_ready_and_start_gate(self):
        a = self.fake_app()
        a.prepare()
        self.assertFalse(a.ready_to_start)
        a.launch_cues.assert_called_once_with([("ready", "t001")])
        a.session = MagicMock()
        a.start()
        a.session.begin_trial.assert_not_called()
        a.cue_results = queue.Queue()
        a.cue_results.put(([], None))
        a.poll_cues()
        self.assertTrue(a.ready_to_start)

    def test_goal_then_next(self):
        a = self.fake_app()
        a.prepare([("goal_reached", "previous")])
        a.launch_cues.assert_called_once_with(
            [("goal_reached", "previous"), ("ready", "t001")])

    def test_final_goal_no_false_ready(self):
        a = self.fake_app()
        a.i = len(a.plan)
        a.prepare([("goal_reached", "t001")])
        a.launch_cues.assert_called_once_with([("goal_reached", "t001")])
        self.assertFalse(a.ready_to_start)
        a.cue_results = queue.Queue()
        a.cue_results.put(([], None))
        a.poll_cues()
        self.assertFalse(a.ready_to_start)


if __name__ == "__main__":
    unittest.main()
