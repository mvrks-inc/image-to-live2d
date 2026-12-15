"""Waistband dimensions and shoulder attachment on a synthetic torso."""
from itertools import product
from math import dist
from unittest import TestCase

from rigpack import waistband, whole
from test_sway import rig
from test_torso import torso


def body():
    b = dict(rig(), cropped=False, floor=980, hem=760, ribcage=True,
             torso_projection=True, stance=True, waistband=[312, 456])
    b['arms']['R']['shoulder'][1] += 36
    return b


class WaistbandTests(TestCase):
    def test_only_measured_bands_are_enabled(self):
        self.assertIsNone(waistband.prepare(rig(), 80))
        for edges in (True, [], [300], [350, 300], [200, 400], [300, float('nan')]):
            with self.subTest(edges=edges), self.assertRaisesRegex(ValueError, 'waistband'):
                waistband.prepare(dict(rig(), waistband=edges), 80)

    def test_bank_preserves_both_widths_and_the_gap_between_seams(self):
        b = body()
        model = torso(b)
        x, _ = b['waist']
        top, bottom = b['waistband']
        for yaw, hip in product((-9, 9), (-.8, .8)):
            def point(i, j):
                i, j = model.WarpTwist(i, j, {whole.LEAN: .25, whole.TWIST: .4, whole.SHRUG: .1})
                i, j = model.WarpTorso(i, j, {whole.TURN: yaw, whole.LIFT: .3, whole.BREATH: .5})
                return model.WarpBalance(i, j, {whole.HIP: hip, whole.RISE: .4, whole.CLOTH: .6})
            for seam in (top, bottom):
                left, right = point(x-58, seam), point(x+58, seam)
                self.assertAlmostEqual(dist(left, right), 116)
                self.assertLess(hip*(right[1]-left[1]), 0)
            for column in (x-58, x, x+58):
                self.assertAlmostEqual(dist(point(column, top), point(column, bottom)), bottom-top)

    def test_turn_keeps_depth_above_the_belt_and_both_arm_pivots(self):
        b = body()
        model = torso(b)
        free = body()
        del free['waistband']
        original = torso(free)
        x, y = b['shoulder']
        for sign in (-1, 1):
            p = {whole.TURN: sign*10, whole.LIFT: .25, whole.BREATH: -.4}
            move = model.WarpTorso
            for arm in b['arms'].values():
                pt = arm['shoulder']
                self.assertEqual(move(*pt, p), original.WarpTorso(*pt, p))
            front = [sign*(move(x, j, p)[0]-x) for j in (y, y+40, b['waistband'][0])]
            self.assertTrue(front[0] > front[1] > front[2] > 0)
            self.assertEqual(move(x, b['hem'], p), original.WarpTorso(x, b['hem'], p))

    def test_transition_remains_ordered_at_combined_limits(self):
        model = torso(body())
        for move, axes, limit in (
                (model.WarpTorso, (whole.TURN, whole.LIFT, whole.BREATH), 10),
                (model.WarpTwist, (whole.LEAN, whole.TWIST, whole.SHRUG), 1),
                (model.WarpBalance, (whole.HIP, whole.RISE, whole.CLOTH), 1)):
            for keys in product((-limit, limit), (-1, 1), (-1, 1)):
                p = dict(zip(axes, keys))
                for x in range(200, 401, 10):
                    for y in range(224, 550, 8):
                        a, b = move(x, y, p)
                        u, v = move(x+5, y, p)
                        q, r = move(x, y+5, p)
                        self.assertGreater((u-a)*(r-b)-(v-b)*(q-a), 0)
