"""Pose-independent, registered full-body hierarchy. All coordinates are in source pixels."""
from math import hypot,dist,cos,sin,radians,ceil,isfinite
from .acting import _ramp as ramp,_point,_turn as rotate,_check,TURN,LIFT,BREATH,X,Y,Z
from . import digits, ears, target, pieces, portrait, sleeves, ribcage, turn as head_turn
from .limb import ROLES, layers, cuff, surfaces, direction as arm_side

HIP,RISE,CLOTH="ParamHip","ParamHipY","ParamSkirtLag"
LEAN,TWIST,SHRUG="ParamLean","ParamTurn","ParamShrug"
AXES=('arm','elbow','wrist','depth')
LIMITS=dict(arm=80,elbow=150,wrist=60)
def axis(key,side):
    return 'Param'+key.title()+side

def arm_defaults(arm):
    """Two-sided joint limits, so both arms can lift away from a separately painted torso."""
    arm.setdefault('backing',False)
    limits=arm.setdefault('limits',{})
    for k,bound in LIMITS.items():
        limits.setdefault(k,[-bound,bound])

def stage(cfg):
    b=cfg['body']
    _check(b)
    ears.validate(cfg)
    for key in ("ribcage","stance","articulated_arms"):
        if type(b.get(key,False)) is not bool:
            raise ValueError(f"body.{key} must be true or false")
    if b.get("stance") and not b.get("cropped",True):
        floor=b.get("floor")
        if type(floor) not in (int,float) or not isfinite(floor) or floor<=b["waist"][1]:
            raise ValueError("Measure body.floor below the waist for the planted feet")
    if type(b.setdefault("torso_projection", bool(b.get("neck") or b.get("ribcage")))) is not bool:
        raise ValueError("body.torso_projection must be true or false")
    if b.get('articulated_arms') and not (b.get('weight_shift') and b.get('ribcage') and b['torso_projection']):
        raise ValueError("Articulated arms need weight_shift, ribcage and torso_projection")
    if any('garment' in spec for spec in b.get('sections',{}).values()):
        from . import garment
        garment.validate(b)
    pieces.setup(cfg)
    portrait.register(cfg)
    if b.get('hand') is not None:
        raise ValueError('body.hand cannot be used. Split it into the left and right of body.arms')
    if set(b.get('arms',{}))!={'L','R'}:
        raise ValueError('Whole-body production needs the character\'s left and right body.arms.L and R. Fill in missing surfaces in the materials first')
    used=set()
    for side,a in b['arms'].items():
        pts=[_point(a,k) for k in ('shoulder','elbow','wrist','tip')]
        if min(dist(u,v) for u,v in zip(pts,pts[1:]))<2:
            raise ValueError('Not enough distance between the shoulder, elbow, wrist and fingertip')
        if not a.get('fingers') or 'Index' not in a['fingers']:
            raise ValueError(side+': measure the root, tip and radius of the fingers on the original. Index is required')
        if 'cuts' in a and set(a['cuts'])!={'shoulder','sleeve','hand'}:
            raise ValueError('Splitting needs the cut areas shoulder, sleeve and hand')
        arm_defaults(a)
        if 'limits' in a:
            for k,(lo,hi) in a['limits'].items():
                if k not in AXES[:3] or not -160<=lo<0<hi<=160:raise ValueError('Each joint must be within ±160 degrees around neutral')
        edge=a.get('inner_edge',[])
        if edge and (len(edge)<2 or any(p[0]>=q[0] for p,q in zip(edge,edge[1:]))):raise ValueError('Put the y values of inner_edge in ascending order')
        if 'armhole' in a:
            sleeves.validate(a,layers(a,side),cfg['order'])
        owned=surfaces(a,side)
        extra=[v for k,v in owned.items() if k not in ROLES]
        names=layers(a,side)+list(a.get('variants',{}).values())+extra
        if cuff(a):
            if set(extra).intersection(b.get('sections',{})) or set(extra).intersection(cfg.get('hidden',[])):
                raise ValueError('Use separate visible arm layers for the lining and upper arm')
            if cuff(a).get('front_angle',70)>max(map(abs,bounds(a,'elbow'))):
                raise ValueError(side+': cuff.front_angle is outside the elbow range')
            a.setdefault('cuff_follow',False)
            unit=dist(a['shoulder'],a['elbow'])
            for role,n in zip(('lining','upper','shoulder','sleeve'),(50,50,40,65)):
                cfg.setdefault('step',{}).setdefault(owned[role],max(1.5,round(unit/n)))
        for name in names:
            if name in used:raise ValueError('Use separate parts for left and right: '+name)
            used.add(name)
        start=b.get('trunk','Body')
        if not set(names)&set(cfg['order']) and start in cfg['order']:
            idx=cfg['order'].index(start)+1
            cfg['order'][idx:idx]=names
        if not set(names)<=set(cfg['order']):raise ValueError('Put all the shoulders, sleeves, hands and variants in order')
        mesh=cfg.setdefault('step',{})
        mesh.setdefault(names[0],6)
        mesh.setdefault(names[1],6)
        mesh.setdefault(names[2],max(1.5,min(f['radius'] for f in a['fingers'].values())*.3))
    if b.get('trunk','Body') in used or b.get('trunk','Body') not in cfg['order']:
        raise ValueError('Separate the trunk from the arms and give body.trunk')
    if b.get('wave_side','L') not in b['arms']:raise ValueError('wave_side must be L or R')
    if b['waist'][1]<=b['shoulder'][1]:raise ValueError('Check the waist position')

