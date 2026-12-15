"""Inertial follow-through for a measured full-body rig."""
from math import atan2, degrees, dist, isfinite

from . import whole as w, sway
from .acting import X, Y, Z, TURN, LIFT, BREATH, _ramp


def lag(values, delay, fps):
    """Two causal low-pass stages with the given mean delay in seconds."""
    a = 1. / (1. + .5 * delay * fps)
    first = second = values[0]
    out = []
    for v in values:
        first += a * (v-first)
        second += a * (first-second)
        out.append(second)
    return out


def unit(value):
    return min(1., max(-1., value))


def _release(i, n, fps):
    return _ramp(0, min(.24*fps, (n-1)/2), n-1-i) if n > 1 else 0.


def settle(frames, *, fps=30., release=True):
    """Follow chest travel with the pelvis and each loose sleeve.

    Frames contain generated torso controls. Fit them to the shoulder span
    after this pass and before solving any hand targets.
    """
    n = len(frames)
    travel = [p[TURN]/10 for p in frames]
    weight = lag(travel, .125, fps)
    for i, p in enumerate(frames):
        tail = _release(i, n, fps) if release else 1.
        p[w.HIP] = unit(.44*p[w.HIP] + .56*weight[i]*tail)
        p[w.CLOTH] = unit(.48*p[w.CLOTH] + .70*(weight[i]-travel[i])*tail)


def loose_arm(body, arm, frames, *, fps=30., release=True):
    """Find the free arm's angular response to its moving shoulder."""
    x, y = arm['shoulder']
    sign = w.arm_side(arm, body)
    reach = dist((x, y), arm['elbow']) + dist(arm['elbow'], arm['wrist'])
    # Project the shoulder excursion across the hanging limb. A forearm
    # resting at an angle also moves sideways when the shoulder rises.
    dx, dy = arm['wrist'][0]-x, arm['wrist'][1]-y
    scale = max(.5*reach, dist(arm['wrist'], (x, y)))
    def excursion(p):
        u, v = w.anchor(body, arm, p)
        return ((u-x)*dy - (v-y)*dx) / scale
    moving = [excursion(p) for p in frames]
    trailing = lag(moving, .128, fps)
    wrist = lag(trailing, .095, fps)
    hand = lag(wrist, .073, fps)
    result = []
    for i, (now, prev, later, last) in enumerate(zip(moving, trailing, wrist, hand)):
        def swing(v):
            return degrees(atan2(v, reach))
        fade = _release(i, len(frames), fps) if release else 1.
        # A resting arm can swing away from the side more freely than into it.
        swing_in = swing(now-prev)
        if swing_in*sign > 0:
            swing_in *= .66
        result.append((fade*swing_in, fade*.82*swing(prev-later), fade*.92*swing(later-last)))
    return result


def tracking(body, samples, fps=30.):
    """Supply missing torso and resting arm channels for a sampled head track.

    Each sample is a mapping from parameter ID to value. Preserve any
    supplied channels, including zeroes. Leave arms with joint cues alone.
    """
    if not isfinite(fps) or fps <= 0:
        raise ValueError("Use a positive sampling rate")
    if not samples:
        return []
    linked = body.get("weight_shift", False)
    if type(body.get("articulated_arms",False)) is not bool:
        raise ValueError("body.articulated_arms must be true or false")
    if body.get("articulated_arms") and not (linked and body.get("ribcage") and body.get("torso_projection")):
        raise ValueError("Articulated arms need weight_shift, ribcage and torso_projection")
    if type(linked) is not bool:
        raise ValueError("body.weight_shift must be true or false")
    if linked:
        from .weight_shift import torso as transfer
        torso = transfer(body, samples, fps)
    else:
        def channel(axis):
            return [p.get(axis, 0.) for p in samples]
        yaw = lag(channel(X), .112, fps)
        roll = lag(channel(Z), .135, fps)
        pitch = lag(channel(Y), .102, fps)
        hip = lag(yaw, .142, fps)
        lift = lag(pitch, .13, fps)
        torso = []
        for i, p in enumerate(samples):
            # Rotation about the spine and lateral weight transfer are separate.
            # The latter diminishes for quick changes in head direction.
            x, y, z = yaw[i]/20, pitch[i]/12, roll[i]/20
            torso.append({TURN: 10*unit(.27*x+.14*z), LIFT: 0.,
                          BREATH: p.get(BREATH, 0.), w.LEAN: unit(.15*x+.39*z),
                          w.HIP: unit(.24*hip[i]/20), w.RISE: unit(.27*lift[i]/12),
                          w.TWIST: unit(.56*x+.47*z), w.SHRUG: unit(.34*y-.21*lift[i]/12),
                          w.CLOTH: 0.})
        settle(torso, fps=fps, release=False)
        if body.get("torso_projection"):
            for i, p in enumerate(torso):
                x, z = yaw[i]/20, roll[i]/20
                p[TURN] = 10*unit(.72*x)
                p[w.LEAN] = unit(.115*x+.42*z)
                p[w.TWIST] = unit(.052*x+.82*z)
    sway.fit(body, 'tracking', torso)
    result = [dict(p, **sample) for p, sample in zip(torso, samples)]
    for side, arm in body['arms'].items():
        ids = [w.axis(k, side) for k in w.AXES]
        if any(k in p for k in ids for p in samples):
            continue
        if linked:
            from .weight_shift import pendulum
            response = pendulum(body, arm, result, fps)
        else:
            response = loose_arm(body, arm, result, fps=fps, release=False)
        for p, angles in zip(result, response):
            for key, joint, v in zip(ids, w.AXES, angles):
                lo, hi = w.bounds(arm, joint)
                value = min(hi, max(lo, v))
                p[key] = value * (arm.get("projection_unit",1) if joint=="depth" else 1)
        if body.get("articulated_arms") and arm.get("drape"):
            from .arm_swing import hang
            pid="ParamDrape"+side
            if not any(pid in p for p in samples):
                angles=[p[w.axis('arm',side)] for p in result]
                for p,v in zip(result,hang(body,arm,result,angles,fps)):
                    p[pid]=v
    return result
