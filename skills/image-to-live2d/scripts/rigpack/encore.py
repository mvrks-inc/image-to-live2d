"""Single actions for the measured, articulated full-body rig.

Every arm trajectory is authored here. Reuse the coupled torso, sleeve and
hair solvers from the base build, with no changes to its assets or motions.
"""
from pathlib import Path
from bisect import bisect_left
from math import atan2, degrees, dist, radians, sin
from make_motion import make_motion, read, relative, through_slopes
from . import acting, contact, hair, score, whole, pieces, target, digits


def available() -> dict[str, str]:
    return {
        "present": "Presents material to the side with the palm up, then brings the gaze back to the front",
        "think": "Brings the index finger to the chin and thinks, looking slightly up",
        "thumbs_up": "Raises the thumb and nods lightly",
        "fist_pump": "Raises the fist, pulls it back and pumps it again",
        "point": "Points diagonally up and looks toward the fingertip",
        "love": "Makes a finger heart near the shoulder and tilts it a little",
        "shrug": "Turns one palm up, tilts the head and shrugs",
    }


# Frames at 30 Hz. The hand names refer to the registered variant library.
# Each arm row specifies frame, upper-arm bearing, forearm bearing, wrist
# flexion and depth. Bearings are clockwise from the outward horizontal.
def _choreography(tag, *, horizontal=False):
    attend = acting.attend
    if tag == "present":
        # The wrist is calibrated below to keep the held palm nearly level.
        return ("Side", "Offer"), 84, [
            (29,60,-43,-7,-.067),
            (36,61,-46,-9,-.069), (53,61,-45,-7,-.069),
        ], acting._keys(84,[58],{
            **attend(20, 43, gaze=(.68,.1), head=(14,1,-2), turn=4, lift=.13),
            acting.GX: [(9,.68),(34,.68),(48,0)],
            acting.X: [(20,14),(39,14),(62,0)],
            acting.BREATH: [(23,.55),(61,-.37)]})
    if tag == "think":
        # Solve the held pose from this model's jaw and the Chin drawing.
        return ("Relax", "Chin"), 87, [], acting._keys(87,[17,66],{
            **attend(29, 55, gaze=(-.48,.36), head=(-4,3,5), turn=2, lift=.08),
            acting.GY: [(14,-.09),(21,-.09),(30,.45),(52,.42),(65,0)],
            acting.BREATH: [(24,.44),(59,-.28)]})
    if tag == "thumbs_up":
        return ("Relax", "Good"), 69, [
            (23,65,-56,-5,-.043),
            (30,66,-51,-7,-.044), (41,67,-52,-6,-.051),
        ], acting._keys(69, [27], {
            **attend(20, 42, gaze=(.08,0), head=(-2,0,4), turn=3, lift=.18),
            acting.Y: [(20,2),(30,-6),(43,1)],
            acting.BREATH: [(18,.62),(45,-.4)]})
    if tag == "fist_pump":
        return ("Relax", "Fist"), 74, [
            (24,39,-86,6,-.015),
            (32,60,-58,1,-.077), (40,46,-82,5,-.03),
            (48,57,-67,1,-.052),
        ], acting._keys(74,[13],{
            **attend(20, 45, gaze=(-.07,.02), head=(-3,0,-5), turn=4, lift=0),
            acting.Y: [(14,-3),(25,6),(34,-3),(42,4),(57,-1)],
            acting.LIFT: [(13,-.12),(24,.48),(33,-.22),(42,.33)],
            acting.BREATH: [(21,.67),(52,-.38)]})
    if tag == "point":
        return ("Relax", "Point"), 86, [
            (27,69,-40,24,-.057),
            (34,70,-41,23,-.06), (55,70.5,-42,24,-.062),
        ], acting._keys(86,[59],{
            **attend(23, 55, gaze=(.8,0 if horizontal else .44), head=(16,0 if horizontal else 5,-2), turn=4, lift=.15),
            acting.BREATH: [(24,.54),(63,-.36)]})
    if tag == "love":
        return ("Relax", "Mini"), 80, [
            (28,62,-88,-13,-.031),
            (37,63,-85,-6,-.044), (46,61,-86,-15,-.028),
        ], acting._keys(80,[15],{
            **attend(24, 53, gaze=(.08,.04), head=(-2,2,5), turn=3, lift=.14),
            acting.BREATH: [(22,.6),(58,-.35)]})
    if tag == "shrug":
        return ("Side", "Offer"), 78, [
            (23,74,-51,17,-.106), (30,72,-60,26,-.083),
            (40,73,-56,25,-.09), (50,75,-52,21,-.101),
        ], acting._keys(78,[45],{
            **attend(21, 48, gaze=(.12,.15), head=(5,2,-8), turn=3, lift=.27),
            acting.BREATH: [(19,.55),(55,-.38)]})
    raise ValueError(f"Unsupported one-shot motion {tag}")


