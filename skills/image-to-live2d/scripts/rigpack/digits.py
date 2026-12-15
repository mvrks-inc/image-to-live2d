"""Five independent finger controls per hand, in original drawing coordinates."""

from math import ceil, hypot, isfinite

_NAMES = ("Thumb", "Index", "Middle", "Ring", "Little")
# Display names of the finger parameters, written into the model's cdi3.json.
_LABELS = ("thumb", "index finger", "middle finger", "ring finger", "little finger")
# Thumb to little finger, (curl, fan). Always key the release of every visible digit.
_POSES = {
    "rest": ((0., 0.),) * 5,
    "relax": ((.26, -.19), (.15, -.12), (.25, -.04), (.40, -.24), (.50, -.28)),
    "open": ((0., .85), (0., .70), (0., .08), (0., .43), (0., .90)),
    "point": ((.43, -.33), (0., .31), (.83, -.15), (.95, -.25), (.98, -.50)),
    "pinch": ((.18, -.95), (.64, .91), (.46, .18), (.56, .26), (.68, .31)),
}


def _ids(name, side):
    return "ParamCurl" + name + side, "ParamFan" + name + side


def _number(x):
    return type(x) in (int, float) and isfinite(x)


def _xy(p):
    if not isinstance(p, (list, tuple)) or len(p) != 2 or not all(map(_number, p)):
        raise ValueError("Give the hand pivots as [x, y] on the original")
    return tuple(p)


def _fingers(arm, side):
    if side not in ("L", "R"):
        raise ValueError("The hand side is L or R as seen by the character")
    data = arm.get("fingers", {})
    if not isinstance(data, dict) or data.keys() - set(_NAMES):
        raise ValueError("The keys of fingers are " + ", ".join(_NAMES))
    result = []
    for i, name in enumerate(_NAMES):
        if name not in data:
            continue
        cfg = data[name]
        if not isinstance(cfg, dict):
            raise ValueError(f"fingers.{name} needs root, tip and radius")
        root, end = _xy(cfg.get("root")), _xy(cfg.get("tip"))
        radius = cfg.get("radius")
        if not _number(radius) or radius <= 0 or root == end:
            raise ValueError(f"The length and radius of fingers.{name} must be positive")
        result.append((i, root, end, radius))
    return result


def pose(arm, side, name):
    """Return a sparse hand pose. No parameters are emitted for omitted fingers."""
    if name not in _POSES:
        raise ValueError("Choose the hand shape from " + ", ".join(_POSES))
    values = {}
    for i, *_ in _fingers(arm, side):
        curl, fan = _ids(_NAMES[i], side)
        values[curl], values[fan] = _POSES[name][i]
    return values


def _smooth(x):
    t = min(1., max(0., x))
    return t*t*(3.-2.*t)


def _motion(finger, fingers, side):
    i, (x0, y0), (x1, y1), radius = finger
    length = hypot(x1-x0, y1-y0)
    ux, uy = (x1-x0)/length, (y1-y0)/length
    # Infer the thumb-to-little direction locally, including reflected drawings.
    nx, ny = -uy, ux
    spread = sum((j-i)*((a+c-x0-x1)*nx + (b+d-y0-y1)*ny)
                 for j, (a, b), (c, d), _ in fingers)
    if spread < 0 or (spread == 0 and side == "R"):
        nx, ny = -nx, -ny
    if i < 2:
        nx, ny = -nx, -ny
    curl, fan = _ids(_NAMES[i], side)
    # Limit shear at the sides and compression at the distal joint.
    shorten = min(.25*length, .78*radius)
    swing = min(.19*length, .31*radius)

    def move(x, y, params):
        dx, dy = x-x0, y-y0
        advance = dx*ux+dy*uy
        across = abs(dx*nx+dy*ny)
        if advance <= 0 or across >= radius or advance >= length+radius:
            return x, y
        weight = (1-_smooth((across/radius-.24)/.76)) * (1-_smooth((advance-length)/radius))
        t = min(advance/length, 1.)
        # Flex the distal phalanges more than the knuckle. Fan from the base.
        bend = params[curl] * weight * (.32*_smooth(t)+.68*_smooth((t-.26)/.74))
        axial = shorten*bend
        lateral = swing*(params[fan]*weight*_smooth(t)-.13*bend)
        return x-ux*axial+nx*lateral, y-uy*axial+ny*lateral

    return move


