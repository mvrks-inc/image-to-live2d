"""Synthetic expression-sheet geometry. No image or SDK dependencies."""
import unittest

from rigpack import binary, features


def target():
    return dict(
        neutral=dict(eye_width=50, mouth_width=40, brow=[-20, -20], lid=[20, 0]),
        poses=dict(sad=dict(mouth=[36, -4], brow=[-24, -16], lid=[16, -3]),
                   angry=dict(mouth=[32, -2], brow=[-10, -22], lid=[18, 5])))


def rig(sag, guide=None):
    eyes = {}
    for side in ("L", "R"):
        def line(y):
            return [[0, y], [100, y]]
        eyes[side] = dict(corners=line(40), top=line(20), bottom=line(60),
                          white="White"+side, lash="Lash"+side, brow="Brow"+side,
                          iris="Iris"+side, lower="Lower"+side, smile_lash="Joy"+side)
    face = dict(eyes=eyes, mouth=dict(open="Open", closed="Closed", corners=line(100),
                                    seal=[[0, 100], [50, 100+sag], [100, 100]]))
    if guide is not None:
        face["expression_guide"] = guide
    model = binary.Project(150, 150)
    layers = {}

    def add(name, ids, move=None, **kwargs):
        layers[name] = move

    poses = features.build(face, model, add, -1)
    return layers, poses


class GuideTests(unittest.TestCase):
    def test_closed_curve_independent_of_original_smile(self):
        for sag in (-4, 0, 16):
            layers, poses = rig(sag, target())
            for tag, width, bend in (("sad", 90, -10), ("angry", 80, -5)):
                p = poses[tag]
                left, corner = layers["Closed"](0, 100, p)
                right, _ = layers["Closed"](100, 100, p)
                _, center = layers["Closed"](50, 100+sag, p)
                self.assertAlmostEqual(center-corner, bend)
                self.assertAlmostEqual(right-left, width)
                self.assertEqual(layers["Closed"](50, 100+sag,
                                 {"ParamMouthForm":0, "ParamMouthSize":0}), (50, 100+sag))

    def test_lids_mirror_and_blink_freely(self):
        layers, poses = rig(8, target())
        for tag, slope in (("sad", -6), ("angry", 10)):
            for side, sign in (("L", 1), ("R", -1)):
                p = dict(poses[tag])
                key = "ParamEye"+side+"Open"
                self.assertFalse({key, "ParamMouthOpenY", "ParamEyeBallX", "ParamEyeBallY"} & p.keys())
                p[key] = 1
                lash = layers["Lash"+side]
                self.assertAlmostEqual(lash(25, 20, p)[1]-lash(75, 20, p)[1], sign*slope)
                self.assertAlmostEqual(layers["White"+side](25, 20, p)[1], lash(25, 20, p)[1])
                p[key] = 0
                self.assertAlmostEqual(lash(25, 20, p)[1], lash(75, 20, p)[1])

    def test_brow_inner_and_outer_displacements(self):
        layers, poses = rig(3, target())
        for name, inner, outer in (("sad", -8, 8), ("angry", 20, -4)):
            for side, x in (("L", 0), ("R", 100)):
                self.assertAlmostEqual(layers["Brow"+side](x, 0, poses[name])[1], inner)
                self.assertAlmostEqual(layers["Brow"+side](100-x, 0, poses[name])[1], outer)

    def test_unguided_expressions_keep_their_shape(self):
        before, old = rig(7)
        after, new = rig(7, target())
        self.assertNotIn("ParamLidSlant", old["happy"])
        for tag in ("happy", "gentle", "embarrassed", "thinking"):
            for name in ("Closed", "BrowL", "BrowR"):
                for x in (0, 25, 50, 100):
                    self.assertAlmostEqual(before[name](x, 80, old[tag])[0], after[name](x, 80, new[tag])[0])
                    self.assertAlmostEqual(before[name](x, 80, old[tag])[1], after[name](x, 80, new[tag])[1])

    def test_reject_ambiguous_measurements(self):
        for field, val in (("mouth", [0, 1]), ("lid", [0, 2]), ("brow", [1, float('nan')])):
            guide = target()
            guide["poses"]["angry"][field] = val
            with self.assertRaises(ValueError):
                rig(3, guide)


if __name__ == "__main__":
    unittest.main()