def required_variants(tag):
    """The transition reference and held drawing used by generate()."""
    return _choreography(tag)[0]


def _present(arm, direction, beats):
    # Relative bearing of the extended fingers depends on the original drawing.
    upper,fore,_ = score._orientation(arm,direction)
    x,y = arm["wrist"]
    i,j = pieces.geometry(arm,"Offer")[0]["Middle"]["tip"]
    offset = (degrees(atan2(j-y,direction*(i-x)))-fore+180)%360-180
    lo,hi = sorted(v*direction for v in whole.bounds(arm,"wrist"))
    poses=[]
    for frame,a,b,pitch,depth in beats:
        wrist=max(lo,min(hi,pitch-b-offset))
        if abs(wrist+b+offset-pitch)>12:
            raise ValueError("The palm does not face up. Check the mounting angle of Offer")
        poses.append((frame,a,b,wrist,depth))
    return poses


def _think(body, arm, direction):
    upper,fore,_ = score._orientation(arm,direction)
    jaw = body.get("neck",{}).get("jaw")
    if not jaw:
        raise ValueError("The thinking gesture needs the body.neck.jaw measurement")
    w,h=body["head"][2:]
    tip=pieces.geometry(arm,"Chin")[0]["Index"]["tip"]
    # Aim beside the jaw rather than over the speaking mouth. Use one stable
    # branch throughout the hold; solving each frame can flip the elbow.
    goal=(jaw[0]+direction*.025*w,jaw[1]-.015*h)
    ref=((62-upper)*direction,(-101-fore-62+upper)*direction,-43*direction)
    def solve(d):
        pose=target.solve(arm,goal,previous=ref,finger=tip,depth=d)
        return pose["error"]+dist(ref,[pose[k] for k in whole.AXES[:3]])*.035, d, pose
    _,d,pose=min(solve(depth) for depth in (-.055,-.092,-.015,.03))
    if pose["error"]>.09*w:
        raise ValueError("The index finger does not reach the chin in the thinking gesture. Check the measurements of the chin, arm and Chin")
    a=upper+pose["arm"]*direction
    b=fore+(pose["arm"]+pose["elbow"])*direction
    r=pose["wrist"]*direction
    return [(29,a,b,r,d), (54,a,b,r,d)]


def _passing(arm,pose,direction):
    """Bend toward the halfway point of the wrist's direct path."""
    _,a,e,_,d=pose
    wrist=arm["wrist"]
    goal=target.forward(arm,(a,e,0),finger=wrist,depth=d)
    middle=[(x+y)/2 for x,y in zip(wrist,goal)]
    # Foreshorten in proportion to travel measured in arm lengths.
    minimum=whole.bounds(arm,"depth")[0]
    reach=dist(arm["shoulder"],arm["elbow"])+dist(arm["elbow"],wrist)
    depth=max(minimum,d/2+minimum*dist(wrist,goal)/reach)
    # Keep the shoulder on its own arc. Without forearm projection, a
    # reach across the body can borrow up to half the inward turn.
    arc=sorted((0,a))
    if not arm.get("foreshorten"):
        upper,fore,_=score._orientation(arm,direction)
        inward=-90-fore-direction*(a+e)
        if inward>0:
            limit=direction*(90-upper+inward)/2
            lo,hi=whole.bounds(arm,"arm")
            arc=max(lo,min(*arc,limit)),min(hi,max(*arc,limit))
    # Stay on the same elbow branch as the destination. The midpoint
    # guides the curve, so an exact hit here is unnecessary.
    limits=dict(arm=arc,wrist=(0,0),elbow=sorted((0,e)))
    shorten=sin(radians(e)/2)**2 / 3 if arm.get("foreshorten") else 0.
    projected=[v+shorten*(u-v) for u,v in zip(arm["elbow"],wrist)]
    control=target.solve(dict(arm,limits=limits,wrist=projected),middle,finger=projected,
                         previous=(a,e,0),depth=depth)
    return control["arm"],control["elbow"],depth,shorten


