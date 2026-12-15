#!/usr/bin/env python3
"""Build an editable layered project and a Cubism runtime model ZIP from a project JSON."""
import argparse
from pathlib import Path
import json, math, re, shutil, struct, subprocess, sys, tempfile
from rigpack import elbow, binary, acting, features, hair, limb, whole, score, pieces, sleeves, visibility
from make_motion import make_motion,read
from model_package import formatted
import toolchain
import asset_storage
ROOT=Path(__file__).resolve().parent
MAX_PARTS=400


def dump(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.name.endswith((".motion3.json",".physics3.json",".exp3.json")):
        path.write_bytes(formatted(obj))
    else:
        path.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2)+'\n',encoding='utf-8')


def name(s):
    if not isinstance(s,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,39}',s):
        raise ValueError(f'Part names must use letters, digits and _ and start with a letter: {s}')
    return s


def png(path):
    with path.open('rb') as f:
        b=f.read(25)
    if len(b)!=25 or b[:8]!=b'\x89PNG\r\n\x1a\n' or b[12:16]!=b'IHDR':
        raise ValueError(f'A PNG is required: {path}')
    if b[24]>8:
        raise ValueError(f'{path} has more than 8 bits per channel. Save it as an 8-bit PNG')
    w,h=struct.unpack('>II',b[16:24])
    if not min(w,h)>0 or max(w,h)>8192 or w*h>17000000:
        raise ValueError('The original must be at most 8192px per side and 17 million pixels in area')
    return w,h


def native(tmp,unit):
    flags=toolchain.native_flags('libpng','cairo')
    exe=toolchain.program(tmp/unit)
    subprocess.run([*toolchain.cxx(),'-std=c++17','-O2',ROOT/'rigpack'/(unit+'.cpp'),'-o',exe,*flags],check=True)
    return exe


def materials(cfg,out,origin,src,override):
    mat=cfg.get('background',{})
    samples=mat.get('samples',[])
    data=[f"{len(samples)} {float(mat.get('low',10))} {float(mat.get('high',55))}"]
    data += [f'{int(x)} {int(y)}' for x,y in samples]
    data.append(mat.get('protect',''))
    parts=out/'parts'
    parts.mkdir()
    seen=set()
    for item in reversed(cfg.get('cuts',[])):
        part=name(item['name'])
        if part.lower() in seen:
            raise ValueError('Duplicate cuts: '+part)
        seen.add(part.lower())
        if 'parent' in item:
            continue
        if 'ink' in item:
            color=item['ink'].lstrip('#')
            if not re.fullmatch('[a-fA-F0-9]{6}',color):
                raise ValueError('ink must be a 6-digit RGB')
            data.append(f"{part} ink {color} {float(item.get('stroke',0))} {item['path']}")
        else:
            mode=item.get('under',3)
            if mode not in ('x','y','skin') and not (type(mode)==int and 0<=mode<=512):
                raise ValueError('under must be x, y, skin or 0..512')
            data.append(f"{part} cut {mode} 0 {item['path']}")
    if any('\n' in line or '\r' in line for line in data):
        raise ValueError('Write each path on one line')
    (out/'split.txt').write_text('\n'.join(data)+'\n')
    if not override:
        subprocess.run([src,'split',*origin],cwd=out,check=True)
    else:
        print('Rebuilding with the existing parts')
    return parts


def subdivisions(cfg):
    """Group children by their source layer. Peel the frontmost sibling first."""
    parents = {}
    available = set(cfg.get("files", {}))
    for item in cfg.get("cuts", []):
        child = item["name"]
        if "parent" in item:
            parent = name(item["parent"])
            amount = item.get("under", 3)
            path = item["path"]
            if parent not in available or child in available or "ink" in item:
                raise ValueError(f"Cut {child} from an earlier, distinct layer: {parent}")
            if type(amount) != int or not 0 <= amount <= 100 or not path or path.splitlines() != [path]:
                raise ValueError(f"{child} needs a single path and an overlap of 0 to 100 px")
            parents.setdefault(parent, []).append(f"{name(child)} {amount} {path}")
        available.add(child)
    for parent, children in parents.items():
        yield [parent, *reversed(children)]


