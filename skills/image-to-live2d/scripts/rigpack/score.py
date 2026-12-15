"""Timed full-body controls and artboard-space targets for both hands."""
from math import dist, degrees, atan2, isfinite
from make_motion import through_slopes
from . import whole as w,digits,target,pieces,sway,follow
from .acting import _ramp as ease, TURN,LIFT,BREATH,X,Y,Z,GX

def _sample(items,t,slopes=None):
    for j,((a,x),(b,y)) in enumerate(zip(items,items[1:])):
        if t<=b:
            v=x+(y-x)*ease(a,b,t)
            if slopes and t>a:
                # Restricted Bezier with time controls at thirds, as in make_motion.
                u=(t-a)/(b-a)
                v+=(b-a)*u*(1-u)*((1-u)*slopes[j]-u*slopes[j+1])
            return v
    return items[-1][1]

def _orientation(arm,sign):
    """Upper arm, forearm and hand directions in the outward-facing half-plane."""
    angles=[]
    for a,b in (('shoulder','elbow'),('elbow','wrist'),('wrist','tip')):
        x,y=arm[a]; u,v=arm[b]
        angle=degrees(atan2(v-y,sign*(u-x)))
        if angle>150:angle-=360
        if angles:angle+=360*round((angles[-1]-angle)/360)
        angles.append(angle)
    return angles

def _transfer(guide,arm,samples,fingertip):
    """Transfer annotated segment bearings. Retain authored spacing and limb lengths."""
    if not isinstance(guide,list) or not guide:
        raise ValueError('Give the motion reference measurements in guide, in time order')
    knots=[(0,(0.,0.,0.))]
    end=max(samples)
    joints=('arm','elbow','wrist')
    for pose in guide:
        i=pose.get('frame') if isinstance(pose,dict) else None
        if type(i)!=int or not knots[-1][0]<i<end or i not in samples:
            raise ValueError('The frames in guide must be increasing integers with no duplicates inside the motion')
        if pose.keys()=={'frame'}:
            knots.append((i,(0.,0.,0.)))
            continue
        pts=('shoulder','elbow','wrist','tip')
        if set(pose)-{'frame','mix',*pts}:
            raise ValueError('guide takes only shoulder, elbow, wrist, tip, frame and mix')
        for name in pts:
            xy=pose.get(name)
            if not (isinstance(xy,(list,tuple)) and len(xy)==2 and
                    all(type(v) in (int,float) and isfinite(v) for v in xy)):
                raise ValueError('guide.'+name+' must be coordinates [x,y] on the reference')
        if any(not dist(pose[a],pose[b]) for a,b in zip(pts,pts[1:])):
            raise ValueError('The joint positions in guide overlap')
        mix=pose.get('mix',1.)
        if type(mix) not in (int,float) or not 0<mix<=1:
            raise ValueError('guide.mix is the amount applied, above 0 up to 1')
        angles,fingers=samples[i]
        # The active drawing may point in a different direction from the resting hand.
        rest=_orientation(dict(arm,tip=fingertip(i,fingers)),1)
        target=_orientation(pose,1)
        delta=[]
        previous=0.
        for key,a,b in zip(joints,rest,target):
            turn=b-a
            offset=(turn-previous-angles[key]+180)%360-180
            delta.append(mix*offset)
            previous=turn
        knots.append((i,delta))
    if not any('tip' in p for p in guide):
        raise ValueError('guide has no reference measurements')
    knots.append((end,(0.,0.,0.)))
    for k,key in enumerate(joints):
        corrections=[(f,d[k]) for f,d in knots]
        lo,hi=w.bounds(arm,key)
        for i,(angles,_) in samples.items():
            value=angles[key]+_sample(corrections,i)
            if not lo-1e-6<=value<=hi+1e-6:
                raise ValueError(f'guide F{i} {key} is outside its range. Check the joints, hand shape and amount applied')
            angles[key]=max(lo,min(hi,value))


