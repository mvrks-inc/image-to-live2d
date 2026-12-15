"""Per-strand follow-through in baked motion and live physics."""
from copy import deepcopy
import math
from unittest import TestCase

from rigpack import hair


def strands(**options):
    return [dict(name="Left", layer="Left", root=[170, 80], tip=[100, 250], **options),
            dict(name="Right", layer="Right", root=[230, 80], tip=[300, 250])]


def motion(axis="ParamAngleX", angle=12):
    return [{"t": 0, axis: 0, "ParamEyeLOpen": 1},
            {"t": .45, axis: angle, "ParamEyeLOpen": 0},
            {"t": .9, axis: 0, "ParamEyeLOpen": 1},
            {"t": 2, axis: 0}]


def curve(rows, key):
    return [(row["t"], row[key]) for row in rows if key in row]


class FollowThroughTests(TestCase):
    def test_zero_matches_omission(self):
        for zero in (0, 0.0):
            locks = strands(follow_through=zero)
            self.assertEqual(hair.bake(motion(), locks, 500), hair.bake(motion(), strands(), 500))
            self.assertEqual(hair.physics(locks, 500, 75), hair.physics(strands(), 500, 75))

    def test_invalid_amounts(self):
        for value in (True, False, math.nan, math.inf, -math.inf, None, "0.5", [.5], {}, -.01, 1.01):
            with self.subTest(value=value, mode="bake"), self.assertRaises(ValueError):
                hair.bake(motion(), strands(follow_through=value), 500)
            with self.subTest(value=value, mode="physics"), self.assertRaises(ValueError):
                hair.physics(strands(follow_through=value), 500, 75)

    def test_live_change_is_local(self):
        locks = strands(follow_through=.65)
        original = deepcopy(locks)
        base, other = hair.physics(strands(), 500, 75)["PhysicsSettings"]
        active, unchanged = hair.physics(locks, 500, 75)["PhysicsSettings"]
        self.assertEqual(locks, original)
        self.assertEqual(unchanged, other)
        self.assertNotEqual(active["Vertices"], base["Vertices"])
        self.assertNotEqual(active["Normalization"], base["Normalization"])
        for output, default in zip(active["Output"], base["Output"]):
            self.assertGreater(output["Scale"], default["Scale"])
            self.assertEqual(output["Weight"], default["Weight"])
        sources = {entry["Source"]["Id"] for entry in active["Input"]}
        self.assertTrue({"ParamAngleX", "ParamAngleY", "ParamAngleZ"} <= sources)

    def test_baked_response_and_return(self):
        # Compare opposite strokes to isolate head-driven travel from idle sway.
        def travel(axis, locks, positive):
            tip = hair.ids(locks[0])[1]
            negative = dict(curve(hair.bake(motion(axis, -12), locks, 500), tip))
            return max(abs(v - negative[t]) for t, v in curve(positive, tip))

        for axis in ("ParamAngleX", "ParamAngleY", "ParamAngleZ"):
            with self.subTest(axis=axis):
                poses, locks = motion(axis), strands(follow_through=1)
                original = deepcopy((poses, locks))
                active = hair.bake(poses, locks, 500)
                self.assertEqual((poses, locks), original)
                base = hair.bake(poses, strands(), 500)
                for key in (axis, "ParamEyeLOpen"):
                    self.assertEqual(curve(active, key), curve(poses, key))
                for key in hair.ids(locks[1]):
                    self.assertEqual(curve(active, key), curve(base, key))
                for key in hair.ids(locks[0]):
                    self.assertEqual((active[0][key], active[-1][key]), (0, 0))
                    self.assertTrue(all(-1 <= v <= 1 for _, v in curve(active, key)))
                self.assertGreater(travel(axis, locks, active), travel(axis, strands(), base))
