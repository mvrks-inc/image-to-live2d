"""Open elbow cuffs on both sides, without needing the SDK or a character image."""
from math import dist
from unittest import TestCase

from PIL import Image, ImageDraw

from build_avatar import bind, register
from rigpack import props, sleeves, whole


def fixture():
    def arm(x, side):
        return dict(shoulder=[x, 120], elbow=[x, 220], wrist=[x, 300],
                    tip=[x, 330], width=12, variants={'Point': 'Point'+side},
                    fingers={'Index': dict(root=[x, 314], tip=[x, 330], radius=3)})
    arms = dict(R=arm(100, 'R'), L=arm(220, 'L'))
    arms['R'].update(layers=dict(shoulder='Panel', sleeve='Bare'),
                     armhole=dict(hold=30, overlap=2, cuff=dict(lining='Inside', upper='Skin')),
                     cuff_profile=dict(inner=[130, 242], outer=[64, 238], depth=12))
    arms['L']['armhole'] = {}
    mouth = dict(corners=[[150, 80], [170, 80]], open='Open', closed='Closed')
    return dict(body=dict(head=[160, 60, 100, 100], shoulder=[160, 120],
                          waist=[160, 270], arms=arms), features=dict(mouth=mouth),
                order='Body Inside Skin Bare Panel HandR PointR ShoulderL SleeveL HandL PointL @face'.split())


