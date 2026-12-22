import unittest
from screening import plan
from study_config import settings
from questionnaire import SPEECH,PROMPTS

class TutorialTests(unittest.TestCase):
    def test_five_brief_practices(self):
        steps=plan(settings(),0,"familiarise")
        self.assertEqual([t["kind"] for t in steps],["brief","practice"]*5)
        self.assertEqual({t["delta"] for t in steps[1::2]},{24})
    @unittest.skipUnless(SPEECH.exists(),"Generate spoken assets first")
    def test_scripts(self):
        for key,t in PROMPTS.items():
            self.assertEqual((SPEECH/(key+".txt")).read_text(),t)
            self.assertGreater((SPEECH/(key+".wav")).stat().st_size,100)