def setup(model, part, arm, side, parent):
    """Return the deepest warp ID for all hand meshes. Keep the forearm upstream."""
    fingers = _fingers(arm, side)
    if not fingers:
        return parent
    points = [_xy(arm["tip"])]
    if "wrist" in arm:
        points.append(_xy(arm["wrist"]))
    for _, root, end, _ in fingers:
        points.extend((root, end))
    radii = [f[3] for f in fingers]
    # All five grids cover the entire hand. Their perimeter stays in the wrist
    # frame, so extension past a grid edge cannot carry a fingertip displacement.
    pad = 2.5*max(radii)
    def axis(values, anchor):
        left, right = anchor-min(values)+pad, max(values)-anchor+pad
        step = max(min(radii)/5, (left+right)/94)
        before, after = ceil(left/step), ceil(right/step)
        return anchor-before*step, (before+after)*step, before+after
    xs, ys = zip(*points)
    x, w, cols = axis(xs, points[0][0])
    y, h, rows = axis(ys, points[0][1])
    for finger in fingers:
        i = finger[0]
        name = _NAMES[i]
        curl, fan = _ids(name, side)
        label = ("Left " if side == "L" else "Right ") + _LABELS[i]
        model.param(curl, [0, 1], 0, label+" curl")
        model.param(fan, [-1, 0, 1], 0, label+" spread")
        parent = model.warp("WarpDigit"+name+side, parent, part, [curl, fan],
                            (x, y, w, h), cols, rows, _motion(finger, fingers, side))
    return parent


def tip(arm, side, params):
    """IK target marker after finger motion, before wrist or arm transforms."""
    fingers = _fingers(arm, side)
    x, y = _xy(arm["tip"])
    if 'library' in arm:
        return flex(arm['fingers'],'Index',side)(x,y,params)
    # Mesh to parent order. The field is affine in the two controls at each node.
    for finger in reversed(fingers):
        curl, fan = _ids(_NAMES[finger[0]], side)
        c, f = params.get(curl, 0.), params.get(fan, 0.)
        if not (_number(c) and _number(f)):
            raise ValueError("Finger parameters must be finite numbers")
        if c or f:
            values = {curl: min(1., max(0., c)), fan: min(1., max(-1., f))}
            x, y = _motion(finger, fingers, side)(x, y, values)
    return x, y


def flex(fingers, name, side):
    """Project three links into the drawing. The same function drives the target solver."""
    from math import cos, sin, radians
    f=fingers[name]
    x0,y0=f['root']
    x1,y1=f['tip']
    length=hypot(x1-x0,y1-y0)
    dx,dy=(x1-x0)/length,(y1-y0)/length
    i=_NAMES.index(name)
    curl,fan=_ids(name,side)
    # Estimate spread relative to the digit ordering in this particular drawing.
    lateral=sum((j-i)*((a['tip'][1]-y1)*dx-(a['tip'][0]-x1)*dy)
                for j,a in enumerate(fingers[k] for k in _NAMES))
    direction=(1 if lateral>0 else -1)*(-1 if i<2 else 1)
    joints=f.get('joints',[(x0+t*(x1-x0),y0+t*(y1-y0)) for t in (.43,.74)])
    points=[(x0,y0),*joints,(x1,y1)]
    offsets=[(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:])]
    reach=sum(hypot(u,v) for u,v in offsets)
    strength=min(1.,(length/reach)**2)
    def move(x,y,p):
        t=((x-x0)*dx+(y-y0)*dy)/length
        if t<=0:return x,y
        c=p.get(curl,0)*strength
        s=p.get(fan,0)*strength
        q=t*reach
        for j,(u,v) in enumerate(offsets):
            l=hypot(u,v)
            a=radians(direction*(s*(9,7,4,6,9)[i]-c*(2,6,11)[j]))
            scale=cos(radians((13,34,52)[j]*c))
            portion=max(0,min(1,q/max(l,1e-5)))
            x+=portion*(scale*(cos(a)*u-sin(a)*v)-u)
            y+=portion*(scale*(cos(a)*v+sin(a)*u)-v)
            q-=l
        return x,y
    return move
