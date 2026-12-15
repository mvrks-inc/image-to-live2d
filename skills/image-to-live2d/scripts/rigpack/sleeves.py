"""Soft shoulder seams, and open cuffs measured from their painted lining."""
from math import dist, hypot, radians

from .acting import _number, _point, _ramp as ramp, _turn
from .binary import STEP
from .limb import cuff as _cuff, direction as _direction, surfaces


def _frame(arm, direction):
    """Forearm coordinates: across (positive = outwards) and along from the elbow."""
    x, y = arm['elbow']
    length = dist(arm['elbow'], arm['wrist'])
    a, b = (arm['wrist'][0]-x)/length, (arm['wrist'][1]-y)/length

    def local(i, j):
        dx, dy = i-x, j-y
        return direction*(dx*b-dy*a), dx*a+dy*b

    def source(u, v):
        return [x+direction*u*b+v*a, y-direction*u*a+v*b]
    return a, b, local, source


def _rim(arm, direction):
    """Return the two ends in forearm coordinates, positive across = outwards."""
    a, b, local, _ = _frame(arm, direction)
    rim = arm['cuff_profile']
    inner, outer = (local(*_point(rim, k)) for k in ('inner', 'outer'))
    return a, b, local, inner, outer


def _opening(alpha, arm, direction):
    """The two ends of the opening and the depth of the lining beyond the line between them."""
    import numpy as np
    _, _, local, source = _frame(arm, direction)
    j, i = np.nonzero(np.asarray(alpha) >= 128)
    if len(i) < 16:
        return None
    u, v = local(i.astype(float), j.astype(float))
    left, right = u.min(), u.max()
    # Average the few pixels at each end of the rim, not one stray corner.
    band = .03*(right-left)
    low, high = v[u <= left+band].mean(), v[u >= right-band].mean()
    rim = low+(high-low)*(u-left)/max(right-left, 1e-6)
    depth = float((v-rim).max())
    # The lip can travel toward the elbow only as far as its lining extends.
    # A short sleeve leaves the painted upper arm visible when the arm bends.
    return dict(inner=source(float(left), float(low)), outer=source(float(right), float(high)),
                depth=depth, open_limit=float((low+high)/2)+depth)


def _panel(arm, side, parts):
    """A single cloth panel can hang from the elbow or run to the cuff."""
    from PIL import Image
    drape = arm['drape']
    if 'raised' in drape:
        if drape.get('seam'):
            raise ValueError('Use a sewn edge only for a single hanging panel')
        return

    def covered(name, points, radius):
        with Image.open(parts/(name+'.png')) as im:
            return all(im.crop((x-radius,y-radius,x+radius,y+radius)).convert('RGBA')
                       .getchannel('A').getextrema()[1] >= 128 for x,y in points)

    pivot, wrist = arm['elbow'], arm['wrist']
    width = arm.get('width', dist(pivot, wrist)/6)
    if 'seam' not in drape:
        mid = [(x+y)/2 for x,y in zip(pivot,wrist)]
        drape['seam'] = wrist[1]>pivot[1] and covered(drape['layer'], (pivot,mid,wrist), max(1,width/2))
    if type(drape['seam']) is not bool:
        raise ValueError('drape.seam must be true or false')
    if drape['seam']:
        owned = surfaces(arm,side)
        for name in (owned['shoulder'],owned['sleeve']):
            if not covered(name, [pivot], max(1,width/4)):
                raise ValueError(f'{side}: {name} ends before the elbow. Place the pivot inside both sleeve pieces and paint the rounded overlap')


def measure(cfg, parts):
    """Store the rim and lining depth so rebinding an exported rig needs no images."""
    from PIL import Image
    body = cfg['body']
    for side, arm in body['arms'].items():
        arm.pop('cuff_profile', None)
        if arm.get('drape'):
            _panel(arm, side, parts)
        cuff = _cuff(arm)
        if not cuff:
            continue
        direction = _direction(arm, body)
        with Image.open(parts/(cuff['lining']+'.png')) as im:
            rim = _opening(im.convert('RGBA').getchannel('A'), arm, direction)
        if rim:
            arm['cuff_profile'] = rim
        problem = _check_rim(arm, direction) if rim else 'it is empty'
        if problem:
            raise ValueError(f"{side}: cannot measure the open cuff from {cuff['lining']}: {problem}. "
                             'Paint the whole inside of the opening on that layer')


