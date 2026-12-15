"""Measure projected shoulder, belt and fingertip motion on synthetic rigs."""
from math import dist
import unittest

from make_motion import through_slopes
from rigpack import acting, digits, encore, score, target, whole


def rig(width=200, offset=0, side="L"):
    body = dict(head=[300, 100, width, 170], shoulder=[300, 220],
                waist=[300+offset, 420], wave_side=side, arms={})
    for key, sign in (("L", 1), ("R", -1)):
        tip = [300+sign*155, 504]
        arm = dict(shoulder=[300+sign*80, 220], elbow=[300+sign*100, 342],
                   wrist=[300+sign*146, 455], tip=tip,
                   fingers={"Index": dict(root=[300+sign*150, 478], tip=tip, radius=7)})
        whole.arm_defaults(arm)
        body["arms"][key] = arm
    return body


def poses(body, tag, **kwargs):
    if tag in encore.available():
        rows = encore._choreography(tag)[-1]
        return score.compose(dict(body=body, **kwargs), "emphasize", rows, {}, motion=tag)
    return score.compose(dict(body=body, **kwargs), tag, acting.motions(body)[tag], {})


def projected(body, rows):
    breath = [(r["t"], r[acting.BREATH]) for r in rows if acting.BREATH in r]
    slopes = through_slopes(breath)
    wx, wy = body["waist"]
    dx, dy = whole.waist_scale(body)
    for row in rows:
        r = row.copy()
        if acting.BREATH not in r:
            r[acting.BREATH] = score._sample(breath, r["t"], slopes)
        l, h = (whole.anchor(body, arm, r) for arm in body["arms"].values())
        x, y = ((a+b)/2 for a,b in zip(l,h))
        hip = (wx+dx*r[whole.HIP], wy+dy*r[whole.RISE])
        yield x, x-hip[0], dist((x,y), hip), l[1]-h[1]


def span(values):
    return max(values) - min(values)


class SwayTests(unittest.TestCase):
    def test_anatomy_and_relative_travel(self):
        for width,offset in ((132,0), (200,-25), (270,36)):
            b = rig(width, offset)
            for tag,cap in (("S",.032), ("L",.024), ("wave",.035), ("shake_head",.030)):
                with self.subTest(width=width, tag=tag):
                    x, relative, lengths, roll = zip(*projected(b, poses(b, tag)))
                    self.assertAlmostEqual(span(x)/160, cap, places=5)
                    if tag in ("S","L"):
                        self.assertLess(span(relative)/160, .008)
                    self.assertLess(span(lengths)/lengths[0], .020)
                    self.assertGreater(span(roll), .2)

    def test_full_and_custom_limits_preserve_independent_channels(self):
        b = rig()
        a = poses(b, "S")
        b["sway"] = {"S":"full", "emphasize":"full", "fist_pump":.017}
        full = poses(b, "S")
        for key in (acting.X, acting.Y, acting.Z, acting.GX, acting.GY, acting.BREATH,
                    "ParamEyeLOpen", "ParamEyeROpen", "ParamArmL", "ParamElbowL",
                    "ParamWristL", "ParamFanIndexL"):
            self.assertEqual([r.get(key) for r in a], [r.get(key) for r in full])
        x, _, _, roll = zip(*projected(b, full))
        self.assertGreater(span(x)/160, .06)
        self.assertAlmostEqual(span(roll), span(list(zip(*projected(b,a)))[3]), places=4)
        x = [p[0] for p in projected(b, poses(b,"fist_pump"))]
        self.assertAlmostEqual(span(x)/160, .017, places=5)

    def test_projection_is_not_a_user_joint_override(self):
        body=rig(side='L')
        body['arms']['L'].update(foreshorten=True,projection_unit=100)
        cue={'angles':[dict(frame=22,shorten=.25)]}
        cfg=dict(body=body,actions={'wave':{'L':cue}})
        with self.assertRaisesRegex(ValueError,'Unsupported arm axis'):
            score.compose(cfg,'wave',acting.motions(body)['wave'],{})

    def test_explicit_targets_use_the_fitted_torso(self):
        for side in "LR":
            b = rig(side=side)
            arm = b["arms"][side]
            record = {}
            score.compose({"body":b}, "wave", acting.motions(b)["wave"], record)
            goal = record["wave"][1]["goal"]
            goal[1] += 4
            actions = {"wave":{side:{"targets":[dict(frame=30, goal=goal)]}}}
            r = poses(b, "wave", actions=actions)[30]
            # The sparse breath passes through F46 between two falling segments.
            u = (30-21)/(46-21)
            slope = 2 / (25/(.2-.9)+15/(-.48-.2))
            r[acting.BREATH] = .9 + (.2-.9)*u*u*(3-2*u) - 25*slope*u*u*(1-u)
            angles = {key:r[whole.axis(key, side)] for key in whole.AXES}
            tip = target.forward(arm, angles, finger=digits.tip(arm,side,r),
                                 anchor=whole.anchor(b,arm,r), depth=angles["depth"])
            self.assertLess(dist(tip, goal), .001)

    def test_small_turn_is_never_amplified(self):
        b = rig()
        rows = acting._keys(20, [], {acting.TURN:[(10,.1)]})
        self.assertEqual(score.compose({"body":b}, "S", rows, {})[10][acting.TURN], .1)

    def test_reject_invalid_limits(self):
        b = rig()
        for opt in (None, [], {"unknown":.03}, *({"wave":v} for v in (True, 0, 2, float("nan"), "yes"))):
            with self.subTest(option=opt), self.assertRaisesRegex(ValueError,"body.sway"):
                poses(dict(b,sway=opt), "S")