def _gesture(tag,arm,sign,n):
    """Reach for a point, or raise the palm in two beats. Angles are clockwise.

    Plan the held poses by direction and joint bend, not by adding a fixed
    rotation to a possibly already bent elbow. The lead-in and release are
    small offsets from the drawing. Depth shortens the reach in transition.
    """
    upper,fore,palm=_orientation(arm,sign)
    bend=fore-upper
    flex=palm-fore
    if tag=='emphasize':
        end=59
        tracks=(
            [(7,2),(16,78.5-upper),(25,77-upper),(36,76.5-upper),(46,3)],
            [(6,1),(22,-94-bend),(30,-89-bend),(37,-84-bend),(52,1.7)],
            [(9,-5),(24,-7-flex),(32,0-flex),(39,-3-flex),(50,-2)],
            [(20,-.109),(32,-.102),(40,-.094),(53,0)])
    else:
        end=84
        tracks=(
            [(6,2),(12,3),(22,51.5-upper),(29,54.5-upper),(40,48.5-upper),
             (50,52.5-upper),(58,51.5-upper),(68,3),(77,1)],
            [(4,2),(19,-114-bend),(29,-106-bend),(39,-116-bend),
             (49,-107-bend),(56,-109-bend),(73,2)],
            [(8,5),(16,9),(23,-15-flex),(30,-8-flex),(43,-18-flex),
             (55,-14-flex),(66,8),(77,0)],
            [(13,-.085),(21,-.04),(53,-.04),(64,-.086),(73,-.01)])
    keys=[[(0,0),*track,(end,0)] for track in tracks]
    def pose(i):
        a,e,h,d=(_sample(track,i*end/n) for track in keys)
        return sign*a,sign*e,sign*h,d
    return pose

def _grip(i,start,stop,last):
    """Close across both frames of a drawing change, open on each side."""
    # Use half the available approach or release, leaving a clean hold.
    duration=min(start,last-stop,(stop-start)/2)/2
    t=min(abs(i-start+.5),abs(i-stop-.5))
    return ease(max(1.,duration),.5,t)


