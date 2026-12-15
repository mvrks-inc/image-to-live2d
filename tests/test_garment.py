"""Hanging cloth and planted feet have independent motion below the same belt."""
from itertools import product
from unittest import TestCase

from rigpack import binary, whole
from test_stance import posture, standing


class Probe(binary.Project):
    def warp(self, name, parent, part, ids, rect, cols, rows, move):
        self.fields[name] = (parent, move)
        return name


def figure(edges=(40, 560), opening=None, hem=1090, pivot=460):
    b = standing()
    b.update(hem=hem, ribcage=True, waistband=[385, 460])
    panel = dict(edges=edges)
    if opening is not None:
        panel['opening'] = opening
    b['sections']['Skirt'].update(pivot=pivot, garment=panel)
    b['sections']['Shoe'] = {}
    return b


def probe(body):
    whole.stage(dict(body=body, order=['Body', 'Skirt', 'Shoe']))
    p = Probe(600, 1200)
    p.fields, p.branches = {}, {}
    whole.setup(p, 0, body, p.branches)
    return p


class GarmentTests(TestCase):
    def test_opt_in_and_layer_ownership(self):
        b = figure()
        p = probe(b)
        self.assertEqual(p.branches['Shoe'], 'WarpTwist')
        self.assertEqual(p.branches['Skirt'], 'WarpGarmentTurn_Skirt')
        self.assertEqual(p.fields[p.branches['Skirt']][0], 'WarpGarment_Skirt')
        self.assertEqual(p.fields['WarpGarment_Skirt'][0], -1)
        del b['sections']['Skirt']['garment']
        self.assertEqual(probe(b).branches['Skirt'], 'WarpSettleSkirt')

    def test_shared_belt_and_independent_feet(self):
        p = probe(figure())
        legs = p.fields['WarpBalance'][1]
        fabric = p.fields['WarpGarment_Skirt'][1]
        for hip, rise, lag in product((-1, 1), repeat=3):
            pose = posture(hip, rise, lag)
            for x in (215, 300, 385):
                self.assertEqual(fabric(x, 460, pose), legs(x, 460, pose))
                self.assertEqual(legs(x, 1120, pose), (x, 1120))
                yaw = {whole.TURN: 10*hip, whole.LIFT: rise, whole.BREATH: lag}
                self.assertEqual(p.fields['WarpGarmentTurn_Skirt'][1](x, 460, yaw),
                                 p.fields['WarpTorso'][1](x, 460, yaw))

    def test_pleats_keep_their_spacing_across_both_knees(self):
        p = probe(figure())
        move = p.fields['WarpGarment_Skirt'][1]
        for hip in (-1, 1):
            pose = posture(hip)
            xs = [move(x, 760, pose)[0] for x in range(120, 500, 40)]
            for a, b in zip(xs, xs[1:]):
                self.assertAlmostEqual(b-a, 40, delta=.2)
            self.assertGreater(abs(move(300, 980, posture(0, lag=1))[0]-300), 3)

    def test_opening_tracks_legs_while_outer_edges_swing(self):
        p = probe(figure(opening=(224, 353)))
        fabric = p.fields['WarpGarment_Skirt'][1]
        for sign in (-1, 1):
            pose = posture(sign, .3, sign)
            for x, y in product((224, 310, 353), (700, 990, 1090)):
                self.assertEqual(fabric(x, y, pose), p.fields['WarpBalance'][1](x, y, pose))
            for x in (40, 560):
                self.assertGreater(sign*(fabric(x, 1090, pose)[0]-x), 3)

    def test_span_length_and_floor_limit_motion(self):
        def edge(edges, hem):
            f = probe(figure(edges, hem=hem)).fields['WarpGarment_Skirt'][1]
            x = edges[1]
            u, v = f(x, hem, posture(0, lag=1))
            return u-x, v-hem
        wide, rise = edge((40, 560), 980)
        self.assertGreater(wide, edge((215, 385), 980)[0])
        self.assertGreater(wide, edge((40, 560), 610)[0])
        slide, contact = edge((40, 560), 1120)
        self.assertTrue(0 < slide < wide)
        self.assertLess(rise, 0)
        self.assertEqual(contact, 0)

    def test_thin_panel_does_not_fold_over_the_slit(self):
        move = probe(figure(opening=(46, 554))).fields['WarpGarment_Skirt'][1]
        for hip, rise, lag in product((-1, 1), repeat=3):
            pose = posture(hip, rise, lag)
            for y in range(480, 1100, 40):
                for x in (*range(40, 46), *range(554, 560)):
                    self.assertGreater(move(x+1, y, pose)[0], move(x, y, pose)[0])

    def test_valid_measurements(self):
        for b in (figure((2, 2)), figure((1, float('nan'))), figure(opening=(40, 350)),
                  figure(opening=(200, 199)), figure(hem=1200), figure(pivot=1100),
                  dict(figure(), cropped=True), dict(figure(), stance=False)):
            with self.assertRaises(ValueError):
                probe(b)