def inside(b,a,x,y,guard=False):
    direction=arm_side(a,b)
    w=b['head'][2]
    levels=a.get('inner_edge')
    if levels:
        edge=levels[-1][1]
        for (ay,ax),(cy,cx) in zip(levels,levels[1:]):
            if y<=cy:
                edge=ax+(cx-ax)*max(0,(y-ay)/(cy-ay));break
    else:
        # Interpolate between upper arm, elbow and wrist along the actual limb.
        def near(p,q):
            dx,dy=q[0]-p[0],q[1]-p[1]
            t=min(1,max(0,((x-p[0])*dx+(y-p[1])*dy)/(dx*dx+dy*dy)))
            return hypot(x-p[0]-dx*t,y-p[1]-dy*t)
        pts=[a[k] for k in ('shoulder','elbow','wrist','tip')]
        d=min(near(u,v) for u,v in zip(pts,pts[1:]))
        return ramp(.55*w,.20*w,d)
    r=a.get('blend',w*.26)
    extra=a.get('backing_bleed',r*1.25)*ramp(a['shoulder'][1],a['elbow'][1],y) if guard else 0
    return ramp(-r,r,direction*(x-edge)+extra)

def waist_scale(b):
    """Nominal belt displacement per unit of hip travel and rise."""
    width,height=b['head'][2:]
    return .084*width,-.050*min(height,b['waist'][1]-b['shoulder'][1])

def chest_weight(sy,by,y):
    """Share motion along the spine, easing into the shoulder and belt."""
    t=max(0.,min(1.,(by-y)/(by-sy)))
    return t*(.8+.2*t*(3-2*t))

def upper(b,x,y,p):
    sx,sy=b['shoulder']; bx,by=b['waist']; w,h=b['head'][2:]
    span=min(h,by-sy)
    t=chest_weight(sy,by,y)
    side=max(-1,min(1,(x-bx-(sx-bx)*t)/w))
    chest=t*ramp(sy-.42*h,sy+.08*h,y)
    ang=p[TURN]/10
    if b.get('ribcage'):
        width,_=ribcage.projection(p[TURN])
        return (w*side*(width*t*ramp(sy-.54*span,sy,y)+.012*chest*p[BREATH]),
                -span*(.104*p[LIFT]+.018*p[BREATH])*t)
    if b.get('torso_projection'):
        # Orthographic shoulder projection. Use the same linear interpolation
        # between neutral and the two extreme keys as the exported mesh.
        width=(cos(radians(10))-1)*abs(ang)
        return (w*side*chest*(width+.012*p[BREATH]),
                -span*(.104*p[LIFT]+.018*p[BREATH])*t)
    return (.135*w*ang*t+.012*w*side*chest*p[BREATH],
            -span*(.104*p[LIFT]+.018*p[BREATH])*t + .057*span*ang*side*chest)

def twist(b,x,y,p):
    sx,sy=b['shoulder'];bx,by=b['waist'];w,h=b['head'][2:]
    span=min(h,by-sy)
    t=chest_weight(sy,by,y)
    side=max(-1,min(1,(x-sx)/w))
    level=t*ramp(sy-.48*span,sy,y)
    if b.get('torso_projection') or b.get('ribcage'):
        return (.17*w*t*p[LEAN], span*level*(.09*side*p[TWIST]-.031*p[SHRUG]))
    return (.055*w*t*p[LEAN]-.043*w*level*side*abs(p[TWIST]),
            span*level*(.046*side*p[TWIST]-.031*p[SHRUG]))

