"""Planar fingertip IK in artboard pixels. Degrees are clockwise relative to the artwork."""

from cmath import phase, rect
from collections.abc import Mapping
from math import acos, ceil, degrees, dist, isfinite, radians

_KEYS = ("arm", "elbow", "wrist")
_DEFAULT = ((-20, 20), (-35, 35), (-30, 30))


def _num(x):
    if type(x) not in (int, float) or not isfinite(x):
        raise ValueError("Angles, coordinates and factors must be finite numbers")
    return x


def _point(p):
    x, y = p
    return complex(_num(x), _num(y))


def _xy(z):
    return [z.real, z.imag]


def _angles(values):
    if isinstance(values, Mapping):
        values = [values[k] for k in _KEYS]
    a, e, w = map(_num, values)
    return a, e, w


def _links(arm, anchor, finger, depth):
    s, e, w = (_point(arm[k]) for k in ("shoulder", "elbow", "wrist"))
    t = _point(arm["tip"] if finger is None else finger)
    scale = 1 + _num(depth)
    if scale <= 0 or e == s or w == e:
        raise ValueError("The upper arm and forearm lengths and 1 + depth must be positive")
    return s if anchor is None else _point(anchor), (e-s)*scale, (w-e)*scale, (t-w)*scale


def _rot(angle):
    return rect(1, radians(angle))


def upper_axes(side):
    return 'ParamUpperShorten'+side, 'ParamUpperIn'+side


def forward(arm, angles, *, anchor=None, finger=None, depth=0.0):
    """Return [x, y] for the supplied relative angles, without clipping."""
    s, a, b, c = _links(arm, anchor, finger, depth)
    x, y, z = _angles(angles)
    if isinstance(angles, Mapping):
        a *= complex(1 - angles.get("upper_shorten", 0.), angles.get("upper_turn", 0.))
        b *= 1 - angles.get("shorten", 0.)
    return _xy(s + _rot(x)*(a + _rot(y)*(b + _rot(z)*c)))


def _clip(x, bounds):
    return max(bounds[0], min(bounds[1], x))


def _align(vector, target, bounds, ref):
    """Closest in-range angle aligning vector with target, allowing full turns."""
    if not vector or not target:
        return ref
    angle = degrees(phase(target / vector))
    angle += 360 * round((ref - angle) / 360)
    if bounds[0] <= angle <= bounds[1]:
        return angle
    other = angle + (360 if angle < bounds[0] else -360)
    return min((_clip(t, bounds) for t in (angle, other)),
               key=lambda t: abs((angle-t+180) % 360 - 180))


def _two(a, b, goal, first, second, ref):
    """Candidates for R(x)(a + R(y)b). Include both bends and box edges."""
    # An interior optimum either hits the goal or has parallel links.
    if a and b:
        cosine = (abs(goal)**2 - abs(a)**2 - abs(b)**2) / (2*abs(a)*abs(b))
        turn = degrees(acos(_clip(cosine, (-1, 1))))
        for sign in (1, -1):
            y = _align(b, a*_rot(sign*turn), second, ref[1])
            yield _align(a + _rot(y)*b, goal, first, ref[0]), y
    for y in (*second, ref[1]):
        yield _align(a + _rot(y)*b, goal, first, ref[0]), y
    for x in first:
        yield x, _align(b, goal/_rot(x) - a, second, ref[1])


def solve(arm, goal, *, anchor=None, previous=None, finger=None, depth=0.0):
    """Minimize tip error. Prefer the previous pose (initially neutral) on ties."""
    s, a, b, c = _links(arm, anchor, finger, depth)
    g = _point(goal) - s
    limits = arm.get("limits", {})
    bounds = [tuple(map(_num, limits.get(k, d))) for k, d in zip(_KEYS, _DEFAULT)]
    if any(len(pair) != 2 or pair[0] > pair[1] for pair in bounds):
        raise ValueError("limits takes [minimum angle, maximum angle] per joint")
    ref = _angles(previous) if previous is not None else (0, 0, 0)
    ref = tuple(map(_clip, ref, bounds))
    bx, by, bz = bounds

    def rank(pose):
        x, y, z = pose
        err = abs(_rot(x)*(a + _rot(y)*(b + _rot(z)*c)) - g)
        # Ignore floating-point differences among equally accurate solutions.
        return round(err, 8), dist(pose, ref), pose

    def wrist(z):
        fore = b + _rot(z)*c
        return min(rank((x, y, z)) for x, y in _two(a, fore, g, bx, by, ref))

    best = rank(ref)
    if best[0] > 0:
        # Fixed shoulder and fixed elbow each leave another two-link problem.
        for x in bx:
            for y, z in _two(b, c, g/_rot(x) - a, by, bz, ref[1:]):
                best = min(best, rank((x, y, z)))
        for y in by:
            for x, z in _two(a + _rot(y)*b, _rot(y)*c, g, bx, bz, (ref[0], ref[2])):
                best = min(best, rank((x, y, z)))
        # Sweep the free wrist angle. Include straight/folded configurations
        # and exact radial tangencies so narrow reachable intervals survive.
        lo, hi = bz
        n = max(1, min(180, ceil((hi-lo)/4)))
        step = (hi-lo)/n
        seeds = {lo + step*i for i in range(n)} | {hi, ref[2], best[2][2]}
        if b and c:
            for radius in (abs(g) + abs(a), abs(g) - abs(a), abs(b) + abs(c), abs(b) - abs(c)):
                cosine = (radius**2 - abs(b)**2 - abs(c)**2)/(2*abs(b)*abs(c))
                turn = degrees(acos(_clip(cosine, (-1, 1))))
                for sign in (1, -1):
                    seeds.add(_align(c, b*_rot(sign*turn), bz, ref[2]))
        best = min(best, min(map(wrist, sorted(seeds))))
        # Refine the least-motion solution without relaxing any joint limits.
        if step and c:
            for _ in range(20):
                step *= .5
                z = best[2][2]
                best = min(best, wrist(max(lo, z-step)), wrist(min(hi, z+step)))

    pose = best[2]
    tip = forward(arm, pose, anchor=anchor, finger=finger, depth=depth)
    error = dist(tip, goal)
    return dict(zip(_KEYS, pose), error=error, reached=error <= .0001, tip=tip)


def arc(start, end, u, *, bend=0.0):
    """Ease in/out. Positive bend offsets the midpoint clockwise in pixels."""
    a, b = _point(start), _point(end)
    t = _clip(_num(u), (0, 1))
    t = t*t*(3-2*t)
    delta = b-a
    normal = 1j*delta/abs(delta) if delta else 0
    return _xy(a + t*delta + 4*t*(1-t)*_num(bend)*normal)


def trajectory(arm, goals, *, anchor=None, previous=None, finger=None, depth=0.0):
    """Solve ordered goals on one arm, retaining every residual."""
    results = []
    for goal in goals:
        previous = solve(arm, goal, anchor=anchor, previous=previous, finger=finger, depth=depth)
        results.append(previous)
    return results
