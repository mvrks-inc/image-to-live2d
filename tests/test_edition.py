#!/usr/bin/env python3
"""Run edition.py against an existing, verified full build without changing it."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

import acting_set
import hand_gestures
import edition
import produce
from edition import check_build, digest, read, require


class ProductionTests(TestCase):
    def test_rebuild_checks_cues_across_export_formats(self):
        baseline = dict(schema=2, numeric=True, features=dict(expressions=['NOLANG_E_happy_01', 'NOLANG_E_sad_01']))
        produce.preserve(dict(expressions=['happy', 'sad']), [baseline])
        with self.assertRaisesRegex(ValueError, 'sad'):
            produce.preserve(dict(expressions=['happy']), [baseline])

    def test_delivery_name(self):
        for name in ('Example-model.zip', 'Example-NoLang.zip'):
            self.assertEqual(edition.delivery_name(Path(name)), 'Example-model.zip')


def exercise(build):
    build = build.resolve()
    source = check_build(build)
    before = digest(source)
    output_name = edition.delivery_name(source)
    with TemporaryDirectory() as tmp:
        def run(name, *args, error=None):
            out = Path(tmp) / name
            cmd = [sys.executable, '-B', str(Path(edition.__file__).resolve()),
                   str(build), '--out', str(out), *args]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if error:
                require(proc.returncode != 0 and not out.exists() and error in proc.stderr,
                        f'Could not confirm the expected rejection reason {error}. {proc.stderr}')
                return
            require(proc.returncode == 0, proc.stdout + proc.stderr)
            check = read(out / 'checks.json')
            require({key for key, value in check.items() if value == 'pending'} == {'visual', 'sdk'},
                    'Only rendering and visual inspection should remain after packaging')
            require(check['source_sha256'] == before and
                    check['package_sha256'] == digest(out / output_name), 'The ZIP and the record do not match')
            with ZipFile(out / output_name) as z:
                model, = (p for p in z.namelist() if p.endswith('.model3.json'))
                doc = json.loads(z.read(model))
                require(doc['Version'] == 3 and not any(key.startswith('Nolang') for key in doc),
                        'The model ZIP has unexpected format metadata')
                require([entry['Name'] for entry in doc['FileReferences']['Expressions']] == check['expressions'],
                        'Expression names must match the selected tags')
            require(not check['axes']['collisions'], 'Speech, expression and motion conflict')
            return check

        first = run('default')
        base_faces = 'happy surprise thinking sad angry excited'.split()
        base_acts = 'wave custom_present point custom_finger_heart'.split()
        reaction_file = acting_set.export(build, Path(tmp)/'acting', allow_empty=True)
        reactions = read(reaction_file) if reaction_file else {'expressions':{},'motions':{}}
        require(first['expressions'] == base_faces + list(reactions['expressions']),
                'The default expressions do not match the supported controls')
        hands = hand_gestures.Gestures(build)
        optional = []
        labels = {'excited':'custom_peace', 'think':'custom_think', 'thumbs_up_wink':'custom_thumbs_up_wink'}
        for cue in hand_gestures.EXTRAS:
            try:
                hands.generate(cue)
            except hand_gestures.Unavailable:
                continue
            optional.append(labels.get(cue, cue))
        require(first['motions'] == base_acts + optional + list(reactions['motions']),
                'The default gestures do not match the supported controls')
        require(list(acting_set.MOTIONS) == list('ABCDEFGHIJKL') and list(acting_set.EXPRESSIONS) == list('ACDEJL'),
                'Check the default reaction catalog')
        require(set(first['declarations'].get('CustomExpressions', {})) == set(reactions['expressions']),
                'The supported held expressions need matching declarations')
        if reactions['motions']:
            repeated = run('requested', '--add-motion', *reactions['motions'])
            require(repeated['motions'] == first['motions'] and repeated['expressions'] == first['expressions'],
                    'Requesting supported reactions must not duplicate or reorder the defaults')
        require(not first['outfit'] and not first['prop'], 'Unexpected outfit or prop')
        custom = first['declarations']['CustomMotions']
        roles = {'custom_present':'speaker', 'custom_finger_heart':'speaker'}
        roles.update({tag:'speaker' if tag=='custom_peace' else 'any'
                      for tag in optional if tag.startswith('custom_')})
        roles.update(dict.fromkeys(reactions['motions'], 'any'))
        require({tag:item['Role'] for tag,item in custom.items()} == roles and
                all(item['Label']['ja'] and item['Description'] for item in custom.values()),
                'Check the default custom declarations and speaker settings')
        base = run('base', '--no-acting-set')
        require(base['expressions']==base_faces and base['motions']==base_acts,
                'Disabling reactions must keep the base actions')
        standard = run('standard', '--tags', 'standard')
        require(not standard['declarations'] and standard['expressions'] == base_faces and
                standard['motions'] == 'wave emphasize point love'.split(),
                'Check the standard tags')
        # In the standard-tag version "emphasize" must be the palm presentation,
        # not the production quick point (emphasize.motion3.json).
        def clips(name):
            with ZipFile(Path(tmp) / name / output_name) as z:
                model, = (p for p in z.namelist() if p.endswith('.model3.json'))
                refs = json.loads(z.read(model))['FileReferences']
                return [z.read(item['File']) for item in refs['Motions']['Motion']]
        initial = clips('default')
        with ZipFile(source) as z:
            model, = (p for p in z.namelist() if p.endswith('.model3.json'))
            original_model = json.loads(z.read(model))
            body = original_model.get('Pointing', original_model.get('NolangBody', {}))
        count = len({frozenset(arm['Params']) for arm in body.get('Arms',[])}) if body.get('Eyes') else 0
        require(len(first['point_samples'])==1+count, 'Not enough finger point references')
        if count==2:
            require(first['point_samples']==[f'motions/{k}.motion3.json' for k in ('point','point_left','point_right')],
                    'Check the order of the finger points of both arms')
        if 'custom_thumbs_up_wink' in optional:
            with ZipFile(Path(tmp)/'default'/output_name) as z:
                model, = (p for p in z.namelist() if p.endswith('.model3.json'))
                entry = json.loads(z.read(model))
                moves = entry['FileReferences']['Motions']['Motion']
                slots = {k:int(i) for side,i,k in (slot.split('/') for slot in read(build/'contract.json')['features']['slots'])
                         if side == hands.body.get('wave_side','L')}
                for tag in ['thumbs_up','custom_thumbs_up_wink']:
                    item, = [m for m in moves if m['Type']==tag]
                    curves = {p['Id']:p['Segments'] for p in json.loads(z.read(item['File']))['Curves']}
                    sign = curves['ParamSign'+hands.body.get('wave_side','L')]
                    require(sign[4::3] == [slots['Fist'],slots['Good'],slots['Fist'],0,0],
                            'Thumbs-up must use the registered fist and thumb')
                    require('ParamMouthOpenY' not in curves, 'Speech must drive the mouth')
        require(clips('base') == clips('standard') and
                len(set(initial)) == len(initial) == len(first['motions'])+count,
                'Switching to standard tags changed the acting, or the same acting is duplicated')
        run('conflict', '--tags', 'standard', '--add-motion', 'emphasize', error='--tags auto')
        previous = Path(tmp) / 'other.json'
        previous.write_text(json.dumps({
            'expressions': base_faces,
            'motions': 'wave nod head_tilt shake_head emphasize love excited'.split()
        }), encoding='utf-8')
        other = run('other', '--selection', str(previous))
        require(other['expressions'] == base_faces and
                other['motions'] == 'wave nod head_tilt shake_head custom_point_brief custom_finger_heart custom_peace'.split()
                and clips('other')[4] not in initial, 'Check that another selection file gives its own 7 motions')
        original = run('original', '--full')
        if 'NolangSchemaVersion' not in original_model:
            require(original['package_sha256'] == before, 'Repacking the production version changed its contents')
        else:
            with ZipFile(source) as old, ZipFile(Path(tmp)/'original'/output_name) as new:
                require(old.namelist() == new.namelist() and
                        all(old.read(k) == new.read(k) for k in old.namelist() if k != model),
                        'Repacking changed the production assets')
                del original_model['NolangSchemaVersion']
                if 'NolangBody' in original_model:
                    original_model['Pointing'] = original_model.pop('NolangBody')
                for entry in original_model['FileReferences']['Expressions']:
                    entry['Name'] = entry['Name'].removeprefix('NOLANG_E_').removesuffix('_01')
                require(json.loads(new.read(model)) == original_model, 'Repacking changed the production settings')
        config = Path(tmp) / 'actions.json'
        config.write_text(json.dumps({
            'expressions': {'custom_shy': {'From': 'embarrassed'}},
            'motions': {'custom_reply': {'From': 'nod', 'Role': 'listener'}}
        }), encoding='utf-8')
        run('bad', '--actions-json', str(config), '--tags', 'standard', error='--tags standard')
        # Add three extra gestures, plus one that is already selected.
        extra = run('extra', '--actions-json', str(config), '--add-motion',
                    'head_tilt', 'custom_point_brief', 'custom_peace', 'custom_finger_heart')
        require(extra['expressions'] == base_faces + ['custom_shy'] and
                extra['motions'] == base_acts + ['head_tilt','custom_point_brief','custom_peace','custom_reply'] and
                extra['declarations']['CustomMotions']['custom_reply']['Role'] == 'listener' and
                extra['declarations']['CustomExpressions']['custom_shy']['Description'],
                'Custom settings, filling in descriptions or adding to the selection failed')
        require(digest(check_build(build)) == before, 'The production version was changed')
        print(source.name, 'checked: first version, standard tags, keeping the production version, custom settings, rejecting invalid combinations')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit('python3 -B tests/test_edition.py work/run/build [other production folders ...]')
    for directory in sys.argv[1:]:
        exercise(Path(directory))
