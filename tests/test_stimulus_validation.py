import unittest
from stimulus_validation import *
from study_config import settings

class Contrast(unittest.TestCase):
    def test_path_drop_range(self):
        c=settings()
        c["psych"]["levels"]["opening"]=[10]
        self.assertFalse(any(r["flagged"] for r in validate_stimuli(c,MODES[-1])))
    def test_scan_aperture(self):
        c=settings()
        for angle in [10,20,30]:
            c["psych"]["levels"]["opening"]=[angle]
            x,y=[trial(MODES[2],"opening",0,0,i,c,0) for i in (1,2)]
            a,b=[render(t["scenes"][0],MODES[2],0,c) for t in (x,y)]
            self.assertFalse(np.array_equal(a,b))
