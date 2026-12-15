"""Fit generated torso motion to the measured body before solving the hands."""
from math import dist, isfinite, sqrt

from . import whole
from .acting import TURN, LIFT, BREATH

# Maximum left-to-right travel in shoulder widths. These are staging
# defaults, not inspection thresholds. Let the face or hand lead small
# gestures, leaving more space for a deliberate whole-body accent.
_IDLE = {"L": .024, "S": .032}
_FACE = {"nod": .020, "shake_head": .030, "think": .030, "head_tilt": .035}
_HAND = {"wave": .035, "love": .040, "shrug": .040, "thumbs_up": .040}
_ACCENT = {"present": .050, "point": .050, "fist_pump": .050,
           "emphasize": .060, "excited": .075}
_TRAVEL = {**_IDLE, **_FACE, **_HAND, **_ACCENT, "tracking": .105}


def _limit(body, tag):
    options = body.get("sway", {})
    if not isinstance(options, dict) or options.keys() - _TRAVEL.keys():
        raise ValueError("Give body.sway per motion name or tracking")
    for name, value in options.items():
        if value != "full" and not (type(value) in (float, int) and isfinite(value) and 0 < value <= 1):
            raise ValueError(f"body.sway.{name} must be a shoulder-width fraction in (0, 1] or 'full'")
    return options.get(tag, _TRAVEL.get(tag, "full"))


def _unit(body, axis):
    """Measure midpoint travel and height difference on the actual shoulder rig."""
    controls = dict.fromkeys((TURN, LIFT, BREATH, whole.LEAN, whole.SHRUG, whole.TWIST), 0.)
    controls[axis] = 1.
    offsets = []
    for arm in body["arms"].values():
        x, y = whole.anchor(body, arm, controls)
        offsets.append((x-arm["shoulder"][0], y-arm["shoulder"][1]))
    (x1, y1), (x2, y2) = offsets
    return (x1+x2)/2, (y1+y2)/2, y1-y2


def _clip(value):
    return max(-1., min(1., value))


def fit(body, tag, frames):
    """Adjust only generated torso channels in place. Keep head and breath cues intact."""
    limit = _limit(body, tag)
    if len(body["arms"]) != 2:
        return  # Partial arm tracks have no measured shoulder span.
    left, right = (body["arms"][side]["shoulder"] for side in "LR")
    breadth = dist(left, right)
    if not breadth:
        raise ValueError("Measure two different shoulder pivots")
    sx, sy = ((a+b)/2 for a, b in zip(left, right))
    wx, wy = body["waist"]
    upright = wy-sy
    hip_x, hip_y = whole.waist_scale(body)
    turn_x, turn_y, turn_roll = _unit(body, TURN)
    lean_x, _, _ = _unit(body, whole.LEAN)
    _, twist_y, twist_roll = _unit(body, whole.TWIST)
    _, lift_y, _ = _unit(body, LIFT)
    _, air_y, _ = _unit(body, BREATH)
    _, shrug_y, _ = _unit(body, whole.SHRUG)
    if upright <= 0 or not lift_y:
        raise ValueError("Check the shoulder pivots and waist height")

    # Fit a single gain to the whole arc. Never enlarge a small move, clip
    # the tops off the peaks or scale the fingers' independent hand tracks.
    separate_yaw = body.get("torso_projection", False)
    if separate_yaw:
        turn_x = 0.  # Yaw narrows the shoulders around their midpoint.
    travel = [turn_x*p[TURN] + lean_x*p[whole.LEAN] for p in frames]
    amount = max(travel) - min(travel)
    gain = 1 if limit == "full" or not amount else min(1, limit*breadth/amount)
    # Give a breathing cycle more room than a short accent. The latter
    # already has an independently timed lift from the legs.
    breath_share = .55 if tag in _IDLE or tag == "wave" else 1/6
    for i, p in enumerate(frames):
        # Restore the difference in shoulder heights lost with the turn.
        if twist_roll:
            p[whole.TWIST] = _clip(p[whole.TWIST] + (1-gain)*p[TURN]*turn_roll/twist_roll)
        if not separate_yaw:
            p[TURN] *= gain
        p[whole.LEAN] *= gain
        if tag in _IDLE and limit != "full":
            # Settle the pelvis with the chest, retaining a little of its lead.
            hip = gain*(.9*travel[i]/hip_x + .1*p[whole.HIP])
        else:
            # Keep the existing phase lag and some independent weight shift.
            hip = p[whole.HIP]*sqrt(gain)
        p[whole.HIP] = _clip(hip)
        p[whole.CLOTH] *= gain

        # The shoulder midpoint moves on an arc about the moving belt.
        # Include the original lean. Solve the lift once, subtracting the
        # motion already contributed by the other vertical controls.
        dx = gain*travel[i] - hip_x*p[whole.HIP]
        projected = sqrt(max(0., upright**2 - dx*(2*(sx-wx)+dx)))
        dy = hip_y*p[whole.RISE] + (upright-projected)
        dy -= turn_y*p[TURN] + twist_y*p[whole.TWIST]
        dy -= (1-breath_share)*air_y*p[BREATH] + .875*shrug_y*p[whole.SHRUG]
        p[LIFT] = _clip(dy/lift_y)
