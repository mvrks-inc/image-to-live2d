"""Derive soft joint keyforms from the two painted surfaces at an elbow."""
from math import dist, hypot, radians
from statistics import median

from .acting import _ramp, _turn
from .limb import layers, elbow as kind


def _axis(pivot, end):
    length = dist(pivot, end)
    return ((end[0]-pivot[0])/length, (end[1]-pivot[1])/length)


def _profile(alpha, pivot, end):
    """Width near the hinge, followed by the signed depth of the cut at three offsets."""
    length = dist(pivot, end)
    dx, dy = _axis(pivot, end)
    pixels = alpha.load()

    def filled(t, u):
        i = round(pivot[0]+dx*t-dy*u)
        j = round(pivot[1]+dy*t+dx*u)
        return 0 <= i < alpha.width and 0 <= j < alpha.height and pixels[i,j] >= 128

    widths = []
    for fraction in (.14,.19,.24):
        t = fraction*length
        if not filled(t, 0):
            continue
        edges = [next((k for k in range(1, round(length/2)) if not filled(t, sign*k)), None)
                 for sign in (-1,1)]
        if None not in edges:
            widths.append((sum(edges)-1)/2)
    if len(widths)<2:
        return None
    r = median(widths)
    if r < 2 or r*3 >= length:
        return None
    depths = []
    for u in (-.7*r, 0., .7*r):
        # Walk down the connected strip from the shaft towards the cut.
        t = round(1.3*r)
        while t > .6*r and not filled(t, u):
            t -= 1
        if not filled(t, u):
            return None
        while t > -1.6*r and filled(t-1, u):
            t -= 1
        if t <= -1.6*r or t > .85*r:
            return None
        depths.append(t)
    return r, depths


def measure(cfg, parts):
    """Store measured geometry so rebinding an exported rig needs no images."""
    from PIL import Image
    for side, arm in cfg['body']['arms'].items():
        arm.pop('elbow_profile', None)
        arm['projection_unit'] = 100
        arm['upper_projection'] = bool(arm.get('variants'))
        arm['foreshorten'] = not (kind(arm) == 'cuff' or 'raised' in arm.get('drape', {}))
        enabled = arm.get('elbow_flex', True)
        if not isinstance(enabled, bool):
            raise ValueError('elbow_flex must be true or false')
        if kind(arm) in ('drape','cuff') or not enabled:
            continue
        profiles = []
        for key, name in zip(('shoulder', 'wrist'), layers(arm, side)):
            with Image.open(parts/(name+'.png')) as im:
                alpha = im.convert('RGBA').getchannel('A')
            profiles.append(_profile(alpha, arm['elbow'], arm[key]))
        if all(profiles):
            arm['elbow_profile'] = profiles


def bend(arm, side, forearm, *, front):
    """Round the exposed cap and draw the inner line back along the limb."""
    ex, ey = arm['elbow']
    end = arm['wrist' if forearm else 'shoulder']
    dx, dy = _axis(arm['elbow'], end)
    profiles = arm['elbow_profile']
    radius = min(p[0] for p in profiles)
    width, (lo, mid, hi) = profiles[int(forearm)]
    pid = 'ParamElbow'+side

    def move(x, y, p):
        angle = p[pid] if forearm else -p[pid]
        if not angle:
            return x, y
        u, v = (x-ex)/radius, (y-ey)/radius
        along = u*dx+v*dy
        cross = v*dx-u*dy
        if abs(along) >= 2.85 or abs(cross) >= 2:
            return x, y
        c = max(-1., min(1., cross*radius/width))
        # Interpolate the painted end and move only its uncovered portion
        # towards a rounded profile. Already rounded ends barely change.
        q = c/.7
        cut = (mid+(hi-lo)*q/2+((lo+hi)/2-mid)*q*q)/radius
        correction = max(-1.45, min(1.12, -.98+.82*c*c-cut))
        pressure = _ramp(0,65,abs(angle))

        inner = _ramp(.05,.9,cross if angle>0 else -cross)
        crease = _ramp(0,150,abs(angle))*inner*(.94 if front else .16)
        shift = pressure*correction*(1-inner)+crease
        # Where a cap is short, stretch the end away from the shaft.
        # A long flat cut instead tucks back towards the shaft.
        if shift < 0:
            taper = _ramp(-2.85,0,along)*_ramp(1.65,.4,along)
        else:
            taper = _ramp(-2.85,-1.55,along)*_ramp(2.85,0,along)
        shift *= radius*taper*_ramp(2,1,abs(cross))
        return x+dx*shift, y+dy*shift
    return move


