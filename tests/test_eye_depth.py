"""Check eye projection and root motion on a direction sheet."""
from unittest import TestCase
from math import dist
from test_turn import Probe, sheet
from rigpack import portrait, turn
from rigpack.acting import X, Y


class TestDepth(TestCase):
    def test_aperture_and_iris(self):
        cfg = sheet()
        for i, side in enumerate("RL"):
            eye = cfg["features"]["eyes"][side]
            (a, y), (b, z) = eye["corners"]
            eye.update(top=[(a, y), ((a+b)/2, y-8), (b, z)],
                       bottom=[(a, y), ((a+b)/2, y+8), (b, z)])
        probe = Probe()
        _, parents = turn.install(probe, 0, cfg, 0, {})
        for side, yaw, cx in (("R", -20, 78), ("L", 20, 122)):
            lid = probe.maps[parents[side]]
            iris = probe.maps[parents["I"+side]]
            for pitch in (-12, 0, 12):
                p = {X:yaw, Y:pitch}
                v = cfg["body"]["portrait"]["views"][turn.select(p)]
                start = 0 if side=="R" else 2
                for i, x in enumerate((cx-10, cx+10)):
                    self.assertEqual(lid(x, 70, p), tuple(v["eyes"][start+i]))
                aperture = dist(lid(cx, 62, p), lid(cx, 78, p))
                self.assertTrue(.9*16 < aperture < 16)
                rx = dist(iris(cx, 70, p), iris(cx+6, 70, p))
                ry = dist(iris(cx, 70, p), iris(cx, 76, p))
                self.assertAlmostEqual(rx, ry)
                self.assertEqual(iris(cx, 70, p), tuple(v["irises"][start//2]))
            self.assertEqual(lid(cx-1, 75, {X:0,Y:0}), (cx-1,75))
            self.assertEqual(iris(cx+6, 74, {X:0,Y:0}), (cx+6,74))

    def test_above_crown(self):
        cfg = sheet()
        cfg["body"]["portrait"]["crown"] = dict(source=25, views=[25]*9)
        cfg["order"] += ["Curl", "Fringe", "Other"]
        cfg["hair_roles"] = {"Curl":"wisp","Fringe":"bangs","Other":"side"}
        root = [96, 40]
        cfg["hair"] = [dict(layer="Curl", root=root, tip=[91, 6]),
                       dict(layer="Other", root=root, tip=[112, 62])]
        portrait.register(cfg)
        m = Probe()
        turn.install(m, 0, cfg, 0, {})
        def shift(layer, point, pose):
            return turn.diff(m.maps[m.depth_parents[layer]](*point, pose), point)
        self.assertEqual(m.depth_parents["Fringe"], m.depth_parents["Other"])
        for x in (-20, 0, 20):
            for y in (-12, 0, 12):
                pose = {X:x, Y:y}
                d = shift("Fringe",root,pose)
                self.assertEqual(shift("Curl",root,pose), d)
                self.assertEqual(shift("Curl",[91,6],pose)[0], x/20)
                for point in ([90,25],[86,30],[95,41]):
                    self.assertEqual(shift("Curl",point,pose), shift("Fringe",point,pose))
