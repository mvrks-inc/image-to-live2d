"""Strand deformation, live pendulums and motion curves."""
import math
import re


DEFAULT_WEIGHT = 75


def smooth(x):
    x = min(1., max(0., x))
    return x*x*(3-2*x)


def ids(lock):
    return "ParamHair"+lock["name"], "ParamEnd"+lock["name"]


def attached(cfg):
    """Scale yaw inertia by the travel of each strand's parent at its root."""
    locks=cfg.get("hair",[])
    mode=cfg.get("hair_inertia","head")
    if mode=="head" or not locks:
        return locks
    if mode not in ("root","support"):
        raise ValueError("hair_inertia must be head, root or support")
    body=cfg["body"]
    g=body.get("portrait",{})
    if not g.get("views"):
        raise ValueError("Root motion needs the body.portrait.views measurements")
    from .turn import follow,point,hairline_forms
    from .acting import _ramp
    _,cy,_,h=body["head"]
    ey=sum(y for x,y in g["corners"])/4
    span=g["neck"][1]-g["neck"][0]
    left,right=g["views"][3],g["views"][5]
    def eyes(v):
        return sum(point(v,span,p)[0] for p in v["eyes"])/4
    travel=eyes(right)-eyes(left)
    front={k:moves for keys,moves in hairline_forms(body) for k in keys}
    tracked={k:follow(tr,g,span) for tr in g.get("tracks",[]) for k in tr["layers"]}
    result=[]
    supports={}
    for lock in locks:
        key=lock["layer"]
        x,y=lock["root"]
        weight=body.get("yaw_layers",{}).get(key)
        parent=lock.get("attach_to")
        support,distal=_attachment(lock,supports)
        if parent in front:front[key]=front[parent]
        if key in front and abs(travel)>1e-8*span:
            shifts=front[key]
            rate=(shifts[5](x,y)-shifts[3](x,y))/travel
        elif isinstance(weight,(float,int)):
            rate=weight*_ramp(cy-h,ey,y)*_ramp(cy+h,ey,y)
        elif key in tracked and abs(travel)>1e-8*span:
            moves=tracked[key]
            rate=(moves[5](x,y)[0]-moves[3](x,y)[0])/travel
        elif support and "_yaw" in support:
            rate=support["_yaw"]
        else:
            result.append(lock)
            supports.setdefault(key,[]).append(lock)
            continue
        if support and "_yaw" in support:
            # Beyond the end of a head field, a lock is still driven by its moving support.
            rate += (support["_yaw"]-rate)*distal*.78
        bound=dict(lock,_yaw=max(-1.,min(1.,rate)))
        supports.setdefault(key,[]).append(bound)
        result.append(bound)
    if mode=="support":
        if not body.get("arms"):
            raise ValueError("Hair driven by shoulder motion needs a full body")
        cx,sy=body["shoulder"]
        width=body["head"][2]
        # Only the length hanging at the shoulder can brush against the
        # jacket. Short ornaments above it stay in the head frame.
        for i,lock in enumerate(result):
            _,_,ux,uy,length,_,_=profile(lock)
            x,y=lock['tip']
            free=smooth((y-sy+.30*h)/(.86*h))*smooth(length/(.86*h))
            if free>0:
                side=min(1.,max(-1.,(x-cx)/width))
                # Project the two components of the socket displacement
                # on the strand normal, including a shoulder rising on roll.
                result[i]=dict(lock,_support=(free*abs(uy),-free*side*ux))
    return result


def _attachment(lock,supports):
    """Find the closest parent strand and the fraction of its length at the join."""
    nearest=math.inf
    result=None,0.
    for support in supports.get(lock.get("attach_to"),[]):
        if "tip" not in support:continue
        x,y,ux,uy,h,_,_=profile(support)
        a,b=lock["root"]
        t=max(0.,min(1.,((a-x)*ux+(b-y)*uy)/h))
        distance=math.hypot(a-x-t*ux*h,b-y-t*uy*h)
        if distance<nearest:
            nearest=distance
            result=support,smooth(t)
    return result