def _check_rim(arm, direction):
    _, _, _, (left, low), (right, high) = _rim(arm, direction)
    if not left < 0 < right:
        return 'the opening must reach across the elbow-to-wrist line'
    if abs(high-low) >= right-left:
        return 'the opening is steeper than it is wide'
    if max(abs(low), abs(high)) >= min(.55*dist(arm['shoulder'], arm['elbow']), dist(arm['elbow'], arm['wrist'])):
        return 'the opening must be near the elbow'
    if not 0 < arm['cuff_profile']['depth'] < (right-left)/2:
        return 'the lining must reach past the rim by less than half the width of the opening'


def validate(arm, parts, order):
    spec = arm['armhole']
    if not isinstance(spec, dict) or set(spec) - {'hold', 'overlap', 'cuff'}:
        raise ValueError('armhole takes hold, overlap and an optional cuff')
    if 'drape' in arm and 'cuff' in spec:
        raise ValueError('Choose hanging cloth or an open elbow cuff on the same arm')
    length = dist(arm['shoulder'], arm['elbow'])
    for name, limit in [('hold', .45), ('overlap', .05)]:
        value = spec.get(name, 0)
        if not _number(value) or not 0 <= value <= limit*length:
            raise ValueError(f'armhole.{name} must be 0 to {limit*length:g} source pixels')
    if 'cuff' not in spec:
        return
    cuff = spec['cuff']
    required = {'lining', 'upper'}
    if not isinstance(cuff, dict) or not required <= cuff.keys() <= required | {'front_angle'}:
        raise ValueError('armhole.cuff takes lining, upper and optionally front_angle. The rim is measured from the lining')
    cap, fore, palm = parts
    if not all(isinstance(cuff[k], str) for k in ('lining', 'upper')):
        raise ValueError('Give two layer names for lining and upper')
    stack = [cuff['lining'], cuff['upper'], fore, cap, palm]
    if len(set(stack)) != len(stack) or [k for k in order if k in stack] != stack:
        raise ValueError('Order the open sleeve from back to front: ' + ', '.join(stack))
    if arm.get('cuff_follow', False):
        raise ValueError('Set cuff_follow to false for a bare forearm inside an open cuff')
    angle = cuff.get('front_angle', 70)
    if not _number(angle) or not 10 <= angle <= 160:
        raise ValueError('cuff.front_angle must be 10 to 160 degrees')


def seam(model, part, side, arm, direction, base):
    """Pin the inside of the seam to the moving chest. Reach full rotation before the elbow."""
    x, y = arm['shoulder']
    length = dist(arm['shoulder'], arm['elbow'])
    spec = arm['armhole']
    hold = spec.get('hold', .3*length)/length
    overlap = spec.get('overlap', 0)/length
    pid, depth = 'ParamArm'+side, 'ParamDepth'+side

    def fit(i, j, p):
        dx, dy = i-x, j-y
        amount = p[depth]*ramp(.36, .71, hypot(dx, dy)/length)
        return i+amount*dx, j+amount*dy

    def move(i, j, p):
        dx, dy = i-x, j-y
        u, v = direction*dx/length, dy/length
        r = hypot(u, v)
        value = p[pid]
        # Limit angular shear at the collar. Spread the remaining twist radially.
        turn = max(-45., min(45., value))
        du = dv = 0.
        if turn*direction < 0:
            inside = min(1., max(0., (.72-r)/(.72-hold)))**1.55
            outer = ramp(-.06, .26, u+.13*v)
            share = 1-inside*(1-outer)
            lift = ramp(0, 46, abs(value))*outer*ramp(.51, -.08, v)
            du, dv = .034*lift, -.058*lift
        else:
            # Fade out the vertical gradient before the inner flap can fold over.
            share = 1-(1-ramp(-.22, .23, v))*(1-ramp(.2, .45, r))
        angle = turn*share + (value-turn)*ramp(.23, .68, r)
        # A short hidden margin can close a breathing gap near the side seam.
        margin = ramp(.16, .34, v)*ramp(.62, .51, v)*ramp(.045, -.10, u)
        du -= overlap*margin*ramp(18, 6, abs(value))
        rx, ry = _turn(dx, dy, radians(angle))
        return x+rx+direction*du*length, y+ry+dv*length

    # Allow for the raised panel on either side of the pivot, including depth.
    radius = 1.6*length
    rect = (x-radius, y-radius, 2*radius, 2*radius)
    fit_parent = model.warp('WarpFit'+side, base, part, [depth], rect, 64, 64, fit)
    return model.warp('WarpSeam'+side, fit_parent, part, [pid], rect, 96, 96, move)