def anchor(b,a,p):
    x,y=a['shoulder']
    u,v=upper(b,x,y,p);r,s=twist(b,x,y,p)
    return x+u+r,y+v+s

def bounds(a,key):
    if key=='depth':return (-.12,.12)
    return a.get('limits',{}).get(key,[-LIMITS[key],LIMITS[key]])

def joint(b,a,kind,x,y,value,local=False):
    ex,ey=a[dict(arm='shoulder',elbow='elbow',wrist='wrist',depth='shoulder')[kind]]
    dx,dy=x-ex,y-ey
    if local:
        falloff=inside(b,a,x,y,True)
        if kind!='wrist':
            sx,sy=a['shoulder']
            falloff*=ramp(0,dist(a['shoulder'],a['elbow'])*.52,hypot(x-sx,y-sy))
        if kind in ('elbow','wrist'):
            prev=a['shoulder' if kind=='elbow' else 'elbow']
            reach=dist((ex,ey),prev)
            along=(dx*(ex-prev[0])+dy*(ey-prev[1]))/reach
            falloff*=ramp(-.22*reach,.18*reach,along)
            if kind=='wrist':
                h=max(dist(a['wrist'],f['tip']) for f in a['fingers'].values())
                falloff=ramp(-.26*h,.05*h,along)*ramp(1.94*h,1.04*h,hypot(dx,dy))
        value*=falloff
    if kind=='depth':
        return x+dx*value,y+dy*value
    m,n=rotate(dx,dy,radians(value))
    return ex+m,ey+n

def validate_sections(rows):
    if not rows or any(len(r)!=5 or not all(map(isfinite,r)) or r[1]>=r[2] or r[3]>=r[4] for r in rows) or any(x[0]>=y[0] for x,y in zip(rows,rows[1:])):
        raise ValueError('Set the cloth cross sections in height order, with space between the left and right edges')

def section_shift(rows,x,y):
    row=rows[0] if y<=rows[0][0] else rows[-1]
    for low,high in zip(rows,rows[1:]):
        if low[0]<=y<high[0]:
            f=(y-low[0])/(high[0]-low[0])
            row=[i+(j-i)*f for i,j in zip(low,high)]
            break
    _,l,r,L,R=row
    g=max(0,min(1,(x-l)/(r-l)))
    return (L-l)*(1-g)+(R-r)*g

