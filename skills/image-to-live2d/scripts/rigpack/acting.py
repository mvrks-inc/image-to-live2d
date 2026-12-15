"""Common artboard-space deformers and sparse acting keys for make_motion.py."""

from math import ceil, cos, dist, hypot, isfinite, radians, sin

X, Y, Z = "ParamAngleX", "ParamAngleY", "ParamAngleZ"
TURN, LIFT, BREATH = "ParamBodyAngleX", "ParamBodyLift", "ParamBreath"
ARM, WRIST = "ParamWaveArm", "ParamWaveWrist"
GX, GY = "ParamEyeBallX", "ParamEyeBallY"


def _number(v):
    return type(v) in (int, float) and isfinite(v)


def _point(obj, key, n=2):
    p = obj.get(key)
    if not isinstance(p, (list, tuple)) or len(p) != n or not all(map(_number, p)):
        raise ValueError(f"Give {n} finite numbers in body.{key}")
    return p


def _check(cfg):
    if not isinstance(cfg, dict):
        raise ValueError("Give the pivots on the original in body")
    _, _, w, h = _point(cfg, "head", 4)
    if min(w, h) <= 0 or not _number(cfg.get("tilt", 0)):
        raise ValueError("The head width and height must be positive, and tilt is a clockwise angle")
    if _point(cfg, "waist")[1] <= _point(cfg, "shoulder")[1]:
        raise ValueError("In original coordinates, the waist y is greater than the shoulder y")
    hand = cfg.get("hand")
    if hand is not None:
        if not isinstance(hand, dict) or not _number(hand.get("width")) or hand["width"] <= 0:
            raise ValueError("Give the palm width in body.hand.width")
        elbow, wrist, tip = (_point(hand, k) for k in ("elbow", "wrist", "tip"))
        if min(dist(elbow, wrist), dist(wrist, tip)) == 0:
            raise ValueError("Check the lengths from the elbow to the wrist and from the wrist to the fingertip")


def _ramp(a, b, x):
    t = min(1., max(0., (x-a)/(b-a)))
    return t*t*(3-2*t)


def _turn(x, y, a):
    c, s = cos(a), sin(a)
    return x*c-y*s, x*s+y*c


def _wave(hand):
    """Transport the palm on the forearm arc, flexing independently at the wrist."""
    ex, ey = hand["elbow"]
    wx, wy = hand["wrist"]
    tx, ty = hand["tip"]
    width = hand["width"]
    joint = hand.get("arm_degrees", 7)
    flexion = hand.get("wrist_degrees", 16)
    if not all(_number(a) and 0 < a <= limit for a,limit in ((joint,25),(flexion,45))):
        raise ValueError("hand.arm_degrees must be above 0 up to 25, and wrist_degrees above 0 up to 45")
    fore, palm = hypot(wx-ex, wy-ey), hypot(tx-wx, ty-wy)
    ux, uy = (tx-wx)/palm, (ty-wy)/palm
    vx, vy = (wx-ex)/fore, (wy-ey)/fore
    # Leave room for a continuous transition to the unmoving pixels beside the limb.
    reach = max(1.65*width, .49*(fore+palm))
    margin = max(1.3*width, .86*palm)

    def wave(x, y, p):
        u, v = x-wx, y-wy
        along = u*ux+v*uy
        offset = min(palm, max(0, along))
        d_hand = hypot(u-offset*ux, v-offset*uy)
        offset = min(fore, max(0, -u*vx-v*vy))
        d_arm = hypot(u+offset*vx, v+offset*vy)
        flex = _ramp(-.45*width, .53*width, along) * _ramp(.56*width+margin, .56*width, d_hand)
        swing = _ramp(.62*width+reach, .62*width, min(d_arm, d_hand))
        swing *= _ramp(0, .45*fore, hypot(x-ex, y-ey))
        if WRIST in p:
            a, b = _turn(u, v, radians(flexion)*p[WRIST]*flex)
            return wx+a, wy+b
        a, b = _turn(x-ex, y-ey, radians(joint)*p[ARM]*swing)
        return ex+a, ey+b

    return wave


