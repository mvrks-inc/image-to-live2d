#!/usr/bin/env python3
"""Add the hand shape sheets and finger joints to a working copy of an original project with the wrists measured."""
import argparse
import json
import math
from pathlib import Path
from shutil import copyfile
from inspect_axes import asset, require
from make_motion import read
from rigpack import encore, pieces, whole
from edition import CANDIDATE, automatic_tags, motion_options
from acting_set import MOTION_TAGS
from produce import TAGS
import registration
import hand_gestures

DEFAULT=Path(__file__).resolve().parents[1]/'assets/hands'


def select_hands(cfg, library, *, selection=None, add_motion=(), actions_json=None, full=False,
                 all_poses=False, baseline=None, tags=None, acting_set=None):
    """Keep prior slots, then append drawings for the authored and selected actions."""
    needed={side:set() for side in 'LR'}
    for cues in cfg.get('actions',{}).values():
        for side,cue in cues.items():
            needed[side].update(pieces.references(cue))
    registered=TAGS['Motion'] if full else read(selection or CANDIDATE)['motions']
    automatic=automatic_tags(tags, full, acting_set, actions_json, [*registered, *add_motion])
    table,_,extras=registration.prepare(actions_json,automatic,[],list(add_motion))
    aliases={v[0]:k for k,v in table['motions'].items()}
    lead=cfg['body'].get('wave_side','L')
    if hand_gestures.automatic(selection, full, tags, actions_json, acting_set):
        for tag in hand_gestures.EXTRAS:
            shapes = hand_gestures.drawings(tag)
            if shapes <= library.keys():
                needed[lead].update(shapes)
    # Both the delivery defaults and overrides use the same choreography as
    # edition.py. Sharing a drawing (e.g. Side) does not allocate a new slot.
    for tag in dict.fromkeys(aliases.get(name,name) for name in [*registered,*extras]):
        if tag == 'thumbs_up_wink' and tag in table['motions']:
            shapes = hand_gestures.drawings(tag)
            require(shapes <= library.keys(), f'{tag} needs {sorted(shapes)} on {lead}')
            needed[lead].update(shapes)
        elif tag in encore.available():
            styles=encore.required_variants(tag)
            if tag == 'thumbs_up' and 'Fist' in library:
                needed[lead].add('Fist')
            missing=set(styles)-library.keys()
            sides='LR' if tag=='point' else lead
            require(not missing,f'Hand shapes on {sides} needed by {tag} are missing {sorted(missing)}. Check poses.json and the sheets')
            for side in sides:
                needed[side].update(styles)
                if tag=='point' and 'PointSide' in library:
                    needed[side].add('PointSide')
        elif tag in table['motions'] and table['motions'][tag][2]:
            # A foreign numeric selector carries no drawing names.
            clip=read(table['motions'][tag][2])
            require(all_poses or not any(c.get('Id') in ('ParamSignL','ParamSignR') for c in clip['Curves']),
                    'Hand shape numbers of outside motions cannot be guessed automatically. Use the original project.json, or give --all-poses only when all hand shapes and numbers match')
        else:
            require(tag in TAGS['Motion'] or tag in MOTION_TAGS,f'Unsupported motion {tag}')
    prior={s:{} for s in needed}
    if baseline:
        for slot in baseline['features']['slots']:
            side,index,style=slot.split('/')
            index=int(index)
            require(index not in prior[side] and style not in prior[side].values(),
                    f'Duplicate hand shape number or name from last time {slot}')
            prior[side][index]=style
    result={}
    for side,names in needed.items():
        require(sorted(prior[side])==list(range(1,len(prior[side])+1)),
                f'{side}: the hand shape numbers from last time have gaps. Check contract.json')
        order=[prior[side][i] for i in sorted(prior[side])]
        names.update(order)
        require(names<=library.keys(), f'{side}: hand shapes are missing {sorted(names-library.keys())}')
        order += [k for k in library if (all_poses or k in names) and k not in order]
        result[side]={k:library[k] for k in order}
    return result


def assemble(project,library,out,**options):
    library=library.resolve(strict=True)
    src=project.resolve().parent
    cfg=read(project)
    sheet=read(library/'poses.json')
    b=cfg['body']
    require(not b.get("presplit"),"Give the project from before cutting")
    for side in 'LR':
        a=b['arms'][side]
        require('library' not in a and 'variants' not in a,side+': already has hand shapes. Merge the libraries by hand')
        require(all(f in a['fingers'] and a['fingers'][f].get('path') for f in pieces.FINGERS),side+': the outlines of the 5 fingers of the normal hand are required')
        x,y=a['wrist']
        r=a['fingers']['Middle']['root']
        require(math.dist((x,y),r)>0,side+': the base of the middle finger overlaps the wrist')
        a.setdefault('direction',round(math.degrees(math.atan2(r[0]-x,y-r[1])),3))
        a.setdefault('mirror',-1 if side=='L' else 1)
        a.setdefault('width',round(.35*math.dist(a['tip'],a['wrist']),3))
        whole.arm_defaults(a)
    for tag,defaults in sheet.get('actions',{}).items():
        cues=cfg.setdefault('actions',{}).setdefault(tag,{})
        if not any(c.get('shapes') or c.get('targets') for c in cues.values()):
            cues.setdefault(b.get('wave_side','L'),{})['shapes']=defaults['shapes']
    contract=src/'contract.json'
    selected=select_hands(cfg,sheet['library'],baseline=read(contract) if contract.is_file() else None,**options)
    for side,poses in selected.items():
        b['arms'][side]['library']=poses
    files={name:asset(src,name) for name in [cfg['source'],*cfg.get('files',{}).values()]}
    if contract.is_file():files['contract.json']=contract
    for name in {d['sheet'] for poses in selected.values() for d in poses.values()}:
        require(name not in files and Path(name).name==name and name.endswith('.png'),'Invalid or duplicate sheet name')
        files[name]=asset(library,name)
    out.mkdir(parents=True,exist_ok=False)
    for name,path in files.items():
        to=out/name
        to.parent.mkdir(parents=True,exist_ok=True)
        copyfile(path,to)
    with (out/'project.json').open('x',encoding='utf8') as f:
        json.dump(cfg,f,ensure_ascii=False,indent=2,allow_nan=False)
    print(out/'project.json')
    for side,poses in selected.items():
        print(side,'0 normal hand',*(f'{i} {name}' for i,name in enumerate(poses,1)),sep='  ')
    print('Hide the left and right arms and sleeves once, and fill in the armpits, back hair and inside of the sleeves. Raise both arms and check the wrist width and direction and the finger overlaps.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project',type=Path)
    parser.add_argument('--library',type=Path,default=DEFAULT)
    parser.add_argument('--out',type=Path,required=True)
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--selection',type=Path,help='The same selection file as edition.py for registration')
    group.add_argument('--full',action='store_true',help='The same production motions as edition.py --full for registration')
    motion_options(parser)
    parser.add_argument('--all-poses',action='store_true',help='Register every hand shape on both sides')
    a=parser.parse_args()
    try:assemble(**vars(a))
    except (ValueError,TypeError,OSError,KeyError,AttributeError) as error:parser.error(str(error))
