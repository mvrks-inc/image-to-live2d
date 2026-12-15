"""Live secondary motion for attached and independent strands."""
from copy import deepcopy
import math
from unittest import TestCase

from rigpack import hair
from test_turn import sheet


def strand(name, x=0, y=80, **options):
    return dict(name=name, layer=name, root=[100, 70], tip=[100+x, 70+y], **options)


def response(link):
    """Small-angle motion after releasing a displaced pendulum at rest."""
    keep = 1/(1 + link['Acceleration'] * link['Delay']**2 / link['Radius'])
    x = last = 1.
    for _ in range(120):
        x, last = keep*(x + link['Mobility']*(x-last)), x
        yield x


class LiveHair(TestCase):
    def test_length_period_and_damping(self):
        def sample(length, **options):
            lock = strand("Lock", y=length, **options)
            setting, = hair.physics([lock], 500, hair.DEFAULT_WEIGHT)["PhysicsSettings"]
            return list(response(setting["Vertices"][1]))

        def turn(samples):
            return next(i for i,x in enumerate(samples) if x<0)

        self.assertLess(turn(sample(60)), turn(sample(300)))
        self.assertEqual(sample(60, period=.8), sample(300, period=.8))
        self.assertLess(min(sample(180, damping=.65)), min(sample(180, damping=1.35)))
        self.assertLess(max(map(abs, sample(180)[-12:])), .01)

    def test_live_output_limits_and_metadata(self):
        for period in (.22, .7, 2.):
            for damping in (.35, 1., 2.):
                locks = [strand("Parent", period=period, damping=damping),
                         strand("Child", x=30, attach_to="Parent", gain=.5)]
                locks[1]['root'] = [100, 145]
                result = hair.physics(locks, 500, 41)
                meta = result['Meta']
                groups = result['PhysicsSettings']
                for field, items in [('TotalInputCount', 'Input'), ('TotalOutputCount', 'Output'),
                                     ('VertexCount', 'Vertices')]:
                    self.assertEqual(meta[field], sum(len(g[items]) for g in groups))
                for g in groups:
                    for o in g['Output']:
                        self.assertEqual(o['Weight'], 41)
                        self.assertIn(o['VertexIndex'], range(1, len(g['Vertices'])))
                    for v in g['Vertices'][1:]:
                        self.assertTrue(0 < v['Mobility'] < 1)
                        self.assertGreater(v['Acceleration'], 0)
                        self.assertLess(max(map(abs, response(v))), 1)
                full, half = (g['Output'][0]['Scale'] for g in groups)
                self.assertAlmostEqual(full/2, half)

    def test_pitch_moves_mirrored_strands_apart(self):
        def pitch(x):
            group, = hair.physics([strand('Side', x=x)], 500, 70)['PhysicsSettings']
            return {v['Source']['Id']:v for v in group['Input']}
        a,b = (pitch(x)['ParamAngleY'] for x in (-35, 35))
        self.assertEqual(a['Weight'], b['Weight'])
        self.assertNotEqual(a['Reflect'], b['Reflect'])
        self.assertNotIn('ParamAngleY', pitch(0))

    def test_attachment_position_controls_inherited_swing(self):
        cfg = sheet()
        cfg["hair_inertia"] = "root"
        cfg["body"]["portrait"]["hairline"] = dict(sides=True, layers=["Parent"])
        cfg["hair"] = [strand("Parent", y=140),
                       strand("Near", x=-20, attach_to="Parent"),
                       strand("Far", x=25, y=200, attach_to="Parent")]
        cfg["hair"][-1]["root"] = [100,210]
        original = deepcopy(cfg)
        locks = hair.attached(cfg)
        self.assertEqual(cfg, original)
        self.assertGreater(locks[-1]['_yaw'], 0)
        primary, near, far = hair.physics(locks, 500, 75)['PhysicsSettings']
        driven = primary['Output'][0]['Destination']
        self.assertNotIn(driven, [v['Source'] for v in near['Input']])
        self.assertIn(driven, [v['Source'] for v in far['Input']])

    def test_child_uses_nearest_support_on_a_shared_surface(self):
        left, right = strand("West",x=-45), strand("East",x=45)
        left['layer'] = right['layer'] = 'Parent'
        child = strand('Child',x=-65,y=150,attach_to='Parent')
        child['root'] = [55,150]
        for parents in ((left, right), (right, left)):
            groups = hair.physics([*parents, child], 500, 75)['PhysicsSettings']
            sources = [v['Source']['Id'] for v in groups[-1]['Input']]
            self.assertIn(hair.ids(left)[0], sources)
            self.assertNotIn(hair.ids(right)[0], sources)

    def test_independent_bend_and_fixed_attachment(self):
        class Field:
            w = h = 500
            def param(self, *args):
                pass
            def warp(self, *args):
                self.sample = args[-1]
                return 0
        model = Field()
        lock = strand("Loose", y=100, range=10)
        hair.setup(model, 0, [lock], 0)
        root, tip = hair.ids(lock)
        self.assertEqual(model.sample(100,70,{root:1,tip:1}), (100,70))
        self.assertEqual(model.sample(100,95,{root:0,tip:1}), (100,95))
        self.assertGreater(model.sample(100,170,{root:0,tip:1})[0],100)
        self.assertGreater(model.sample(100,170,{root:1,tip:-1})[0],100)
        self.assertAlmostEqual(model.sample(100,170,{root:1,tip:1})[0],110)

    def test_invalid_controls(self):
        for options in [dict(gain=math.inf),dict(damping=0),dict(damping=math.nan)]:
            with self.assertRaises(ValueError):
                hair.physics([strand("Loose",**options)], 500, 75)
