"""Check reaction timing, supported feature selection and voice-safe exports."""

from argparse import ArgumentParser
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import acting_set
import action_metadata
import edition
import equip_hands
from make_motion import read
from model_package import check_motion
import registration


class ActingSetTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.build = root / 'build'
        self.out = root / 'actions'
        self.export = self.build / 'export'
        self.export.mkdir(parents=True)
        self.bounds = {
            'Param' + name: (-1, 1) for name in (
                'EyeBallX', 'EyeBallY', 'MouthForm', 'MouthSize', 'TongueY',
                'EyeLSmile', 'EyeRSmile', 'LidSlant', 'BrowAngle', 'BrowY',
                'IrisScale', 'PupilSize', 'BodyLift', 'Shrug',
            )
        }
        for name in ('EyeLOpen', 'EyeROpen', 'Cheek', 'MouthOpenY'):
            self.bounds['Param' + name] = (0, 1)
        for direction in 'XYZ':
            self.bounds['ParamAngle' + direction] = (-30, 30)
        self.effects = {
            'ParamEyeShadow': (0, 1), 'ParamEyeDull': (0, 1), 'ParamEyeStar': (0, 1),
            'ParamTears': (0, 1), 'ParamEarR': (-15, 15), 'ParamEarL': (-15, 15),
        }
        model = dict(FileReferences=dict(DisplayInfo='rig.cdi3.json'), Groups=[
            dict(Name='LipSync', Ids=['ParamMouthOpenY']),
            dict(Name='LipSyncConflictParameters', Ids=['ParamTongueY']),
            dict(Name='EyeBlink', Ids=['ParamEyeLOpen', 'ParamEyeROpen']),
        ])
        (self.export / 'rig.model3.json').write_text(json.dumps(model), encoding='utf-8')

    def write_rig(self):
        cdi = dict(Parameters=[dict(Id=k) for k in self.bounds])
        rig = dict(parameters=[dict(id=k, minimum=lo, maximum=hi) for k, (lo, hi) in self.bounds.items()])
        (self.export / 'rig.cdi3.json').write_text(json.dumps(cdi), encoding='utf-8')
        (self.build / 'ranges.json').write_text(json.dumps(rig), encoding='utf-8')

    def write_full_rig(self):
        self.bounds.update(self.effects)
        self.bounds.update(ParamBodyAngleX=(-30, 30), ParamCheekPuffL=(0, 1), ParamCheekPuffR=(0, 1),
                           ParamEyeLLower=(-1, 1), ParamEyeRLower=(-1, 1), ParamBreath=(-1, 1),
                           ParamBrowAsymmetry=(-1, 1), ParamEyeLight=(0, 1))
        self.write_rig()

    def prepare(self, *options, selection=None, full=False):
        parser = ArgumentParser()
        edition.motion_options(parser)
        parser.add_argument('--add-expression', nargs='+', action='extend', default=[])
        args = parser.parse_args(options)
        args.full = full
        args.selection = selection
        return edition.prepare_actions(self.build, self.out, selection, args)

    def checked_keys(self, path, clip, *, neutral=False):
        """Read frame numbers from the exported Cubism curves, including range checks on Bézier handles."""
        notes = set()
        ids = check_motion(clip, path.name, notes)
        self.assertFalse(notes)
        self.assertFalse(ids & {'ParamMouthOpenY', 'ParamTongueY'})
        self.assertFalse(clip['Meta']['Loop'])
        self.assertEqual(clip['Meta']['Duration'], 3.6)
        self.assertEqual(clip['Meta']['Fps'], 30)
        keys = {}
        for curve in clip['Curves']:
            axis, s = curve['Id'], curve['Segments']
            with self.subTest(clip=path.name, axis=axis):
                self.assertEqual((s[0], s[-2]), (0, 3.6))
                self.assertEqual(s[1], s[-1])
                if neutral:
                    self.assertEqual(s[-1], 1 if axis in {'ParamEyeLOpen', 'ParamEyeROpen'} else 0)
                self.assertEqual(set(s[2::7]), {1})
                lo, hi = self.bounds[axis]
                self.assertTrue(all(lo <= v <= hi for v in s[1::7] + s[4::7] + s[6::7]))
            keys[axis] = {round(t * 30): y for t, y in zip(s[::7], s[1::7], strict=True)}
        return keys

    def test_requiring_supported_defaults_does_not_duplicate_them(self):
        self.write_rig()
        with redirect_stderr(StringIO()):
            table, faces, motions = self.prepare('--add-motion', 'custom_head_sway', 'custom_wink')
        self.assertEqual(faces, [])
        self.assertEqual(motions, ['custom_double_take', 'custom_sulk', 'custom_head_sway', 'custom_wink'])
        for tag in motions:
            path = table['motions'][tag][2]
            clip = json.loads(registration.import_clip(path, 'motions', self.bounds))
            ids = check_motion(clip, path.name, set())
            self.assertTrue({'ParamEyeLOpen', 'ParamEyeROpen'} <= ids)
            self.assertFalse(ids & {'ParamMouthOpenY', 'ParamTongueY'})

    def test_exact_choices_without_automatic_reactions(self):
        self.bounds.update(self.effects)
        self.write_rig()
        table, faces, motions = self.prepare('--no-acting-set', '--add-motion', 'custom_wink',
                                             '--add-motion', 'custom_shadow_smile')
        self.assertEqual(motions, ['custom_wink', 'custom_shadow_smile'])
        self.assertEqual(faces, [])
        self.assertNotIn('custom_eye_shadow', table['expressions'])
        self.out = self.out.parent / 'selected'
        selected = dict(expressions=['custom_eye_shadow'], motions=['custom_head_sway'])
        table, faces, motions = self.prepare(selection=selected)
        self.assertEqual((faces, motions), ([], []))
        self.assertTrue(table['motions']['custom_head_sway'][2].is_file())
        self.assertTrue(table['expressions']['custom_eye_shadow'][2].is_file())
        self.assertNotIn('custom_shadow_smile', table['motions'])
        self.out = self.out.parent / 'full'
        _, faces, motions = self.prepare('--add-motion', 'custom_wink', full=True)
        self.assertEqual((faces, motions), ([], ['custom_wink']))

    def test_register_all_supported_reactions_by_default(self):
        self.write_full_rig()
        (self.build / 'contract.json').write_text(json.dumps(dict(ranges=self.bounds)))
        stage = self.out.parent / 'stage'
        (stage / 'motions').mkdir(parents=True)
        (stage / 'expressions').mkdir()
        refs = dict(Expressions=[dict(Name='happy')],
                    Motions=dict(Idle=[dict(Type='L'), dict(Type='S')], Motion=[dict(Type='wave')]))
        (stage / 'rig.model3.json').write_text(json.dumps(dict(FileReferences=refs)))
        table, faces, motions = self.prepare()
        selected = dict(expressions=['happy'], motions=['wave'])
        (expressions, gestures), model = edition.select(self.build, stage, selected, faces, motions, table)
        self.assertEqual(expressions, ['happy', *[v[0] for v in acting_set.EXPRESSIONS.values()]])
        self.assertEqual(gestures, ['wave', *[v[0] for v in acting_set.MOTIONS.values()]])
        self.assertEqual((len(faces), len(motions)), (6, 12))
        self.assertEqual(set(model['CustomExpressions']), set(expressions[1:]))
        self.assertEqual(set(model['CustomMotions']), set(gestures[1:]))
        self.assertEqual([e['Name'] for e in model['FileReferences']['Expressions']], expressions)
        self.assertNotIn('nolang', json.dumps(model).lower())
        clips = []
        for tag in motions:
            path = stage / 'motions' / f'{tag}.motion3.json'
            axes = check_motion(read(path), path.name, set())
            clips.append(('Motion', dict(Type=tag, File=path.name), axes))
        held = {param['Id'] for tag in faces
                for param in read(stage / 'expressions' / f'{tag}.exp3.json')['Parameters']}
        report = edition.check_axes({'ParamMouthOpenY', 'ParamTongueY'}, held, clips)
        self.assertFalse(report['collisions'])

    def test_sway_wink_stun_laugh_and_puff_timing(self):
        self.write_full_rig()
        actions = read(acting_set.export(self.build, self.out, list('HIJKL')))
        keys = {}
        for tag, spec in actions['motions'].items():
            path = self.out / spec['File']
            keys[tag] = self.checked_keys(path, read(path), neutral=True)

        sway = keys['custom_head_sway']
        tilt, gaze = sway['ParamAngleZ'], sway['ParamEyeBallX']
        self.assertEqual((min(gaze, key=gaze.get), max(tilt, key=tilt.get)), (13, 21))
        self.assertEqual((max(gaze, key=gaze.get), min(tilt, key=tilt.get)), (39, 49))

        wink = keys['custom_wink']
        left, right = wink['ParamEyeLOpen'], wink['ParamEyeROpen']
        self.assertEqual((left[32], left[66], left[71]), (0, 0, 1))
        self.assertTrue(all(right[t] >= .9 for t in (31, 36, 58, 71)))
        self.assertGreater(wink['ParamEyeLSmile'][32], wink['ParamEyeRSmile'][40])
        for eye in (left, right):
            self.assertEqual((eye[83], eye[92], eye[97]), (0, 0, 1))

        stunned = keys['custom_stunned']
        shadow, iris = stunned['ParamEyeShadow'], stunned['ParamIrisScale']
        self.assertEqual((iris[17], iris[65], iris[97]), (-1, -1, 0))
        self.assertEqual((shadow[15], shadow[19], shadow[72], shadow[82]), (0, 1, 1, 0))
        self.assertGreater(stunned['ParamAngleY'][20], 10)
        self.assertLess(stunned['ParamAngleY'][78], -10)

        laugh = keys['custom_laugh_sway']
        head, body = laugh['ParamAngleX'], laugh['ParamBodyAngleX']
        self.assertEqual((min(head, key=head.get), min(body, key=body.get)), (31, 32))
        self.assertEqual((max(head, key=head.get), max(body, key=body.get)), (61, 62))
        for side in 'LR':
            eye = laugh[f'ParamEye{side}Open']
            self.assertEqual((eye[18], eye[66], eye[75], eye[82]), (0, 0, 0, 0))
            self.assertTrue(0 < eye[71] < .4)

        puff = keys['custom_cheek_puff']
        left, right = puff['ParamCheekPuffL'], puff['ParamCheekPuffR']
        self.assertEqual((right[28], left[32], right[43]), (1, 1, 1))
        self.assertTrue(right[57] < .1 and left[52] == left[64] == 1)
        self.assertEqual((right[71], left[72]), (0, 0))
        self.assertLess(puff['ParamMouthForm'][60], 0)
        self.assertGreater(puff['ParamMouthForm'][79], 0)

    def test_reactions_yield_active_controls_to_speech(self):
        self.write_full_rig()
        model = self.export / 'rig.model3.json'
        spec = read(model)
        groups = {group['Name']: group['Ids'] for group in spec['Groups']}
        groups['LipSync'].append('ParamMouthSize')
        groups['LipSyncConflictParameters'].append('ParamCheek')
        model.write_text(json.dumps(spec))
        actions = read(acting_set.export(self.build, self.out))
        blocked = set(groups['LipSync'] + groups['LipSyncConflictParameters'])
        for tag, action in actions['motions'].items():
            with self.subTest(tag=tag):
                axes = {c['Id'] for c in read(self.out / action['File'])['Curves']}
                if tag in ('custom_wink', 'custom_cheek_puff'):
                    self.assertIn('ParamMouthForm', axes)
                self.assertFalse(axes & blocked)
        for action in actions['expressions'].values():
            axes = {p['Id'] for p in read(self.out / action['File'])['Parameters']}
            self.assertFalse(axes & blocked)

    def test_explicit_holds_can_be_registered_without_their_gestures(self):
        self.write_full_rig()
        selected = ['custom_stunned_eyes', 'custom_puffed_cheeks']
        table, faces, motions = self.prepare('--no-acting-set', '--add-expression', *selected)
        self.assertEqual(faces, selected)
        self.assertEqual(motions, [])
        self.assertFalse({'custom_stunned', 'custom_cheek_puff'} & table['motions'].keys())
        values = {}
        for tag in selected:
            path = table['expressions'][tag][2]
            clip = json.loads(registration.import_clip(path, 'expressions', self.bounds))
            values[tag] = {p['Id']:p['Value'] for p in clip['Parameters']}
            self.assertFalse(set(values[tag]) & {'ParamEyeLOpen', 'ParamEyeROpen', 'ParamEyeBallX', 'ParamEyeBallY'})
            self.assertFalse(any(k.startswith(('ParamAngle', 'ParamBody')) for k in values[tag]))
        stunned, puffed = (values[tag] for tag in selected)
        self.assertEqual((stunned['ParamEyeShadow'], stunned['ParamIrisScale']), (1, -1))
        self.assertEqual((puffed['ParamCheekPuffL'], puffed['ParamCheekPuffR']), (1, 1))
        paired = read(acting_set.export(self.build, self.out.parent / 'paired', ['J', 'L']))
        self.assertEqual(set(paired['expressions']), set(selected))
        self.assertEqual(set(paired['motions']), {'custom_stunned', 'custom_cheek_puff'})

    def test_import_named_actions_without_descriptions(self):
        self.write_full_rig()
        config = acting_set.export(self.build, self.out, ['A'])
        sources = read(config)
        clips = {kind: next(iter(items.values())) for kind, items in sources.items()}
        # An expression and a motion may share a name in their separate lists.
        settings = {kind: {'shade_2': dict(File=item['File'], Label=item['Label'])}
                    for kind, item in clips.items()}
        settings['motions']['greeting'] = {'From': 'wave'}
        config.write_text(json.dumps(settings))
        table, faces, motions = self.prepare('--actions-json', str(config))
        (self.build / 'contract.json').write_text(json.dumps(dict(ranges=self.bounds)))
        stage = self.out.parent / 'stage'
        (stage / 'motions').mkdir(parents=True)
        (stage / 'expressions').mkdir()
        refs = dict(Expressions=[dict(Name='happy')], Motions=dict(
            Idle=[dict(Type='L'), dict(Type='S')], Motion=[dict(Type='wave', File='wave.motion3.json')]))
        (stage / 'rig.model3.json').write_text(json.dumps(dict(FileReferences=refs)))
        tags, model = edition.select(self.build, stage, None, faces, motions, table)
        self.assertEqual(tags, [['happy', 'shade_2'], ['greeting', 'shade_2']])
        output = model['FileReferences']
        for kind, entry in [('expressions', output['Expressions'][1]), ('motions', output['Motions']['Motion'][1])]:
            self.assertEqual(read(stage / entry['File']), read(self.out / clips[kind]['File']))
            self.assertEqual(model[registration.KINDS[kind]]['shade_2'], {'Label': clips[kind]['Label']})

    def test_custom_files_and_aliases_cannot_hide_existing_cues(self):
        config = self.out.parent / 'actions.json'
        for kind, tag, source, filename in [('expressions', 'happy', 'sad', 'face.exp3.json'),
                                           ('motions', 'wave', 'nod', 'move.motion3.json'),
                                           ('motions', 'present', 'nod', 'move.motion3.json')]:
            for rule in ({'From': source}, {'File': filename, 'Label': {'en': 'New'}}):
                config.write_text(json.dumps({kind: {tag: rule}}))
                with self.subTest(kind=kind, tag=tag, rule=rule), self.assertRaisesRegex(ValueError, tag + '.*in use'):
                    self.prepare('--actions-json', str(config))

    def test_supplied_alias_precedes_named_reaction(self):
        del self.bounds['ParamMouthForm']
        self.write_rig()
        config = self.out.parent / 'supplied.json'
        config.write_text(json.dumps({'motions': {'custom_wink': {'From': 'nod', 'Role': 'listener'}}}))
        table, faces, motions = self.prepare('--actions-json', str(config), '--add-motion',
                                             'custom_wink', 'custom_head_sway')
        self.assertEqual((faces, motions), ([], ['nod', 'custom_head_sway']))
        self.assertEqual(table['motions']['nod'][0], 'custom_wink')
        self.assertNotIn('custom_wink', table['motions'])
        self.assertTrue(table['motions']['custom_head_sway'][2].is_file())

    def test_requested_reactions_explain_missing_controls_and_tag_conflicts(self):
        self.write_rig()
        with self.assertRaisesRegex(ValueError, '--tags standard'):
            self.prepare('--tags', 'standard', '--add-motion', 'custom_wink')
        with redirect_stderr(StringIO()), self.assertRaisesRegex(ValueError, 'custom_stunned.*ParamEyeShadow'):
            self.prepare('--add-motion', 'custom_head_sway', 'custom_stunned')
        del self.bounds['ParamEyeROpen']
        self.write_rig()
        with self.assertRaisesRegex(ValueError, 'custom_wink.*ParamEyeROpen'):
            self.prepare('--no-acting-set', '--add-motion', 'custom_wink')
        self.assertFalse(self.out.exists())

    def test_default_catalog_and_hands(self):
        output = StringIO()
        with patch('sys.argv', ['edition.py', '--list']), redirect_stdout(output):
            edition.main()
        menu = json.loads(output.getvalue())
        reactions = menu['default reactions when supported']
        self.assertEqual(list(reactions), list('ABCDEFGHIJKL'))
        self.assertEqual([k for k,v in reactions.items() if v['expression']], list('ACDEJL'))
        self.assertEqual(reactions['J']['expression'], 'custom_stunned_eyes')
        self.assertEqual(reactions['L']['expression'], 'custom_puffed_cheeks')
        self.assertEqual(reactions['H']['motion'], 'custom_head_sway')
        self.assertIn('ParamMouthForm', reactions['I']['requires'])
        self.assertTrue({'think', 'shake_head', 'fist_pump'} <= menu['added motions'].keys())
        cfg, library = {'body': {}}, read(equip_hands.DEFAULT / 'poses.json')['library']
        tags = [spec['motion'] for spec in reactions.values()]
        self.assertEqual(equip_hands.select_hands(cfg, library, add_motion=tags),
                         equip_hands.select_hands(cfg, library))
        with self.assertRaisesRegex(ValueError, '--tags standard'):
            equip_hands.select_hands(cfg, library, add_motion=tags, tags='standard')

    def test_action_metadata_in_local_models(self):
        # Long labels and large libraries still need valid IDs and structured entries.
        settings = {f"custom_{'a'*58}_{i}": dict(File=f"{i}.motion3.json",
                    Label={"en": "A"*41}, Description="B"*201) for i in range(33)}
        table = registration.rules({"motions": settings}, self.build)
        self.assertEqual(set(table["motions"]), set(settings))
        for bad in ({"Role": "invalid"}, {"Label": {}}, {"Description": "a\nb"}, {"Extra": 1}):
            entry = {**next(iter(settings.values())), **bad}
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                registration.rules({"motions": {"custom_test": entry}}, self.build)
        with self.assertRaises(ValueError):
            registration.rules({"motions": {"custom_../test": next(iter(settings.values()))}}, self.build)

    def test_expression_ids_preserve_user_names_and_custom_suffixes(self):
        for name, expected in (("NOLANG_E_happy_01", "happy"),
                               ("NOLANG_E_custom_shy_01", "custom_shy_01"),
                               ("Smile_01", "Smile_01")):
            self.assertEqual(action_metadata.expression_id(name), expected)

    def test_export_for_registration(self):
        self.write_full_rig()
        actions = acting_set.export(self.build, self.out)
        table, faces, motions = registration.prepare(actions, False, [], [])
        self.assertEqual(set(faces), {'custom_eye_shadow', 'custom_dull_eyes', 'custom_star_eyes', 'custom_tears',
                                      'custom_stunned_eyes', 'custom_puffed_cheeks'})
        self.assertEqual(set(motions), acting_set.MOTION_TAGS)
        self.assertEqual(len(motions), 12)
        for kind, entries in table.items():
            for tag, (_, _, path) in entries.items():
                with self.subTest(tag=tag):
                    clip = json.loads(registration.import_clip(path, kind, self.bounds))
                    if kind == 'expressions':
                        ids = {p['Id'] for p in clip['Parameters']}
                        self.assertFalse(ids & {'ParamEyeLOpen', 'ParamEyeROpen', 'ParamEyeBallX', 'ParamEyeBallY'})
                        self.assertFalse(any(k.startswith(('ParamAngle', 'ParamBody')) for k in ids))
                        self.assertFalse(ids & {'ParamMouthOpenY', 'ParamTongueY'})
                    else:
                        self.checked_keys(path, clip)

    def test_blink_and_ear_timing(self):
        self.bounds.update(self.effects)
        self.write_rig()
        actions = read(acting_set.export(self.build, self.out, ['A', 'G']))
        self.assertEqual(set(actions['motions']), {'custom_shadow_smile', 'custom_ear_flick'})
        self.assertEqual(set(actions['expressions']), {'custom_eye_shadow'})

        def keys(tag, axis):
            doc = read(self.out / actions['motions'][tag]['File'])
            curve, = (c for c in doc['Curves'] if c['Id'] == axis)
            s = curve['Segments']
            return {round(t * 30): y for t, y in zip(s[::7], s[1::7], strict=True)}

        shadow = keys('custom_shadow_smile', 'ParamEyeShadow')
        blink = keys('custom_shadow_smile', 'ParamEyeLOpen')
        self.assertEqual((shadow[21], shadow[27], shadow[55], shadow[64]), (0, 1, 1, 0))
        self.assertEqual((blink[52], blink[68], blink[73]), (0, 0, 1))
        right = keys('custom_ear_flick', 'ParamEarR')
        left = keys('custom_ear_flick', 'ParamEarL')
        self.assertEqual((max(right, key=right.get), max(left, key=left.get)), (31, 33))
        self.assertTrue(0 < right[50] < right[31] and 0 < left[53] < left[33])

    def test_empty_default_set_leaves_no_files(self):
        del self.bounds['ParamEyeLOpen']
        self.write_rig()
        with redirect_stderr(StringIO()):
            self.assertIsNone(acting_set.export(self.build, self.out, allow_empty=True))
            with self.assertRaisesRegex(ValueError, 'No supported reactions'):
                acting_set.export(self.build, self.out)
            with self.assertRaisesRegex(ValueError, 'ParamEyeLOpen'):
                acting_set.export(self.build, self.out, ['B'], allow_empty=True)
        self.assertFalse(self.out.exists())

    def test_partial_rig_and_explicit_selection(self):
        self.bounds['ParamEarL'] = (-15, 15)
        self.bounds['ParamMouthForm'] = (-.4, .4)
        self.write_rig()
        with self.assertRaisesRegex(ValueError, 'ParamEarR'):
            acting_set.export(self.build, self.out, ['B', 'G'])
        self.assertFalse(self.out.exists())
        with redirect_stderr(StringIO()):
            actions = read(acting_set.export(self.build, self.out))
        self.assertFalse(actions['expressions'])
        self.assertEqual(set(actions['motions']), {'custom_double_take', 'custom_sulk', 'custom_head_sway', 'custom_wink'})
        with self.assertRaises(FileExistsError):
            acting_set.export(self.build, self.out, ['B'])


if __name__ == '__main__':
    unittest.main()
