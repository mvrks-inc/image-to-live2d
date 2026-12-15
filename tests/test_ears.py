"""Exercise ear angles, neutral pose, mesh orientation and parent selection."""
from math import dist
from unittest import TestCase

from rigpack import binary, ears, hair, whole
from test_sway import rig


def example():
    return dict(
        order=['Outer', 'Inner', 'Body', '@face'],
        body=dict(rig(), ears={
            'R': dict(layer='Outer', root=[210, 130], tip=[170, 70]),
            'L': dict(layer='Inner', root=[390, 130], tip=[430, 70]),
        }),
    )


class Probe(binary.Project):
    def warp(self, name, parent, part, ids, rect, cols, rows, move):
        setattr(self, name, move)
        return super().warp(name, parent, part, ids, rect, cols, rows, move)


class EarTests(TestCase):
    def test_opt_in_and_validation(self):
        project = Probe(600, 800)
        ears.install(project, 0, {'body': {}}, -1, {}, {})
        self.assertEqual(project.params, [])
        for bad in (True, {'X': {}}, {'R': None},
                    {'R': dict(layer='Missing', root=[20, 30], tip=[10, 10])},
                    {'R': dict(layer='Outer', root=[20, 30], tip=[20, 30])}):
            cfg = example()
            cfg['body']['ears'] = bad
            with self.assertRaises(ValueError):
                whole.stage(cfg)
        cfg = example()
        cfg['body']['ears']['L']['layer'] = 'Outer'
        with self.assertRaises(ValueError):
            whole.stage(cfg)
        with self.assertRaises(ValueError):
            ears.install(project, 0, example(), -1, {}, {'Outer': 0})

    def test_angles_and_inherited_motion(self):
        cfg = example()
        project = Probe(600, 800)
        part = project.part('PartModel')
        project.param('ParamAngleX', [-30, 0, 30], 0)
        head = project.warp('WarpLook', -1, part, ['ParamAngleX'], (0, 0, 600, 800),
                            2, 2, lambda x, y, p: (x+p['ParamAngleX'], y))
        project.depth_parents = {'Outer': head}
        locks = [dict(layer='Outer', name='Tip', root=[210, 130], tip=[170, 70])]
        parents = hair.setup(project, part, locks, head)
        support = parents['Outer']
        ears.install(project, part, cfg, head, parents, {})
        self.assertEqual(project.warps[support].par, head)
        self.assertEqual(project.warps[parents['Outer']].par, support)
        self.assertEqual(project.warps[parents['Inner']].par, head)
        for side, ear in cfg['body']['ears'].items():
            warp = project.warps[parents[ear['layer']]]
            index, = project.binds[warp.band]
            channel = project.params[index]
            self.assertEqual(channel.name, 'ParamEar'+side)
            self.assertEqual(channel.label, '右耳' if side == 'R' else '左耳')
            self.assertEqual((min(channel.keys), channel.default, max(channel.keys)), (-15, 0, 15))
            move = getattr(project, warp.name)
            base, tip = ear['root'], ear['tip']
            self.assertEqual(move(*tip, {channel.name: 0}), tuple(tip))
            for angle in (-15, 15):
                p = {channel.name: angle}
                self.assertEqual(move(*base, p), tuple(base))
                self.assertEqual(move(230, 160, p), (230, 160))
                raised = move(*tip, p)
                self.assertGreater((tip[1]-raised[1])*angle, 0)
                self.assertAlmostEqual(dist(base, tip), dist(base, raised))

    def test_inner_edge_and_upright_tip(self):
        cfg = example()
        cfg['body']['ears']['L']['tip'] = [390, 70]
        model = Probe(600, 800)
        ears.install(model, model.part('PartModel'), cfg, -1, {}, {})
        self.assertEqual(model.WarpEarR(225, 90, {'ParamEarR': -15}), (225, 90))
        x, y = model.WarpEarL(390, 70, {'ParamEarL': 15})
        self.assertLess(x, 375)
        self.assertAlmostEqual(dist((390, 130), (x, y)), 60)

    def test_no_inverted_cells(self):
        cfg = example()
        cfg['body']['tilt'] = 16
        model = binary.Project(600, 800)
        ears.install(model, model.part('PartModel'), cfg, -1, {}, {})
        for warp in model.warps:
            stride = 2*(warp.cols+1)
            for start in model.wforms[warp.k0:warp.k0+warp.nk]:
                for y in range(warp.rows):
                    for x in range(warp.cols):
                        i = start+y*stride+2*x
                        for j, step in ((i, 1), (i+stride+2, -1)):
                            a, b = model.positions[j:j+2]
                            c, d = model.positions[j+2*step:j+2*step+2]
                            e, f = model.positions[j+stride*step:j+stride*step+2]
                            self.assertGreater((c-a)*(f-b)-(d-b)*(e-a), 0)
