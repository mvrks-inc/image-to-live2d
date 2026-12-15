"""Check projected contours, lateral anchors and independent rear hair."""
from unittest import TestCase

from rigpack import portrait, turn
from rigpack.acting import X, Y
from test_turn import Probe, sheet


def projection():
    cfg = sheet()
    cfg["hair_roles"] = {"Lock": "side", "Back": "rear", "Pin": "accessory"}
    cfg["order"].extend(cfg["hair_roles"])
    guide = cfg["body"]["portrait"]
    guide["volume"] = True
    guide["crown"] = dict(source=10, views=[10]*9)
    portrait.register(cfg)
    probe = Probe()
    _, parents = turn.install(probe, 0, cfg, 0, {})
    return (probe.maps[parents["Skin"]], probe.maps[probe.depth_parents["Pin"]],
            probe.maps[probe.depth_parents["Back"]])


class TestVolume(TestCase):
    def test_near_and_far_attachments(self):
        skin, pin, back = projection()
        for yaw in (-1, 1):
            pose = {X: yaw*20, Y: 0}
            def span(side):
                a, b = 100+side*42, 100+side*56
                return side*(pin(b, 64, pose)[0]-pin(a, 64, pose)[0])
            self.assertLess(span(yaw), 14)
            self.assertGreater(span(-yaw), 14)
            near = 100-42*yaw
            self.assertEqual(skin(near, 70, pose), pin(near, 70, pose))
            for x in (46, 154):
                self.assertEqual(pin(x, 64, pose), back(x, 64, pose))
            self.assertLess(yaw*(back(100, 120, pose)[0]-100), 0)
            self.assertGreater(yaw*(pin(100, 120, pose)[0]-100), 0)

    def test_pitch_and_jaw(self):
        skin, pin, _ = projection()
        for yaw in (-1, 0, 1):
            for pitch in (-1, 1):
                pose = {X: yaw*20, Y: -pitch*12}
                self.assertEqual(skin(100, 120, pose), (100+yaw*7, 120+pitch))
                self.assertLess(abs(pin(154, 70, pose)[1]-70), abs(pin(100, 70, pose)[1]-70))

    def test_lattices_stay_ordered_and_preserve_rest(self):
        for surface in projection():
            for yaw in (-20, 0, 20):
                for pitch in (-12, 0, 12):
                    pose = {X: yaw, Y: pitch}
                    for y in range(20, 161, 4):
                        for x in range(20, 181, 4):
                            u, v = surface(x, y, pose)
                            if yaw == pitch == 0:
                                self.assertEqual((u, v), (x, y))
                            a, b = surface(x+4, y, pose)
                            c, d = surface(x, y+4, pose)
                            self.assertGreater((a-u)*(d-v)-(b-v)*(c-u), 0)

    def test_boolean_required(self):
        guide = sheet()["body"]["portrait"]
        guide["volume"] = "false"
        with self.assertRaisesRegex(ValueError, "volume"):
            turn.validate(guide)