def setup(model, part, cfg, branches=None):
    """Pass the body object. Attach every mesh or local deformer to the returned ID."""
    _check(cfg)
    cx, cy, w, h = cfg["head"]
    sx, sy = cfg["shoulder"]
    bx, by = cfg["waist"]
    tilt = radians(cfg.get("tilt", 0))
    # Unit scale comes from anatomy, independently of crop and transparent margins.
    span = min(h, by-sy)
    pad = .48*max(w, h)
    rect = (-pad, -pad, model.w+2*pad, model.h+2*pad)

    def grid(name, parent, keys, step, fn):
        cols, rows = (min(96, max(12, ceil(size/step))) for size in rect[2:])
        return model.warp(name, parent, part, keys, rect, cols, rows, fn)

    def torso(x, y, p):
        # The shoulders ride on the hip shift. Pixels below the waist stay planted.
        lean = p[TURN]/10
        weight = _ramp(by, sy, y)
        center = bx+(sx-bx)*weight
        side = min(1., max(-1., (x-center)/w))
        chest = weight*_ramp(sy-.42*h, sy+.08*h, y)
        dy = span*(.104*p[LIFT]+.018*p[BREATH])
        return (x + .135*w*lean*weight + .012*w*side*chest*p[BREATH],
                y - dy*weight + .057*span*lean*side*chest)

    def roll(x, y, p):
        # Roll around the base of the skull. The rim follows less than the face.
        radius = hypot(x-cx, y-cy)
        weight = _ramp(.53*max(w, h)+.57*h, .53*max(w, h), radius)
        ox, oy = _turn(0, .32*h, tilt)
        u, v = _turn(x-cx-ox, y-cy-oy, radians(.82*p[Z])*weight)
        return cx+ox+u, cy+oy+v

    def look(x, y, p):
        u, v = _turn(x-cx, y-cy, -tilt)
        u, v = u/w, v/h
        # Project the cheeks less than the central features and pin the collar.
        depth = _ramp(.66, .14, abs(u))*_ramp(-.56, -.13, v)*_ramp(.61, .28, v)
        yaw, pitch = p[X]/30, p[Y]/30
        dx = w*depth*(.093*yaw-.048*yaw*yaw*u)
        dy = h*depth*(-.084*pitch-.055*pitch*pitch*v)
        a, b = _turn(dx, dy, tilt)
        return x+a, y+b

    for key, limit in ((TURN, 10), (LIFT, 1), (BREATH, 1), (X, 30), (Y, 30)):
        model.param(key, [-limit, 0, limit], 0)
    model.param(Z, [-30, -15, 0, 15, 30], 0)
    root = grid("WarpTorso", -1, [TURN, LIFT, BREATH], span/5, torso)
    root = grid("WarpRoll", root, [Z], min(w, h)/12, roll)
    root = grid("WarpLook", root, [X, Y], min(w, h)/15, look)
    if cfg.get("hand") is not None:
        base = root
        for key in (ARM, WRIST):
            model.param(key, [-1, 0, 1], 0)
        # Separate arcs keep both falloffs from compressing the same grid cell.
        wave = _wave(cfg["hand"])
        step = cfg["hand"]["width"]/5
        root = grid("WarpForearm", root, [ARM], step, wave)
        wrist = grid("WarpWrist", root, [WRIST], step, wave)
        hand = cfg['hand']
        if 'layers' in hand or 'forearm_layers' in hand:
            palms, sleeves = hand.get("layers"), hand.get("forearm_layers", [])
            if branches is None or not isinstance(palms,list) or not palms or not isinstance(sleeves,list):
                raise ValueError("Give the hand layer names as an array in hand.layers")
            if len(set(palms+sleeves))!=len(palms+sleeves):
                raise ValueError("The wrist and forearm target layers are duplicated")
            branches.update(dict.fromkeys(palms,wrist))
            branches.update(dict.fromkeys(sleeves,root))
            return base
        return wrist
    return root


