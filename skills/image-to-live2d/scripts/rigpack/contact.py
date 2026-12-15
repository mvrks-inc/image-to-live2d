"""Fit a fingertip near the face while keeping the elbow on its own side."""

from cmath import phase
from math import degrees, sqrt

from . import target


def _samples(bounds, low, high, step, direction):
    a, b = sorted(direction * v for v in bounds)
    a, b = max(a, low), min(b, high)
    if a > b:
        return ()
    return sorted({a, b, *(v for v in range(low, high + 1, step) if a < v < b)})


def fit(arm, goal, tip, anchor, direction, depth, limits, projection, shoulder_span):
    """Choose one bend for the entire hold. All distances are in source pixels.

    Work in the outward-facing frame. At a fixed forearm and hand bearing
    the remaining displacement to the goal is the required upper arm vector.
    Resolve it along and perpendicular to the resting bone, subject to the
    rig's projection limits. Reject collapsed or overextended silhouettes.
    """
    s, a, b, c = target._links(arm, anchor, tip, depth)

    def outward(z):
        return complex(direction * z.real, z.imag)

    a, b, c, g = map(outward, (a, b, c, complex(*goal) - s))
    short, across, fore = projection
    upper = _samples(limits['arm'], -72, 21, 3, direction)
    elbows = _samples(limits['elbow'], -160, -88, 4, direction)
    wrists = _samples(limits['wrist'], -36, 36, 6, direction)
    lengths = _samples((0, fore * 100), 0, 50, 5, 1)
    best = None
    for x in upper:
        bone = target._rot(x) * a
        for y in elbows:
            rot = target._rot(x + y)
            lower = rot * b
            bearing = degrees(phase(lower))
            if not -142 <= bearing <= -55:
                continue
            for z in wrists:
                finger = rot * target._rot(z) * c
                angle = degrees(phase(finger))
                if not -168 <= angle <= -64:
                    continue
                residual = g - finger - lower
                cost = (
                    ((bearing + 91) / 23) ** 2
                    + ((angle + 119) / 38) ** 2
                    + (z / 32) ** 2
                    + ((y + 145) / 28) ** 2
                )
                for percent in lengths:
                    f = percent / 100
                    needed = residual + f * lower
                    ratio = needed / bone
                    v = min(across, max(0.0, ratio.imag))
                    u = min(short, max(1 - ratio.real, 1 - sqrt(1 - v * v)))
                    elbow = bone * complex(1 - u, v)
                    if elbow.real < -0.45 * shoulder_span or elbow.imag < 0.45 * abs(a):
                        continue
                    err = abs(elbow - needed)
                    # Prefer a modest bend and a downward upper arm over
                    # forcing an exact target with a horizontal forearm.
                    loss = (
                        cost
                        + ((elbow.real / abs(a) + 0.13) / 0.35) ** 2
                        + (f / 0.32) ** 2
                        + (u / 0.43) ** 2
                        + (v / 0.59) ** 2
                        + (err / (0.022 * abs(a))) ** 2
                    )
                    candidate = (loss, err, x, y, z, u, v, f)
                    if best is None or candidate < best:
                        best = candidate
    if best is None:
        raise ValueError('No safe elbow bend within the arm limits')
    _, err, x, y, z, u, v, f = best
    return dict(
        arm=x * direction,
        elbow=y * direction,
        wrist=z * direction,
        upper_shorten=u,
        upper_turn=v * direction,
        shorten=f,
        error=err,
    )


def chin(body, arm, side, direction, params, hold):
    """Fit a held index to the jaw using only the exported controls."""
    from . import pieces, whole

    jaw = body['neck']['jaw']
    w, h = body['head'][2:]
    tip = pieces.geometry(arm, 'Chin')[0]['Index']['tip']
    anchor = whole.anchor(body, arm, hold) if hold is not None else arm['shoulder']
    unit = arm.get('projection_unit', 1)
    depth = 'ParamDepth' + side
    base = hold[depth] / unit if hold is not None else 0.0
    limits = {}
    for key in whole.AXES[:3]:
        lo, hi = whole.bounds(arm, key)
        low, high, _ = params[whole.axis(key, side)]
        limits[key] = max(lo, low), min(hi, high)
    axes = (*target.upper_axes(side), 'ParamForeshorten' + side)
    projection = [params.get(pid, (0, 0, 0))[1] / unit for pid in axes]
    span = 2 * abs(arm['shoulder'][0] - body['shoulder'][0])
    goal = jaw[0] + direction * 0.022 * w, jaw[1] + 0.012 * h

    def solve(d):
        pose = fit(arm, goal, tip, anchor, direction, d, limits, projection, span)
        return dict(pose, depth=d)

    best = solve(base)
    if best['error'] > 0.035 * w:
        # A very long sleeve may leave no independent forearm projection.
        lo, hi, _ = params[depth]
        for d in (max(-0.12, lo / unit), min(0.12, hi / unit)):
            candidate = solve(d)
            if candidate['error'] < best['error']:
                best = candidate
    if best['error'] > 0.09 * w:
        raise ValueError('Index finger cannot reach the jaw with a safe elbow bend')
    return best


def check_elbow(body, arm, direction, joints, face):
    """Reject an upper arm cutting across the chest, including in transit."""
    shoulder = complex(*arm['shoulder'])
    bone = complex(*arm['elbow']) - shoulder
    delta = bone * target._rot(joints['arm']) * complex(1 - joints['upper_shorten'], joints['upper_turn'])
    span = 2 * abs(shoulder.real - body['shoulder'][0])
    inside = -direction * delta.real * (1 + joints['depth'])
    if (inside > 0.72 * span and delta.imag < 0.60 * abs(delta)) or (face and inside > 0.55 * span):
        raise ValueError('The elbow crosses the chest')
