"""Check the neck in torso coordinates using a synthetic direction sheet."""
from unittest import TestCase
from rigpack import binary, portrait, whole
from rigpack.acting import X, Y, Z
from test_turn import sheet


class Probe(binary.Project):
    def warp(self, name, parent, part, ids, rect, cols, rows, move):
        if name == "WarpJawSupport":
            self.support = move
        if name == "WarpThroat":
            self.move = move
            self.grid = rect, cols, rows
        return name


def neck(guide):
    body = sheet()["body"]
    body.update(portrait=guide, arms={}, sections={"Neck": {}},
                shoulder=[100, 160], waist=[100, 240])
    body["neck"].update(left=[80, 130], base=[100, 164], right=[120, 130])
    probe = Probe(200, 320)
    branches = {}
    whole.setup(probe, 0, body, branches)
    return probe


class TestNeck(TestCase):
    def test_measured_yaw_tapers_to_the_lapels(self):
        guide = sheet()["body"]["portrait"]
        level = dict(portrait.level(guide), neck=guide["neck"], corners=guide["corners"])
        for source in (guide, level):
            move = neck(source).move
            self.assertEqual(move(100, 120, {X: 0, Y: 0, Z: 0}), (100, 120))
            for sign in (-1, 1):
                pose = {X: sign*20, Y: 0, Z: 0}
                upper, middle = [sign*(move(100, y, pose)[0]-100) for y in (120, 142)]
                self.assertTrue(0 < middle < upper < 7)
                for point in ((80, 130), (90, 147), (100, 164), (110, 147), (120, 130)):
                    self.assertEqual(move(*point, pose), point)

    def test_nod_keeps_a_band_below_the_chin(self):
        guide = sheet()["body"]["portrait"]
        for view, y in zip(guide["views"][6:], (125, 129, 127)):
            view["jaw"][1] = y
        probe = neck(guide)
        poses = [{X: x, Y: -12, Z: 0} for x in (-20, 0, 20)]
        band = [probe.move(100, 123, p)[1] for p in poses]
        self.assertTrue(band[0] < band[2] < band[1])
        for view, pos, p in zip(guide["views"][6:], band, poses):
            x, y = view["jaw"]
            chin = probe.support(x, y, p)[1]
            self.assertGreater(pos, chin)
            self.assertLess(chin, y)
            self.assertGreaterEqual(chin, 120)
            self.assertEqual(probe.support(x, 225, p), (x, 225))
            self.assertEqual(probe.support(x, y, {Y:0}), (x, y))

    def test_short_nod_retains_the_original_guide(self):
        self.assertFalse(hasattr(neck(sheet()["body"]["portrait"]), "support"))

    def test_extreme_diagonal_and_roll_keep_grid_orientation(self):
        guide = sheet()["body"]["portrait"]
        guide["views"][8]["jaw"] = [125, 155]
        probe = neck(guide)
        (l, t, w, h), cols, rows = probe.grid
        for roll in (-30, 0, 30):
            pose = {X: 20, Y: -12, Z: roll}
            grid = [[complex(*probe.move(l+w*i/cols, t+h*j/rows, pose))
                     for i in range(cols+1)] for j in range(rows+1)]
            for top, bottom in zip(grid, grid[1:]):
                for a, b, c, d in zip(top, top[1:], bottom, bottom[1:]):
                    for u in (b-a, d-c):
                        for v in (c-a, d-b):
                            self.assertGreater((u.conjugate()*v).imag, 0)
