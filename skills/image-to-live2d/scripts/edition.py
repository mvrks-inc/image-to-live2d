#!/usr/bin/env python3
"""Make a model ZIP with only the chosen items from a measured and inspected production version (build/ of produce.py)."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, BadZipFile

from make_motion import read
from action_metadata import expression_id
from model_package import formatted, require
from point_check import pointing
import registration
import hand_gestures
from rigpack import encore, props, wardrobe, extra_faces, whole, point_axis

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent/'assets/selection.json'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def delivery_name(source):
    if source.name.endswith('-NoLang.zip'):
        return source.name.removesuffix('-NoLang.zip') + '-model.zip'
    return source.name


def check_build(build):
    contract = read(build/'contract.json')
    require(contract.get('numeric') is True, 'The numeric checks of the production version are not complete')
    records = contract['sha256']
    packages = [p for p in build.glob('*.zip') if p.name.endswith(('-model.zip', '-NoLang.zip'))
                and 'build/'+p.name in records]
    require(len(packages)==1, 'The production record needs one matching model ZIP')
    package, = packages
    for name in ['project.json', 'source.png', 'markers.json', 'layout.json', package.name]:
        require(records.get('build/'+name) == digest(build/name), f'Does not match the production record: {name}')
    if 'build/point.json' in records:
        require(records['build/point.json']==digest(build/'point.json'), 'The finger point check record does not match the production version')
    limits=read(build/'ranges.json')['parameters']
    require({p['id'] for p in limits} == set(contract['ranges']) and len(limits)==len(contract['ranges']),
            'The parameter list does not match the production version')
    for p in limits:
        lo,hi=contract['ranges'][p['id']]
        require(abs(p['minimum']-lo)<1e-4 and abs(p['maximum']-hi)<1e-4 and lo-1e-4<=p['default']<=hi+1e-4,
                'The range of motion does not match the production version: '+p['id'])
    # Earlier exports can differ from the package in SDK numeric formatting.
    with ZipFile(package) as z:
        for name in z.namelist():
            path = (build/'export'/name).resolve()
            require(path.is_relative_to(build/'export') and path.is_file(), f'Check the reference in the editable source: {name}')
            original = z.read(name)
            same = read(path) == json.loads(original) if name.endswith('.json') else path.read_bytes() == original
            require(same, f'The production ZIP and the editable source do not match: {name}')
    return package


def names(xs, label):
    require(isinstance(xs,list) and all(isinstance(x,str) and x for x in xs)
            and len(set(xs)) == len(xs), f'{label} must be a list of tags with no duplicates')
    return xs


def point_samples(build, declaration):
    """One diagonal and one outward reach per available arm in the same point slot."""
    if not declaration.get('Arms') or not declaration.get('Eyes'):
        return []
    contract = read(build/'contract.json')
    require('build/point.json' in contract['sha256'], 'There is no measured finger point record. Run produce.py again')
    measured = {r['mesh']: r for r in read(build/'point.json')['measurement']['arms']}
    body = read(build/'project.json')['body']
    primary = {}
    available = set()
    for side,_,style,key,_ in point_axis.hands(body):
        available.add('ArtMesh'+key)
        if style=='Point':
            primary[side] = 'ArtMesh'+key
    declared = {d['Finger']['Mesh'] for d in declaration['Arms']}
    require(declared in (set(primary.values()),available) and declared==set(measured)
            and len(declared)==len(declaration['Arms']),
            'The measured finger point does not match the declaration')
    axes = {side:measured[mesh] for side,mesh in primary.items()}
    point_axis.registration_limits(body,declaration)
    lead = body.get('wave_side','L')
    lead = lead if lead in axes else next(iter(axes))
    directions = [('point',lead,True)]
    for side in sorted(axes, key=lambda k: body['arms'][k]['shoulder'][0]):
        label = 'left' if whole.arm_side(body['arms'][side],body)<0 else 'right'
        directions.append(('point_'+label,side,False))
    return [(name, dict(point_side=side,axis=axes[side],up=up)) for name,side,up in directions]


def select(build, stage, selection, add_e, add_m, table, *, add_gestures=False, hand_controls=None):
    path, = stage.glob('*.model3.json')
    obj = read(path)
    # Read older production versions on the staged copy only.
    obj.pop('NolangSchemaVersion', None)
    if 'NolangBody' in obj:
        obj['Pointing'] = pointing(obj)
        del obj['NolangBody']
    refs = obj['FileReferences']
    require(not set(registration.KINDS.values()).intersection(obj) and
            not any(k.startswith('Nolang') for k in (*obj, *refs)),
            'Use model_package.py to repack existing ZIPs with extra declarations. The input of edition.py is a whole-body production version')
    groups = refs['Motions']
    require(set(groups) == {'Idle','Motion'} and sorted(m['Type'] for m in groups['Idle']) == ['L','S'],
            'The production version needs the idles S and L')
    e = {expression_id(it['Name']):it for it in refs['Expressions']}
    m = {it['Type']:it for it in groups['Motion']}
    require(len(e)==len(refs['Expressions']) and len(m)==len(groups['Motion']), 'The production version has duplicate tags')
    registration.check_ids('expressions', table['expressions'], e)
    registration.check_ids('motions', table['motions'], m)
    full = selection is None
    if full:
        selection = dict(expressions=list(e), motions=list(m))
    require(set(selection) == {'expressions','motions'}, 'The selection file takes expressions and motions')
    def resolve(kind):
        aliases = {spec[0]:key for key,spec in table[kind].items()}
        return names([aliases.get(x,x) for x in names(selection[kind],kind)], kind)
    faces = resolve('expressions')
    acts = resolve('motions')
    # Re-requesting an included tag must not create a second randomly selected take.
    faces = list(dict.fromkeys(faces + names(add_e, 'added expressions')))
    acts = list(dict.fromkeys(acts + names(add_m, 'added motions')))
    require(faces and acts,'Choose at least one expression and one motion')
    if {'present', 'emphasize'} <= set(acts) and not {'present', 'emphasize'}.intersection(table['motions']):
        raise ValueError('With standard tags, the open-palm presentation and the quick point both become emphasize. To use both, give --tags auto')
    body = obj.get('Pointing',{})
    samples = []
    if 'point' in acts and 'point' not in table['motions']:
        samples = point_samples(build,body)
    elif not full:
        # A reduced set without the 3 point files must not carry the arm
        # declaration that goes with them.
        body.pop('Arms',None)
    limits = read(build/'contract.json')['ranges']
    if hand_controls is not None and (not full or add_m):
        # Keep checked production assets intact, including the original wave
        # and peace sign. Only the selected delivery files are referenced.
        fitted = hand_gestures.Gestures(build)
        optional = [tag for tag in hand_gestures.EXTRAS if add_gestures and not full and tag not in acts]
        enabled = []
        for tag in [*acts, *optional]:
            rule = table['motions'].get(tag)
            if (full and tag in m) or tag not in hand_gestures.TRACKS or (rule and rule[2]):
                continue
            if tag == 'thumbs_up_wink':
                require(rule, 'The thumbs-up wink needs a custom tag. Use --tags auto')
            side = samples[0][1]['point_side'] if tag == 'point' and samples else None
            try:
                clip, face = fitted.generate(tag, side)
            except hand_gestures.Unavailable as error:
                if tag in optional:
                    print(f'Skipping {tag}: {error}', file=sys.stderr)
                elif tag == 'thumbs_up_wink':
                    raise ValueError(f'{tag}: {error}') from error
                else:
                    print(f'Using the original {tag} gesture: {error}', file=sys.stderr)
                continue
            name = tag + '_gesture' if tag in m else tag
            file = f'motions/{name}.motion3.json'
            with (stage/file).open('xb') as target:
                target.write(formatted(clip))
            m[tag] = dict(Type=tag, File=file, FadeInTime=0., FadeOutTime=0.)
            hand_controls[file] = face
            if tag in optional:
                enabled.append(tag)
        # Keep named additions in their requested order and reactions together.
        from acting_set import MOTION_TAGS
        at = next((i for i, name in enumerate(acts) if name in MOTION_TAGS), len(acts))
        acts[at:at] = enabled
    for tags, src, mod, folder, suffix in (
        (faces,e,extra_faces,'expressions','exp3'), (acts,m,encore,'motions','motion3')
    ):
        for tag in tags:
            if tag in src:
                continue
            rule = table[folder].get(tag)
            if rule and rule[2]:
                data = registration.import_clip(rule[2], folder, limits)
            else:
                require(tag in mod.available(), f'Not supported: {folder}/{tag}. Check the candidates with --list')
                options = samples[0][1] if folder=='motions' and tag=='point' and samples else {}
                try:
                    data = formatted(mod.generate(build,tag,**options))
                except ValueError as error:
                    hint = (', or add transparent margins at the left and right of the picture'
                            ' (references/five-sheets.md)') if 'screen edge' in str(error) else ''
                    raise ValueError(f'{tag}: {error}{hint}') from error
            file = f'{folder}/{tag}.{suffix}.json'
            with (stage/file).open('xb') as target:
                target.write(data)
            if folder=='expressions':
                src[tag] = dict(Name=tag, File=file)
            elif rule and rule[2]:
                src[tag] = dict(Type=tag,File=file,FadeOutTime=.25)
            else:
                src[tag] = dict(Type=tag,File=file,FadeInTime=0.,FadeOutTime=0.)
    refs['Expressions'] = [e[k] for k in faces]
    groups['Motion'] = [m[k] for k in acts]
    public = registration.assign(obj, table, (faces,acts))
    for name, options in samples[1:]:
        file = f'motions/{name}.motion3.json'
        with (stage/file).open('xb') as target:
            target.write(formatted(encore.generate(build,'point',**options)))
        groups['Motion'].append(dict(Type='point',File=file,FadeInTime=0.,FadeOutTime=0.))
    path.write_bytes(formatted(obj))
    return public, obj


def check_axes(lip, exp, clips, hand_controls=None):
    """Held expressions take priority on intentionally animated face controls."""
    from acting_set import MOTIONS, TRACKS, expand
    allowed = {info[0]: {pid for pid, _ in expand(TRACKS[code])
                         if pid.startswith(('ParamEye', 'ParamBrow', 'ParamMouthForm', 'ParamMouthSize',
                                            'ParamCheek', 'ParamIris', 'ParamPupil', 'ParamLid',
                                            'ParamTongue', 'ParamTears'))}
               for code, info in MOTIONS.items()}
    motion, shared = set(), {}
    for group, entry, axes in clips:
        motion.update(axes)
        overlap = exp & axes
        if overlap:
            tag = entry.get('Type') if group == 'Motion' else None
            permitted = allowed.get(tag, set())
            if group == 'Motion' and hand_controls:
                permitted = permitted | hand_controls.get(entry['File'], set())
            require(overlap <= permitted,
                    f"Speech, expression and motion axes conflict in {entry['File']}: {sorted(overlap - permitted)}")
            shared[entry['File']] = sorted(overlap)
    conflicts = lip & (exp | motion)
    require(not conflicts, f'Speech, expression and motion axes conflict: {sorted(conflicts)}')
    return dict(expression=len(exp), motion=len(motion), lip=len(lip), collisions=[], shared_face_controls=shared)


def crosscheck(source, variant, faces, acts, outfit, prop, expected, front, hand_controls=None):
    with ZipFile(source) as base, ZipFile(variant) as z:
        model, = (p for p in z.namelist() if p.endswith('.model3.json'))
        spec, src = [json.loads(s.read(model)) for s in (z,base)]
        refs, old = spec['FileReferences'], src['FileReferences']
        require(spec['Groups']==src['Groups'] and refs['Motions']['Idle']==old['Motions']['Idle'],
                'The idle, lip sync or blink settings changed')
        declared = {k:spec[k] for k in registration.KINDS.values() if k in spec}
        require(declared=={k:expected[k] for k in registration.KINDS.values() if k in expected},
                'The custom tag declarations changed')
        require(all(refs[k]==expected['FileReferences'][k] for k in ('Expressions','Motions')),
                'The expression or motion references changed')
        require(spec.get('Pointing')==expected.get('Pointing'), 'The body part declarations changed')
        point_files = [m['File'] for m in refs['Motions']['Motion'] if m['Type']=='point']
        if point_files and spec.get('Pointing',{}).get('Arms') and spec['Pointing'].get('Eyes'):
            arms = {frozenset(item['Params']) for item in spec['Pointing']['Arms']}
            require(len(set(point_files))==len(arms)+1,'Finger point references are missing')
        require([e['Name'] for e in refs['Expressions']]==faces and
                list(dict.fromkeys(m['Type'] for m in refs['Motions']['Motion']))==acts, 'The given tags differ from the export')
        changed = {model}
        if outfit:
            changed.update(old['Textures'])
        if front:
            changed.add(old['Moc'])
        if prop:
            changed.update([old['Moc'], old['DisplayInfo']])
        for name in set(z.namelist()).intersection(base.namelist()) - changed:
            require(z.read(name)==base.read(name), f'A shared material was changed: {name}')
        frozen = [old['Moc'],old['DisplayInfo'],*old['Textures']]
        if old.get('Physics'): frozen.append(old['Physics'])
        require(set(frozen)<=set(z.namelist()), 'Required model files are missing')
        lip = {p for g in spec['Groups'] if g['Name'].startswith('LipSync') for p in g['Ids']}
        exp = {p['Id'] for e in refs['Expressions'] for p in json.loads(z.read(e['File']))['Parameters']}
        clips = ((group, m, {p['Id'] for p in json.loads(z.read(m['File']))['Curves']
                             if p['Target']=='Parameter'})
                 for group, entries in refs['Motions'].items() for m in entries)
        axes = check_axes(lip, exp, clips, hand_controls)
        return {'expressions':faces,'motions':acts,'declarations':declared,'idle':['S','L'],'axes':axes,
            'point_samples':point_files,'foreground_hand':front,'outfit':outfit.get('kind'),'prop':prop.get('kind'),'source_sha256':digest(source),
            'package_sha256':digest(variant),'visual':'pending','sdk':'pending'}


def package(*args):
    subprocess.run([sys.executable, '-B', str(HERE/'model_package.py'),*args],check=True)


def motion_options(parser):
    """Use the same motion selection switches for drawing selection and packaging."""
    parser.add_argument('--tags', choices=('auto','standard'),
                        help='Use auto for custom tags. With --full, the default keeps production tags')
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--acting-set', action=argparse.BooleanOptionalAction,
                         help='Include supported A–L reactions and, for new models, extra hand gestures. '
                              'On by default for new models. Explicit selections remain available when disabled')
    actions.add_argument('--actions-json', type=Path, help='Custom expression and motion declarations and materials')
    parser.add_argument('--add-motion', nargs='+', action='extend', default=[],
                        help='Add motion tags or require specific reactions. See edition.py --list')


def automatic_tags(tags, full, acting_set, actions_json, requested):
    if tags == 'standard':
        require(not (acting_set or actions_json or any(tag.startswith('custom_') for tag in requested)),
                '--tags standard cannot include custom actions or the acting set. Use --tags auto')
    return tags == 'auto' or (not tags and not full)


def prepare_actions(build, out, selection, a):
    """Resolve declared aliases first, then supply any requested reaction files."""
    from acting_set import EXPRESSIONS, MOTIONS, export
    chosen = {} if selection is None else selection
    require(isinstance(chosen, dict), 'The selection file takes expressions and motions')
    faces = names(chosen.get('expressions', []), 'expressions')
    motions = names(chosen.get('motions', []), 'motions')
    automatic = automatic_tags(a.tags, a.full, a.acting_set, a.actions_json,
                               [*faces, *motions, *a.add_expression, *a.add_motion])
    defaults = a.acting_set
    if defaults is None:
        defaults = automatic and not (a.full or a.selection or a.actions_json)
    table, add_e, add_m = registration.prepare(a.actions_json, automatic, a.add_expression, a.add_motion)
    wanted = {}
    for kind, catalog, selected, added in (('expressions', EXPRESSIONS, faces, add_e),
                                           ('motions', MOTIONS, motions, add_m)):
        codes = {info[0]:code for code, info in catalog.items()}
        declared = {tag for tag, _, _ in table[kind].values()}
        wanted[kind] = {tag:codes[tag] for tag in [*selected, *added] if tag in codes and tag not in declared}
    required = [code for tags in wanted.values() for code in tags.values()]
    if defaults:
        path = export(build, out, include=required, allow_empty=a.acting_set is None)
    elif required:
        path = export(build, out, only=required)
    else:
        path = None
    if path:
        generated = registration.rules(read(path), path.parent)
        for kind, added in (('expressions', add_e), ('motions', add_m)):
            if defaults:
                added[:] = [tag for tag in added if tag not in generated[kind]] + list(generated[kind])
                table[kind].update(generated[kind])
            else:
                # A named gesture can have a paired expression. Only register the requested tags.
                table[kind].update({tag:generated[kind][tag] for tag in wanted[kind]})
    return table, add_e, add_m


def create(a):
    build = a.build.resolve(strict=True)
    out = a.out.absolute()
    require(not out.exists() and not out.is_symlink(),'Give an unused directory as the output')
    require(not out.resolve().is_relative_to(build),'Save the output outside the input')
    selection = None if a.full else read(a.selection or CANDIDATE)
    outfit = read(a.outfit_json) if a.outfit_json else ({'kind':a.outfit} if a.outfit else {})
    require(not a.outfit_json or 'kind' in outfit,'The outfit settings need kind')
    if a.pattern:
        require(a.outfit,'Use --pattern together with --outfit')
        outfit['pattern'] = a.pattern
    prop = {'kind':a.prop} if a.prop else {}
    if a.board_image:
        require(a.prop=='board','--board-image is only for --prop board')
        prop['image'] = str(a.board_image)
    source=check_build(build)
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=out.parent,prefix='.edition-') as scratch:
        stage, result = Path(scratch)/'stage', Path(scratch)/'result'
        result.mkdir()
        table,add_e,add_m=prepare_actions(build, Path(scratch)/'acting', selection, a)
        package(source,'--stage',stage)
        add_gestures = hand_gestures.automatic(a.selection, a.full, a.tags, a.actions_json, a.acting_set)
        shared = {}
        (faces,acts),expected=select(build,stage,selection,add_e,add_m,table,
                                    add_gestures=add_gestures,hand_controls=shared)
        if outfit: wardrobe.apply(build,stage,outfit)
        front=props.foreground_hand(read(build/'project.json'),expected['FileReferences']['Motions']['Motion'],
                                    expected.get('Pointing') if selection is not None else None)
        if prop or front: props.apply(build,stage,prop,front)
        dest=result/delivery_name(source)
        package(stage,'--pack',dest)
        package(dest)
        report=crosscheck(source,dest,faces,acts,outfit,prop,expected,front,shared)
        report['hand_gestures'] = list(shared)
        (result/'checks.json').write_bytes(formatted(report))
        require(not out.exists() and not out.is_symlink(),'The output is in use')
        result.rename(out)
    print('Static checks passed. A candidate before rendering and checks on the real model:',out/dest.name)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('build',type=Path,nargs='?')
    p.add_argument('--list',action='store_true',help='List default reactions, required controls and other available tags')
    p.add_argument('--out',type=Path)
    group=p.add_mutually_exclusive_group()
    group.add_argument('--selection',type=Path,help='Replace the default set with a selection JSON. Use --acting-set to include supported reactions too')
    group.add_argument('--full',action='store_true',help='Keep every expression and motion in the production version')
    motion_options(p)
    p.add_argument('--add-expression',nargs='+',action='extend',default=[],
                   help='Add expression tags or require specific held reactions. See --list')
    group=p.add_mutually_exclusive_group()
    group.add_argument('--outfit',choices=[k for k in wardrobe.available() if k!='custom'])
    group.add_argument('--outfit-json',type=Path)
    p.add_argument('--pattern',choices=['diamond'])
    p.add_argument('--prop',choices=props.available())
    p.add_argument('--board-image',type=Path)
    a=p.parse_args()
    if a.list:
        from acting_set import MOTIONS, EXPRESSIONS, required_controls
        initial = read(CANDIDATE)
        presets = read(registration.PRESETS)
        aliases = {spec['From']:tag for tag,spec in presets['motions'].items()}
        faces = 'happy gentle surprise sad serious embarrassed thinking angry'.split()
        motions = 'wave nod head_tilt shake_head emphasize excited'.split()
        menu={'production tags for new models':initial,
              'registration motion tags for new models':[aliases.get(m,m) for m in initial['motions']],
              'default hand gestures when supported':{
                  aliases.get(tag,tag):sorted(hand_gestures.drawings(tag))
                  for tag in hand_gestures.EXTRAS},
              'default reactions when supported':{
                  code:dict(motion=info[0], label=info[1], description=info[3],
                            expression=EXPRESSIONS[code][0] if code in EXPRESSIONS else None,
                            expression_label=EXPRESSIONS[code][1] if code in EXPRESSIONS else None,
                            requires=required_controls(info))
                  for code,info in MOTIONS.items()},
              'automatic assignment (chosen motions only)':presets,
              'motions renamed in the standard-tag version':registration.STANDARD_MOTIONS,
              'production expressions':faces,'production motions':motions,
              'added expressions':{k:registration.describe('expressions', k)['Description']
                       for k in [*faces,*extra_faces.available()] if k not in initial['expressions']},
              'added motions':{k:registration.describe('motions', k)['Description']
                       for k in [*motions,*encore.available()] if k not in initial['motions']},
              'outfits':wardrobe.available(),'props':props.available()}
        print(json.dumps(menu,ensure_ascii=False,indent=2))
        return
    if not a.build or not a.out: p.error('build and --out are required')
    create(a)


if __name__=='__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, ImportError, AttributeError, BadZipFile, subprocess.CalledProcessError) as e:
        sys.exit('Stopped making the candidate. '+str(e))
