import unittest
from psychophysics import *
from study_config import settings

class Perception(unittest.TestCase):
    def test_truth(self):
        for task in ("width","depth","opening","side"):
            for answer in (1,2):
                t=trial(MODES[0],task,1,0,answer,settings(),20)
                rays=[Maze(s).raycast(ORIGIN,[90,-90,0,15,-15])
                      for s in t["scenes"]]
                left,right,_,a,b=rays[0]
                first={"width":left+right>sum(rays[-1][:2]),
                       "depth":rays[0][2]<rays[-1][2],
                       "opening":a>b,"side":left<right}
                self.assertEqual(first[task],answer==1)

    def test_duration_and_silence(self):
        c=settings()
        c["psych"].update(interval_s=2.,gap_s=.25)
        t=trial(MODES[2],"depth",0,0,1,c,42)
        y=stimulus(t,c)
        self.assertEqual(y.shape,(204000,2))
        self.assertFalse(y[96000:108000].any())

    def test_omission(self):
        result=score(dict(answer=1),None,None,[[1,"left"]])
        self.assertTrue(result["omission"] and result["premature_response"])
        self.assertFalse(result["correct"])

    def test_invalid_depth(self):
        c=settings()
        c["psych"]["levels"]["depth"]=[3]
        with self.assertRaises(ValueError):
            trial(MODES[-1],"depth",0,0,1,c,1)
