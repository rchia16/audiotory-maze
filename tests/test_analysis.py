import unittest
from analysis import discrimination
from navigation import navigation_metrics

class Summary(unittest.TestCase):
    def test_accuracy(self):
        r=[dict(mode="A",task="width",level=1,correct=i==0,
            omission=i==1,premature_response=False,choice=1 if not i else None,
            response_time_ms=300 if not i else None) for i in range(2)]
        s=next(discrimination(r))
        self.assertEqual(s["accuracy"],.5)
        self.assertEqual(s["correct_median_ms"],300)
    def test_door(self):
        e=dict(event="movement_tick",before_pose=[3,0,0],after_pose=[5,.4,0],
            abs_rotation_rad=0,step_m=2,elapsed_s=1.,dt_s=.01)
        t=dict(task="door",map=dict(feature_x=4,door_centre=.1))
        r=navigation_metrics([e],t,2.,.5)
        self.assertAlmostEqual(r["door_signed_error_m"],.1)
        self.assertEqual(r["pauses"],2)