def compose(cfg,tag,rows,record,*,focus=(),motion=None):
    b=cfg['body']; end=rows[-1]['t']; n=round(end*30)
    side0=b.get('wave_side','L')
    accent=tag in ('emphasize','excited')
    coupled=accent or tag in ('nod','head_tilt','shake_head')
    direction=w.arm_side(b['arms'][side0],b) if accent else 1
    tracks={k:[(r['t'],r[k]) for r in rows if k in r] for k in (TURN,LIFT,BREATH,Z)}
    # Preserve the original sparse chest and breathing curves in the loops
    # and wave, including the tangents at keys crossed without stopping.
    slopes={} if coupled else {k:through_slopes(tracks[k]) for k in (TURN,BREATH)}
    bytime={round(row['t'],6):row.copy() for row in rows}
    if direction<0:
        # Match the head and gaze to the leading hand. Explicit artboard
        # targets and side-specific action cues retain their original axes.
        # Authored directions use screen coordinates regardless of arm side.
        axes=set()
        if 'look' not in focus:axes.add(GX)
        if 'head' not in focus:axes.update((X,Z))
        else:tracks[Z]=[(t,-v) for t,v in tracks[Z]]
        for item in bytime.values():
            for k in axes:
                if k in item:item[k]=-item[k]
    def row(i):
        t=round(i/30,6)
        return bytime.setdefault(t,{'t':t})
    def value(k,i):
        return _sample(tracks[k],i/30) if tracks[k] else 0.
    def chest(k,i):
        return _sample(tracks[k],i/30,slopes.get(k)) if tracks[k] else 0.
    def bell(i):
        return ease(0,min(6,n*.2),i)*ease(n,n-min(8,n*.2),i)
    def envelope(i):
        return ease(0,min(6,n*.2),i)*ease(n,n-min(7,n*.2),i)
    def body_pose(i):
        u=bell(i)
        a=value(TURN,i)/10; y=value(LIFT,i)
        k={'wave':.56,'nod':.88,'head_tilt':.65}.get(tag,1.)
        hip=k*u*(value(TURN,i+2)/10+(-.19*value(LIFT,i+2) if tag=="nod" else 0))
        rise=k*u*value(LIFT,i+2)
        cloth=k*u*min(1,max(-1,(value(TURN,i-2)-value(TURN,i+2))*.17))
        air=chest(BREATH,i)
        if coupled:
            weight=envelope(i)
            roll=value(Z,i)/24
            if tag=='shake_head':
                # A change of gaze leads the shoulders. The pelvis follows
                # with a smaller, smoothed response instead of anticipating it.
                hip=u*.57*sum(value(TURN,i-d) for d in (0,2,4))/30
                cloth=u*.42*min(1,max(-1,(value(TURN,i-5)-value(TURN,i-1))*.17))
                roll*=.56
            rise*=.94*weight
            shrug=.18*weight*(value(LIFT,i-2)-rise)
            return {TURN:direction*10*(.56*a+.14*roll),LIFT:y,
                    BREATH:air,w.HIP:direction*weight*(.78*hip+.11*roll),w.RISE:rise,
                    w.CLOTH:direction*.68*cloth,w.LEAN:direction*(.20*a+.28*roll),
                    w.TWIST:direction*(.33*roll-.15*a),w.SHRUG:shrug}
        if tag=="wave":rise=u*value(LIFT,i-1)
        return {TURN:chest(TURN,i),LIFT:y,BREATH:air,w.HIP:hip,w.RISE:rise,w.CLOTH:cloth,
                w.LEAN:.30*a*u,w.TWIST:-.44*a*u,w.SHRUG:.50*y*u}
    # Plan the body once. The goal generator and IK must use the same
    # shoulder position as the exported animation, including its in-betweens.
    torso=[body_pose(i) for i in range(n+1)]
    # Let the front of the chest turn after the eyes. Follow the final
    # screen direction, including mirrored actions and custom head cues.
    yaw=sorted((r['t'],r[X]) for r in bytime.values() if X in r)
    turns=follow.lag([_sample(yaw,i/30) for i in range(n+1)], .112, 30) if yaw else [0.]*(n+1)
    if coupled:
        follow.settle(torso)
    linked=b.get("weight_shift",False)
    if b.get('torso_projection'):
        for i,p in enumerate(torso):
            drive=p[TURN]/10
            # Shift weight with the authored accent. Yaw follows a sustained
            # change of gaze while a fast head shake stays mostly in the neck.
            p[w.LEAN]=follow.unit((.135*drive+.055*p[w.LEAN])/.17)
            p[w.TWIST]=follow.unit((.057*drive+.046*p[w.TWIST])/.09)
            # Apply the head lead once, either here or through the damped chain.
            lead=0. if linked else .011*turns[i]*envelope(i)
            p[TURN]=10*follow.unit(.67*drive+lead)
    if type(linked) is not bool:
        raise ValueError("body.weight_shift must be true or false")
    if linked:
        from . import weight_shift
        head_keys={key:sorted((r['t'],r[key]) for r in bytime.values() if key in r) for key in (X,Y,Z)}
        head=[{key:_sample(pts,i/30) for key,pts in head_keys.items() if pts} for i in range(n+1)]
        weight_shift.integrate(b,torso,head)
    sway.fit(b,motion or tag,torso)
    for i,pose in enumerate(torso):
        item=row(i)
        for k,v in pose.items():
            if coupled or k!=BREATH:item[k]=round(v,6)
    for side,arm in b['arms'].items():
        s=w.arm_side(arm,b)
        unit=arm.get('projection_unit',1)
        primary=side0==side and tag=='wave'
        gesture=_gesture(tag,arm,s,n) if side0==side and accent else None
        amplitude=arm.get('gain',1.)
        if not 0<amplitude<=2:raise ValueError('arm.gain must be above 0 up to 2')
        cue=cfg.get('actions',{}).get(tag,{}).get(side,{})
        if set(cue)-{'targets','shapes','angles','guide'}:raise ValueError('The hand settings are targets, shapes, angles and guide')
        guided='guide' in cue
        if guided and (cue.get('targets') or cue.get('angles')):
            raise ValueError('On the same arm, do not combine guide with angles or targets; compare them as separate versions')
        samples={}
        shape=cue.get('shapes',[])
        angles={}
        for key in cue.get('angles',[]):
            angles.setdefault(key['frame'],{}).update((k,v) for k,v in key.items() if k!='frame')
        projection=motion is not None and arm.get('foreshorten') and angles
        goals=list(cue.get('targets',[]))
        def selected(i):
            return next((g['variant'] for g in shape if g.get('variant') and
                         g['frame']<=i<=g.get('through',g['frame'])),None)
        grips=[]
        for g in shape:
            if g.get('grip'):
                if not g.get('variant') or not g['frame'] < g.get('through',0) < n:
                    raise ValueError('Give the held variant and its frame and through for grip')
                grips.append((g['frame'],g['through']))
        if grips and 'grip_length' not in arm:
            raise ValueError('A continuous grip needs a measured hand with Relax.fold')
        def pressure(i):
            return max(_grip(i,a,b,n) for a,b in grips)
        edge=pieces.profile(arm)
        turns=[(g['frame'],g.get('through',g['frame'])) for g in shape
               if edge and g.get('variant')==edge]
        def projected(i):
            # Match the roll-in and roll-out duration to the profile hold.
            return max((ease(max(0,a-(b-a+2)),a-1,i)*ease(min(n,b+(b-a+2)),b+2,i)
                        for a,b in turns if b>a>1 and b+2<n),default=0.)
        def fingertip(i,controls=None):
            style=selected(i)
            if style:
                if 'library' not in arm:raise ValueError('Hand shapes used for fingertip targets need joint information in library')
                hand=pieces.geometry(arm,style)[0]
                tip=hand['Index']['tip']
                tip=digits.flex(hand,'Index',side)(*tip,controls or {})
            else:
                hand=arm['fingers']
                tip=arm['tip'] if controls is None else digits.tip(arm,side,controls)
            if turns:
                project=pieces.turn(arm,side,style,hand)
                if project:tip=project(*tip,{'ParamHandTurn'+side:projected(i)},'Index')
            if grips:
                tip=pieces.grip(arm,side,style,hand)(*tip,{'ParamGrip'+side:pressure(i)})
            return tip
        if primary:
            origin=_orientation(arm,s)
            def salute(i):
                # Lift from the elbow first. Delay the upper arm until the hand clears the flank.
                elbow=ease(1,21,i)*ease(74,53,i)
                palm=ease(5,22,i)*ease(73,53,i)
                up=ease(1,22,i)*ease(74,53,i)
                up*=.5+.5*up
                wave=_sample([(0,0),(14,0),(22,1),(30,-1),(38,.92),(46,-.90),(53,.58),(60,0),(n,0)],i)
                wrist=_sample([(0,0),(15,0),(23,1),(31,-1),(39,.97),(47,-.9),(54,.56),(62,0),(n,0)],i)
                lift=arm.get('raise_angle',38)
                u=(lift-origin[0]+1.6*wave)*up
                f=(-85-origin[1]+6*wave)*elbow
                t=(-88-origin[2]+17*wrist)*palm
                depth=-.068*(elbow-up)**2-.017*elbow-.031*4*elbow*(1-elbow)
                return dict(arm=s*u,elbow=s*(f-u),wrist=s*(t-f),depth=depth)
            if not goals and not guided:
                # Plan spatial targets from the measured links at each reversal.
                goals=[]
                for i in (22,30,38,46,53):
                    pose=salute(i)
                    goal=[round(v,8) for v in target.forward(arm,pose,finger=fingertip(i),anchor=w.anchor(b,arm,torso[i]),depth=pose['depth'])]
                    goals.append(dict(frame=i,goal=goal))
        free=follow.loose_arm(b,arm,torso) if coupled and not (
            gesture or guided or goals or angles or shape) else None
        balance=weight_shift.pendulum(b,arm,torso,release=True) if linked and not (
            primary or gesture or guided or goals or angles or shape) else None
        step=1 if primary or coupled or guided or grips or balance else 3
        for i in sorted({0,n,*range(step,n,step),*(g['frame'] for g in goals),*angles,*(g['frame'] for g in shape)}):
            if type(i)!=int or i<0 or i>n:raise ValueError('Check the motion frame numbers')
            u=bell(i)
            power=value(LIFT,i-2)
            aim=u*amplitude
            pose='open' if tag in ('wave','excited','emphasize') else 'relax'
            amount=aim*(.14+.38*abs(power))
            if primary:
                v=salute(i)
                a,e,hand,depth=(v[k] for k in w.AXES)
                amount=u*(.40+.50*ease(5,18,i)*ease(69,54,i))
            elif gesture:
                a,e,hand,depth=gesture(i)
            elif coupled:
                # A relaxed arm counters the chest turn. Delay the elbow
                # and let the hand settle last, even on the non-leading side.
                weight=envelope(i)
                lag=value(TURN,i-4)/10
                counter=(value(TURN,i)/10-lag)*weight
                force=value(LIFT,i-3)*weight
                a=amplitude*(direction*(.63*counter-.91*lag*weight)-.58*force*s)
                e=amplitude*s*(-1.72*force+1.22*counter)
                hand=amplitude*s*weight*(2.2*(value(LIFT,i-6)-force)+1.6*value(Z,i-4)/24)
                depth=amplitude*.004*force
                if free and not balance:
                    upper,fore,palm=free[i]
                    a+=amplitude*upper
                    e+=amplitude*fore
                    hand+=amplitude*palm
            else:
                q=value(TURN,i-2)/10
                breath=value(BREATH,i)
                a=aim*(.52*q-s*(.64*power+.14*breath))
                e=aim*s*(-1.26*power+.56*q)
                hand=aim*s*(-1.9*power+.8*breath)
                depth=-.009*aim*power
            if balance:
                shoulder,fore,palm,shorten=balance[i]
                a+=amplitude*shoulder
                e+=amplitude*fore
                hand+=amplitude*palm
                depth+=shorten
            values={k:min(w.bounds(arm,k)[1],max(w.bounds(arm,k)[0],v)) for k,v in zip(w.AXES,(a,e,hand,depth))}
            controls=angles.get(i,{})
            for k,val in controls.items():
                if projection and k=='shorten':continue
                if k not in w.AXES:raise ValueError('Unsupported arm axis '+k)
                values[k]=val
            if shape:
                custom=[(g['frame'],digits.pose(arm,side,g['name']),g.get('amount',1)) for g in shape]
                if any(t<=0 or t>=n for t,_,_ in custom):raise ValueError('shapes must be on frames inside the motion')
                fingers={key:_sample([(0,0)]+sorted((t,form[key]*mul) for t,form,mul in custom)+[(n,0)],i)
                         for key in digits.pose(arm,side,'rest')}
            else:
                fingers={k:v*min(1,amount) for k,v in digits.pose(arm,side,pose).items()}
            active=selected(i)
            if arm.get('variants'):
                swaps=list(arm['variants'])
                fingers['ParamSign'+side]=1+swaps.index(active) if active else 0
            if projection:
                fingers['ParamForeshorten'+side]=controls.get('shorten',0.)*unit
            if turns:fingers['ParamHandTurn'+side]=projected(i)
            if grips:
                f=pressure(i)
                fingers['ParamGrip'+side]=f
                if not active:
                    # The little finger closes first and the index opens first.
                    for j,name in enumerate(pieces.FINGERS):
                        curl,fan=digits._ids(name,side)
                        bend=ease((4-j)/8,1.,f)
                        fingers[curl]=max(fingers[curl],bend)
                        fingers[fan]+=(-.45-fingers[fan])*bend
            samples[i]=(values,fingers)
        if guided:
            _transfer(cue['guide'],arm,samples,fingertip)
            # Keep the same five independent SDK checks at the wave reversals.
            if primary:
                for i in (22,30,38,46,53):
                    v,f=samples[i]
                    tip=target.forward(arm,v,anchor=w.anchor(b,arm,torso[i]),finger=fingertip(i,f),depth=v['depth'])
                    goals.append(dict(frame=i,goal=tip))
        seen=set()
        for g in sorted(goals,key=lambda a:a['frame']):
            i=g['frame']
            if i<=0 or i>=n or i in seen:raise ValueError('targets must be on non-duplicate frames during the motion')
            seen.add(i)
            v,f=samples[i]
            goal=g['goal']
            ans=target.solve(arm,goal,anchor=w.anchor(b,arm,torso[i]),finger=fingertip(i,f),previous=v,depth=v['depth'])
            if ans['error']>max(1,dist(arm['shoulder'],arm['tip'])*.008):
                raise ValueError(f"{tag}/{side} F{i}: the fingertip target is outside the range of motion. Residual {ans['error']:.1f}px")
            # Distribute the correction over adjacent keys, with exact target knots.
            correction={k:ans[k]-v[k] for k in ('arm','elbow','wrist')}
            for j,(joint,_) in samples.items():
                if j in (0,n) or (j!=i and j in seen):continue
                fall=ease(min(10,i,n-i),0,abs(j-i))
                for k in correction:
                    lo,hi=w.bounds(arm,k)
                    joint[k]=min(hi,max(lo,joint[k]+fall*correction[k]))
            record.setdefault(tag,[]).append({'side':side,'frame':i,'goal':goal,'predicted':[round(x,8) for x in ans['tip']],'error':round(ans['error'],8)})
        hanging=None
        if (balance and b.get('articulated_arms') and arm.get('drape')
                and not any(arm['drape'].get(k) for k in ('raised','seam','profile'))):
            from .arm_swing import hang
            hanging=hang(b,arm,torso,[samples[j][0]['arm'] for j in range(n+1)],30.)
        angle=speed=0.
        for i,(v,f) in sorted(samples.items()):
            if 'drape' in arm:
                # Gravitational return, with a short delayed response to the initial lift.
                drape=arm['drape']
                if coupled:
                    # Follow the solved bend, including any user targets.
                    hold=ease(4,56,abs(v['elbow']))
                    lag=0
                else:
                    hold=ease(2,18,i)*ease(73,55,i) if primary else 0
                    prior=samples[max(k for k in samples if k<=max(0,i-3))][0]
                    lag=.12*(v['elbow']-prior['elbow'])*bell(i)
                fall=-v['arm']+s*hold*drape.get('rest_angle',26)+lag
                if 'raised' in drape:
                    bend=abs(v['elbow'])
                    f['ParamFold'+side]=float(bend>=7)
                    if 'ends' in drape:
                        # Separate cards share the tip until the transfer ends.
                        f['ParamFold'+side]=ease(3,27,bend)
                        f['ParamGather'+side]=ease(27,69,bend)
                        if 'crease' in drape:
                            # The top of the fabric turns with the forearm;
                            # its free end stays on the shared gravity pivot.
                            prior=samples[max(k for k in samples if k<=max(0,i-2))][0]
                            flex=.72*bend+.28*abs(prior['elbow'])
                            f['ParamCrease'+side]=ease(3,126,flex)*bell(i)
                            f['ParamFold'+side]=ease(4,43,bend)
                            f['ParamGather'+side]=ease(43,85,bend)
                            if drape.get('profile'):
                                f['ParamGather'+side]=ease(1,70,flex)*bell(i)
                                f['ParamFold'+side]=ease(2,32,flex)*bell(i)
                        release=ease(2,42,bend)
                        folded=v['elbow']/(1+(bend/8)**2)
                        fall=(1-release)*folded+release*fall
                    else:
                        release=ease(7,45,bend)
                        fall=(1-release)*v['elbow']+release*fall
                if drape.get('profile'):
                    # The free hem follows the solved elbow with inertia.
                    # The independent cuff and fingers keep their solved pose.
                    speed=.42*speed+.27*(fall-angle)
                    angle+=speed
                    fall=angle*envelope(i)
                if drape.get('seam') and 'raised' not in drape:
                    origin=_orientation(arm,s)[1]
                    bearing=origin+s*(v['elbow']+v['arm'])
                    # A sleeve opens toward horizontal then gathers back as the hand rises.
                    opening=ease(-90,0,bearing)
                    edge=-origin*ease(origin,0,bearing) if origin>0 else 0.
                    # A short lift folds the cloth. Let it open fully only
                    # when the forearm sustains its direction.
                    speed=.48*speed+.18*(edge*opening-angle)
                    angle+=speed
                    fall=-v['arm']
                    f['ParamSeam'+side]=s*max(-90,min(0,angle*envelope(i)))
                if hanging is not None:
                    fall=hanging[i]*envelope(i)
                f['ParamDrape'+side]=max(-160,min(160,fall))
            r=row(i)
            for k,val in v.items():r[w.axis(k,side)]=round(val*unit if k=='depth' else val,6)
            r.update({k:round(val,6) for k,val in f.items()})
    return [bytime[t] for t in sorted(bytime)]

def markers(cfg,width,height):
    b=cfg['body']
    for key in ('waist','hem','thigh'):
        w._point(b.get('markers',{}),key)
    points={}
    for side in ('L','R'):
        a=b['arms'][side]; parts=w.layers(a,side)
        for key,i in [('shoulder',0),('elbow',1),('wrist',2),('tip',2)]:
            layer=parts[i]+('Index' if key=='tip' and 'library' in a else '')
            points[key+side]=[layer,*a.get('markers',{}).get(key,a[key])]
    for name in ('waist','hem','thigh'):
        points[name]=[b.get('marker_layers',{}).get(name,b.get('trunk','Body')),*b['markers'][name]]
    if set(points).intersection(cfg.get('markers',{})):raise ValueError('Standard measuring points cannot be overwritten')
    points.update(cfg.get('markers',{}))
    return dict(canvas=[width,height],points=list(points),values=list(points.values()))