def prepare_eyes(cfg, base, parts, override, size, atlas, partial=False, face_only=False):
    """Resolve face defaults and eye artwork before saving even a split-only project."""
    from rigpack import cheek_puff, eye_effects, eye_shadow

    face = cfg['features']
    body = cfg.get('body', {})
    # A saved build must keep both its original layers and its parameter list.
    saved = any((base / key).is_file() for key in ('split.txt', 'layout.json', 'contract.json'))
    fresh = 'arms' in body and not partial and not saved and not body.get('presplit') and override is None
    # Only a freshly cut eye has a disposable ink guide.
    if not saved and not partial and ('arms' in body or face_only):
        eyes = face.get("eyes")
        if isinstance(eyes, dict) and not body.get('presplit') and override is None:
            from rigpack import smile_lids
            smile_lids.prepare(cfg, parts, atlas)
        if isinstance(eyes, dict) and any(isinstance(eye, dict) and "lower" in eye for eye in eyes.values()):
            face.setdefault("smile_lift", True)
    if fresh:
        cheek_puff.enable_default(cfg)
    if 'eye_shadow' in face or 'eye_effects' in face:
        if 'eye_shadow' in face:
            eye_shadow.prepare(face, name(face['eye_shadow']), parts, override, size)
        eye_effects.prepare(face, parts, override)
    elif fresh:
        eye_effects.defaults(face, parts, size, atlas, MAX_PARTS)


def register(cfg,w,h,face_only=False):
    project=binary.Project(w,h)
    part=project.part('PartModel')
    branches={}
    full='arms' in cfg['body']
    from rigpack import cheek_puff
    puff=cheek_puff.profile(cfg,full or face_only)
    if face_only:
        from rigpack import portrait,turn
        portrait.register(cfg)
        for pid in turn.EXTENT:project.param(pid,turn.keys(pid),0)
        root=-1
    else:
        root=(whole if full else acting).setup(project,part,cfg['body'],branches)
    choices={}
    bends={}
    flexed={}
    cuffs={}
    folds=set()
    if full:
        for side,a in cfg['body']['arms'].items():
            kind=limb.elbow(a)
            if kind=='flex':
                arm_layers=whole.layers(a,side)[:2]
                front=max(arm_layers,key=cfg['order'].index)
                for i, layer in enumerate(arm_layers):
                    move=elbow.bend(a,side,i==1,front=layer==front)
                    bends[layer]=(whole.axis('elbow',side),move)
                    flexed[layer]=elbow.shared_bend(a,whole.arm_side(a,cfg['body']),i==1)
            elif kind=='cuff':
                bends.update(sleeves.forms(a,side,whole.arm_side(a,cfg['body'])))
                cuffs.update(sleeves.crossings(a,side))
            if 'raised' in a.get('drape',{}):
                if a['drape'].get('crease'):folds.add('ParamFold'+side)
                for i,key in enumerate(('layer','raised')):
                    if a['drape'].get('profile') and (i or a['drape'].get('lining')):continue
                    choices[a['drape'][key]]=('ParamFold'+side,i)
            if a.get('variants'):
                for i,layer in enumerate([whole.layers(a,side)[2],*a['variants'].values()]):
                    for sub in (pieces.drawings(layer) if 'library' in a else [layer]):choices[sub]=('ParamSign'+side,i)
    locks=cfg.get('hair',[])
    if set(cfg['body'].get("yaw_layers",{}))-(set(cfg["order"])-{"@face"}):
        raise ValueError('Give yaw_layers for hair and ornaments in order')
    face_parents={}
    if (full or face_only) and "views" in cfg["body"].get("portrait",{}):
        from rigpack.turn import install
        root,face_parents=install(project,part,cfg,root,branches)
    parents=hair.setup(project,part,locks,root)
    parents.update(face_parents)
    if cfg['body'].get('ears'):
        from rigpack import ears
        ears.install(project, part, cfg, root, parents, branches)
    if set(branches) & set(parents) or set(branches)-(set(cfg['order'])-{'@face'}):
        raise ValueError('For wrist and forearm targets, give part names in order other than hair and face')
    parents.update(branches)
    layers={}
    def add(key,ids=(),move=lambda x,y,p:(x,y),opacity=lambda p:1.,step=12,mask=None,par=None):
        name(key)
        if key in layers or (mask and mask not in layers):
            raise ValueError(f'Duplicate, or invalid mask reference order: {key}')
        if key in bends:
            pid,move=bends[key]
            ids=[pid]
        if key in choices:
            pid,idx=choices[key]
            ids=[pid]
            opacity=lambda p:float(p[pid]==idx)
            if pid.startswith('ParamFold'):
                # Keep the overlapping cloth opaque while handing off the visible seam.
                opacity=lambda p:min(1,(1.25 if idx and pid in folds else 2)*(p[pid] if idx else 1-p[pid]))
        if face_parents and key==cfg['features']['skin']:
            step=cfg.get('step',{}).get(key,max(1,min(step,round(cfg['body']['head'][2]/48))))
        layers[key]=(ids,move,opacity,step,mask,parents.get(key,root if par is None else par))
    expressions={}
    order=cfg['order']
    if type(order)!=list or order.count('@face')!=1:
        raise ValueError('Put @face in order exactly once')
    for key in order:
        if key=='@face':
            expressions=features.build(cfg['features'],project,add,root)
        else:
            add(key,step=cfg.get('step',{}).get(key, max(5,round(min(w,h)/110))))
    if len(layers)>MAX_PARTS or len(set(k.lower() for k in layers))!=len(layers):
        raise ValueError(f"Up to {MAX_PARTS} parts, and part names that differ only in case are not allowed")
    if set(parents)-set(layers):
        raise ValueError(f"Hair parts are missing {set(parents)-set(layers)}")
    if 'mouth' not in cfg['features']:
        raise ValueError('features.mouth is required for lip sync')
    if puff:
        cheek_puff.install(project,layers,cfg['features'],puff)
    project.elbows=flexed
    project.cuffs=cuffs
    project.mapping=pieces.group_map(cfg,layers)
    for group in sorted(set(project.mapping.values())-set(project.parts)):project.part(group)
    return project,part,layers,expressions


