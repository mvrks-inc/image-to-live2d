"""The pointing finger's axis declared in Pointing, fitted to the *distal* 60% of the painted index.

The builder packs each finger unscaled into a separate atlas rectangle.
Work in source pixels during export. Re-read the packed atlas and
Cubism's UVs/vertices at the Hand pose for the independent production check.
"""
from bisect import bisect_right
from math import atan2, degrees, dist, isfinite
from pathlib import Path
import json
import struct
import subprocess

import toolchain
from . import digits, pieces, whole


def _require(ok, text):
    if not ok:
        raise ValueError("Pointing: " + text)


def enabled(arm):
    """A model can leave one arm out of the declaration with point_enabled: false."""
    use=arm.get('point_enabled',True)
    _require(type(use) is bool,'point_enabled must be true / false')
    return use and 'Point' in arm.get('variants',{})


def target_limits(arm, direction):
    """Joint ranges written in Pointing. Positive direction is screen right.

    Let the elbow cross the torso, keeping the upper arm near the silhouette.
    The shoulder and elbow limits are mirrored in canvas space. Do not change
    the model keys used by the other motions.
    """
    overrides = arm.get('point_limits', {})
    _require(isinstance(overrides,dict) and set(overrides)<={'arm','elbow','wrist'},
             'point_limits takes ranges for arm, elbow and wrist')
    result = {}
    for joint, (low,high) in dict(arm=(-80,21),elbow=(-110,140),wrist=(-22,22)).items():
        if direction < 0:
            low,high = -high,-low
        floor,ceiling = whole.bounds(arm,joint)
        pair = overrides.get(joint, (max(low,floor),min(high,ceiling)))
        _require(isinstance(pair,(tuple,list)) and len(pair)==2 and
                 all(type(x) in (int,float) and isfinite(x) for x in pair) and
                 floor<=pair[0]<=0<=pair[1]<=ceiling and pair[0]<pair[1],
                 joint+': the pointing range is outside its range of motion or does not include the rest pose')
        result[joint] = list(pair)
    return result


def registration_limits(body, declaration):
    """Narrow a previous build's declarations without enlarging custom limits."""
    meshes = {item['Finger']['Mesh']:item for item in declaration['Arms']}
    for side,arm,style,key,_ in hands(body):
        entry = meshes.get('ArtMesh'+key)
        if style=='PointSide' and entry is None:
            continue
        _require(entry, key+': missing pointing declaration')
        for joint, (low,high) in target_limits(arm,whole.arm_side(arm,body)).items():
            axis = whole.axis(joint,side)
            a,b = entry['Params'][axis]
            span = [max(a,low),min(b,high)]
            _require(span[0]<=0<=span[1] and span[0]<span[1],axis+': check the pointing range')
            entry['Params'][axis] = span


def hands(body, *, include_side=True):
    """Keep the primary arms in L/R order, then list optional side views."""
    for style in (('Point','PointSide') if include_side else ('Point',)):
        for side in 'LR':
            arm = body.get('arms', {}).get(side, {})
            if not enabled(arm) or style not in arm['variants']:
                continue
            _require(style in arm.get('library', {}), side+': the index finger of '+style+' is not measured')
            key = arm['variants'][style] + 'Index'
            slot = list(arm['variants']).index(style) + 1
            yield side, arm, style, key, {'ParamSign'+side: slot}


def _eyes(cfg):
    eyes = cfg['features'].get('eyes', {})
    _require(all(eyes.get(s, {}).get('iris') for s in 'LR'), 'Left and right iris layers are required')
    return ['ArtMesh'+eyes[s]['iris'] for s in 'LR']


def _uv_pixels(out, box, uv, core=False):
    l,t,r,b,u,v,page = box
    path = Path(out)/'export'/f'atlas{page}.png'
    with path.open('rb') as stream:
        header = stream.read(24)
    _require(len(header)==24 and header.startswith(b'\x89PNG\r\n\x1a\n'), 'Check the atlas PNG')
    w,h = struct.unpack('>II', header[16:])
    _require(0<=u<u+r-l<=w<=8192 and 0<=v<v+b-t<=h<=8192, 'The hand shape rectangle is outside the atlas')
    coords = [(x*w+l-u, (1-y if core else y)*h+t-v) for x,y in uv]
    # The builder adds a two-pixel transparent margin to each mesh.
    _require(len(coords)>=4 and dist(coords[0],(l-2,t-2))<.01 and
             dist(coords[-1],(r+2,b+2))<.01, 'The mesh UVs and the atlas rectangle do not match')
    return coords