def _stroke(arm,pose,direction):
    """Time the elbow and wrist together by distance along their shared arc."""
    _,a,e,w,d=pose
    x,y,tuck,shorten=_passing(arm,pose,direction)
    def at(t):
        bend=3*t*(1-t)
        return a*t**3+x*bend,e*t**3+y*bend,w*t,d*t**3+tuck*bend,4*t*(1-t)*shorten
    def sample(t):
        u,v,r,z,h=at(t)
        angles=dict(arm=u,elbow=v,wrist=r,shorten=h)
        wrist=target.forward(arm,angles,finger=arm["wrist"],depth=z)
        elbow=target.forward(arm,(u,0,0),finger=arm["elbow"],depth=z)
        return elbow+wrist
    count=48
    path=[sample(i/count) for i in range(count+1)]
    lengths=[0.]
    for p,q in zip(path,path[1:]):
        lengths.append(lengths[-1]+dist(p,q))
    def stroke(u):
        # Integrate a smooth speed ramp over each outer third.
        t=3*min(u,1-u)
        progress=(t**3*(1-.5*t) if t<1 else t-.5)/2
        if u>.5:progress=1-progress
        goal=progress*lengths[-1]
        if goal==0 or lengths[-1]<1e-6:return at(progress)
        i=bisect_left(lengths,goal,1)
        return at((i-1+(goal-lengths[i-1])/(lengths[i]-lengths[i-1]))/count)
    return stroke


def _angles(arm, direction, beats, last):
    """Move through the authored poses under a single lift and release."""
    upper,fore,_ = score._orientation(arm,direction)
    poses = [(i,(a-upper)*direction,(b-fore-a+upper)*direction,w*direction,d)
             for i,a,b,w,d in beats]
    curves = [[(row[0],row[j]) for row in poses] for j in range(1,5)]
    tracks = [(curve,through_slopes(curve)) for curve in curves]
    start,end = poses[0][0],poses[-1][0]
    first,final = (_stroke(arm,p,direction) for p in (poses[0],poses[-1]))
    for frame in range(last+1):
        if frame<start:
            *pose,shorten=first(frame/start)
        elif frame>end:
            *pose,shorten=final((last-frame)/(last-end))
        else:
            pose=[score._sample(c,frame,s) for c,s in tracks]
            shorten=0.
        values={"frame":frame}
        if arm.get("foreshorten"):
            values["shorten"] = round(shorten,6)
        for key,v in zip(whole.AXES,pose):
            lo,hi=whole.bounds(arm,key)
            if not lo-1e-8<=v<=hi+1e-8:
                raise ValueError(f"F{frame} {key} is outside its range. Check the original's joints and the range of motion")
            values[key]=round(v,6) if lo<=v<=hi else float(lo if v<lo else hi)
        yield values


def _check_hand(body, side, arm, rows, canvas):
    # Screen-space guard against a fingertip crossing the screen edge on any
    # measured rig. Actual occlusion, garment seams and skin require a preview.
    variants=[None,*arm["variants"]]
    hands={None:arm["fingers"]}
    w,h=canvas
    for frame,row in enumerate(rows):
        joints={k:row[whole.axis(k,side)] for k in whole.AXES}
        unit=arm.get("projection_unit",1)
        joints["depth"]/=unit
        joints["shorten"]=row.get("ParamForeshorten"+side,0.)/unit
        shrink,inward=target.upper_axes(side)
        direction=whole.arm_side(arm,body)
        joints["upper_shorten"]=row.get(shrink,0.)/unit
        joints["upper_turn"]=direction*row.get(inward,0.)/unit
        selector=row["ParamSign"+side]
        if type(selector) is not int or not 0<=selector<len(variants):
            raise ValueError(f"F{frame} {side}: invalid hand shape number")
        active=variants[selector]
        try:
            contact.check_elbow(body,arm,direction,joints,active=="Chin")
        except ValueError as error:
            raise ValueError(f"F{frame} {side}: {error}") from error
        if active not in hands:
            hands[active]=pieces.geometry(arm,active)[0]
        fingers=hands[active]
        anchor=whole.anchor(body,arm,row)
        project=pieces.turn(arm,side,active,fingers)
        close=pieces.grip(arm,side,active,fingers)
        for finger,data in fingers.items():
            tip=digits.flex(fingers,finger,side)(*data["tip"],row)
            if project:tip=project(*tip,row,finger)
            if close:tip=close(*tip,row)
            x,y=target.forward(arm,joints,anchor=anchor,finger=tip,depth=joints["depth"])
            if min(x,y,w-x,h-y)<min(w,h)*.012:
                raise ValueError(f"F{frame} {side} {active or 'normal hand'} {finger} came close to the screen edge. Adjust the elbow and wrist directions")


