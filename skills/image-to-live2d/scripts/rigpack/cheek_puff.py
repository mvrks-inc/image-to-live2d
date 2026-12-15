"""Puff the two cheeks independently underneath the measured head turn."""
from math import isfinite


AXES = ("ParamCheekPuffR", "ParamCheekPuffL")


def _smooth(value):
    t = min(1., max(0., value))
    return t*t*(3-2*t)


def enable_default(cfg):
    """Enable cheek motion on a fresh production rig with measured face geometry."""
    if "cheek_puff" in cfg["features"]:
        return
    try:
        _measurements(cfg, True)
    except ValueError:
        return
    cfg["features"]["cheek_puff"] = True


def _measurements(cfg, has_turn):
    face = cfg["features"]
    body = cfg["body"]
    guide = body.get("portrait", {})
    views = guide.get("views") if isinstance(guide, dict) else None
    if not has_turn or not face.get("skin") or not isinstance(views, list) or len(views) != 9:
        raise ValueError("features.cheek_puff needs a separate skin layer and nine measured head views")
    eyes = face.get("eyes")
    if not isinstance(eyes, dict) or not all(
            isinstance(eyes.get(side), dict) and {"white", "iris", "lash", "top", "corners"} <= eyes[side].keys()
            for side in "RL"):
        raise ValueError("features.cheek_puff needs two split eyes with measured corners")
    try:
        jaw_x, jaw_y = body["neck"]["jaw"]
        left, right = guide["source"]["cheeks"]
        lips = face["mouth"]["corners"]
        corners = [p for side in "RL" for p in eyes[side]["corners"]]
        mouth_y = sum(y for x, y in lips) / 2
        eye_y = sum(y for x, y in corners) / 4
        valid = (len(lips) == 2 and len(corners) == 4 and left < jaw_x < right and eye_y < mouth_y < jaw_y
                 and all(isfinite(v) for v in (jaw_x, jaw_y, left, right, mouth_y, eye_y)))
    except (KeyError, ValueError, TypeError):
        valid = False
    if not valid:
        raise ValueError("features.cheek_puff needs portrait.source.cheeks on either side of the jaw "
                         "and measured eye corners above the mouth and chin")
    return jaw_x, jaw_y, left, right, mouth_y, eye_y


def profile(cfg, has_turn):
    """Return an artboard-space deformation or leave unselected models unchanged."""
    enabled = cfg["features"].get("cheek_puff", False)
    if type(enabled) is not bool:
        raise ValueError("features.cheek_puff must be true or false")
    if not enabled:
        return None
    jaw_x, jaw_y, left, right, mouth_y, eye_y = _measurements(cfg, has_turn)
    upper = eye_y + .56*(mouth_y-eye_y)
    peak = mouth_y - .08*(mouth_y-eye_y)
    fall = peak + .29*(jaw_y-peak)

    def deform(x, y, p):
        if y <= upper or y >= jaw_y:
            return x, y
        sign, edge, pid = (-1, left, AXES[0]) if x < jaw_x else (1, right, AXES[1])
        width = abs(jaw_x-edge)
        u = abs(x-jaw_x)/width
        # The fullest part is beside the lips. The lower curve hangs a little
        # below it and tapers at the chin, leaving the lip seam undisturbed.
        span = (y-upper)/(peak-upper) if y <= peak else (jaw_y-y)/(jaw_y-peak)
        drop = (y-upper)/(fall-upper) if y <= fall else (jaw_y-y)/(jaw_y-fall)
        dx = sign*.175*width*_smooth((u-.21)/.61)*_smooth(span)
        dy = .165*(jaw_y-mouth_y)*_smooth((u-.18)/.57)*_smooth((1.21-u)/.41)*_smooth(drop)
        return x+p[pid]*dx, y+p[pid]*dy

    return deform


def install(model, layers, face, deform):
    """Keep skin, shading and blush together. Preserve opacity and clipping."""
    for pid, label in zip(AXES, ("右の頬を膨らませる", "左の頬を膨らませる")):
        model.param(pid, [0, 1], 0, label)
    lids = [eye["lid_skin"] for eye in face["eyes"].values() if "lid_skin" in eye]
    for key in (face["skin"], *lids, face.get("blush"), *face.get("shade", {}).values()):
        if key is None:
            continue
        ids, move, opacity, step, mask, parent = layers[key]

        def puff(x, y, p, move=move):
            return deform(*move(x, y, p), p)

        layers[key] = ([*ids, *AXES], puff, opacity, step, mask, parent)