def _opaque(out, box):
    l,t,r,b,u,v,page = box
    w,h = r-l,b-t
    path = Path(out)/'export'/f'atlas{page}.png'
    # Read the actual packed texture, not the unscaled hand library.
    with path.open('rb') as stream:
        result = subprocess.run([toolchain.ffmpeg(),'-v','error','-f','image2pipe','-c:v','png','-i','pipe:0',
            '-vf',f'crop={w}:{h}:{u}:{v}:exact=1,alphaextract','-frames:v','1',
            '-pix_fmt','gray','-f','rawvideo','pipe:1'],stdin=stream,stdout=subprocess.PIPE)
    alpha = result.stdout
    _require(result.returncode==0 and len(alpha)==w*h, 'Cannot read the index finger\'s opacity: '+path.name)
    return [(l+i%w+.5,t+i//w+.5) for i,a in enumerate(alpha) if a>128]


def _axis(pixels, root, tip):
    """Split by projection, not image Y: the hand can be mirrored or rotated."""
    _require(len(pixels)>=12 and dist(root,tip)>1, 'The index finger does not have enough opaque pixels or length')
    x,y = root
    dx,dy = tip[0]-x,tip[1]-y
    length = dist(root,tip)
    def axis(p):
        return ((p[0]-x)*dx+(p[1]-y)*dy)/length
    extent = list(map(axis,pixels))
    lo,hi = min(extent),max(extent)
    _require(hi-lo>4, 'The index finger is not long enough')
    begin = hi-.60*(hi-lo)
    middle = hi-.30*(hi-lo)
    groups = [[],[]]
    for point,d in zip(pixels,extent):
        if d>=begin:
            groups[int(d>=middle)].append(point)
    _require(min(map(len,groups))>=3, 'Both halves of the 60% toward the tip need opaque pixels')
    a,b = [tuple(sum(k)/len(g) for k in zip(*g)) for g in groups]
    _require(axis(b)-axis(a)>1 and axis(tip)>middle, 'Check the fingertip direction or the measured positions')
    # Constrain the line to pass through score.compose's exact fingertip.
    # Its other end lies at the base plane of the distal 60 percent.
    scale = (axis(tip)-begin)/(axis(b)-axis(a))
    base = tuple(t-scale*(j-i) for t,i,j in zip(tip,a,b))
    return base, (a,b)


def _locate(uv, point):
    """Barycentric coordinates in the same two triangles as build_avatar.bind."""
    xs,ys = (sorted(set(axis)) for axis in zip(*uv))
    n = len(xs)
    _require(n>=2 and len(ys)>=2 and n*len(ys)==len(uv) and
             all(p==(xs[i%n],ys[i//n]) for i,p in enumerate(uv)), 'The vertex order of the index finger differs from the production version')
    def cell(values,x):
        _require(values[0]-.001<=x<=values[-1]+.001, 'The index finger target point is outside the mesh')
        i = min(len(values)-2,max(0,bisect_right(values,x)-1))
        return i,max(0.,min(1.,(x-values[i])/(values[i+1]-values[i])))
    x,u = cell(xs,point[0])
    y,v = cell(ys,point[1])
    k = y*n+x
    if u+v<=1:
        weights = [(k,1-u-v),(k+n,v),(k+1,u)]
    else:
        weights = [(k+1,1-v),(k+n,1-u),(k+n+1,u+v-1)]
    return [[i,w] for i,w in weights if w>0]


def _blend(pts,weights):
    _require(weights and all(type(i)==int and 0<=i<len(pts) and type(w) in (float,int)
             and 0<w<=1 for i,w in weights) and abs(sum(w for _,w in weights)-1)<1e-6,
             'Check the vertices and weights of the index finger')
    return tuple(sum(pts[i][j]*w for i,w in weights) for j in (0,1))


def _angle(a,b,c,d):
    x,y = b[0]-a[0], b[1]-a[1]
    u,v = d[0]-c[0], d[1]-c[1]
    _require(dist(a,b)>1 and dist(c,d)>1 and all(map(isfinite,(x,y,u,v))), 'Invalid finger axis length')
    return abs(degrees(atan2(x*v-y*u,x*u+y*v)))


def _measure(out, box, arm, side, hand, style='Point'):
    fingers = pieces.geometry(arm,style)[0]
    digit = fingers['Index']
    tip = digits.flex(fingers,'Index',side)(*digit['tip'],hand)
    pixels = _opaque(out,box)
    _require(pixels and min(dist(p,tip) for p in pixels)<=max(4,digit['radius']*.75),
             side+': the fingertip is off the picture')
    root,centers = _axis(pixels,digit['root'],tip)
    return root,tip,centers


def side_axis(build, arm, side):
    """Measure the horizontal drawing separately from the declared Point mesh."""
    layout = json.loads((build/'layout.json').read_text(encoding='utf-8'))
    box = layout[arm['variants']['PointSide']+'Index']
    root,tip,_ = _measure(build,box,arm,side,{},'PointSide')
    return dict(root_px=root,tip_px=tip)


def _mesh_uv(model, mesh):
    return [tuple(model.uvs[i:i+2]) for i in range(mesh.uv,mesh.uv+mesh.nv*2,2)]


def declare(cfg, model, layout, out):
    """Export one measured finger per pointing shape on each enabled arm."""
    candidates = list(hands(cfg['body']))
    if not candidates:
        return None
    meshes = {m.name:m for m in model.meshes}
    params = {p.name:p for p in model.params}
    eyes = _eyes(cfg)
    _require(len(set(eyes))==2 and all(k in meshes for k in eyes), 'Left and right iris meshes are required')
    entries = []
    for side,arm,style,key,hand in candidates:
        name = 'ArtMesh'+key
        _require(name in meshes and key in layout, name+': the pointing mesh does not exist')
        mesh = meshes[name]
        box = layout[key]
        _require(box[-1]==mesh.tex, name+': check the atlas number')
        selector = 'ParamSign'+side
        _require(selector in params and hand[selector] in params[selector].keys,
                 name+': check the hand shape number')
        uv = _uv_pixels(out,box,_mesh_uv(model,mesh))
        root,tip,_ = _measure(out,box,arm,side,hand,style)
        direction = whole.arm_side(arm,cfg['body'])
        limits = {}
        for joint,(lo,hi) in target_limits(arm,direction).items():
            pid = whole.axis(joint,side)
            _require(pid in params, pid+' does not exist')
            _require(min(params[pid].keys)<=lo<hi<=max(params[pid].keys), pid+' is outside its range')
            limits[pid] = [lo,hi]
        finger = dict(Mesh=name,Root=_locate(uv,root),Tip=_locate(uv,tip))
        entries.append(dict(Params=limits,Finger=finger,Hand=hand))
    return dict(Arms=entries,Eyes=eyes)


def _audit(cfg, layout, out, declaration, projected, *, include_side=True):
    candidates = list(hands(cfg['body'],include_side=include_side))
    if not candidates and declaration is None:
        return {'arms':[]}
    _require(candidates and declaration and {'Arms','Eyes'} <= declaration.keys() and declaration['Eyes']==_eyes(cfg)
             and len(candidates)==len(declaration['Arms']), 'The arms and eyes of the declaration and the production data do not match')
    report=[]
    for (side,arm,style,key,hand),item in zip(candidates,declaration['Arms']):
        finger = item['Finger']
        name = 'ArtMesh'+key
        _require(finger['Mesh']==name and hand==item['Hand'], name+': the hand shape does not match')
        box = layout[key]
        uv,xy = projected(name,box)
        expected,tip,centers = _measure(out,box,arm,side,hand,style)
        # Compare the rendered segment against independently sampled painted
        # centroids. Never estimate the silhouette's direction from the declaration.
        a,b = [_blend(xy,_locate(uv,p)) for p in centers]
        root_px,tip_px = [_blend(xy,finger[k]) for k in ('Root','Tip')]
        angle = _angle(root_px,tip_px,a,b)
        _require(angle<=1, f'{name}: differs from the axis of the 60% toward the tip by {angle:.4f}° (limit 1°)')
        _require(dist(_blend(uv,finger['Tip']),tip)<.05, name+': the tip is off the measured fingertip')
        _require(dist(_blend(uv,finger['Root']),expected)<.25, name+': the root is off the end of the 60% toward the tip')
        report.append(dict(mesh=name,root_px=list(root_px),tip_px=list(tip_px),
                           centroids_px=[list(a),list(b)],angle_error_deg=angle))
    return {'arms':report}


def audit(cfg, model, layout, out, declaration):
    """Recheck the declaration against the source binder before SDK load."""
    def projected(name,box):
        mesh = next(m for m in model.meshes if m.name==name)
        uv = _uv_pixels(out,box,_mesh_uv(model,mesh))
        return uv,uv
    return _audit(cfg,layout,out,declaration,projected)


def audit_build(build, declaration, probe):
    """Re-read ink and use the SDK's actual Hand-pose vertex positions and UVs."""
    build=Path(build)
    def read(name):
        return json.loads((build/name).read_text(encoding='utf-8'))
    arms = {a['mesh']:a for a in probe.get('arms',[])}
    _require(len(arms)==len(probe.get('arms',[]))==len((declaration or {}).get('Arms',[])),
             'The number of arms actually checked differs from the number declared')
    def projected(name,box):
        _require(name in arms, name+': there is no SDK check')
        data = arms[name]
        _require(data['texture']==box[-1] and data['opacity']>0 and
                 len(data['uv'])==len(data['xy'])==data['vertices'], name+': check the SDK vertices and display')
        return _uv_pixels(build,box,data['uv'],core=True), data['xy']
    cfg = read('project.json')
    # A checked package may declare only the primary hand on each arm.
    primary = sum(1 for _ in hands(cfg['body'],include_side=False))
    return _audit(cfg,read('layout.json'),build,declaration,projected,include_side=len(arms)>primary)