def _keys(end, blinks, tracks):
    """Author on the 30 fps time grid. Keep independent times for each axis."""
    lids = [(f+dt, value) for f in blinks for dt, value in ((0, 1), (2, 0), (4, 0), (8, 1))]
    out = {f: {"t": f/30} for f in (0, end)}
    for key, values in dict(tracks, ParamEyeLOpen=lids, ParamEyeROpen=lids).items():
        neutral = 1 if key in ("ParamEyeLOpen", "ParamEyeROpen") else 0
        out[0][key] = out[end][key] = neutral
        for f, v in values:
            out.setdefault(f, {"t": f/30})[key] = v
    return [out[f] for f in sorted(out)]


def direct(rows, cues):
    """Replace only selected head or eye tracks on the original time grid."""
    if not isinstance(cues,dict) or set(cues)-{'look','head','blink'}:
        raise ValueError('focus takes look, head and blink')
    if not cues:
        return rows
    end=round(rows[-1]['t']*30)
    frames={round(r['t']*30):r.copy() for r in rows}
    tracks={}
    for name,axes,bounds in [('look',(GX,GY),(1,1)),('head',(X,Y,Z),(20,12,30))]:
        if name not in cues:continue
        keys=cues[name]
        if not isinstance(keys,list) or not keys:
            raise ValueError('focus.'+name+': give times and values')
        prev=0
        for key in keys:
            if (not isinstance(key,list) or len(key)!=len(axes)+1 or type(key[0])!=int
                or not prev<key[0]<end or any(not _number(v) or abs(v)>b for v,b in zip(key[1:],bounds))):
                raise ValueError('focus.'+name+': check the values, times and range')
            prev=key[0]
            for axis,v in zip(axes,key[1:]):
                tracks.setdefault(axis,[]).append((prev,v))
    if 'blink' in cues:
        times=cues['blink']
        if not isinstance(times,list) or any(type(t)!=int or t<0 or t+8>end or
                (i and times[i-1]+8>t) for i,t in enumerate(times)):
            raise ValueError('focus.blink must be start frames of non-overlapping blinks inside the motion')
        lids=[(t+d,v) for t in times for d,v in [(0,1),(2,0),(4,0),(8,1)]]
        tracks.update(ParamEyeLOpen=lids,ParamEyeROpen=lids)
    for axis,keys in tracks.items():
        for r in frames.values():r.pop(axis,None)
        neutral=1 if axis.endswith('Open') else 0
        for t,value in [(0,neutral),*keys,(end,neutral)]:
            frames.setdefault(t,{'t':t/30})[axis]=value
    return [frames[t] for t in sorted(frames) if len(frames[t])>1]


