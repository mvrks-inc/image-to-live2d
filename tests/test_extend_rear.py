"""Check paint order and part selection without a native renderer."""
import unittest
from extend_rear import plan


class TestBackHair(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(body=dict(trunk="Coat", neck=dict(layer="Collar", jaw=[120, 188]),
                                 head=[121, 120, 102, 140],
                                 arms={"R":dict(layers=dict(shoulder="Arm"))}),
                        features=dict(skin="Face"), hair_roles=dict(Wave="rear",Lock="side",Braid="rear"),
                        order=["Wave","Collar","Coat","Arm","Braid","@face","Lock"])
        self.keys = {"Wave","Collar","Arm","Coat","Braid","Face","Lock"}

    def test_only_paint_behind_all_clothing(self):
        args = plan(self.cfg, self.keys)
        self.assertEqual(args[:6], ["120","188","102","140","3","3"])
        self.assertEqual(args[6:9], ["Coat","Collar","Arm"])
        self.assertCountEqual(args[9:12], ["Face","Lock","Braid"])
        self.assertEqual(args[12:], ["Wave"])

    def test_missing_contours(self):
        for remove in ({"Face"}, {"Wave"}, {"Arm","Coat","Collar"}):
            with self.subTest(remove=remove), self.assertRaises(ValueError):
                plan(self.cfg, self.keys-remove)

    def test_invalid_head_frame(self):
        self.cfg["body"]["head"][2] = float("nan")
        with self.assertRaises(ValueError):
            plan(self.cfg, self.keys)