def bind(model,part,layers,layout,size):
    indices={}
    for key,(ids,move,opacity,step,mask,parent) in layers.items():
        l,t,r,b,u,v,page=layout[key]
        if step<=0:
            raise ValueError("step must be positive")
        nx=math.ceil((r-l+4)/step)
        ny=math.ceil((b-t+4)/step)
        if (nx+1)*(ny+1)>=32768:
            if ids!=['ParamEyeShadow']:
                raise ValueError(f'{key} has too many vertices. Increase step')
            # This opacity-only mesh follows the head warp. Keep even a large
            # soft gradient within the vertex index limit (181² < 32768).
            nx,ny=min(nx,180),min(ny,180)
        points=[(l-2+(r-l+4)*i/nx,t-2+(b-t+4)*j/ny) for j in range(ny+1) for i in range(nx+1)]
        uv=[((u+x-l)/size,(v+y-t)/size) for x,y in points]
        tri=[]
        for j in range(ny):
            for i in range(nx):
                a=j*(nx+1)+i
                tri.extend([a,a+nx+1,a+1,a+1,a+nx+1,a+nx+2])
        if key in getattr(model, 'elbows', ()):
            keys = next(p.keys for p in model.params if p.name == ids[0])
            move = elbow.fit_mesh(move,ids[0],keys,points,tri,model.elbows[key])
        indices[key]=model.mesh('ArtMesh'+key,parent,model.parts.index(model.mapping.get(key,'PartModel')),ids,points,uv,tri,move,
                                opacity=opacity,mask=indices.get(mask),tex=page)
    sleeves.order(model)
    if hasattr(model, 'occlusion'):
        from rigpack import occlusion
        occlusion.bind(model, layout)


