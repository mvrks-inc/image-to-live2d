"""Keep a measured waistband together as the chest turns above the pelvis."""
from math import cos, isfinite, radians, sin

from . import ribcage
from .acting import TURN, _ramp


def prepare(body, half):
    """A pair of source y coordinates marks the upper and lower seams."""
    if 'waistband' not in body:
        return None
    edges = body['waistband']
    if not (isinstance(edges, (list, tuple)) and len(edges) == 2
            and all(type(v) in (float, int) and isfinite(v) for v in edges)
            and body['shoulder'][1] < edges[0] < edges[1]):
        raise ValueError('Measure body.waistband as [top, bottom] below the shoulders')
    return Band(body, half, *edges)


class Band:
    def __init__(self, body, half, top, bottom):
        from .whole import waist_scale
        self.travel, self.lift = waist_scale(body)
        self.x, self.y = body['waist']
        sx, sy = body['shoulder']
        span = min(body['head'][3], self.y-sy)
        floor = body.get('floor', bottom+span)
        self.ribs = body.get('ribcage', False)
        self.projected = body.get('torso_projection', False)
        self.half = half
        self.top, self.bottom = top, bottom
        shoulders = sorted(a['shoulder'] for a in body['arms'].values())
        # A sloped shoulder needs a shorter free section on its lower side.
        self.lead = max(sy+min(.06*span, .1*(top-sy)), top-.51*span)
        self.roots = [(abs(x-sx), y) for x, y in shoulders]
        self.sx = sx
        self.tail = bottom+min(.64*span, .45*max(1., floor-bottom))
        self.pad = min(.055*span, .15*(bottom-top))
        # Keep the waistband above the weight-bearing hip, without
        # transferring the leg's full slope into the cloth.
        radius = max(half, .35*body['head'][2])
        self.bank = .25*min(.046*span, .008*max(0., floor-self.y))/radius
        self.limit = 1.5*max([radius]+[r for r, _ in self.roots])

    def weight(self, x, y):
        if y <= self.lead or y >= self.tail:
            return 0.
        if y < self.top:
            start = self.lead
            if self.roots:
                width, height = self.roots[-1 if x > self.sx else 0]
                if width > 0 and height > start:
                    start += (height-start)*_ramp(0., width, abs(x-self.sx))
            if y <= start:
                return 0.
            return _ramp(start, self.top-min(self.pad, .15*(self.top-start)), y)
        if y > self.bottom:
            return _ramp(self.tail, self.bottom+min(self.pad, .15*(self.tail-self.bottom)), y)
        return 1.

    def trunk(self, x, y, p, i, j):
        """Use one rounded cross-section at both seams. Keep the width
        between symmetric points while the front turns past the sides."""
        k = self.weight(x, y)
        if not k:
            return i, j
        front = 0.
        if self.half and TURN in p:
            if self.ribs:
                yaw = ribcage.projection(p[TURN])[1]
            elif self.projected:
                yaw = sin(radians(10))*p[TURN]/10
            else:
                yaw = 0.
            depth = 1-_ramp(.22, 1., abs(x-self.x)/self.half)
            front = .155*self.half*yaw*depth
        return i+k*(x+front-i), j+k*(y-j)

    def balance(self, x, y, p, i, j):
        """Translate and bank the two seams as a single rigid piece."""
        k = self.weight(x, y)
        if not k:
            return i, j
        hip = p['ParamHip']
        a = -self.bank*hip
        c, s = cos(a)-1, sin(a)
        dx = min(self.limit, max(-self.limit, x-self.x))
        dy = y-self.y
        u = self.travel*hip+c*dx-s*dy
        v = self.lift*p['ParamHipY']+s*dx+c*dy
        return i+k*(x+u-i), j+k*(y+v-j)
