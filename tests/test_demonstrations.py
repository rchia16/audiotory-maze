import unittest
import wave
from demonstrations import *
from familiarisation import check_assets

class Scenes(unittest.TestCase):
    def test_all_trajectories(self):
        for scene in SCENES:
            rows=build_demo_scenario(scene)
            self.assertEqual(len(rows),900 if scene=="L_maze" else 600 if scene=="brief" else 210)

    def test_scripts(self):
        self.assertEqual(len(load_demonstration_catalog()["protocols"]),5)
        for mode in MODES:
            self.assertTrue(get_protocol_description(mode))

    @unittest.skipUnless(MEDIA.exists(),"Regenerate release media first")
    def test_release_integrity(self):
        for name in PROMPTS:
            with wave.open(str(MEDIA/"spoken"/(name+".wav"))) as w:
                self.assertGreater(w.getnframes(),0)
        for m in MODES:
            for scene in SCENES:
                self.assertTrue(check_assets(m,scene))
