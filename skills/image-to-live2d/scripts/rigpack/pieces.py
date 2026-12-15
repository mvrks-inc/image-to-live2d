"""Bind registered drawings, preserving the same wrist and articulated controls for every pose."""
from math import cos,sin,radians,dist
from pathlib import Path
import re,subprocess,shutil
from . import digits, limb

FINGERS=digits._NAMES
def key(s):
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,38}',s):raise ValueError(f'Invalid layer ID {s}')
    return s

def hand(arm,side):
    return arm.get('layers',{}).get('hand','Hand'+side)

def groups_for_arm(arm,side):
    return [hand(arm,side),*arm.get('variants',{}).values()]

def drawings(base):
    return [base]+[key(base+f) for f in FINGERS]

def references(cue):
    """Include the resting grip reference even when it stays hidden."""
    shapes=cue.get('shapes',[])
    names={g['variant'] for g in shapes if 'variant' in g}
    if any(g.get('grip') for g in shapes):
        names.add('Relax')
    return names


def _fold(spec):
    fraction=spec['fold']
    if type(fraction) not in (int,float) or not .2<=fraction<=1:
        raise ValueError("fold is the ratio of the finger's projected length at full curl (0.2 to 1)")
    return fraction


def setup(cfg):
    b=cfg['body']
    order=cfg['order']
    sections=b.get('sections',{})
    trunk=b.get('trunk','Body')
    if sections and not set(sections)&set(order):
        i=order.index(trunk)
        order[i+1:i+1]=reversed(sections)
    for side,a in b['arms'].items():
        if 'library' not in a:continue
        if set(a['fingers'])!=set(FINGERS):raise ValueError('Measure the 5 fingers on both sides')
        a['variants']={key(k):key(k+side) for k in a['library']}
        if 'fold' in a['library'].get('Relax',{}):
            # Use the resting drawing's knuckles to size a shared curled profile.
            fold=_fold(a['library']['Relax'])
            def length(f):
                root,tip=(dist(a['wrist'],f[key]) for key in ('root','tip'))
                return root+fold*max(0,tip-root)
            a['grip_length']=max(length(f) for f in a['fingers'].values())
        main=hand(a,side)
        ids=[x for base in groups_for_arm(a,side) for x in drawings(base)]
        if main in order and main+'Index' not in order:
            i=order.index(main)
            order[i:i+1]=ids
        if not set(ids)<=set(order):raise ValueError('Add the palm and 5 fingers of each hand shape to order')
        for item in ids:
            # Extra poses are authored as separate drawings. Their fine articulation
            # is local to each digit, so no full-hand subpixel grid is needed.
            step=a['width']*(.065 if item.startswith(main) else .105)
            cfg.setdefault('step',{}).setdefault(item,max(1.6,step))

def geometry(a,style):
    d=a['library'][style]
    u,v=d['wrist']
    x,y=a.get('joint',a['wrist'])
    r=radians(a['direction']+d.get('angle',0)*a['mirror'])
    k=a['width']/d['width']
    m=d.get('mirror',1)*a['mirror']
    c,s=k*cos(r),k*sin(r)
    length=d.get('length_scale',1)
    coeffs=(m*c,-s*length,m*s,c*length,x-m*c*u+s*v*length,y-m*s*u-c*v*length)
    def transform(i,j):
        return [x+m*c*(i-u)-s*(j-v)*length,y+m*s*(i-u)+c*(j-v)*length]
    fingers={}
    if len(d['bones'])!=5:raise ValueError('Give 5 fingers per hand shape, starting from the thumb')
    for name,chain in zip(FINGERS,d['bones']):
        if len(chain)!=9:raise ValueError('Give each finger as 4 points and a radius')
        pts=[transform(*chain[i:i+2]) for i in (0,2,4,6)]
        fingers[name]=dict(root=pts[0],tip=pts[-1],joints=pts[1:3],radius=k*chain[-1])
    return fingers,coeffs

def partition(rows,out,art,dims):
    (out/'limbs.txt').write_text('\n'.join(rows)+'\n')
    subprocess.run([art,'partition',*dims],cwd=out,check=True)