def profile(lock):
    x0,y0 = lock["root"]
    x1,y1 = lock["tip"]
    h = math.hypot(x1-x0,y1-y0)
    width = lock.get("radius",h*.46)
    amp = lock.get("range",min(width*.27,h*.145))
    if h <= 0 or width <= 0 or not 0 < amp <= min(width*.58,h*.42):
        raise ValueError(f"{lock['name']}: check range relative to root, tip and radius")
    return x0,y0,(x1-x0)/h,(y1-y0)/h,h,width,amp


def setup(model,part,locks,parent):
    """Allow separate responses on a single drawing without a Cartesian product of keys."""
    parents = dict(getattr(model,'depth_parents',{}))
    names = set()
    bound = set()
    for lock in locks:
        key, end = ids(lock)
        if key in names or not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,30}', lock['name']):
            raise ValueError(f"invalid or duplicate strand {key}")
        names.add(key)
        layer = lock["layer"]
        model.param(key, [-1,0,1],0)
        model.param(end, [-1,0,1],0)
        rx,ry,ux,uy,h,w,amp = profile(lock)
        pins = lock.get('pins',[])
        for px,py,inner,outer in pins:
            if not all(map(math.isfinite,(px,py,inner,outer))) or not 0<=inner<outer:
                raise ValueError("pins: use [x, y, fixed_radius, release_radius]")
        # Local normal, with downward strands moving screen-right for positive input.
        nx,ny = uy,-ux
        if nx < 0:
            nx,ny = -nx,-ny
        # Artist-measured direction for a curl, flyaway, or opening pair.
        if 'sway_axis' in lock:
            nx,ny=lock['sway_axis']
            mag=math.hypot(nx,ny)
            if not math.isfinite(mag) or mag<=0:
                raise ValueError("sway_axis must be the positive displacement [dx,dy], with non-zero length")
            nx,ny=nx/mag,ny/mag
        def move(x,y,p):
            dx,dy = x-rx,y-ry
            along = (dx*ux+dy*uy)/h
            # The support is measured normal to the lock, even for an oblique stroke.
            across = abs(dx*uy-dy*ux)/w
            influence = (1-smooth((across-.29)/.71))*(1-smooth((along-1.06)/.48))
            t = smooth((along-.05)/.88)
            if not t or not influence:
                return x,y
            # Ease to zero where a strand is tucked behind a foreground object.
            for px,py,inner,outer in pins:
                influence *= smooth((math.hypot(x-px,y-py)-inner)/(outer-inner))
            # The first joint drives the shaft. The second adds a relative
            # bend that starts farther down, without cancelling the shaft.
            sway = .66*p[key]*t + .34*p[end]*smooth((along-.35)/.65)
            # Follow an arc. Remove a little longitudinal length at large excursions.
            drift = amp*influence*sway
            shortening = drift*drift/(2*max(.25,along)*h)
            return x+nx*drift-ux*shortening,y+ny*drift-uy*shortening
        size=max(model.w,model.h)
        margin=size*.06
        def grid(length):
            return min(86,max(18,math.ceil((length+2*margin)*5/min(w,h*.62))))
        rect=(-margin,-margin,model.w+margin*2,model.h+margin*2)
        # A wisp growing out of a swinging lock shares its parent's motion.
        base = lock.get("attach_to", layer)
        if base != layer and (base not in bound or layer in bound):
            raise ValueError("Attach a new hair layer to a previously rigged layer")
        bound.add(layer)
        mount = getattr(model,'ornament_parents',{}).get(layer,parents.get(base,parent))
        parents[layer] = model.warp('WarpHair'+lock['name'],mount,part,
                                    [key,end],rect,grid(model.w),grid(model.h),move)
    return parents


def time_constant(lock,total):
    h=profile(lock)[4]
    tau=lock.get('period',.43+.62*math.sqrt(h/total))
    if not .22<=tau<=2:
        raise ValueError("period must be 0.22 to 2 seconds")
    return tau


def _follow_through(lock):
    amount = lock.get("follow_through", 0)
    if type(amount) not in (int, float) or not 0 <= amount <= 1:
        raise ValueError("follow_through must be a number from 0 to 1")
    return amount


