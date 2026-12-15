"""Check hand timing, mirrored controls and speech-safe Cubism gestures."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from gesture_tracks import TRACKS
from edition import check_axes, select
from registration import prepare
import hand_gestures as gestures
from model_package import check_motion
from rigpack import pieces


SHAPES = ('Good', 'Peace', 'Side', 'Mini', 'Chin', 'Point', 'Fist', 'Palm')


def arm(side):
    x = 344 if side == 'L' else 296
    shape = dict(width=10, wrist=[0, 0],
                 bones=[[i, 10, i, 16, i, 23, i, 30, 1] for i in range(-2, 3)])
    names = SHAPES if side == 'L' else SHAPES[::-1]
    a = dict(shoulder=[x, 250], elbow=[x, 310], wrist=[x, 380], tip=[x, 410],
             width=10, direction=0, mirror=1 if side == 'L' else -1,
             variants={name: name + side for name in names}, library=dict.fromkeys(names, shape))
    a['fingers'] = pieces.geometry(a, 'Palm')[0]
    return a


class HandGestureTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / 'export').mkdir()
        body = dict(head=[320, 155, 120, 120], shoulder=[320, 250], waist=[320, 420],
                    neck=dict(jaw=[320, 194]), arms={s: arm(s) for s in 'LR'})
        ranges = {name: (-1, 1, 0) for name in (
            'EyeLight', 'EyeBallX', 'EyeBallY', 'MouthSize', 'BrowAsymmetry', 'BodyLift', 'Breath',
            'BustX', 'BustY', 'MouthOpenY', 'MouthForm', 'TongueY')}
        ranges.update({'Angle' + axis: (-30, 30, 0) for axis in 'XYZ'})
        for side in 'LR':
            for joint, limit in [('Arm', 80), ('Elbow', 150), ('Wrist', 60), ('Depth', .12)]:
                ranges[joint + side] = (-limit, limit, 0)
            ranges['Sign' + side] = (0, len(SHAPES), 0)
            ranges['Foreshorten' + side] = (0, .5, 0)
            ranges['Eye' + side + 'Open'] = (0, 1, .95)
        parameters = [dict(id='Param' + name, minimum=lo, maximum=hi, default=neutral)
                      for name, (lo, hi, neutral) in ranges.items()]
        groups = [dict(Name='LipSync', Ids=['ParamTongueY']),
                  dict(Name='LipSyncConflictParameters', Ids=['ParamMouthSize'])]
        files = {
            'project.json': dict(body=body),
            'markers.json': dict(canvas=[640, 640]),
            'ranges.json': dict(parameters=parameters),
            'export/rig.cdi3.json': dict(Parameters=[dict(Id=p['id']) for p in parameters]),
            'export/rig.model3.json': dict(FileReferences=dict(DisplayInfo='rig.cdi3.json'), Groups=groups),
        }
        for name, data in files.items():
            (root / name).write_text(json.dumps(data), encoding='utf-8')
        self.rig = gestures.Gestures(root)

    def test_hand_order_and_duration(self):
        expected = {
            'wave': (76, ['Side', 'Palm', 'Side']), 'point': (86, ['Point']),
            'love': (80, ['Mini']), 'excited': (84, ['Peace']),
            'thumbs_up': (69, ['Fist', 'Good', 'Fist']), 'fist_pump': (74, ['Fist']),
            'think': (87, ['Chin']), 'thumbs_up_wink': (69, ['Fist', 'Good', 'Fist']),
        }
        self.assertEqual(set(TRACKS), set(expected))
        for tag, (frames, names) in expected.items():
            with self.subTest(tag=tag):
                count, tracks = TRACKS[tag]
                self.assertEqual(count, frames)
                self.assertEqual([v for _, v in tracks['SignL']], names + [None])
                self.assertEqual(gestures.drawings(tag), set(names))
                self.assertNotIn('MouthOpenY', tracks)
                for keys in tracks.values():
                    times = [t for t, _ in keys]
                    self.assertEqual(times, sorted(set(times)))
                    self.assertTrue(all(type(t) is int and 0 < t < frames for t in times))

    def test_exports_return_to_rig_defaults_and_respect_limits(self):
        self.assertFalse({'ParamMouthOpenY', 'ParamTongueY', 'ParamMouthSize'} & self.rig.params.keys())
        for tag, (frames, _) in TRACKS.items():
            with self.subTest(tag=tag):
                clip, face = self.rig.generate(tag)
                notes = set()
                ids = check_motion(clip, tag, notes)
                self.assertFalse(notes)
                self.assertEqual(clip['Meta']['Fps'], 30)
                self.assertAlmostEqual(clip['Meta']['Duration'], frames / 30)
                self.assertTrue({'ParamEyeLOpen', 'ParamEyeROpen', 'ParamMouthForm'} <= face <= ids)
                self.assertFalse(ids & {'ParamMouthOpenY', 'ParamMouthSize', 'ParamTongueY',
                                        'ParamBustX', 'ParamBustY', 'ParamJoy', 'ParamCheek'})
                for curve in clip['Curves']:
                    axis, data = curve['Id'], curve['Segments']
                    lo, hi, neutral = self.rig.params[axis]
                    self.assertEqual((data[0], data[1], data[-1]), (0, neutral, neutral), axis)
                    self.assertAlmostEqual(data[-2], frames / 30)
                    step = axis.startswith('ParamSign')
                    stride = 3 if step else 7
                    self.assertEqual(set(data[2::stride]), {2 if step else 1})
                    for start in range(2, len(data), stride):
                        self.assertTrue(all(lo <= y <= hi for y in data[start+2:start+stride:2]), axis)

    def test_drawing_numbers_and_half_frame_switches(self):
        for side, fist, good in [('L', 7, 1), ('R', 2, 8)]:
            self.rig.body['wave_side'] = side
            for tag in ('thumbs_up', 'thumbs_up_wink'):
                with self.subTest(side=side, tag=tag):
                    clip, _ = self.rig.generate(tag)
                    selector, = [c for c in clip['Curves'] if c['Id'].startswith('ParamSign')]
                    self.assertEqual(selector['Id'], 'ParamSign' + side)
                    self.assertEqual((selector['FadeInTime'], selector['FadeOutTime']), (0, 0))
                    data = selector['Segments']
                    self.assertEqual(data[1::3], [0, fist, good, fist, 0, 0])
                    self.assertEqual(data[::3], [f / 30 for f in (0, 6.5, 22.5, 49.5, 58.5, 69)])

    def test_explicit_addition_preserves_full_production_and_lip_sync(self):
        root = self.rig.rig.parent
        (root / 'contract.json').write_text('{"ranges": {}}')
        stage = root / 'stage'
        (stage / 'motions').mkdir(parents=True)
        wave = dict(Type='wave', File='motions/wave.motion3.json')
        refs = dict(Expressions=[dict(Name='NOLANG_E_happy_01')],
                    Motions=dict(Idle=[dict(Type='S'), dict(Type='L')], Motion=[wave]))
        body = {'Eyes': ['EyeL', 'EyeR']}
        (stage / 'a.model3.json').write_text(json.dumps(dict(Version=3, NolangSchemaVersion=1,
                                                            NolangBody=body, FileReferences=refs)))
        tag = 'custom_thumbs_up_wink'
        table, faces, motions = prepare(None, True, [], [tag])
        shared = {}
        (_, tags), model = select(root, stage, None, faces, motions, table, hand_controls=shared)
        self.assertEqual(tags, ['wave', tag])
        self.assertNotIn('nolang', json.dumps(model).lower())
        self.assertEqual(model['FileReferences']['Expressions'], [dict(Name='happy')])
        self.assertEqual(model['Pointing'], body)
        self.assertIn(tag, model['CustomMotions'])
        old, added = model['FileReferences']['Motions']['Motion']
        self.assertEqual(old, wave)
        self.assertEqual(added['Type'], tag)
        self.assertEqual(set(shared), {added['File']})
        axes = {c['Id'] for c in json.loads((stage / added['File']).read_text())['Curves']}
        clips = [('Motion', added, axes)]
        check_axes({'ParamMouthOpenY'}, {'ParamMouthForm'}, clips, shared)
        for lip, held in [('ParamMouthForm', 'ParamMouthForm'), ('ParamMouthOpenY', 'ParamAngleX')]:
            with self.assertRaises(ValueError):
                check_axes({lip}, {held}, clips, shared)
        with self.assertRaises(ValueError):
            check_axes(set(), {'ParamMouthForm'}, [('Motion', wave, axes)], shared)

    def test_mirrored_wink_and_projection_units(self):
        def sample(side, direction):
            arm_data = self.rig.body['arms'][side]
            keys = gestures._keys('thumbs_up_wink', side, arm_data, direction, self.rig.params, {})
            return [dict(row) for row in gestures._rows(keys, 69)]

        left, right = sample('L', 1), sample('R', -1)
        for a, b in zip(left, right, strict=True):
            for axis in ('Arm', 'Elbow', 'Wrist'):
                self.assertAlmostEqual(a['Param' + axis + 'L'], -b['Param' + axis + 'R'])
            for axis in ('AngleX', 'AngleZ', 'EyeBallX', 'BrowAsymmetry'):
                self.assertAlmostEqual(a['Param' + axis], -b['Param' + axis])
            for axis in ('AngleY', 'EyeBallY', 'EyeLight'):
                self.assertAlmostEqual(a['Param' + axis], b['Param' + axis])
        self.assertAlmostEqual(right[26]['ParamEyeLight'], .84)
        self.assertEqual((left[35]['ParamEyeLOpen'], right[35]['ParamEyeROpen']), (0, 0))
        self.assertGreater(right[35]['ParamEyeLOpen'], .8)
        self.assertAlmostEqual(left[10]['ParamForeshortenL'], .34)
        self.assertAlmostEqual(right[10]['ParamDepthR'], -.10)
        self.assertEqual(gestures._axis('WristL', 'R', 1), ('ParamWristR', 1))

    def test_projection_units_and_selector_range(self):
        arm_data = self.rig.body['arms']['L']
        arm_data['projection_unit'] = 100
        params = dict(self.rig.params, ParamDepthL=(-12, 12, 0), ParamForeshortenL=(0, 50, 0))
        keys = gestures._keys('thumbs_up', 'L', arm_data, 1, params, {})
        self.assertEqual(dict(keys['ParamDepthL'])[10], -10)
        self.assertEqual(dict(keys['ParamForeshortenL'])[10], 34)
        params['ParamSignL'] = (0, 6, 0)
        with self.assertRaisesRegex(ValueError, 'selector'):
            gestures._keys('thumbs_up', 'L', arm_data, 1, params, {})

    def test_point_limits_and_unavailable_controls(self):
        arm_data = self.rig.body['arms']['R']
        arm_data['point_limits'] = {'wrist': [-11, 14]}
        clip, _ = self.rig.generate('point', point_side='R')
        wrist, = [c['Segments'] for c in clip['Curves'] if c['Id'] == 'ParamWristR']
        self.assertEqual(min(wrist[1::7]), -11)
        del arm_data['library']['Point']
        with self.assertRaisesRegex(gestures.Unavailable, 'Point'):
            self.rig.generate('point', point_side='R')
        del self.rig.body['neck']['jaw']
        with self.assertRaisesRegex(gestures.Unavailable, 'jaw'):
            self.rig.generate('think')
        del self.rig.params['ParamElbowL']
        with self.assertRaisesRegex(gestures.Unavailable, 'ParamElbowL'):
            self.rig.generate('wave')

    def test_chin_projects_both_arms_with_one_smooth_bend(self):
        from math import dist
        from rigpack import encore, target, whole

        def sample(side, unit):
            body = self.rig.body
            body['neck']['jaw'] = [320, 208]
            arm_data = body['arms'][side]
            direction = whole.arm_side(arm_data, body)
            arm_data['projection_unit'] = unit
            params = self.rig.params.copy()
            for name, low, high in [('Depth', -.12, .12), ('Foreshorten', 0, .5),
                                    ('UpperShorten', 0, .55), ('UpperIn', 0, .60)]:
                params['Param'+name+side] = (low*unit, high*unit, 0)
            curves = gestures._keys('think', side, arm_data, direction, params, {})
            hold = gestures._rows(curves, 87)[33]
            gestures._chin(body, arm_data, side, direction, curves, hold, params)
            rows = gestures._rows(curves, 87)
            encore._check_hand(body, side, arm_data, rows, self.rig.canvas)
            tip = pieces.geometry(arm_data, 'Chin')[0]['Index']['tip']
            positions = []
            for frame, row in enumerate(rows):
                joints = {k: row[whole.axis(k, side)] for k in whole.AXES}
                joints['upper_shorten'] = row['ParamUpperShorten'+side]/unit
                joints['upper_turn'] = direction*row['ParamUpperIn'+side]/unit
                joints['shorten'] = row['ParamForeshorten'+side]/unit
                self.assertLessEqual(direction*joints['elbow'], 0)
                at = target.forward(arm_data, joints, anchor=whole.anchor(body, arm_data, row),
                                    finger=tip, depth=joints['depth']/unit)
                if 28 <= frame <= 57:
                    self.assertLess(dist(at, body['neck']['jaw']), .05*body['head'][2])
                positions.append(at)
            for pid in target.upper_axes(side):
                self.assertGreater(rows[33][pid], 0)
                self.assertEqual((rows[0][pid], rows[-1][pid]), (0, 0))
            self.assertLess(dist(positions[27], positions[28]), 1)
            self.assertLess(dist(positions[57], positions[58]), 1)
            return positions

        for left, right in zip(sample('L', 100), sample('R', 1), strict=True):
            self.assertAlmostEqual(left[0]+right[0], 640)
            self.assertAlmostEqual(left[1], right[1])

    def test_reject_crossing_even_between_poses_and_without_chin(self):
        from rigpack import encore
        for side, direction in [('L', 1), ('R', -1)]:
            body = self.rig.body
            a = body['arms'][side]
            curves = gestures._keys('wave', side, a, direction, self.rig.params, {})
            rows = gestures._rows(curves, 76)
            rows[4]['ParamArm'+side] = 80*direction
            with self.assertRaisesRegex(ValueError, 'F4 .*elbow crosses'):
                encore._check_hand(body, side, a, rows, self.rig.canvas)

    def test_keep_authored_chin_motion_when_it_already_fits(self):
        from copy import deepcopy
        from rigpack import target, whole
        body = self.rig.body
        a = body['arms']['L']
        curves = gestures._keys('think', 'L', a, 1, self.rig.params, {})
        original = deepcopy(curves)
        row = gestures._rows(curves, 87)[33]
        tip = pieces.geometry(a, 'Chin')[0]['Index']['tip']
        joints = [row[whole.axis(k, 'L')] for k in whole.AXES[:3]]
        body['neck']['jaw'] = target.forward(a, joints, anchor=whole.anchor(body, a, row),
                                             finger=tip, depth=row['ParamDepthL'])
        gestures._chin(body, a, 'L', 1, curves, row, self.rig.params)
        self.assertEqual(original, curves)

    def test_unreachable_face_does_not_force_contact(self):
        self.rig.body['neck']['jaw'] = [320, 20]
        with self.assertRaisesRegex(gestures.Unavailable, 'cannot reach'):
            self.rig.generate('think')