def prepare(cfg,base,out,art,dims,png):
    b=cfg['body']
    sections=b.get('sections',{})
    if sections and not b.get('presplit'):
        rows=[key(b.get('trunk','Body'))]
        for item,d in sections.items():
            if len(d['path'].splitlines())!=1:raise ValueError('A cut path contains a line break')
            rows.append(f"{key(item)} {int(d.get('overlap',2))} {d['path']}")
        partition(rows,out,art,dims)
    if b.get('presplit'):return
    patches=[]
    for patch in cfg.get('inlays',[]):
        path=patch['path']
        colors=patch.get('colors',[])
        if not colors:colors=['-1','-1']
        if len(colors)!=2 or not all(re.fullmatch(r'-1|[0-9a-fA-F]{6}',c) for c in colors) or len(path.splitlines())!=1:
            raise ValueError('Check the colors and areas of inlays')
        axis=list(map(float,patch.get('axis',[0,0,0,0])))
        if len(axis)!=4:raise ValueError('inlays.axis must be 4 coordinates')
        mode=patch.get('mode','over')
        if mode not in ('over','behind','feather','radial','source','extend'):raise ValueError('Invalid inlays.mode')
        if mode=='radial' and not 0<=axis[2]<axis[3]:raise ValueError('Make the inner radius smaller than the outer radius')
        if mode=='feather' and axis[0:2]==axis[2:]:raise ValueError('Give the fade direction')
        patches.append(' '.join(map(str,[key(patch['layer']),mode,*colors,*axis,path])))
    if patches:
        (out/'inlay.txt').write_text('\n'.join(patches)+'\n')
        subprocess.run([art,'inlay',*dims],cwd=out,check=True)
    lines=[]
    for side,a in b['arms'].items():
        if 'library' not in a:continue
        tone=a.get('match_hand_tone',True)
        if type(tone) is not bool:raise ValueError('match_hand_tone must be a boolean')
        lines.append(key(hand(a,side))+(' -' if tone else ' - keep'))
        for f in FINGERS:
            d=a['fingers'][f]
            if len(d['path'].splitlines())!=1:raise ValueError('A finger outline path contains a line break')
            lines.append(f+' '+d['path'])
        for style,d in a['library'].items():
            src=d['sheet']
            if Path(src).name!=src or not re.fullmatch(r'[\w-]+\.png',src) or src=='source.png':raise ValueError('The hand shape grid must be a PNG directly in the project')
            size=png(base/src)
            if not (out/src).exists():shutil.copyfile(base/src,out/src)
            fingers,params=geometry(a,style)
            lines.append(' '.join(map(str,[a['variants'][style],src,*size,*d['box'],*params,*d['wrist'],d['width']])))
            for f in FINGERS:
                info=fingers[f]
                lines.append(' '.join(map(str,[f,*info['root'],*info['joints'][0],*info['joints'][1],*info['tip'],info['radius']])))
    if lines:
        (out/'hands.txt').write_text('\n'.join(lines)+'\n')
        subprocess.run([art,'hands',*dims],cwd=out,check=True)

def profile(arm):
    profiles=[k for k,v in arm.get('library',{}).items() if v.get('turn_from')]
    if len(profiles)>1:raise ValueError('Give turn_from on one side view per hand')
    if not profiles:return None
    edge=profiles[0]
    sources=arm["library"][edge]["turn_from"]
    if not isinstance(sources,list) or any(not isinstance(k,str) or not k or k==edge for k in sources):
        raise ValueError("turn_from takes an array of the hand shape names that turn to the side view")
    return edge


