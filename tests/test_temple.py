"""Side locks and the skin extending from the eyes to the ears."""
from unittest import TestCase

from rigpack import portrait, turn
from rigpack.acting import X, Y
from test_turn import Probe, sheet


def surfaces():
    cfg = sheet()
    cfg["hair_roles"] = {"Lock": "side"}
    cfg["order"].append("Lock")
    portrait.register(cfg)
    probe = Probe()
    _, parents = turn.install(probe, 0, cfg, 0, {})
    return probe.maps[parents["Skin"]], probe.maps[probe.depth_parents["Lock"]]


class TestTemple(TestCase):
    def test_near_seam_and_far_ear(self):
        skin, lock = surfaces()
        for yaw in (-1, 1):
            for pitch in (-1, 0, 1):
                p = {X: 20*yaw, Y: -12*pitch}
                near = 100 - yaw*42
                self.assertEqual(skin(near, 70, p), lock(near, 70, p))
                far = 100 + yaw*42
                ear = 100 + yaw*54
                width = yaw*(skin(ear, 70, p)[0]-skin(far, 70, p)[0])
                self.assertGreater(width, 0)
                self.assertLess(width, abs(ear-far))
                for cheek in (62, 138):
                    self.assertEqual(skin(cheek, 100, p)[0], cheek+yaw)
                self.assertEqual(skin(100, 120, p), (100+7*yaw, 120+pitch))

    def test_contour_order_and_front(self):
        skin, _ = surfaces()
        for yaw in (-20, 0, 20):
            for pitch in (-12, 0, 12):
                for y in range(40, 131, 3):
                    row = [skin(x, y, {X: yaw, Y: pitch})[0] for x in range(35, 166)]
                    self.assertTrue(all(a < b for a, b in zip(row, row[1:])))
                    if yaw == 0:
                        self.assertEqual(row, list(range(35, 166)))