def _grasp(rows,side,start,stop,amount=1.):
    """Gather the visible fingers during the approach, then release in reverse."""
    # Time the bend from the open hand through the intermediate drawing.
    # Avoid doubling the bend already painted into the completed fist.
    for row in rows:
        row["ParamGrip"+side]=0.
    for frame in [*range(max(0,start-8),start),*range(stop+1,min(len(rows),stop+9))]:
        t=start-frame if frame<start else frame-stop
        row=rows[frame]
        row['ParamGrip'+side]=round(.5*(acting._ramp(8,5,t)+amount*acting._ramp(5,1,t)),6)
        for i,name in enumerate(pieces.FINGERS):
            delay=.3*(len(pieces.FINGERS)-1-i)
            pressure=amount*acting._ramp(6-delay,1,t)
            curl,fan=digits._ids(name,side)
            row[curl]=round(max(row[curl],.22*pressure),6)
            row[fan]=round(row[fan]*(1-pressure)-.10*pressure,6)


def _reach(arm,direction,canvas,axis,up,*,style='Point'):
    """Choose an extended pose by the measured finger axis, never by its mesh name."""
    upper,fore,_=score._orientation(arm,direction)
    root,tip=axis['root_px'],axis['tip_px']
    bearing=degrees(atan2(tip[1]-root[1],direction*(tip[0]-root[0])))
    offset=(bearing-fore+180)%360-180
    rooms=(canvas[0]-arm['shoulder'][0] if direction>0 else arm['shoulder'][0])
    # Leave space for shoulder, fingertip radius, and a small arc on entry.
    margin=.033*min(canvas)
    desired=rooms-margin
    angle=-47 if up else -2
    from .point_axis import target_limits
    limits=target_limits(arm,direction)
    tip=pieces.geometry(arm,style)[0]['Index']['tip']
    profile=style=='PointSide'
    upper_angles=range(-6,23,2) if profile else range(30,93,2)
    fore_angles=range(8,31,2) if profile else (range(-83,-29,2) if up else range(-38,15,2))
    poses=[]
    for a in upper_angles:
        for b in fore_angles:
            if profile and not 6<=b-a<=20:continue
            wrist=angle-b-offset
            if abs(wrist)>55 or b-a < -151:continue
            angles=[v*direction for v in (a-upper,b-fore-(a-upper),wrist)]
            if not all(lo+1<=v<=hi-1 for key,v in zip(whole.AXES[:3],angles)
                       for lo,hi in [limits.get(key,whole.bounds(arm,key))]):continue
            x,y=target.forward(arm,angles,finger=tip)
            reach=direction*(x-arm['shoulder'][0])
            if reach<=0:continue
            depth=min(-.014,desired/reach-1)
            if depth<-.113 or not margin<y<canvas[1]-margin:continue
            h=(y-arm['shoulder'][1])*(1+depth)
            if profile:
                # A shallow bend above the shoulder-to-wrist line lets the
                # forearm descend without cocking the wrist to level the index.
                loss=(abs(a-6)+abs(b-16)+.5*abs(wrist)+abs(depth)*80)
            else:
                loss=((desired-reach*(1+depth))*.65+abs(h-(-.2 if up else .085)*rooms)*.32
                      +abs(wrist)*.55+(0 if up else max(0,abs(wrist)-15)*3)+abs(a-(50 if up else 62))*.5+abs(depth)*80)
            poses.append((loss,a,b,wrist,depth))
    if not poses:
        if profile:return []
        raise ValueError("The finger point references do not fit in the range of motion. Check the shoulder, the hand shape direction and the original's margins")
    _,a,b,r,d=min(poses)
    return [(32,a,b,r,d), (55,a,b,r,d)]