def turn(arm,side,style,fingers):
    """Turn the palm toward the edge view. Keep the wrist and digit diameters."""
    edge=profile(arm)
    if not edge or (style or 'default') not in arm['library'][edge]['turn_from']:
        return None
    key='ParamHandTurn'+side
    anchor=complex(*arm['wrist'])
    target=geometry(arm,edge)[0]
    def basis(data):
        axis=sum(complex(*d['tip'])-anchor for n,d in data.items() if n!='Thumb')
        if not axis:raise ValueError('Check the fingertips and wrist of the hand shape turned to the side')
        axis/=abs(axis)
        offsets=[((complex(*d['tip'])-anchor)/axis).imag for d in data.values()]
        return axis,max(arm['width'],max(offsets)-min(offsets))
    unit,width=basis(fingers)
    dest,span=basis(target)
    ratio=min(1.,span/width)
    reach=max(arm['width'],abs(complex(*fingers['Middle']['root'])-anchor))
    def move(x,y,p,digit=None):
        amount=p.get(key,0)
        if not amount:return x,y
        z=complex(x,y)
        v=(z-anchor)/unit
        # The palm narrows gradually from the cuff to the knuckles.
        u=digits._smooth(v.real/reach)
        lateral=v.imag
        if digit:
            # Compress only the finger centerline, tapering off the common
            # palm deformation after the knuckle. Finger tips stay round.
            root,tip=[(complex(*fingers[digit][k])-anchor)/unit for k in ('root','tip')]
            length=tip.real-root.real
            if length>0:
                t=max(0,min(1,(v.real-root.real)/length))
                center=root.imag+t*(tip.imag-root.imag)
                lateral+=digits._smooth(t*length/(2*fingers[digit]['radius']))*(center-lateral)
        end=anchor+dest*complex(v.real,v.imag-(1-ratio)*lateral)
        result=z+amount*u*(end-z)
        return result.real,result.imag
    return move


def _profile_grip(arm,side,fingers):
    """Roll the palm and gather the fingers toward the forearm axis."""
    anchor=complex(*arm['wrist'])
    fore=anchor-complex(*arm['elbow'])
    fore/=abs(fore)
    tips=[complex(*d['tip'])-anchor for d in fingers.values()]
    roots=[complex(*d['root'])-anchor for d in fingers.values()]
    # Short, bent fingers can point back at the wrist. Weight the extended
    # digits more heavily so an outstretched finger leads the turn.
    radius=max(map(abs,tips))
    axis=sum(v*(abs(v)/radius)**4 for v in tips) if radius else 0
    if not axis:raise ValueError("Check the grip direction and the wrist")
    axis/=abs(axis)
    width=arm['width']
    span=max(abs((v/axis).imag) for v in tips+roots)
    thin=width/max(width,2*span)
    hinge=min(width,.5*arm['grip_length'])
    reach=min(1.,(arm['grip_length']-hinge)/max(radius-hinge,1e-6))
    key='ParamGrip'+side
    def close(x,y,p):
        z=complex(x,y)-anchor
        v=z/axis
        t=p.get(key,0)*digits._smooth(v.real/hinge)
        a=v.real-(1-reach)*max(0,v.real-hinge)
        dest=fore*complex(a,v.imag*thin)
        out=anchor+z+t*(dest-z)
        return out.real,out.imag
    return close


def grip(arm,side,style,fingers):
    """Turn the knuckles toward the palm on a common surface, so seams stay joined."""
    if 'grip_length' in arm:
        return _profile_grip(arm,side,fingers)
    spec=arm['library'].get(style or 'Relax',{})
    if 'fold' not in spec:return None
    fraction=_fold(spec)
    anchor=complex(*arm['wrist'])
    chain=[d for k,d in fingers.items() if k!='Thumb']
    # Give each finger one vote for the axis, regardless of its reach.
    rays=[complex(*d['tip'])-anchor for d in chain]
    direction=sum(v/abs(v) for v in rays if v)
    if not direction:raise ValueError("Check the grip direction and the wrist")
    direction/=abs(direction)
    hinge=sum(((complex(*d['root'])-anchor)/direction).real for d in chain)/len(chain)
    if hinge<=0:raise ValueError("Check the wrist and the finger bases")
    if style is None:
        # Prepare a long resting hand to meet the shorter intermediate one.
        # A shorter resting drawing already clears the silhouette.
        reach=max(abs(complex(*d['tip'])-anchor) for d in chain)
        relaxed=geometry(arm,'Relax')[0]
        target=max(abs(complex(*d['tip'])-anchor) for d in relaxed.values())
        if reach<=max(hinge,target):return None
        fraction=max(.2,(target-hinge)/(reach-hinge))
    key='ParamGrip'+side
    def close(x,y,p):
        t=p.get(key,0)
        t=min(1.,2*t) if style is None else max(0.,2*t-1.)
        if not t:return x,y
        z=(complex(x,y)-anchor)/direction
        # Keep the wrist fixed. As fingers bend toward the palm their projected
        # reach shrinks, and their spread tapers at the base of the fingers.
        a=z.real-t*(1-fraction)*max(0,z.real-hinge)
        b=z.imag*(1-.16*t*digits._smooth(z.real/hinge))
        out=anchor+direction*complex(a,b)
        return out.real,out.imag
    return close