def neutral_mesh(model,mesh,key,box,atlas):
    """Project a visible cloth mesh through its bound warp grids at the default keys."""
    def default_form(node):
        form,stride=node.k0,1
        for i in model.binds[node.band]:
            p=model.params[i]
            form+=stride*p.keys.index(p.default)
            stride*=len(p.keys)
        return form

    coords=model.positions
    offset=model.mforms[default_form(mesh)][2]
    points=[coords[i:i+2] for i in range(offset,offset+2*mesh.nv,2)]
    parent=mesh.par
    while parent>=0:
        warp=model.warps[parent]
        start=model.wforms[default_form(warp)]
        cols,rows=warp.cols,warp.rows
        def project(x,y):
            x*=cols
            y*=rows
            i,j=max(0,min(cols-1,int(x))),max(0,min(rows-1,int(y)))
            u,v=x-i,y-j
            a=start+2*(j*(cols+1)+i)
            b=a+2*(cols+1)
            return tuple((1-v)*((1-u)*coords[a+k]+u*coords[a+k+2])+
                         v*((1-u)*coords[b+k]+u*coords[b+k+2]) for k in (0,1))
        points=[project(x,y) for x,y in points]
        parent=warp.par
    l,t,_,_,u,v,_=box
    yield f'{key} {mesh.nv} {mesh.nt}'
    for i,(x,y) in enumerate(points):
        s,r=model.uvs[mesh.uv+2*i:mesh.uv+2*i+2]
        yield f'{x*model.w+model.w/2} {y*model.w+model.h/2} {s*atlas+l-u} {r*atlas+t-v}'
    yield ' '.join(map(str,model.tris[mesh.tr:mesh.tr+mesh.nt]))