def generate(build: Path, tag: str, *, point_side=None, axis=None, up=False) -> dict:
    """Return one motion3 object, leaving build, its base ZIP and MOC intact."""
    (via,style),last,beats,tracks=_choreography(tag,horizontal=point_side and not up)
    build=Path(build)
    cfg=read(build/"project.json")
    canvas=read(build/"markers.json")["canvas"]
    b=cfg["body"]
    if point_side:
        if tag!="point" or axis is None:
            raise ValueError("Check the pointing arm and the measurements")
        b["wave_side"]=point_side
    side=b.get("wave_side","L")
    arm=b["arms"][side]
    for hand in (via,style):
        if hand not in arm.get("variants",{}) or hand not in arm.get("library",{}):
            raise ValueError(f"{tag} needs the {hand} hand shape on {side}. Give equip_hands.py --add-motion {tag} for new measured input, or add it at the end of the existing hand shapes")
    direction=whole.arm_side(arm,b)
    if point_side:
        beats=[]
        if not up and 'PointSide' in arm['variants']:
            from .point_axis import side_axis
            beats=_reach(arm,direction,canvas,side_axis(build,arm,side),False,style='PointSide')
            if beats:style='PointSide'
        if not beats:
            beats=_reach(arm,direction,canvas,axis,up)
    projection=None
    if tag=="think":
        params={p["id"]:(p["minimum"],p["maximum"],p["default"])
                for p in read(build/"ranges.json")["parameters"]}
        if set(target.upper_axes(side))<=params.keys():
            projection=contact.chin(b,arm,side,direction,params,None)
            u,f,_=score._orientation(arm,direction)
            x,y,z,d=(projection[k] for k in whole.AXES)
            beats=[(i,u+direction*x,f+direction*(x+y),direction*z,d) for i in (29,54)]
        else:
            beats=_think(b,arm,direction)
    if tag=="present":
        beats=_present(arm,direction,beats)
    angles=list(_angles(arm,direction,beats,last))
    # Both strokes are timed by arc length. Turn the hand halfway through
    # each stroke, away from the slow start and the held pose.
    start=round(beats[0][0]/2)
    stop=last-round((last-beats[-1][0])/2)
    grip=via=="Relax" and "grip_length" in arm
    if not grip:
        start+=2
        stop-=2
    shapes=[
        dict(name="relax",amount=.11,frame=start,variant=style,through=stop,grip=grip),
        dict(name="open" if style=="Offer" else "relax",amount=.045,frame=beats[0][0]),
        dict(name="relax",amount=.16,frame=stop)]
    if not grip:
        shapes.insert(0,dict(name="relax",amount=.37,frame=start-4,variant=via,through=start-1))
        shapes.append(dict(name="relax",amount=.38,frame=stop+1,variant=via,through=stop+4))
    # Select score's coupled torso/cloth solver. All arm channels are supplied
    # for every single frame, so no default accent trajectory is inherited.
    cfg["actions"]={"emphasize":{side:dict(angles=angles,shapes=shapes)}}
    rows=score.compose(cfg,"emphasize",tracks,{},motion=tag)
    if not grip and "fold" in arm["library"][via]:
        # Match the approaching silhouette to the next drawing.
        fingers=pieces.geometry(arm,via)[0]
        goal=pieces.geometry(arm,style)[0]
        project=pieces.grip(arm,side,via,fingers)
        def extent(hand,grip=False):
            def reach(data):
                tip=data["tip"]
                if grip:tip=project(*tip,{"ParamGrip"+side:1.})
                return dist(arm["wrist"],tip)
            return sum(reach(d) for name,d in hand.items() if name!="Thumb")
        opened=extent(fingers)
        span=opened-extent(fingers,True)
        change=opened-extent(goal)
        if span>0 and change>0:
            _grasp(rows,side,start,stop,min(1.,change/span))
    if tag=="shrug":
        for i,row in enumerate(rows):
            u=score._sample([(0,0),(11,-.1),(23,.94),(31,.72),(46,-.08),(last,0)],i)
            row[whole.SHRUG]=round(u,6)
            row[acting.LIFT]=round(row[acting.LIFT]-.15*u,6)
    if projection:
        unit=arm.get("projection_unit",1)
        shrink,inward=target.upper_axes(side)
        for i,row in enumerate(rows):
            mix=score._sample([(0,0),(7,0),(29,1),(54,1),(last-7,0),(last,0)],i)
            row[shrink]=mix*projection["upper_shorten"]*unit
            row[inward]=mix*direction*projection["upper_turn"]*unit
            pid='ParamForeshorten'+side
            if pid in row:
                row[pid]+=mix*(projection["shorten"]*unit-row[pid])
    _check_hand(b,side,arm,rows,canvas)
    if "views" in b.get("portrait",{}):
        from .turn import fit_motion
        fit_motion(rows, b["portrait"])
    poses=hair.bake(rows,hair.attached(cfg),max(canvas))
    model,=(build/"export").glob("*.model3.json")
    # The source rig blends baked hair with live physics. Exclude only those
    # known duplicate warnings, and reject face and lip channels outright.
    shared={k for lock in cfg.get("hair",[]) for k in hair.ids(lock)}
    spec=dict(fps=30,loop=False,interpolation="smooth",poses=poses)
    motion=make_motion(model,spec,build/"ranges.json",reported=shared)
    used={curve["Id"] for curve in motion["Curves"]}
    face={p["Id"] for e in read(model)["FileReferences"].get("Expressions",[])
          for p in relative(model,e["File"])["Parameters"]}
    if used & (face | {"ParamMouthOpenY"}):
        raise ValueError("The motion conflicts with the speech or held expression axes")
    return motion