def rig(model,part,a,side,outer,branches):
    if any('fold' in d for d in a['library'].values()):
        model.param('ParamGrip'+side,[0,.5,1],0)
    if profile(a):model.param('ParamHandTurn'+side,[0,1],0)
    for style,base in zip([None,*a['library']],groups_for_arm(a,side)):
        fingers=geometry(a,style)[0] if style else a['fingers']
        project=turn(a,side,style,fingers)
        close=grip(a,side,style,fingers)
        attach=outer
        if close:
            x,y=a['wrist']
            r=max(dist((x,y),f['tip'])+2*f['radius'] for f in fingers.values())
            attach=model.warp('WarpGrip'+base,outer,part,['ParamGrip'+side],
                              (x-r,y-r,2*r,2*r),32,32,close)
        def view(digit):
            if not project:return attach
            x,y=a['wrist']
            r=max(dist((x,y),f['tip'])+2*f['radius'] for f in fingers.values())
            return model.warp('WarpTurn'+base+(digit or ''),attach,part,['ParamHandTurn'+side],
                              (x-r,y-r,2*r,2*r),28,28,lambda x,y,p:project(x,y,p,digit))
        branches[base]=view(None)
        for finger in digits._fingers(dict(fingers=fingers),side):
            i,(x,y),(u,v),radius=finger
            name=FINGERS[i]
            curl,fan=digits._ids(name,side)
            if not style:
                label=('Left ' if side=='L' else 'Right ')+digits._LABELS[i]
                model.param(curl,[0,1],0,label+' curl')
                model.param(fan,[-1,0,1],0,label+' spread')
            length=dist((x,y),(u,v))
            r=length+2.5*radius
            # Affine sections along the proximal, middle and distal phalanges.
            # The attachment stays registered, including on a mirrored drawing.
            fn=digits.flex(fingers,name,side)
            branches[base+name]=model.warp('Warp'+base+name,view(name),part,[curl,fan],(u-r,v-r,2*r,2*r),20,20,fn)

def group_map(cfg,keys):
    b=cfg['body']
    groups={'PartModel':[b.get('trunk','Body')]}
    groups['PartHair']=[x['layer'] for x in cfg.get('hair',[])]
    for k in b.get('sections',{}):groups['Part'+k]=[k]
    for side,a in b.get('arms',{}).items():
        owned=limb.surfaces(a,side)
        groups['PartArm'+side]=[owned[k] for k in ('shoulder','sleeve','lining','upper') if k in owned]
        if a.get('drape'):groups['PartCloth'+side]=[a['drape'].get(k) for k in ('layer','raised')]
        groups['PartHand'+side]=[k for base in groups_for_arm(a,side) for k in drawings(base)]
    face=[k for k in keys if k not in cfg['order']]
    features=cfg['features']
    m=features.get("mouth",{})
    groups['PartMouth']=[m.get(k) for k in ('open','closed','rim','tongue')]
    groups['PartFace']=[features.get('eye_shadow'),features.get('skin'),features.get('blush'),*features.get('nose',{}).values(),*features.get('shade',{}).values()]
    groups['PartEyes']=[k for k in face if k not in groups['PartMouth'] and k not in groups['PartFace']]
    return {k:g for g,layers in groups.items() for k in layers if k in keys}


