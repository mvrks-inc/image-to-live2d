"""Projection of lateral head ornaments across the nine portrait views."""
import math
from unittest import TestCase

from rigpack.ornament import poses


def ornament(**options):
    spec = dict(anchor=[160, 80], depth=25, span=40)
    spec.update(options)
    heights = [lambda x, y, pitch=pitch: y + pitch * (3 + abs(x-100)/20)
               for pitch in (-1, 0, 1) for _ in range(3)]
    return poses(spec, 100, 20, heights)


class OrnamentTests(TestCase):
    def test_front_preserves_the_drawing(self):
        views = ornament()
        self.assertEqual(len(views), 9)
        for point in ((160, 80), (127, 86), (194, 63), (172, 175)):
            self.assertEqual(views[4](*point), point)

    def test_mirrored_mount_and_turn(self):
        right, left = ornament(), ornament(anchor=[40, 80])
        for row in (0, 3, 6):
            for col in range(3):
                for x, y in ((160, 80), (142, 65), (186, 91), (168, 153)):
                    u, v = right[row+col](x, y)
                    a, b = left[row+2-col](200-x, y)
                    self.assertAlmostEqual(u+a, 200)
                    self.assertAlmostEqual(v, b)

    def test_mount_follows_the_head_independently_of_span(self):
        short, long = ornament(span=20), ornament(span=60)
        for i in range(9):
            with self.subTest(view=i):
                angle = math.radians((i % 3 - 1) * 20)
                x = 100 + 60*math.cos(angle) + 25*math.sin(angle)
                y = 80 + 6*(i // 3 - 1)
                for view in (short[i], long[i]):
                    u, v = view(160, 80)
                    self.assertAlmostEqual(u, x)
                    self.assertAlmostEqual(v, y)

    def test_outer_fold_recedes_more_than_the_inner_fold_and_tail(self):
        near, front, far = ornament()[3:6]

        def width(view, y):
            return view(184, y)[0] - view(160, y)[0]

        outer = width(far, 80)
        self.assertGreater(outer, 0)
        self.assertLess(outer, width(front, 80))
        self.assertLess(outer, width(near, 80))
        self.assertLess(outer, far(160, 80)[0] - far(136, 80)[0])
        self.assertLess(outer, width(far, 160))

    def test_projection_preserves_triangle_orientation_around_mount(self):
        for i, view in enumerate(ornament()[3:6], start=3):
            for x in range(120, 200):
                for y in range(40, 120):
                    u, v = view(x, y)
                    a, b = view(x+1, y)
                    c, d = view(x, y+1)
                    s, t = view(x+1, y+1)
                    self.assertGreater((a-u)*(d-v) - (b-v)*(c-u), 0, (i, x, y))
                    self.assertGreater((c-s)*(b-t) - (d-t)*(a-s), 0, (i, x, y))

    def test_zero_depth_still_projects_the_mount(self):
        left, front, right = ornament(depth=0)[3:6]
        self.assertAlmostEqual(left(160, 80)[0], right(160, 80)[0])
        self.assertLess(left(160, 80)[0], front(160, 80)[0])

    def test_invalid_dimensions_and_coordinates(self):
        bad_numbers = (None, True, False, "1", math.nan, math.inf, -math.inf)
        anchors = [None, [], [1], [1, 2, 3], "12"]
        anchors.extend([value, 80] for value in bad_numbers)
        anchors.extend([160, value] for value in bad_numbers)
        for key, values in (("anchor", anchors), ("depth", (*bad_numbers, -1)),
                            ("span", (*bad_numbers, -1, 0))):
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    ornament(**{key: value})

    def test_each_mount_keeps_its_own_transform(self):
        from rigpack.ornament import install
        from test_turn import Probe, sheet
        from rigpack.turn import select
        from rigpack.acting import X, Y
        cfg=sheet()
        a=dict(layers=["A","B"],underpainted=True,anchor=[160,80],depth=27,span=34)
        b=dict(layers=["C"],underpainted=True,anchor=[40,80],depth=15,span=24)
        cfg["body"]["portrait"]["ornaments"]=[a,b]
        cfg["hair_roles"]={k:"accessory" for k in "ABC"}
        cfg["hair"]=[dict(layer=k) for k in "ABC"]
        probe=Probe()
        def build():
            install(probe,0,cfg,0,range(9),lambda v:lambda x,y:y,20,select)
        build()
        mounts=probe.ornament_parents
        self.assertEqual(mounts["A"],mounts["B"])
        self.assertNotEqual(mounts["A"],mounts["C"])
        for key, spec in (("A",a),("C",b)):
            x,y=spec["anchor"]
            u,v=probe.maps[mounts[key]](x,y,{X:20,Y:0})
            angle=math.radians(20)
            self.assertAlmostEqual(u,100+(x-100)*math.cos(angle)+spec["depth"]*math.sin(angle))
            self.assertEqual(v,y)
        b["layers"]=["B"]
        with self.assertRaises(ValueError):
            build()

    def test_cap_is_optional_and_preserves_the_frontal_view(self):
        from test_turn import sheet
        from rigpack import turn
        cfg=sheet()
        body=cfg["body"]
        guide=body["portrait"]
        guide.update(volume=True, crown=dict(source=10,views=[10]*9),
                     hairline=dict(layers=["Fringe"],sides=True))
        def samples():
            turn.validate(guide)
            return [move(100,29) for move in turn.hairline_forms(body)[0][1]]
        old=samples()
        guide["hairline"]["dome"]=0
        self.assertEqual(samples(),old)
        guide["hairline"]["dome"]=.8
        curved=samples()
        self.assertEqual(curved[4],0)
        self.assertLess(curved[3],old[3])
        self.assertGreater(curved[5],old[5])
        for invalid in (-.2,1.2,True,math.nan):
            guide["hairline"]["dome"]=invalid
            with self.assertRaises(ValueError):
                samples()

    def test_keep_a_shared_surface_and_a_flexible_parent(self):
        from rigpack.ornament import install
        from test_turn import Probe, sheet
        from rigpack.turn import select
        cfg = sheet()
        guide = cfg["body"]["portrait"]
        cfg["hair_roles"] = {"Base":"side", "Left":"accessory", "Right":"accessory"}
        cfg["hair"] = [dict(layer="Base", root=[60,48], tip=[40,110]),
                       dict(layer="Left", root=[40,109], attach_to="Base"),
                       dict(layer="Right", root=[158,52])]
        pair = dict(layers=["Left","Right"], anchor=[40,109], depth=14, span=24)
        guide["ornaments"] = [pair]
        def build():
            probe = Probe()
            install(probe, 0, cfg, 0, range(9), lambda v:lambda x,y:y, 20, select)
            return probe
        with self.assertWarnsRegex(UserWarning, "free end"):
            self.assertEqual(build().maps, {})
        cfg["hair"][1]["root"] = [60,49]
        pair["anchor"] = [60,49]
        with self.assertWarnsRegex(UserWarning, "continuous artwork"):
            self.assertEqual(build().maps, {})
        pair["underpainted"] = 1
        with self.assertRaises(ValueError):
            build()
        pair["underpainted"] = True
        self.assertEqual(len(build().maps),1)
        guide["hairline"] = dict(layers=["Right"], sides=True)
        with self.assertWarnsRegex(UserWarning, "shares"):
            self.assertEqual(build().maps, {})
        del guide["hairline"]
        pair["anchor"] = [40,121]
        with self.assertWarnsRegex(UserWarning, "outside"):
            self.assertEqual(build().maps, {})