def _pendulum(period,damping,segment):
    """Fit the two poles of a damped pendulum to the SDK's discrete particle step."""
    omega=2*math.pi/(30*max(.27,period*(.73 if segment==0 else .90)))
    zeta=max(.18,min(.90,damping*(.46 if segment==0 else .38)))
    decay=math.exp(-omega*zeta)
    carry=2*decay*math.cos(omega*math.sqrt(1-zeta*zeta))-decay**2
    # Near rest the normalized link retains 1 / (1 + acceleration * delay² / radius).
    radius=4.5-.6*segment
    delay=.8
    return dict(Radius=radius,Delay=delay,Mobility=min(.98,decay**2/carry),
                Acceleration=(1/carry-1)*radius/(delay*delay))


def physics(locks,total,weight):
    if not 0<=weight<=100:
        raise ValueError("physics weight must be in 0..100")
    groups=[]
    labels=[]
    supports={}
    for i,lock in enumerate(locks):
        tau=time_constant(lock,total)
        root,end=ids(lock)
        def target(key):
            return dict(Target="Parameter",Id=key)
        follow=lock.get("head_weight",55)
        if type(follow) not in (int,float) or not 0<=follow<=100:
            raise ValueError("head_weight is the head-to-body share, from 0 to 100")
        damp=lock.get('damping',1)
        if type(damp) not in (int,float) or not .35<=damp<=2:
            raise ValueError("damping must be 0.35 to 2")
        gain=lock.get('gain',1.)
        if type(gain) not in (int,float) or not math.isfinite(gain):
            raise ValueError("Give a finite strand gain")
        swing=_follow_through(lock)
        yaw=lock.get('_yaw',1)
        drivers=[('ParamAngleX','X',follow*yaw),('ParamBodyAngleX','X',100-follow),('ParamAngleZ','Angle',100)]
        if '_support' in lock:
            lateral,bank=lock['_support']
            drivers.extend((key,'X',amount) for key,amount in (
                ('ParamLean',32*lateral),('ParamTurn',15*bank)) if abs(amount)>.01)
        # Project vertical head travel onto the normal of oblique strands.
        _,_,ux,uy,_,_,_=profile(lock)
        pitch=follow*.5*(ux if uy>=0 else -ux)
        if abs(pitch)>.01:drivers.append(('ParamAngleY','X',pitch))
        support,distal=_attachment(lock,supports)
        if support and distal>0:
            drivers.append((ids(support)[0],'X',29*distal))
        if 'layer' in lock:supports.setdefault(lock['layer'],[]).append(lock)
        inputs=[dict(Source=target(key),Type=kind,Weight=abs(w),Reflect=w<0) for key,kind,w in drivers]
        # Let the free end lag longer than the shaft. Keep the original
        # travel limits and the authored blend with the motion curves.
        if swing:
            damp=max(.35,damp*(1-.25*swing))
            gain*=1+.72*swing
        outputs=[dict(Destination=target(key),VertexIndex=j,Type='Angle',Scale=scale*gain,
                      Weight=weight,Reflect=False) for j,key,scale in [(1,root,2.45),(2,end,1.6)]]
        vertices=[dict(Position=dict(X=0,Y=0),Mobility=0,Delay=0,Acceleration=0,Radius=0)]
        reach=0
        for j in range(2):
            period=tau*(1+.23*distal)
            if swing:
                period*=1+(.10+.15*j)*swing
            link=_pendulum(period,damp,j)
            reach+=link['Radius']
            vertices.append(dict(Position=dict(X=0,Y=reach),**link))
        key=f"PhysicsSetting{i+1}"
        labels.append(dict(Id=key,Name=lock["name"]))
        # Short, stiff locks need more input displacement to show the same arc.
        extent=9.7*min(2.,max(.8,.86/tau))
        if swing:
            extent*=1+.38*swing
        groups.append(dict(Id=key,Input=inputs,Output=outputs,Vertices=vertices,
                           Normalization=dict(Position=dict(Minimum=-extent,Default=0,Maximum=extent),
                                              Angle=dict(Minimum=-15,Default=0,Maximum=15))))
    count=len(groups)
    meta=dict(PhysicsSettingCount=count,TotalInputCount=sum(len(g['Input']) for g in groups),TotalOutputCount=count*2,
              VertexCount=count*3,Fps=30,PhysicsDictionary=labels,
              EffectiveForces=dict(Gravity=dict(X=0,Y=-1),Wind=dict(X=0,Y=0)))
    return dict(Version=3,Meta=meta,PhysicsSettings=groups)


