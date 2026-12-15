"""Check the shirt front and the side seams in source pixels."""
from unittest import TestCase

from rigpack import binary, whole
from test_sway import rig


class Probe(binary.Project):
    def warp(self, name, parent, part, ids, rect, cols, rows, move):
        if name in ("WarpTorso", "WarpBalance", "WarpTwist"):
            setattr(self, name, move)
        return name


def torso(body, sewn=True):
    if sewn:
        for arm in body["arms"].values():
            arm["armhole"] = {}
    probe = Probe(600, 800)
    whole.setup(probe, 0, body, {})
    return probe


class TorsoTests(TestCase):
    def test_equal_shoulder_and_hip_travel_keeps_the_placket_straight(self):
        for offset in (-30, 0, 30):
            b = rig(offset=offset)
            probe = torso(b)
            upper = {whole.TURN: 3, whole.LIFT: 0, whole.BREATH: 0}
            sx, sy = b["shoulder"]
            wx, wy = b["waist"]
            dx = probe.WarpTorso(sx, sy, upper)[0]-sx
            hip = {whole.HIP: dx/whole.waist_scale(b)[0], whole.RISE: 0, whole.CLOTH: 0}
            for i in range(11):
                t = i/10
                x, y = sx+(wx-sx)*t, sy+(wy-sy)*t
                u, v = probe.WarpTorso(x, y, upper)
                # On a tilted original the turn also changes the sampling height.
                self.assertAlmostEqual(probe.WarpBalance(u, v, hip)[0]-x, dx, delta=.001)
                self.assertAlmostEqual(u-x, (1-t)*dx, delta=.03*dx)

    def test_turn_projects_the_chest_between_the_arm_pivots(self):
        for width in (130, 200, 300):
            b = rig(width=width)
            probe = torso(b)
            x, y = b["shoulder"]
            for sign in (-1, 1):
                pose = {whole.TWIST: sign, whole.LEAN: 0, whole.SHRUG: 0}
                move = probe.WarpTwist
                self.assertGreater((move(x, y, pose)[0]-x)*sign, 0)
                self.assertEqual(move(*b["waist"], pose), tuple(b["waist"]))
                self.assertEqual(move(x, 100, pose), (x, 100))
                for arm in b["arms"].values():
                    a, c = arm["shoulder"]
                    u, v = whole.twist(b, a, c, pose)
                    self.assertEqual(move(a, c, pose), (a+u, c+v))
                xs = [move(i, y, pose)[0] for i in range(200, 401)]
                self.assertTrue(all(a < c for a, c in zip(xs, xs[1:])))

    def test_sewn_side_moves_partway_with_the_sleeve(self):
        free, sewn = (torso(rig(), value) for value in (False, True))
        for sign in (-1, 1):
            pose = {whole.TURN: 5*sign, whole.BREATH: 0, whole.LIFT: 0}
            for x in (225, 375):
                def travel(probe, y):
                    return (probe.WarpTorso(x, y, pose)[0]-x)*sign
                self.assertTrue(travel(free, 350) < travel(sewn, 350) < travel(sewn, 220))
                self.assertEqual(travel(sewn, 500), 0)

    def test_yaw_preserves_the_shoulder_midpoint_and_does_not_lean(self):
        for width in (130, 200, 300):
            body = dict(rig(width=width), torso_projection=True)
            probe = torso(body)
            cx, cy = body['shoulder']
            for angle in (-10, -3, 3, 10):
                p = {whole.TURN: angle, whole.BREATH: 0, whole.LIFT: 0}
                left, right = [probe.WarpTorso(*a['shoulder'], p) for a in body['arms'].values()]
                self.assertAlmostEqual((left[0]+right[0])*.5, cx)
                self.assertEqual(left[1], right[1])
                self.assertLess(abs(right[0]-left[0]), 160)
                front = probe.WarpTorso(cx, cy, p)
                self.assertGreater((front[0]-cx)*angle, 0)
                self.assertEqual(probe.WarpTorso(cx, cy-120, p), (cx,cy-120))
                self.assertEqual(probe.WarpTorso(*body['waist'], p), tuple(body['waist']))

    def test_projected_turn_is_independent_of_weight_transfer(self):
        from test_sway import poses, projected, span
        narrow = dict(rig(), torso_projection=True, sway={"shake_head": .008})
        full = dict(narrow, sway={"shake_head": "full"})
        a, b = (poses(body, "shake_head") for body in (narrow, full))
        self.assertEqual([r[whole.TURN] for r in a], [r[whole.TURN] for r in b])
        self.assertGreater(span([r[whole.TURN] for r in a]), 2)
        self.assertLess(span([x for x,*_ in projected(narrow, a)]), .0081*160)
