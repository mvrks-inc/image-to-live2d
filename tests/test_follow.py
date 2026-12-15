"""Check the ordering of shoulder, wrist and belt motion."""
import math
import unittest
from rigpack import acting, follow, whole
from test_sway import rig, poses


class FollowTests(unittest.TestCase):
    def test_turn_and_settle(self):
        for rate in (24, 30, 60):
            arc = [{acting.X: 18*math.sin(math.pi*i/rate)**2 if i<rate else 0}
                   for i in range(3*rate)]
            path = follow.tracking(rig(), arc, rate)
            def peak(axis):
                return max(range(len(path)), key=lambda i: path[i][axis])/rate
            self.assertLess(peak(acting.X), peak(whole.TWIST))
            self.assertLess(peak(whole.TWIST), peak(whole.HIP))
            self.assertLess(peak(whole.HIP), .9)
            self.assertGreater(max(r["ParamArmL"] for r in path), .1)
            self.assertLess(min(r["ParamArmL"] for r in path), -.1)
            self.assertLess(max(map(abs, path[-1].values())), .0001)
            self.assertEqual(arc[0], {acting.X: 0})

    def test_supplied_joints_and_empty_samples(self):
        b = rig()
        path = follow.tracking(b, [{acting.X: x, acting.TURN: 0, 'ParamElbowR': 9}
                                   for x in range(20)])
        for p in path:
            self.assertEqual(p[acting.TURN], 0)
            self.assertEqual(p['ParamElbowR'], 9)
            self.assertNotIn('ParamArmR', p)
        self.assertEqual(follow.tracking(b, []), [])
        for fps in (0, -1, float('inf')):
            with self.assertRaises(ValueError):
                follow.tracking(b, [{}], fps)

    def test_scale_and_mirror(self):
        b = rig()
        for arm in b['arms'].values():
            for k in ['shoulder', 'elbow', 'wrist']:
                arm[k] = [v*2 for v in arm[k]]
        for k in ['shoulder', 'waist', 'head']:
            b[k] = [v*2 for v in b[k]]
        def trace(body, sign):
            return follow.tracking(body, [{acting.X: sign*x} for x in range(20)])
        for a,c in zip(trace(rig(), 1), trace(b, -1)):
            for axis in ['Arm','Elbow','Wrist']:
                self.assertAlmostEqual(a['Param'+axis+'L'], -c['Param'+axis+'R'])

    def test_generated_strokes_rest(self):
        for tag in ('shake_head','head_tilt','nod','point','think'):
            r = poses(rig(),tag)
            for axis in [whole.TWIST, whole.HIP, whole.CLOTH,'ParamArmR','ParamWristR']:
                self.assertEqual((r[0][axis],r[-1][axis]),(0.,0.))