def cuff_motion(arm, direction, pid, lining):
    """Roll the lip back along the forearm, opening the lining about the same rim."""
    a, b, local, (left, low), (right, high) = _rim(arm, direction)
    radius, center = (right-left)/2, (left+right)/2
    profile = arm['cuff_profile']
    depth = profile['depth']
    open_level = min(.08*depth, profile.get('open_limit', float('inf')))
    angle = arm['armhole']['cuff'].get('front_angle', 70)
    run = .78*dist(arm['shoulder'], arm['elbow'])
    level = (low+high)/2
    # Both sides of the lip travel together. Only the front rolls in at the center.
    def move(x, y, p):
        bend = ramp(2, angle, abs(p[pid]))
        if not bend:
            return x, y
        u, v = local(x, y)
        s = (u-center)/radius
        slope = .5*(high-low)*max(-1., min(1., s))
        rim = level+slope
        if lining:
            weight = 1.
            target = slope + open_level + (v-rim)*max(1., .52*radius/depth)
        else:
            weight = max(0., min(1., (v+run)/(rim+run)))
            roll = min(.4*radius, .25*run)*max(0., 1-s*s)
            target = v-weight*(level-open_level+roll)
        du = bend*weight*(.13*radius-.065*(u-center))
        dv = bend*(target-v)
        return x+direction*b*du+a*dv, y-direction*a*du+b*dv

    return move


def forms(arm, side, direction):
    """Elbow keyforms of an open cuff. The forearm keeps its shape, only its order switches."""
    owned, pid = surfaces(arm, side), 'ParamElbow'+side
    return {owned['shoulder']: (pid, cuff_motion(arm, direction, pid, False)),
            owned['lining']: (pid, cuff_motion(arm, direction, pid, True)),
            owned['sleeve']: (pid, lambda x, y, p: (x, y))}


def crossings(arm, side):
    """The forearm that passes in front of the lip, its palm, and the bend where it is clear."""
    owned = surfaces(arm, side)
    return {owned['sleeve']: (owned['hand'], _cuff(arm).get('front_angle', 70))}


def clearance(model, mesh):
    """Return one flag per original form, before adding the hand selector."""
    cuff = getattr(model, 'cuffs', {}).get(mesh.name.removeprefix('ArtMesh'))
    if not cuff:
        return [True]*mesh.nk
    axis, = model.binds[mesh.band]
    return [abs(value) >= cuff[1] for value in model.params[axis].keys]


def order(model):
    """Reapply after foreground hand placement as well as the initial mesh bind."""
    if not getattr(model, 'cuffs', None):
        return
    meshes = {m.name: m for m in model.meshes}
    for fore, (palm, _) in model.cuffs.items():
        arm, hand = meshes['ArtMesh'+fore], meshes['ArtMesh'+palm]
        # Just behind the palm, in front of whatever was drawn before it.
        front = model.mforms[hand.k0][1]-STEP//2
        for index, clear in enumerate(clearance(model, arm), arm.k0):
            if clear:
                alpha, _, offset = model.mforms[index]
                model.mforms[index] = alpha, front, offset
