"""Check shoulder projection, sleeve caps and the transition to the waist."""
from math import dist
from unittest import TestCase

from rigpack import binary, ribcage, whole
from test_sway import rig


def pose(yaw):
    return {whole.TURN: yaw, whole.LIFT: 0, whole.BREATH: 0,
            whole.LEAN: 0, whole.TWIST: 0, whole.SHRUG: 0}


class Probe(binary.Project):
    def warp(self, name, parent, part, ids, rect, cols, rows, move):
        if name in ('WarpTorso', 'WarpSleeveCapR', 'WarpSleeveCapL', 'WarpSettleCloth'):
            setattr(self, name, move)
        return name


def model(**settings):
    b = dict(rig(), torso_projection=True, hem=575, floor=780,
             sections={'Cloth': dict(swing=.02, lag=.05)}, **settings)
    for arm in b['arms'].values():
        arm['armhole'] = {}
    probe = Probe(600, 800)
    whole.setup(probe, 0, b, {})
    return b, probe


class RibcageTests(TestCase):
    def test_flags_and_floor(self):
        for name in ('ribcage', 'stance'):
            with self.assertRaisesRegex(ValueError, name):
                whole.stage({'body': dict(rig(), **{name: 'true'})})
        b = dict(rig(), stance=True, cropped=False)
        with self.assertRaisesRegex(ValueError, 'floor'):
            whole.stage({'body': b})
        b.update(floor=720, ribcage=True)
        whole.stage({'body': b, 'order': ['Body']})
        self.assertTrue(b['torso_projection'])

    def test_yaw_changes_breadth_and_front_depth_without_drifting(self):
        body, probe = model(ribcage=True)
        x, y = body['shoulder']
        for sign in (-1, 1):
            last = 160
            for value in (2.5, 5, 7.5, 10):
                p = pose(sign*value)
                left, right = [whole.anchor(body, body['arms'][k], p) for k in 'RL']
                self.assertAlmostEqual((left[0]+right[0])/2, x)
                self.assertLess(dist(left, right), last)
                last = dist(left, right)
                front = probe.WarpTorso(x, y, p)
                self.assertGreater(sign*(front[0]-x), 0)
                xs = [probe.WarpTorso(i, y, p)[0] for i in range(200, 401)]
                self.assertTrue(all(a < b for a, b in zip(xs, xs[1:])))
            self.assertLess(last, 150)
            self.assertGreater(last, 130)
            self.assertGreater(abs(front[0]-x), 15)

    def test_solver_interpolates_the_projected_shoulder_keys(self):
        body, probe = model(ribcage=True)
        keys = next(p.keys for p in probe.params if p.name == whole.TURN)
        self.assertEqual(tuple(keys), ribcage.KEYS)
        for arm in body['arms'].values():
            for a, b in zip(keys, keys[1:]):
                values = [probe.WarpTorso(*arm['shoulder'], pose(k))[0] for k in (a, b)]
                p = pose(.4*a+.6*b)
                self.assertAlmostEqual(whole.anchor(body, arm, p)[0], .4*values[0]+.6*values[1])

    def test_cap_widens_on_the_near_side_and_leaves_the_elbow_alone(self):
        self.assertFalse(hasattr(model()[1], 'WarpSleeveCapR'))
        body, probe = model(ribcage=True)
        for side, sign in [('R', 1), ('L', -1)]:
            move = getattr(probe, 'WarpSleeveCap'+side)
            arm = body['arms'][side]
            x, y = arm['shoulder']
            for yaw in (-10, 0, 10):
                p = pose(yaw)
                for joint in ('shoulder', 'elbow'):
                    point = arm[joint]
                    self.assertEqual(move(*point, p), tuple(point))
                width = dist(move(x-15, y+20, p), move(x+15, y+20, p))
                if yaw:
                    self.assertGreater((width-30)*yaw*sign, 0)
                else:
                    self.assertAlmostEqual(width, 30)

    def test_belt_and_hem_release_the_turn(self):
        body, probe = model(ribcage=True, stance=True)
        p = pose(10)
        x, y = body['waist']
        chest = probe.WarpTorso(*body['shoulder'], p)[0]-x
        belt = probe.WarpTorso(x, y, p)[0]-x
        self.assertTrue(0 < belt < chest)
        self.assertEqual(probe.WarpTorso(x, body['hem'], p)[0], x)
        cloth = {whole.HIP: 0, whole.CLOTH: 1}
        self.assertEqual(probe.WarpSettleCloth(x, y, cloth)[0], x)
        self.assertAlmostEqual(probe.WarpSettleCloth(x, body['hem'], cloth)[0]-x,
                               .05*body['head'][2])
