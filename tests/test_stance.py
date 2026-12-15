"""Weight transfer across the two legs of a front-facing rig."""
from itertools import product
from unittest import TestCase

from rigpack import stance, whole
from test_sway import rig
from test_torso import torso


def posture(hip, rise=0., lag=0.):
    return {whole.HIP: hip, whole.RISE: rise, whole.CLOTH: lag}


def standing(width=200, offset=0):
    return dict(rig(width=width, offset=offset), floor=1120, hem=615, cropped=False,
                stance=True, sections={'Skirt': {'swing': .02, 'lag': .04}})


class StanceTests(TestCase):
    def test_floor_height_must_be_finite_and_below_the_waist(self):
        for floor in (float('nan'), float('inf'), 420, 200):
            with self.assertRaisesRegex(ValueError, 'body.floor'):
                whole.stage(dict(body=dict(standing(), floor=floor), order=['Body']))

    def test_ankles_and_soles_are_fixed(self):
        body = standing()
        field = torso(body).WarpBalance
        for hip, rise, lag in product((-1, 0, 1), repeat=3):
            for x, y in product((240, 360), (1010, 1060, 1120)):
                self.assertEqual(field(x, y, posture(hip, rise, lag)), (x, y))

    def test_contact_ends_at_the_crop(self):
        body = standing()
        for cropped, floor in ((True, 1120), (False, 420)):
            body.update(cropped=cropped, floor=floor)
            self.assertEqual(stance.lower(body, 250, 600, posture(1), 4, -3), (254, 597))

    def test_belt_and_torso_are_continuous(self):
        body = standing()
        base = torso(dict(body, stance=False)).WarpBalance
        tested = torso(body).WarpBalance
        for sense in (-1, 1):
            p = posture(sense, .5, -.5)
            for y in range(200, 421, 10):
                self.assertEqual(base(300, y, p), tested(300, y, p))
            u, v = tested(*body['waist'], p)
            self.assertAlmostEqual(tested(300, 420.001, p)[0], u, places=4)
            self.assertAlmostEqual(tested(300, 420.001, p)[1]-.001, v, places=4)

    def test_free_knee_tracks_farther_than_supporting_knee(self):
        for width, offset in ((130, 28), (200, 0), (300, -16)):
            body = standing(width, offset)
            field = torso(body).WarpBalance
            for sign in (-1, 1):
                loaded = 300+offset+sign*.34*width
                free = 300+offset-sign*.34*width
                p = posture(sign)
                u, v = field(loaded, 760, p)
                a, b = field(free, 760, p)
                self.assertGreater(sign*(u-loaded), 0.)
                self.assertGreater(sign*(a-free), sign*(u-loaded))
                self.assertLess(v, b)
                for x in (loaded, free):
                    trail = [sign*(field(x, y, p)[0]-x) for y in range(540, 1030, 5)]
                    self.assertTrue(all(i >= j for i, j in zip(trail, trail[1:])))

    def test_garment_lag_does_not_pull_the_thigh(self):
        body = standing()
        field = torso(body).WarpBalance
        for y in (610, 650, 755):
            left, right = (field(358, y, posture(.82, .3, lag)) for lag in (-1, 1))
            self.assertEqual(left, right)

    def test_merged_garment_can_still_move(self):
        body = standing()
        body['sections'] = {}
        field = torso(body).WarpBalance
        u, _ = field(358, 610, posture(0, lag=1))
        self.assertGreater(u, 358)
        self.assertEqual(field(358, 755, posture(0, lag=1)), (358, 755))

    def test_intermediate_positions_match_the_exported_keys(self):
        field = torso(standing()).WarpBalance
        for x, y in product((232, 368), (470, 610, 755, 930)):
            for sign in (-1, 1):
                key = field(x, y, posture(sign, 1, -sign))
                pose = field(x, y, posture(.6*sign, .6, -.6*sign))
                for rest, end, sample in zip((x, y), key, pose):
                    self.assertAlmostEqual(.4*rest+.6*end, sample)

    def test_grid_stays_ordered_at_full_travel(self):
        for w in (100, 200, 380):
            body = standing(w)
            field = torso(body).WarpBalance
            for hip, rise, lag in product((-1, 1), repeat=3):
                p = posture(hip, rise, lag)
                for x in range(100, 510, 25):
                    for y in range(420, 1010, 20):
                        a, b = field(x, y, p)
                        u, v = field(x+25, y, p)
                        q, r = field(x, y+20, p)
                        self.assertGreater((u-a)*(r-b)-(q-a)*(v-b), 0.)