def shared_bend(arm, direction, forearm):
    """Join overlapping artwork along one quadratic arc on a shallow outward bend."""
    if 'PointSide' not in arm.get('variants', {}):
        return None
    profiles = arm['elbow_profile']
    radius = min(r for r, _ in profiles)
    # Both cuts must extend well past the hinge on both edges. A short
    # underlap needs the rounded cap, as does an arm already folded at rest.
    if any(max(depths) > -.5*radius for _, depths in profiles):
        return None
    e = arm['elbow']
    ax,ay = _axis(arm['shoulder'],e)
    bx,by = _axis(e,arm['wrist'])
    if ax*bx+ay*by < .9:
        return None
    ux,uy = _axis((0,0),(ax+bx,ay+by))
    span = min(3.6*radius, .45*dist(e,arm['shoulder']), .45*dist(e,arm['wrist']))

    def join(x,y,angle,base):
        bend = direction*angle
        weight = _ramp(5,15,bend)*_ramp(45,25,bend)
        if not weight:
            return base
        dx,dy = x-e[0],y-e[1]
        t = min(1.,max(0.,.5+(dx*ux+dy*uy)/(2*span)))
        # Split each point into upper and lower contributions. The parent
        # already rotates the forearm, so undo its turn on the upper share.
        arc = span*t*(1-t)
        qx,qy = t*dx+arc*ux,t*dy+arc*uy
        if forearm:
            qx,qy,angle = dx-qx,dy-qy,-angle
        rx,ry = _turn(qx,qy,radians(angle))
        return (base[0]+weight*(x+rx-qx-base[0]),
                base[1]+weight*(y+ry-qy-base[1]))
    return join


def fit_mesh(move, pid, keys, vertices, triangles, join=None):
    """Keep every triangle oriented, even on a coarse or diagonal mesh.

    The cap offsets are parallel to the bone. Signed area is thus
    linear in the gain and between adjacent keys. One gain for the whole
    bend preserves continuity through the turn and back.
    """
    def area(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    cells = [(i,j,k,area(vertices[i],vertices[j],vertices[k]))
             for i,j,k in zip(triangles[::3],triangles[1::3],triangles[2::3])]
    gain = 1.
    for angle in keys:
        p = {pid:angle}
        v = [move(x,y,p) for x,y in vertices]
        ratio = min(area(v[i],v[j],v[k])/start for i,j,k,start in cells)
        if ratio < .15:
            gain = min(gain, .85/(1-ratio))
    if gain == 1. and not join:
        return move

    def limited(x,y,p):
        a,b = move(x,y,p)
        return x+gain*(a-x), y+gain*(b-y)
    if not join:
        return limited

    def joined(x,y,p):
        return join(x,y,p[pid],limited(x,y,p))

    # A two-axis correction has quadratic signed area between keys. The
    # three Bernstein coefficients bound the entire interval, including
    # subframes. Keep the fitted cap if the shared arc could fold the mesh.
    previous = None
    for angle in keys:
        p = {pid:angle}
        v = [joined(x,y,p) for x,y in vertices]
        if previous is not None:
            mid = [((a+c)/2,(b+d)/2) for (a,b),(c,d) in zip(previous,v)]
            for i,j,k,start in cells:
                lo = area(previous[i],previous[j],previous[k])/start
                hi = area(v[i],v[j],v[k])/start
                control = 2*area(mid[i],mid[j],mid[k])/start-(lo+hi)/2
                if min(lo,hi,control)<.1:
                    return limited
        previous = v
    return joined
