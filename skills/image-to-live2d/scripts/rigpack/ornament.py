"""Project lateral head ornaments from a fixed mount before applying free sway."""
from math import isfinite, radians, sin, cos
from .acting import X, Y, _ramp


def poses(spec, axis, yaw, heights):
    """Foreshorten the outer fold independently of the inner fold and hanging ends."""
    anchor = spec.get("anchor")
    def numeric(x):
        return type(x) in (int, float) and isfinite(x)
    if not isinstance(anchor, list) or len(anchor)!=2 or not all(map(numeric, anchor)):
        raise ValueError("Give the ornament anchor in canvas coordinates")
    ax, ay = anchor
    depth = spec.get("depth")
    span = spec.get("span")
    if not numeric(depth) or depth < 0 or not numeric(span) or span <= 0:
        raise ValueError("Give a nonnegative depth and positive span for the ornament")
    side = 1 if ax >= axis else -1
    def view(i, height):
        turn = (i % 3 - 1) * side
        if not turn and i == 4:
            return lambda x,y: (x,y)
        angle = radians(turn*yaw)
        c, s = cos(angle), sin(angle)
        dx = (ax-axis)*(c-1) + side*depth*s
        dy = height(ax, ay)-ay
        # The mount follows the lateral arc. The cloth turns on a tangent
        # with a rolled outer edge. Limit unwrapping on the visible side.
        def project(x,y):
            t = side*(x-ax)
            v = y-ay
            away = max(0.,turn)
            along = _ramp(.26*span,.69*span,v)
            # Integrating the slope keeps the fold monotone at the mount.
            slope = (.32 if t < 0 else 1.42) if away else (.22 if t < 0 else .32)
            distance = abs(t)
            rounding = .094*span
            fold = distance**2/(distance+rounding)
            relief = slope * (fold if t >= 0 else -fold)
            projected = t * (c-1) - s*relief
            # Cloth falls under gravity. Release the lateral projection
            # progressively below the mount, keeping the tips free to swing.
            tail = -.32*s*t - .20*span*s
            u = projected + along*(tail-projected)
            lift = (.31*s*t - .09*s*v) * (1-along)
            return x+dx+side*u, y+dy+lift
        return project
    return [view(i,h) for i,h in enumerate(heights)]


def shared_support(cfg, layers, anchor):
    """Keep pieces cut into a common surface or hanging from moving hair together."""
    body = cfg["body"]
    guide = body["portrait"]
    common = set((guide.get("hairline") or {}).get("layers", []))
    common.update(key for track in guide.get("tracks", []) for key in track["layers"])
    common.update(body.get("yaw_layers", {}))
    if common.intersection(layers):
        return "shares a measured surface"
    cx, cy, w, h = body["head"]
    if abs(anchor[0]-cx) > w or not cy-h <= anchor[1] <= min(cy+h, body["neck"]["jaw"][1]):
        return "lies outside the head"
    for lock in cfg["hair"]:
        if lock["layer"] not in layers or "attach_to" not in lock:
            continue
        for parent in cfg["hair"]:
            if parent["layer"] != lock["attach_to"]:
                continue
            x, y = lock["root"]
            x0, y0 = parent["root"]
            x1, y1 = parent["tip"]
            if (x-x1)**2 + (y-y1)**2 <= (x-x0)**2 + (y-y0)**2:
                return "is fastened to the free end of a strand"
    return None


def install(model, part, cfg, roll, views, height_at, extent, index):
    import warnings
    body = cfg["body"]
    cx, cy, w, h = body["head"]
    rect = cx-w, cy-h, w*2, h*2
    model.ornament_parents = {}
    mounts = body["portrait"]["ornaments"]
    if not isinstance(mounts, list):
        raise ValueError("Give a list of ornaments")
    seen = set()
    for n, spec in enumerate(mounts):
        layers = spec.get("layers") if isinstance(spec, dict) else None
        if not isinstance(layers, list) or not layers:
            raise ValueError("Give one or more ornament layers")
        for layer in layers:
            if (not isinstance(layer, str) or layer in seen
                or cfg.get("hair_roles", {}).get(layer) != "accessory"
                or not any(k["layer"] == layer for k in cfg.get("hair", []))):
                raise ValueError("Use each accessory strand once in ornaments")
            seen.add(layer)
        forms = poses(spec, cx, extent, [height_at(v) for v in views])
        reason = shared_support(cfg, layers, spec["anchor"])
        painted = spec.get("underpainted", False)
        if type(painted) is not bool:
            raise ValueError("underpainted must be a boolean")
        if not reason and not painted:
            reason = "needs continuous artwork beneath the ornament"
        if reason:
            warnings.warn(f"Keeping the original mount for {', '.join(layers)}. The group {reason}.",
                          UserWarning, stacklevel=2)
            continue
        warp = model.warp("WarpOrnament"+str(n), roll, part, [X, Y], rect, 88, 84,
                          lambda x, y, p, f=forms: f[index(p)](x, y))
        for layer in layers:
            model.ornament_parents[layer] = warp