def attend(start, stop, *, gaze, head, turn, lift):
    """Hold an intention from arrival to release, on the 30 fps acting grid.

    Look first, settle the head, then let the weight arrive. The hand can
    continue to move during the hold without re-triggering a head gesture.
    """
    def hold(value, delay=0):
        return [(start+delay, value), (stop+delay, value)]

    def look(value):
        # The eyes find the target quickly and leave before the hand returns.
        return [(start//2, value), (stop-3, value), (stop+7, 0)]

    x, y, z = head
    return {GX: look(gaze[0]), GY: look(gaze[1]),
            X: hold(x), Y: hold(y), Z: hold(z, 2),
            TURN: hold(turn, 4), LIFT: hold(lift, 4)}


def motions(cfg):
    """S and L loop. The other clips play once, with no dependency on expression IDs."""
    _check(cfg)
    salute = {}
    sign = 1
    if "arms" in cfg:sign=1 if cfg["arms"][cfg.get("wave_side","L")]["shoulder"][0]>cfg["shoulder"][0] else -1
    if cfg.get("hand") is not None:
        hand = cfg["hand"]
        sign = 1 if hand["wrist"][0] >= cfg["shoulder"][0] else -1
        # Swing away from the face on the first beat, whether raised or relaxed.
        arm = sign if hand["wrist"][1] < hand["elbow"][1] else -sign
        wrist = sign if hand["tip"][1] < hand["wrist"][1] else -sign
        salute[ARM] = [(f, arm*v) for f, v in (
            (6,-.16), (16,.92), (24,.14), (32,.79), (39,.2), (47,.62), (59,-.08), (68,0))]
        salute[WRIST] = [(f, wrist*v) for f, v in (
            (9,-.22), (18,1), (26,-.8), (34,.93), (41,-.63), (49,.65), (57,-.18), (65,.05))]

    return {
        "S": _keys(186, [49, 147], {
            GX: [(54,0), (63,-.3), (87,-.26), (99,0)],
            GY: [(20,-.06), (46,0), (108,.04), (140,0)],
            X: [(30,2), (79,-4), (92,-4), (134,1)],
            Y: [(17,1.5), (28,-5), (49,1), (106,1), (121,-3), (145,1)],
            Z: [(43,-1.4), (93,1.7), (151,-.6)],
            TURN: [(37,2.7), (94,-2.5), (157,1.1)],
            LIFT: [(19,.09), (30,-.15), (61,.10), (123,-.11), (148,.08)],
            BREATH: [(28,.7), (72,-.6), (117,.88), (166,-.39)]}),
        "L": _keys(222, [66, 180], {
            GX: [(43,.1), (81,.1), (103,0)], GY: [(124,0), (135,-.15), (159,0)],
            X: [(61,2.5), (91,2.5), (169,-1.5)],
            Y: [(65,1), (119,.5), (138,-4), (158,.5)],
            Z: [(78,-2), (112,-2), (177,1)],
            TURN: [(61,-1.7), (115,1.7), (169,.7)],
            LIFT: [(70,.06), (120,.05), (141,-.12), (160,.04)],
            BREATH: [(36,.9), (94,-.69), (151,.79), (201,-.46)]}),
        "wave": _keys(76, [52], {
            **attend(20, 52, gaze=(-.08*sign,.04), head=(-3*sign,0,7*sign), turn=3.8*sign, lift=.16),
            Y: [(19,3.5), (36,.5), (46,2), (60,-1.5)],
            BREATH: [(21,.9), (46,.2), (61,-.48)], **salute}),
        "nod": _keys(46, [12], {
            GX: [(16,0)], GY: [(6,.06), (14,-.45), (28,0)],
            X: [(16,-1)], Y: [(7,2), (17,-12), (20,-12), (33,1)],
            Z: [(19,1)], TURN: [(20,1.5)],
            LIFT: [(9,.12), (21,-.42), (34,.08)], BREATH: [(8,.45), (23,-.62)]}),
        "head_tilt": _keys(73, [10], {
            **attend(25, 43, gaze=(-.23,.23), head=(-6,3,17), turn=3, lift=.21),
            BREATH: [(25,.69), (52,-.52)]}),
        "shake_head": _keys(56, [5], {
            GX: [(7,-.19), (19,.16), (31,-.11), (42,.05)],
            GY: [(12,-.06), (34,-.06)],
            X: [(9,-16), (21,14), (33,-10), (44,5)],
            Y: [(12,-1.5), (34,-1.5)],
            Z: [(11,.6), (23,-.5), (35,.3), (46,-.15)],
            TURN: [(12,-3.6), (24,3.2), (36,-2.4), (47,1)],
            LIFT: [(15,-.09), (39,-.04)], BREATH: [(13,.49), (34,-.56)]}),
        "emphasize": _keys(59, [34], {
            **attend(19, 34, gaze=(.37,.12), head=(8,2,-4), turn=5, lift=.25),
            BREATH: [(18,.7), (43,-.45)]}),
        "excited": _keys(84, [17, 62], {
            **attend(23, 53, gaze=(.09,.04), head=(3,4,7), turn=4, lift=.32),
            BREATH: [(19,.75), (48,-.45), (69,.24)]}),
    }
