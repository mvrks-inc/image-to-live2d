"""Check transfer timing, scale and authored cues on a two-arm rig."""
import unittest

from rigpack import follow, whole, acting, weight_shift
from test_sway import rig, poses


class WeightShiftTests(unittest.TestCase):
    def setUp(self):
        self.body = dict(rig(), torso_projection=True, weight_shift=True, ribcage=True)

    def test_zero_pose_and_validation(self):
        track = follow.tracking(self.body, [{}]*4)
        for frame in track:
            self.assertFalse(any(frame.values()))
        for b in (dict(self.body, weight_shift=1), dict(self.body, torso_projection=False)):
            with self.assertRaises(ValueError):
                follow.tracking(b, [{}])

    def test_chest_precedes_pelvis_and_quick_glances_carry_less_weight(self):
        for fps in (24, 30, 60, 120):
            track = follow.tracking(self.body, [{}]*fps + [{acting.X: 16}]*fps, fps)
            def onset(axis):
                return next(i for i,row in enumerate(track) if row[axis] > .5*track[-1][axis])
            self.assertLess(onset(acting.TURN), onset(whole.HIP))
            self.assertTrue(.09 < (onset(whole.HIP)-fps)/fps < .39)
            short = follow.tracking(self.body, [{}]*fps + [{acting.X:16}]*(fps//10) + [{}]*fps, fps)
            self.assertLess(max(abs(p[whole.HIP]) for p in short), .6*track[-1][whole.HIP])
            self.assertLess(min(p[whole.CLOTH] for p in track), 0.)

    def test_authored_arm_and_torso_values_are_kept(self):
        arm = whole.axis('arm', 'L')
        cues = [{acting.X: i/3, acting.TURN: 0., arm: 1.5} for i in range(40)]
        rows = follow.tracking(self.body, cues)
        self.assertTrue(all(p[acting.TURN]==0. and p[arm]==1.5 for p in rows))
        self.assertFalse(any(whole.axis('wrist','L') in p for p in rows))
        self.assertGreater(max(abs(p[whole.axis('elbow','R')]) for p in rows), 0.)

    def test_mirroring_and_time_step(self):
        def transfer(fps,sign):
            return weight_shift.torso(self.body, [{acting.X:sign*min(18,i*36/fps)}
                                                       for i in range(fps+1)], fps)
        a,b,c = transfer(30,1),transfer(30,-1),transfer(60,1)
        for i,(left,right) in enumerate(zip(a,b)):
            for k in (whole.HIP,whole.LEAN,whole.TWIST,whole.CLOTH,acting.TURN):
                self.assertAlmostEqual(left[k], -right[k])
                self.assertAlmostEqual(left[k], c[2*i][k], delta=.025)

    def test_generated_gestures_release_and_preserve_head(self):
        for tag in ('S','L','nod','shake_head','wave','point'):
            base = poses(dict(self.body,weight_shift=False),tag)
            rows = poses(self.body,tag)
            for k in (acting.X,acting.Y,acting.Z):
                self.assertEqual([r[k] for r in rows if k in r], [r[k] for r in base if k in r])
            for k in (whole.HIP, whole.CLOTH, acting.TURN):
                self.assertAlmostEqual(rows[-1][k],base[-1][k],places=4)