def setup(model,part,b,branches):
    sx,sy=b['shoulder'];bx,by=b['waist']
    cx,cy,w,h=b['head']; span=min(h,by-sy)
    layered='views' in b.get('portrait',{})
    fit=portrait.Fit(b) if 'portrait' in b and not layered else None
    look_depth=b.get('look_depth',1 if fit else 0)
    if type(look_depth) not in (int,float) or not 0<=look_depth<=1:
        raise ValueError('body.look_depth must be a number from 0 to 1')
    tilt=radians(b.get('tilt',0));pad=max(model.w,model.h)*.25
    rect=(-pad,-pad,model.w+2*pad,model.h+2*pad)
    def grid(label,par,ids,step,fn):
        cols,rows=[min(90,max(10,ceil(v/step))) if step else 3 for v in rect[2:]]
        return model.warp('Warp'+label,par,part,ids,rect,cols,rows,fn)
    for pid,extent in ((TURN,10),(X,30),(Y,30),(LIFT,1),(BREATH,1),(HIP,1),(RISE,1),(CLOTH,1),(LEAN,1),(TWIST,1),(SHRUG,1)):
        keys=[-extent,0,extent]
        if pid==TURN and b.get('ribcage'):
            keys=list(ribcage.KEYS)
        elif layered and pid in (X,Y):
            keys=head_turn.keys(pid)
        elif fit and pid==X:keys=[-30,-20,0,20,30]
        model.param(pid,keys,0)
    model.param(Z,[-30,-15,0,15,30],0)
    def side_at(x):
        return max(b['arms'].values(),key=lambda a:arm_side(a,b)*(x-bx))
    half=min([.55*w]+[abs(a['shoulder'][0]-sx) for a in b['arms'].values()])
    band=None
    if 'waistband' in b:
        from . import waistband
        band=waistband.prepare(b,half)
    def ridge(a,x,y):
        # Confine the overlapping surface to the shoulder and sleeve. End before a cropped hem.
        bound=b.get('floor',model.h)
        lock=ramp(bound-.66*span,bound-.13*span,y) if b.get('cropped',True) else 0
        if not a.get('backing',True):
            if 'armhole' not in a or not half:return 0.
            # Carry the side seam partway with the sleeve. Limit the pull
            # on a narrow chest and release the cloth below the belt.
            spine=bx+(sx-bx)*chest_weight(sy,by,y)
            outer=ramp(.50*half,.96*half,abs(x-spine))
            share=min(.52,1.4*half/w)*outer*(1-lock)
            return share*ramp(sy,sy+.60*span,y)*ramp(by+.36*span,by-.20*span,y)
        return (1-lock)*inside(b,a,x,y)*ramp(a['shoulder'][1],a['shoulder'][1]+.44*span,y)
    def trunk(fn,x,y,p):
        a=side_at(x); ax,ay=a['shoulder']
        blend=ridge(a,x,y)
        u,v=fn(b,x,y,p); m,n=fn(b,ax,ay,p)
        projected=b.get('torso_projection') or b.get('ribcage')
        if half and fn is (upper if projected else twist):
            # Project the front of the rib cage ahead of the shoulder
            # line on a turn. Neither arm pivot inherits this depth.
            t=chest_weight(sy,by,y)
            across=(x-bx-(sx-bx)*t)/half
            depth=half*max(0.,1-across*across)
            if b.get('ribcage'):
                _,yaw=ribcage.projection(p[TURN])
                hem=b.get('hem',by)
                if b.get('stance') and hem>by:
                    # Carry a quarter of the front projection to the belt,
                    # then let the lower garment follow the pelvis.
                    t+=.25*(1-t)*ramp(hem,by,y)
                u+=.62*depth*yaw*t*ramp(sy-.54*span,sy,y)
            elif projected:
                # At the shoulder line the centre front is nearer to
                # the viewer than the arm joints. Release the head.
                yaw=sin(radians(10))*p[TURN]/10
                u+=.6*depth*yaw*t*ramp(sy-.54*span,sy,y)
            else:
                u+=.12*depth*p[TWIST]*t*ramp(sy-.42*span,sy,y)
        i,j=x+u+(m-u)*blend,y+v+(n-v)*blend
        return band.trunk(x,y,p,i,j) if band else (i,j)
    hip_dx,hip_dy=waist_scale(b)
    def balance(x,y,p):
        vx,vy=p[HIP],p[RISE]
        u=(y-by)/span
        across=(x-bx)/w
        a=side_at(x)
        base=(1-ridge(a,x,y))*(1-chest_weight(sy,by,y))
        # The foot can lie beyond a cropped canvas. Never expose its cut edge.
        foot=b.get('floor',model.h)
        if foot<=by:return x,y
        f=(foot-by)/span
        kx=1-(.66 if b.get('cropped',True) else 1)*ramp(min(.72,f*.5),f,u)
        ky=1-ramp(min(.84,f*.52),f*.98,u)
        hem=b.get('hem',by+1.11*span)
        skirt=ramp(by,hem,y)*(1-ramp(hem,hem+.42*span,y))*ky
        dx=hip_dx*vx*kx+w*.024*skirt*p[CLOTH]
        dy=ky*(hip_dy*vy+span*.015*vx*max(-.85,min(.85,across)))
        if b.get('stance'):
            from .stance import lower
            i,j=lower(b,x,y,p,base*dx,base*dy)
        else:
            i,j=x+base*dx,y+base*dy
        return band.balance(x,y,p,i,j) if band else (i,j)
    def roll(x,y,p):
        r=hypot(x-cx,y-cy)
        t=ramp(.53*max(w,h)+.57*h,.53*max(w,h),r)*ramp(sy+.13*h,sy-.22*h,y)
        ox,oy=rotate(0,.32*h,tilt)
        u,v=rotate(x-cx-ox,y-cy-oy,radians(.82*p[Z])*t)
        return cx+ox+u,cy+oy+v
    def look(x,y,p):
        u,v=rotate(x-cx,y-cy,-tilt);u,v=u/w,v/h
        depth=ramp(.66,.14,abs(u))*ramp(-.56,-.13,v)*ramp(.61,.28,v)
        yaw,pitch=p[X]/30,p[Y]/30
        z,q=rotate(w*depth*(.093*yaw-.048*yaw*yaw*u),h*depth*(-.084*pitch-.055*pitch*pitch*v),tilt)
        if look_depth:
            # Keep the central face together. Let the cheek on the far
            # side shorten and turn the chin above the painted throat.
            yaw_d=ramp(.56,.148,abs(u))*ramp(-.61,-.09,v)*ramp(.69,.31,v)
            pitch_d=ramp(.63,.14,abs(u))*ramp(-.56,-.07,v)*ramp(.78,.26,v)
            du,dv=rotate(w*yaw_d*(.177*yaw-.088*yaw*yaw*u),
                         h*pitch_d*(-.141*pitch-.065*pitch*pitch*v),tilt)
            z,q=z+look_depth*(du-z),q+look_depth*(dv-q)
        if fit:
            # Calibrate in screen space. Keep the original pitch and separate roll.
            z=fit.shift(x,y,p[X])
            q=h*(depth*(-.084*pitch-.055*pitch*pitch*v)*(1-look_depth) +
                 (pitch_d*(-.141*pitch-.065*pitch*pitch*v)*look_depth if look_depth else 0))
        return x+z,y+q
    up=[TURN,LIFT,BREATH]; turn=[LEAN,TWIST,SHRUG]
    root=grid('Balance',-1,[HIP,RISE,CLOTH],span/11,balance)
    root=grid('Torso',root,up,span/9,lambda x,y,p:trunk(upper,x,y,p))
    root=grid('Twist',root,turn,span/9,lambda x,y,p:trunk(twist,x,y,p))
    for side,a in b['arms'].items():
        ax,ay=a['shoulder']
        def shift(fn,x,y,p):
            u,v=fn(b,ax,ay,p);return x+u,y+v
        outer=grid('Shoulder'+side,-1,up,0,lambda x,y,p:shift(upper,x,y,p))
        outer=grid('Base'+side,outer,turn,0,lambda x,y,p:shift(twist,x,y,p))
        parts=layers(a,side)
        base=outer
        unit=a.get('projection_unit',1)
        scale='ParamForeshorten'+side
        if a.get('foreshorten'):
            model.param(scale,[0,.5],0,unit=unit)
        for key in ('depth','arm','elbow','wrist'):
            if key=='elbow' and a.get('drape'):
                # Pendulous fabric pivots at the elbow, independently of forearm flexion.
                fall='ParamDrape'+side
                model.param(fall,list(range(-160,161,5)),0)
                d=a['drape']
                if 'raised' not in d:
                    branches[d['layer']]=grid('Drape'+side,outer,[fall],0,
                        lambda x,y,p:joint(b,a,'elbow',x,y,p[fall]))
                    if d.get('seam'):
                        edge='ParamSeam'+side
                        sign=arm_side(a,b)
                        model.param(edge,sorted(-sign*n for n in range(0,91,10)),0)
                        axes=[edge,scale] if a.get('foreshorten') else [edge]
                        ex,ey=a['elbow']
                        reach=dist(a['elbow'],a['wrist'])
                        dx,dy=a['wrist'][0]-ex,a['wrist'][1]-ey
                        def sew(x,y,p):
                            # Shear along the bisector: keep area on either side
                            # of the seam, then translate the free hem intact.
                            u,v=rotate(dx,dy,radians(p[edge]))
                            i,j=dx+u,dy+v
                            t=((x-ex)*i+(y-ey)*j)/(dx*i+dy*j)
                            t=max(0.,min(1.,t))
                            # Away from the cuff, carry the weight from
                            # the middle of the seam, keeping the hem free.
                            t+=(.5-t)*ramp(1.,2.5,(y-ey)/reach)
                            length=1-p.get(scale,0.)
                            return x+t*(length*u-dx),y+t*(length*v-dy)
                        branches[d['layer']]=grid('SeamCloth'+side,branches[d['layer']],axes,reach/6,sew)
                else:
                    model.param('ParamFold'+side,[0,.5,1],0)
                    pivot=a['elbow']
                    hang=arm_side(a,b)*d.get('rest_angle',26)
                    base=grid('DrapeUp'+side,outer,[fall],0,lambda x,y,p:joint(b,a,'elbow',x,y,p[fall]-hang))
                    if 'ends' in d:
                        # Shared gravity frame prevents two independent pendants
                        # during the transfer between drawings.
                        branches[d['layer']]=grid('DrapeDown'+side,outer,[fall],0,
                            lambda x,y,p:joint(b,a,'elbow',x,y,p[fall]))
                        # Register the tips of both drawings in the same elbow frame.
                        down,folded=d['ends']
                        dx,dy=rotate(down[0]-pivot[0],down[1]-pivot[1],radians(hang))
                        dx+=pivot[0]-folded[0];dy+=pivot[1]-folded[1]
                        reach=dist(pivot,folded)
                        if reach<1 or hypot(dx,dy)>reach*.30:raise ValueError('Check the tips and angle of the hanging cloth again')
                        gather='ParamGather'+side
                        model.param(gather,[0,1],0)
                        profile=d.get('profile')
                        if profile:
                            validate_sections(profile)
                            lining=d.get('lining')
                            if lining:
                                validate_sections(lining)
                                def tuck(x,y,p):
                                    # Roll the inside under the front surface.
                                    # Both layers remain opaque throughout.
                                    return x+p['ParamFold'+side]*section_shift(lining,x,y),y
                                branches[d['layer']]=grid('Tuck'+side,branches[d['layer']],['ParamFold'+side],span/12,tuck)
                        def settle_seam(x,y,p):
                            if profile:
                                # Fit the fabric to its neutral silhouette. Each
                                # row maps two material points in increasing order.
                                u,v=joint(b,a,'elbow',x,y,-hang)
                                end=ramp(profile[-1][0],folded_y,v)
                                du=section_shift(profile,u,v)*(1-end)+end*(down[0]-folded_x)
                                dv=ramp(pivot[1],folded_y,v)*(down[1]-folded_y)
                                u,v=rotate(du,dv,radians(hang))
                                return x+u*(1-p[gather]),y+v*(1-p[gather])

                            k=(1-p[gather])*ramp(.12*reach,reach,hypot(x-pivot[0],y-pivot[1]))
                            return x+k*dx,y+k*dy
                        folded_x,folded_y=joint(b,a,'elbow',*folded,-hang)
                        if profile and not pivot[1]<profile[-1][0]<folded_y:
                            raise ValueError('Put the last cloth cross section between the elbow and the tip')
                        base=grid('Gather'+side,base,[gather],span/12,settle_seam)
                    branches[d['raised']]=base
            pid=axis(key,side)
            lo,hi=bounds(a,key)
            keys=[lo,0,hi]
            if key!='depth':
                keys=sorted({0,lo,hi}|{i for i in range(-160,161,5) if lo<i<hi})
            model.param(pid,keys,0,unit=unit if key=='depth' else 1)
            if key=='wrist' and a.get('foreshorten'):
                # Only the elbow-to-wrist distance changes in projection.
                # Move the entire palm by the cuff displacement, preserving its size.
                ex,ey = a['elbow']
                dx,dy = a['wrist'][0]-ex, a['wrist'][1]-ey
                def project(x,y,p):
                    t = p[scale]*((x-ex)*dx+(y-ey)*dy)/(dx*dx+dy*dy)
                    return x-t*dx,y-t*dy
                branches[parts[1]]=grid('Forearm'+side,outer,[scale],0,project)
                outer=grid('Palm'+side,outer,[scale],0,lambda x,y,p:(x-dx*p[scale],y-dy*p[scale]))
            if key=='wrist' and a.get('cuff_follow',not cuff(a)):
                # Concealed pixels in the cuff follow the palm without rotating the whole sleeve.
                branches[parts[1]]=grid('Cuff'+side,branches[parts[1]],[pid],span/12,lambda x,y,p:joint(b,a,key,x,y,p[pid],True))
            outer=grid(key.title()+side,outer,[pid],0,lambda x,y,p:joint(b,a,key,x,y,p[pid]))
            if key!='depth':branches[parts[AXES.index(key)]]=outer
            if key=='arm' and 'armhole' in a:
                # The outer sleeve keeps its seam on the chest. An open cuff
                # draws its lining and upper arm on the rigid upper arm.
                branches[parts[0]]=sleeves.seam(model,part,side,a,arm_side(a,b),base)
                if cuff(a):
                    branches[cuff(a)['lining']]=branches[cuff(a)['upper']]=outer
            if key=='arm' and a.get('upper_projection'):
                # Project the upper arm independently of forearm rotation.
                # Move the elbow and all descendants as a single rigid unit.
                shrink,inward=target.upper_axes(side)
                model.param(shrink,[0,.55],0,unit=unit)
                model.param(inward,[0,.60],0,unit=unit)
                ex,ey=a['elbow']
                vx,vy=ex-ax,ey-ay
                sign=arm_side(a,b)
                def place(x,y,p,t=1.):
                    u,v=p[shrink],sign*p[inward]
                    return x-t*(u*vx+v*vy),y-t*(u*vy-v*vx)
                def project_upper(x,y,p):
                    t=((x-ax)*vx+(y-ay)*vy)/(vx*vx+vy*vy)
                    # Preserve the painted caps at both ends of the bone.
                    return place(x,y,p,max(0.,min(1.,(t-.07)/.86)))
                ids=[shrink,inward]
                def panel(label,parent):
                    return grid(label+side,parent,ids,span/16,project_upper)
                branches[parts[0]]=panel('UpperProject',branches[parts[0]])
                if cuff(a):
                    branches[cuff(a)['lining']]=branches[cuff(a)['upper']]=panel('CuffProject',outer)
                outer=grid('ElbowPlace'+side,outer,ids,0,place)
            if a.get('backing',True):
                # Register only the nearby occluded surface. Explicit arms remain separate.
                def backing(x,y,p):
                    u,v=joint(b,a,key,x,y,p[pid],True)
                    foot=b.get('floor',model.h)
                    keep=1-ramp(foot-.58*span,foot-.14*span,y) if b.get('cropped',True) else 1
                    return x+(u-x)*keep,y+(v-y)*keep
                root=grid('Backing'+key.title()+side,root,[pid],span/11,backing)
        if b.get('ribcage'):
            branches[parts[0]]=ribcage.cap(model,part,branches[parts[0]],side,a,arm_side(a,b))
        if 'crease' in a.get('drape',{}):
            # In a bent elbow the material shares the change of angle
            # across both panels. The hem, cuff and joints remain pinned.
            d=a['drape']
            c=d['crease']
            pivot=a['elbow']
            radius=c['radius']
            if not 0<radius<min(dist(pivot,a[k]) for k in ('shoulder','wrist')):
                raise ValueError('The radius of the cloth gathering at the elbow must be shorter than the upper arm and forearm')
            if not {'ends','raised'}<=d.keys():raise ValueError('Set the sleeve variant and both tips')
            pressure='ParamCrease'+side
            model.param(pressure,[0,.25,.5,.75,1],0)
            for name,layer,sign in (('Cap',parts[0],-1),('Sleeve',parts[1],1),('Fold',d['raised'],-1)):
                amount=c.get(name.lower(),dict(Cap=14,Sleeve=30,Fold=20)[name])
                if not 0<=amount<=45:raise ValueError('The cloth follow angles must be 0 to 45 degrees')
                def crush(x,y,p):
                    dx,dy=x-pivot[0],y-pivot[1]
                    r=hypot(dx,dy)
                    k=p[pressure]*ramp(radius,.12*radius,r)
                    turn=arm_side(a,b)*sign*amount*k
                    u,v=rotate(dx,dy,radians(turn))
                    scale=1-.09*k
                    return pivot[0]+scale*u,pivot[1]+scale*v
                branches[layer]=grid('Crease'+name+side,branches[layer],[pressure],radius/10,crush)
        if 'raised' in a.get('drape',{}) and 'ends' not in a['drape']:
            # Keep the resting lining registered until the folded fabric takes over.
            branches[a['drape']['layer']]=branches[parts[1]]
        for name in a.get('variants',{}).values():branches[name]=outer
        if a.get('variants'):model.param('ParamSign'+side,list(range(1+len(a['variants']))),0)
        if 'library' in a:pieces.rig(model,part,a,side,outer,branches)
        else:branches[parts[2]]=digits.setup(model,part,a,side,outer)
    for name,spec in b.get('sections',{}).items():
        if 'garment' in spec:
            from . import garment
            branches[name]=garment.rig(grid,name,b,spec,balance,trunk)
            continue
        if 'swing' not in spec:continue
        top=spec.get('pivot',by)
        floor=b.get('floor',model.h)
        if b.get('stance') and by<=top<b.get('hem',floor):
            floor=b.get('hem',floor)
        def settle(x,y,p):
            f=ramp(top,floor,y)
            return x+w*f*(spec['swing']*p[HIP]+spec.get('lag',0)*p[CLOTH]),y
        branches[name]=grid('Settle'+name,root,[HIP,CLOTH],span/10,settle)
    # Hair and facial features inherit head motion. The collar stays in
    # shoulder space, including compensation for the far arm. A partial
    # rotation of the upper neck is pinned to the two measured lapel edges.
    trunk_frame=root
    branches[b.get('trunk','Body')]=trunk_frame
    for name in b.get('sections',{}):branches.setdefault(name,trunk_frame)
    neck=b.get('neck')
    if neck:
        jaw,left,center,right=[_point(neck,key) for key in ('jaw','left','base','right')]
        layer=neck.get('layer','Neck')
        if layer not in b.get('sections',{}) or 'swing' in b['sections'][layer]:
            raise ValueError('Make the neck a separate sections layer')
        def clearance(x,y):
            # Positive on the inside of either side of the V.
            def side(a,b):
                dx,dy=b[0]-a[0],b[1]-a[1]
                if hypot(dx,dy)<1:raise ValueError('Measure the 3 collar points separately')
                return ((x-a[0])*dy-(y-a[1])*dx)/hypot(dx,dy)
            return min(side(left,center),side(center,right))
        reach=clearance(*jaw)
        if reach<=1:raise ValueError('Put the point under the chin inside the collar')
        if layered:
            g=b['portrait']
            head_turn.validate(g)
            tips=[v["jaw"] for v in head_turn.projected_views(b)]
            offsets=[head_turn.diff(t,tips[4]) for t in tips]
            # Keep space for the foreshortened neck above the lapels.
            # Share the excess descent across the down row to preserve the
            # measured yaw differences, without lifting a chin past level.
            room=max((min(left[1],right[1])-jaw[1])/3,reach/6)
            descent=[tips[i+3][1]-tips[i][1] for i in (3,4,5)]
            lift=max(0.,min(min(descent),descent[1]-room))
            if lift:
                offsets=[(u,v-lift if i>=6 else v) for i,(u,v) in enumerate(offsets)]
                def support(x,y,p):
                    # Taper off below the jaw for long hair and accessories.
                    t=ramp(jaw[1]+.8*h,jaw[1]+.3*h,y)
                    return x,y-lift*t if p[Y]<0 else y
                root=grid('JawSupport',root,[Y],min(w,h)/10,support)
        rim=min(left[1],center[1],right[1])
        def throat(x,y,p):
            # Above both lapels carry the sides of the neck too. Keep a
            # stationary strip along the V for the seam with the torso.
            share=ramp(.12*reach,reach,max(rim-y,clearance(x,y)))
            if layered:
                dx,dy=offsets[head_turn.select(p)]
                a,bottom=jaw[0]+dx,jaw[1]+dy
            else:
                a,bottom=look(*jaw,p)
            u,v=roll(a,bottom,p)
            # Turning rotates skin over the throat. A nod compresses it
            # below the chin, carrying a high collar out of the jaw's way.
            dx=.20*(a-jaw[0])+.50*(u-a)
            dy=(.90 if v>jaw[1] else .50)*(v-jaw[1])
            # Smoothstep's maximum slope is 1.5. Bound the displacement
            # so even the steepest part of the blend stays unfolded.
            k=share*min(1.,.41*reach/max(.001,hypot(dx,dy)))
            return x+k*dx,y+k*dy
        r=1.45*max(dist(jaw,pt) for pt in (left,center,right))
        region=(jaw[0]-r,jaw[1]-r,2*r,2*r)
        branches[layer]=model.warp('WarpThroat',trunk_frame,part,[X,Y,Z],region,36,36,throat)
    root=grid('Roll',root,[Z],min(w,h)/13,roll)
    if layered:return root
    # Give independent depth planes the same roll and pitch. A single
    # painting shared by multiple locks must have a single depth parent.
    planes={}
    model.depth_parents={}
    for layer,ratio in b.get("yaw_layers",{}).items():
        if not fit or type(ratio) not in (int,float) or not -1<=ratio<=1 or layer in branches:
            raise ValueError("body.yaw_layers takes −1 to 1 for each head layer measured in portrait")
        if ratio==1:continue
        if ratio<0:
            for curves in fit.knots.values():
                for curve in curves:
                    if any(bx2+ratio*dv2<=bx1+ratio*dv1 for (bx1,dv1),(bx2,dv2) in zip(curve,curve[1:])):
                        raise ValueError("Reverse parallax flips the picture. Check the measurements and depth")
        if ratio not in planes:
            def behind(x,y,p,weight=ratio):
                u,v=look(x,y,p)
                return x+weight*(u-x),v
            planes[ratio]=grid("Plane"+str(len(planes)),root,[X,Y],min(w,h)/15,behind)
        model.depth_parents[layer]=planes[ratio]
    root=grid('Look',root,[X,Y],min(w,h)/15,look)
    return root

