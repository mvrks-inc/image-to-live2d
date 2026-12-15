"""Yaw of a rounded chest and the sleeve caps around the shoulder joints."""
from math import cos, dist, hypot, radians, sin
from .acting import TURN, _ramp


# Small turns leave room for the head to lead. Larger turns engage both
# shoulders. Use the same sampled projection for the rig and the hand solver.
KEYS = tuple(i*2.5 for i in range(-4, 5))


def _pose(value):
    t = value/10
    angle = radians(t*(10+18*t*t))
    return cos(angle)-1, sin(angle)


_FORMS = {key: _pose(key) for key in KEYS}


def projection(value):
    if value in _FORMS:
        return _FORMS[value]
    value = max(-10., min(10., value))
    a = 2.5*(value//2.5)
    b = min(a+2.5, 10.)
    t = (value-a)/2.5
    return tuple(u+t*(v-u) for u, v in zip(_FORMS[a], _FORMS[b]))


def cap(model, part, parent, side, arm, direction):
    """Give the nearer shoulder more breadth while preserving the elbow seam."""
    x, y = arm['shoulder']
    ex, ey = arm['elbow']
    length = dist((x, y), (ex, ey))
    nx, ny = (ey-y)/length, (x-ex)/length

    def move(i, j, p):
        dx, dy = i-x, j-y
        depth = -direction*projection(p[TURN])[1]
        size = .34*depth*_ramp(.86, .32, hypot(dx, dy)/length)
        across = dx*nx+dy*ny
        # Expand the crown of the cap as well as the sides of the sleeve.
        top = .18*min(0., dy*nx-dx*ny)
        return i+size*(nx*across-ny*top), j+size*(ny*across+nx*top)

    r = 1.3*length
    return model.warp('WarpSleeveCap'+side, parent, part, [TURN],
                      (x-r, y-r, 2*r, 2*r), 48, 48, move)
