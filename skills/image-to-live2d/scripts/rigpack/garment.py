"""A hanging, separately drawn lower garment with measured hem and optional slit."""
from math import isfinite
from .acting import _ramp as ramp
from . import whole as w


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def _edges(values):
    return (isinstance(values, (list, tuple)) and len(values) == 2
            and all(map(_number, values)) and values[0] < values[1])


def validate(b):
    """Check measurements in source pixels. Footwear belongs on other layers."""
    for name, spec in b.get('sections', {}).items():
        if 'garment' not in spec:
            continue
        panel = spec['garment']
        if (not isinstance(panel, dict) or set(panel)-{'edges', 'opening'}
                or not _edges(panel.get('edges'))):
            raise ValueError(f'{name}: give garment.edges as the left and right hem x positions')
        if name == b.get('trunk', 'Body') or not b.get('stance') or b.get('cropped', True):
            raise ValueError(f'{name}: garment needs a separate layer and a full standing figure with stance')
        left, right = panel['edges']
        if 'opening' in panel:
            gap = panel['opening']
            if not _edges(gap) or gap[0] <= left or gap[1] >= right:
                raise ValueError(f'{name}: put both sides of garment.opening inside the hem edges')
        by = b['waist'][1]
        top, hem, floor = spec.get('pivot', by), b.get('hem'), b.get('floor')
        if not all(map(_number, (top, hem, floor))) or not by <= top < hem <= floor:
            raise ValueError(f'{name}: measure pivot at or below the waist, then hem at or above the floor')
        if not _number(spec.get('swing')) or not _number(spec.get('lag', 0.)):
            raise ValueError(f'{name}: give a numeric swing and optional lag')


def rig(grid, name, b, spec, balance, trunk):
    """Fork before leg deformation and attach only the seam and slit to the body."""
    by = b['waist'][1]
    width, height = b['head'][2:]
    span = min(height, by-b['shoulder'][1])
    top = spec.get('pivot', by)
    length, clearance = b['hem']-top, b['floor']-top
    panel = spec['garment']
    left, right = panel['edges']
    gap = panel.get('opening')
    travel, lift = w.waist_scale(b)
    # Bound the angle of a short skirt and the lateral stretch of a narrow panel.
    reach = min(width, .65*length, .65*(right-left))
    if gap:
        reach = min(reach, gap[0]-left, right-gap[1])
    swing, lag = spec['swing']*reach, spec.get('lag', 0.)*reach
    scale = max(1., (abs(swing)+abs(lag))/(.16*reach))
    swing, lag = swing/scale, lag/scale

    def drape(x, y, p):
        if y <= top:
            return balance(x, y, p)
        t = min(1., (y-top)/length)
        down = (y-top)/clearance
        across = max(-1., min(1., 2*(x-left)/(right-left)-1))
        free = ramp(0., .21, t)
        if gap:
            a, c = gap
            # The opening rides against the legs. Fan the rest of each panel
            # toward the free side. A narrow strip needs a gentler gradient
            # so a full hip shift cannot fold it over the edge of the slit.
            free *= ramp(a, min(left, a-3*travel), x) + ramp(c, max(right, c+3*travel), x)

        # Carry the waist as a single horizontal line through the knee region.
        # Only contact with the ground arrests the hanging fabric.
        hip = p[w.HIP]
        dx = travel*hip*(1-.83*ramp(.08, 1., down))
        dy = lift*p[w.RISE]*(1-.35*t)
        # A small rotation about the belt raises the leading corner. At the
        # floor the hem can slide, but it cannot travel through the ground.
        arc = t*t*(2-t)
        push, trail = swing*hip, lag*p[w.CLOTH]
        wind = (push+trail)*arc
        spread = .09*(abs(push)+abs(trail))*arc
        dx += wind*(.84+.16*across*across)+spread*across
        dy -= .28*wind*across*min(1., (right-left)/(2*length))
        dx *= 1-.35*ramp(.82, 1., down)
        dy *= 1-ramp(.83, 1., down)
        if free < 1.:
            u, v = balance(x, y, p)
            dx = free*dx+(1-free)*(u-x)
            dy = free*dy+(1-free)*(v-y)
        return x+dx, y+min(dy, max(0., b['floor']-y))

    # Share the front projection of the belt. Lean, breathing and shoulder
    # roll end at the waist and do not drive the hem.
    def turn(x, y, p):
        return trunk(w.upper, x, y, {w.TURN: p[w.TURN], w.LIFT: 0., w.BREATH: 0.})

    base = grid('Garment_'+name, -1, [w.HIP, w.RISE, w.CLOTH], span/11, drape)
    return grid('GarmentTurn_'+name, base, [w.TURN], span/9, turn)