class SleeveTests(TestCase):
    def test_short_cuff_keeps_upper_arm_visible(self):
        for scale in (1, 2):
            for side in (-1, 1):
                for offset in (-34, 20):
                    arm = dict(shoulder=(100*scale, 100*scale), elbow=(100*scale, 200*scale),
                               wrist=(100*scale, 280*scale), armhole=dict(cuff={}))
                    lining = Image.new('L', (200*scale, 300*scale))
                    ImageDraw.Draw(lining).ellipse((70*scale, (192+offset)*scale,
                                                    130*scale, (208+offset)*scale), fill=255)
                    rim = arm['cuff_profile'] = sleeves._opening(lining, arm, side)
                    front, back = [sleeves.cuff_motion(arm, side, 'bend', i) for i in (False, True)]
                    for point in (rim['inner'], rim['outer']):
                        self.assertEqual(front(*point, {'bend': 0}), tuple(point))
                        for bend in (-90, 90):
                            with self.subTest(scale=scale, side=side, offset=offset, bend=bend):
                                a, b = (fn(*point, {'bend': bend}) for fn in (front, back))
                                self.assertLess(dist(a, b), 1e-6)
                                if offset < 0:
                                    self.assertAlmostEqual(a[1]-point[1], rim['depth'])
                                    self.assertLess(a[1], arm['elbow'][1])
                                else:
                                    self.assertLessEqual(arm['elbow'][1], a[1])
                                    self.assertLess(a[1], arm['elbow'][1]+rim['depth'])

    def test_open_cuff_and_fitted_sleeve(self):
        cfg = fixture()
        whole.stage(cfg)
        model, part, layers, _ = register(cfg, 320, 400)
        layout = {k: (80, 190, 120, 240, 0, 0, 0) for k in layers}
        bind(model, part, layers, layout, 512)
        meshes = {m.name: m for m in model.meshes}

        def z(layer, bend, sign):
            mesh = meshes['ArtMesh'+layer]
            i, stride = mesh.k0, 1
            for pid in model.binds[mesh.band]:
                axis = model.params[pid]
                value = {'ParamElbowR': bend, 'ParamSignR': sign}.get(axis.name, 0)
                i += stride*axis.keys.index(value)
                stride *= len(axis.keys)
            return model.mforms[i][1]

        for foreground in (False, True):
            if foreground:
                props.place_hand(model, ['PointR'], cfg)
            for bend in (-150, -70, -65, 0, 65, 70, 150):
                for sign in (0, 1):
                    with self.subTest(bend=bend, sign=sign, foreground=foreground):
                        arm, lip = z('Bare', bend, sign), z('Panel', bend, sign)
                        self.assertEqual(arm > lip, abs(bend) >= 70)
                        self.assertLess(arm, z('PointR' if sign else 'HandR', bend, sign))
                        if foreground:
                            self.assertEqual(arm > z('SleeveL', bend, sign), sign == 1 and abs(bend) >= 70)

    def test_rim_moves_together_at_the_ends_and_opens_in_the_middle(self):
        for scale in (.5, 2.5):
            for side in (-1, 1):
                def pt(u, v):
                    return (100+scale*side*u, 200+scale*v)
                rim = dict(inner=pt(-30, 20), outer=pt(30, 20), depth=10)
                arm = dict(shoulder=pt(0, -100), elbow=pt(0, 0),
                           wrist=pt(0, 80), armhole=dict(cuff={}), cuff_profile=rim)
                front, back = [sleeves.cuff_motion(arm, side, 'bend', i) for i in (False,True)]
                for u in (-30, 0, 30):
                    p = pt(u, 20)
                    self.assertEqual(front(*p, {'bend': 0}), p)
                    for bend in (-90, 90):
                        top, bottom = (fn(*p, {'bend': bend}) for fn in (front, back))
                        if u:
                            self.assertLess(dist(top, bottom), 1e-6)
                        else:
                            self.assertLess(top[1], bottom[1]-scale*10)
                            self.assertAlmostEqual(top[0], bottom[0])

    def test_rim_and_depth_measured_from_the_painted_lining(self):
        lining = Image.new('L', (200, 300))
        ImageDraw.Draw(lining).ellipse((70, 210, 130, 230), fill=255)
        arm = dict(shoulder=(100, 100), elbow=(100, 200), wrist=(100, 280))
        for direction in (-1, 1):
            rim = sleeves._opening(lining, arm, direction)
            for key, x in (('inner', 100-30*direction), ('outer', 100+30*direction)):
                self.assertLess(dist(rim[key], (x, 220)), 1.5)
            self.assertAlmostEqual(rim['depth'], 10, delta=1)

    def test_seam_holds_the_inside_without_shortening_reach(self):
        class Grid:
            def warp(self, name, parent, part, ids, rect, cols, rows, fn):
                setattr(self, name, fn)
                return name
        for direction in (-1, 1):
            grid = Grid()
            arm = dict(shoulder=[0, 0], elbow=[0, 100], armhole={})
            sleeves.seam(grid, 0, 'L', arm, direction, -1)
            p = {'ParamArmL': -90*direction}
            seam = (-10*direction, 15)
            self.assertLess(dist(grid.WarpSeamL(*seam, p), seam), .01)
            self.assertLess(dist(grid.WarpSeamL(0, 100, p), (direction*100, 0)), .01)
            self.assertEqual(grid.WarpFitL(*seam, {'ParamDepthL': .1}), seam)
            self.assertAlmostEqual(grid.WarpFitL(0, 100, {'ParamDepthL': .1})[1], 110)
            # A wide inner flap must not fold back under the collar.
            for x in range(-55, 0, 5):
                for y in range(-20, 20, 5):
                    def move(i, j):
                        return grid.WarpSeamL(i, j, {'ParamArmL': 80*direction})
                    a, b = move(x*direction, y)
                    c, d = move(x*direction+1, y)
                    e, f = move(x*direction, y+1)
                    self.assertGreater((c-a)*(f-b)-(d-b)*(e-a), 0)


class HangingPanelTests(TestCase):
    def test_seam_uses_coverage_at_both_ends_and_in_the_middle(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            parts=Path(folder)
            def surface(name,box):
                im=Image.new('RGBA',(80,140))
                ImageDraw.Draw(im).rectangle(box,fill='black')
                im.save(parts/(name+'.png'))
            def measure(**settings):
                arm=dict(shoulder=[40,10],elbow=[40,50],wrist=[40,100],
                         width=10,armhole={},drape=dict(layer='Cloth',**settings))
                sleeves.measure(dict(body=dict(arms=dict(L=arm))),parts)
                return arm['drape']['seam']
            surface('ShoulderL',(32,8,48,56))
            surface('SleeveL',(32,44,48,106))
            surface('Cloth',(22,48,38,130))
            self.assertTrue(measure())
            self.assertFalse(measure(seam=False))
            surface('Cloth',(22,48,38,62))
            self.assertFalse(measure())
            surface('ShoulderL',(32,8,48,38))
            with self.assertRaisesRegex(ValueError,'ShoulderL'):
                measure(seam=True)