def export(cfg,out,model,expressions,layout,face_only=False):
    art=name(cfg.get('name','Avatar'))
    folder=out/'export'
    asset_storage.write_new(folder/(art+'.moc3'),model.encode())
    spec=[dict(id=p.name,minimum=min(p.keys),maximum=max(p.keys),default=p.default) for p in model.params]
    pids={p.name for p in model.params}
    dump(out/'ranges.json',dict(parameters=spec))
    dump(folder/(art+'.cdi3.json'),dict(Version=3,Parameters=[dict(Id=p.name,GroupId='',Name=p.label) for p in model.params],
                                      ParameterGroups=[],Parts=[dict(Id=g,Name=art if g=='PartModel' else g[4:]) for g in model.parts]))
    pages=max(row[-1] for row in layout.values())+1
    refs=dict(Moc=art+'.moc3',Textures=[f'atlas{n}.png' for n in range(pages)],DisplayInfo=art+'.cdi3.json',
              Expressions=[],Motions={'Idle':[],'Motion':[]})
    eyes=[i for i in ('ParamEyeLOpen','ParamEyeROpen') if i in pids]
    groups=[dict(Target='Parameter',Name='LipSync',Ids=['ParamMouthOpenY'])]
    if eyes:
        groups.append(dict(Target='Parameter',Name='EyeBlink',Ids=eyes))
    manifest=folder/(art+'.model3.json')
    obj=dict(Version=3,FileReferences=refs,Groups=groups)
    for label,values in expressions.items():
        path=f'expressions/{name(label)}.exp3.json'
        refs['Expressions'].append(dict(Name=label,File=path))
        dump(folder/path,dict(Type='Live2D Expression',FadeInTime=.22,FadeOutTime=.24,
                             Parameters=[dict(Id=k,Value=v,Blend='Overwrite') for k,v in values.items()]))
    if face_only:
        dump(manifest,obj)
        print("Only for previewing the face drawing and angles. Whole-body motions, physics and the distribution ZIP were not generated.")
        return
    if 'arms' in cfg['body']:
        from rigpack import point_axis
        decl=point_axis.declare(cfg,model,layout,out)
        if decl:
            point_axis.audit(cfg,model,layout,out,decl)
            obj['Pointing']=decl
    locks=hair.attached(cfg)
    total=max(model.w,model.h)
    weight=cfg.get('physics_weight',hair.DEFAULT_WEIGHT)
    if locks and weight:
        refs['Physics']=art+'.physics3.json'
        dump(folder/refs['Physics'],hair.physics(locks,total,weight))
    dump(manifest,obj)
    available=acting.motions(cfg['body'])
    focus=cfg['body'].get('focus',{})
    if not isinstance(focus,dict) or set(focus)-set(available):
        raise ValueError('Give body.focus per motion name in the production version')
    goals={}
    full='arms' in cfg['body']
    if full:dump(out/'markers.json',visibility.markers(cfg,score.markers(cfg,model.w,model.h),out))
    can_wave=full or cfg['body'].get('hand') is not None
    tags=cfg.get('motions',[k for k in available if k!='wave' or can_wave])
    if not can_wave and 'wave' in tags:
        print('Note: a wave without body.hand is a greeting with the neck and shoulders only. It has no hand wave',file=sys.stderr)
    if not tags or len(set(tags))!=len(tags):
        raise ValueError('motions is empty or duplicated')
    reported=set()
    for tag in tags:
        idle=tag in ('L','S')
        keys=acting.direct(available[tag],focus.get(tag,{}))
        poses=[{k:v for k,v in p.items() if k=='t' or k in pids} for p in keys]
        poses=[p for p in poses if len(p)>1]
        if full:poses=score.compose(cfg,tag,poses,goals,focus=focus.get(tag,{}))
        if "views" in cfg["body"].get("portrait",{}):
            from rigpack.turn import fit_motion
            fit_motion(poses, None if "head" in focus.get(tag, {}) else cfg["body"]["portrait"])
        poses=hair.bake(poses,locks,total,idle)
        doc=dict(fps=30,loop=idle,interpolation='smooth',poses=poses)
        path=f'motions/{tag}.motion3.json'
        entry=dict(Type=tag,File=path)
        if full and tag in ('wave','excited','emphasize'):
            # These strokes include the entire lift and release from rest.
            entry.update(FadeInTime=0., FadeOutTime=0.)
        elif not idle:
            entry['FadeOutTime']=.25
        refs['Motions']['Idle' if idle else 'Motion'].append(entry)
        dump(out/'poses'/(tag+'.json'),doc)
        dump(folder/path,make_motion(manifest,doc,out/'ranges.json',reported))
    dump(manifest,obj)
    if full:dump(out/'goals.json',goals)
    subprocess.run([sys.executable,'-B',ROOT/'model_package.py',folder,'--pack',out/(art+'-model.zip')],check=True)


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('project',type=Path)
    a.add_argument('--out',required=True,type=Path)
    a.add_argument('--parts',type=Path,help='Folder of full-size layer PNGs. Skips cutting')
    a.add_argument('--split-only',action='store_true')
    a.add_argument('--no-psd',action='store_true')
    a.add_argument('--face-only',action='store_true',help='Early preview of the 9 directions and the eyes and mouth. Makes a preview MOC from head-only input')
    a.add_argument('--partial',action='store_true',help='A partial prototype with no arms set up. Not covered by the whole-body checks')
    args=a.parse_args()
    if args.split_only and args.parts:
        a.error('--split-only cannot be combined with --parts')
    if sys.byteorder!='little':
        raise ValueError('A little-endian CPU is required')
    cfg=read(args.project)
    b=cfg.get('body',{})
    full='arms' in b
    if args.face_only:
        if full or args.partial or args.split_only or "views" not in b.get("portrait",{}):
            a.error("--face-only is for head input with the 9 directions measured and no arms")
        cfg.setdefault("markers",{})
    elif full:whole.stage(cfg)
    elif not (args.partial or args.split_only):
        raise ValueError('Both arms are not set up. See references/whole-body.md. For a partial prototype without arms only, use --partial')
    base=args.project.resolve().parent
    source=base/cfg['source']
    w,h=png(source)
    atlas=cfg.get('atlas',max(2048,1<<math.ceil(math.log2(max(w,h)+12))))
    if atlas not in (512,1024,2048,4096,8192):
        raise ValueError('Check the atlas size')
    dims=list(map(str,(w,h,atlas)))
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    (out/'export').mkdir()
    shutil.copyfile(source,out/'source.png')
    with tempfile.TemporaryDirectory(dir=out) as t:
        tmp=Path(t)
        art=native(tmp,'art')
        parts=materials(cfg,out,dims,art,args.parts)
        files={} if args.parts else cfg.get('files',{})
        for key,filename in files.items():
            path=parts/(name(key)+'.png')
            asset=base/filename
            if png(asset)!=(w,h):
                raise ValueError(f'The layer size does not match the original: {key}')
            shutil.copyfile(asset,path)
        saved=dict(cfg,source='source.png',files={key:'parts/'+key+'.png' for key in files})
        if full and not args.parts:
            lines=[name(b.get('trunk','Body'))]
            for side,arm in b['arms'].items():
                if not arm.get('cuts'):continue
                keys=whole.layers(arm,side)
                for label,key in zip(('hand','sleeve','shoulder'),reversed(keys)):
                    edge=arm['cuts'][label]
                    if len(edge.splitlines())!=1:raise ValueError('Give each path on one line')
                    amount=int(arm.get('overlap',{}).get(label,{'hand':5,'sleeve':10,'shoulder':9}[label]))
                    lines.append(f'{name(key)} {amount} {edge}')
            if len(lines)>1:
                pieces.partition(lines,out,art,dims)
            pieces.prepare(cfg,base,out,art,dims,png)
        if not args.parts:
            for group in subdivisions(cfg):
                pieces.partition(group,out,art,dims)
        prepare_eyes(saved,base,parts,args.parts,(w,h),atlas,args.partial,face_only=args.face_only)
        if args.split_only:
            if not any(parts.glob('*.png')):
                raise ValueError('Give cuts or files')
            dump(out/'project.json',saved)
            return
        if full:
            elbow.measure(cfg,args.parts or parts)
            sleeves.measure(cfg,args.parts or parts)
        project,part,layers,expr=register(cfg,w,h,args.face_only)
        hidden=set(cfg.get('hidden',[]))
        projected=set()
        for side,arm in b.get('arms',{}).items():
            if arm.get('armhole',{}).get('overlap'):
                projected.add(whole.layers(arm,side)[0])
            for layer in arm.get('variants',{}).values():hidden.update(pieces.drawings(layer) if 'library' in arm else [layer])
            drape=arm.get('drape',{})
            if 'raised' in drape:
                if drape.get('profile'):projected.add(drape['raised'])
                else:hidden.add(drape['raised'])
        hidden.update(features.source_hidden(cfg['features']))
        if args.parts:
            saved['cuts']=[]
            saved['body']['presplit']=True
            for arm in saved['body'].get('arms',{}).values():arm.pop('cuts',None)
            saved['files']={key:'parts/'+key+'.png' for key in layers}
        dump(out/'project.json',saved)
        for key in layers:
            path=parts/(key+'.png')
            if args.parts and not path.exists():
                shutil.copyfile(args.parts/path.name,path)
            if png(path)!=(w,h):
                raise ValueError(f'The layer size does not match the original: {key}')
        if set(p.stem for p in parts.glob('*.png'))!=set(layers) or hidden-set(layers):
            raise ValueError('Match the layer names in cuts, files, order and features')
        (out/'order.txt').write_text(''.join(f'{k} {int(k not in hidden)}\n' for k in layers))
        (out/'psd.txt').write_text(f'{w} {h}\n'+' '.join(sorted(hidden)))
        visibility.ink_targets(cfg,out)
        result=subprocess.check_output([art,'pack',*dims],cwd=out,text=True)
        layout={k:list(map(int,values)) for k,*values in map(str.split,result.splitlines())}
        if (1+max(row[-1] for row in layout.values()))*atlas**2>8192**2:
            print('Note: the total texture area exceeds the preview limit of 8192². Adjust the material sizes and the atlas',file=sys.stderr)
        dump(out/'layout.json',layout)
        bind(project,part,layers,layout,atlas)
        if projected:
            (out/'neutral').mkdir()
            data='\n'.join(line for key,mesh in zip(layers,project.meshes) if key in projected
                           for line in neutral_mesh(project,mesh,key,layout[key],atlas))
            subprocess.run([art,'neutral',*dims],cwd=out,input=data,text=True,check=True)
        if not args.no_psd:
            subprocess.run([native(tmp,'psd'),*layers],cwd=out,check=True)
        export(cfg,out,project,expr,layout,args.face_only)


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,subprocess.CalledProcessError) as error:
        sys.exit(f'Generation error: {error}')