def bake(poses,locks,total,loop=False):
    """Compute local lag from base motion at 120 Hz and sample it at about 15 Hz."""
    if not locks:
        return poses
    table={p['t']:p.copy() for p in poses}
    duration=poses[-1]['t']
    n=max(4,round(duration*15))
    dt=duration/(n*8)
    controls={}
    for p in poses:
        for k,v in p.items():
            if k!='t':
                controls.setdefault(k,[]).append((p['t'],v))
    def read(k,t):
        pts=controls.get(k,[])
        for (a,x),(b,y) in zip(pts,pts[1:]):
            if t<=b:
                return x+(y-x)*smooth((t-a)/(b-a))
        return pts[-1][1] if pts else 0
    def driver(t,follow,yaw,lateral,bank):
        return (.028*(follow/55)*yaw*read('ParamAngleX',t)+.036*read('ParamAngleZ',t)+
                .044*((100-follow)/45)*read('ParamBodyAngleX',t)+.11*read('ParamBodyLift',t)+
                .31*lateral*read('ParamLean',t)+.15*bank*read('ParamTurn',t)+
                .18*read('ParamWaveArm',t)+.0018*(read('ParamElbowR',t)-read('ParamElbowL',t))+.08*read('ParamBreath',t))
    cache={}
    for i,lock in enumerate(locks):
        k0,k1=ids(lock)
        follow=lock.get('head_weight',55)
        damp=lock.get('damping',1)
        if not 0<=follow<=100 or not .35<=damp<=2:
            raise ValueError("head_weight must be 0 to 100, and damping 0.35 to 2")
        source=(follow,lock.get('_yaw',1),*lock.get('_support',(0.,0.)))
        if source not in cache:
            cache[source]=[driver(j*dt,*source) for j in range(n*8+1)]
        drivers=cache[source]
        tau=time_constant(lock,total)
        phase=lock.get('phase',i*1.43)
        strength=lock.get('gain',1.)
        swing=_follow_through(lock)
        if swing:
            # Pitch drives oblique strands with the same sign as live playback.
            # Keep the cached rigid input shared by identical supports intact.
            _,_,ux,uy,_,_,_=profile(lock)
            pitch=.014*(follow/55)*(ux if uy>=0 else -ux)
            if pitch:
                drivers=[d+swing*pitch*read('ParamAngleY',j*dt) for j,d in enumerate(drivers)]
            damp=max(.35,damp*(1-.25*swing))
        omega=2*math.pi/tau
        bend=omega
        if swing:
            omega/=1+.10*swing
            bend/=1+.25*swing
        x=v=y=u=0.
        cycles=max(1,round(duration/(1.45+tau)))
        for j,d in enumerate(drivers):
            t=j*dt
            wind=(.34*math.sin(2*math.pi*cycles*t/duration+phase)
                  +.16*math.sin(2*math.pi*(cycles+1)*t/duration+phase*.73))
            speed=(d-drivers[max(j-1,0)])/dt
            goal=wind-.20*speed-.19*d
            if swing:
                # Excite the spring on changes of direction without increasing idle wind.
                goal-=.20*swing*speed
            xforce=(goal-x)*omega*omega-1.24*damp*omega*v
            v+=dt*xforce
            x+=dt*v
            u+=dt*((x-y)*bend*bend*1.2-1.08*damp*bend*u)
            y+=dt*u
            if j%8:
                continue
            # Return to rest without a discontinuity even on interruption-safe idle loops.
            envelope=smooth(t/min(.34,duration*.22))*smooth((duration-t)/min(.37,duration*.23))
            at=duration if j==n*8 else round(t,6)
            at=next((z for z in table if abs(z-at)<.0001),at)
            row=table.setdefault(at,dict(t=at))
            row[k0]=round(envelope*math.tanh(strength*x),6)
            row[k1]=round(envelope*math.tanh(strength*(y*1.21+.08*wind)),6)
    return [table[t] for t in sorted(table)]

