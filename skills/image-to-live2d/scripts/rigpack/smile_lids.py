"""Turn a uniform ink guide into a closed pose of the painted upper lashes."""
import warnings


def trace(path, eye):
    """Fit the middle of the stroke between the corners, ignoring projecting wings."""
    import numpy as np
    from PIL import Image
    from .features import _points

    (left, a), (right, b) = _points(eye["corners"], "corners", True)
    width = right-left
    with Image.open(path) as image:
        alpha = image.getchannel("A")
        box = alpha.getbbox()
        if not box:
            return None
        mask = np.asarray(alpha.crop(box))
    j, i = np.nonzero(mask)
    x, y = i+box[0]+.5, j+box[1]+.5
    t = (x-left)/width
    inside = (t>=0) & (t<=1)
    u, v = t[inside], y[inside]
    if len(np.unique(u)) < max(5, .65*width) or np.ptp(u) < .75:
        return None
    weights = mask[j[inside],i[inside]]/255.
    fit = np.polyfit(u, v, 2, w=weights)
    if np.average((np.polyval(fit,u)-v)**2, weights=weights) > (.14*width)**2:
        return None
    # A fit through the empty space between two strokes is not a lid.
    center = (u >= .1) & (u <= .9)
    near = (np.abs(np.polyval(fit, u)-v) <= max(1., .025*width)) & (weights >= .25)
    if len(np.unique(u[center & near])) < .5*len(np.unique(u[center])):
        return None
    samples = np.linspace(0, 1, 13)
    height = np.polyval(fit, samples)
    if np.max(np.abs(height-(a+(b-a)*samples))) > .48*width:
        return None
    return [[float(left+width*q), float(z)] for q,z in zip(samples, height)]


def long_tail(path, side, eye):
    """Detect a descending outline that would hang below the closed eye."""
    import numpy as np
    from PIL import Image
    from .features import _lash_scale, _points, _sample

    (left, _), (right, _) = _points(eye["corners"], "corners", True)
    top = _points(eye["top"], "top")
    width = right-left
    sign = 1 if side == "L" else -1
    with Image.open(path) as image:
        alpha = image.getchannel("A")
        box = alpha.getbbox()
        if not box:
            raise ValueError(f"{eye['lash']}: supply a visible upper lash")
        ink = np.asarray(alpha.crop(box)) >= 200
    # Compare the lowest opaque point in each column to the traced rim.
    columns = np.flatnonzero(ink.any(axis=0))
    bottom = box[3]-.5-np.argmax(ink[::-1, columns], axis=0)
    deep = 0
    for x, y in zip(columns+box[0]+.5, bottom):
        outside = sign*(x-(left+right)*.5)/width
        scale = _lash_scale(outside, 1.) if "lower" in eye else .8
        if (y-_sample(top, x))*scale > width*.25:
            deep += 1
    return deep >= max(2, .01*width)


def guides(cfg):
    """Map a split eye to its own ink stroke and painted upper lash."""
    if cfg.get("body", {}).get("presplit"):
        return {}
    ink = {c["name"] for c in cfg.get("cuts", []) if "ink" in c}
    custom = set(cfg.get("files", {})) | {p["layer"] for p in cfg.get("inlays", [])}
    found = {}
    for side, eye in cfg.get("features", {}).get("eyes", {}).items():
        if not isinstance(eye, dict) or not {"smile_lash", "lash", "top", "corners", "white"} <= eye.keys():
            continue
        key = eye["smile_lash"]
        if key not in ink or key in custom or "smile_seal" in eye:
            continue
        if any(key == existing for existing, _ in found.values()):
            raise ValueError("The two eyes need separate smile guides")
        found[side] = (key, eye["lash"])
    return found


def prepare(cfg, parts, atlas):
    """Consume only freshly rasterized guides. Leave supplied artwork intact."""
    from . import lid_skin
    from PIL import Image

    face = cfg["features"]
    files = cfg.get("files", {})
    for side, (key, lash) in guides(cfg).items():
        eye = face["eyes"][side]
        guide = parts/(key+".png")
        seal = trace(guide, eye)
        if not seal:
            raise ValueError(f"{key}: trace a single line spanning at least 75% of the eye or supply a painted PNG")
        if long_tail(parts/(lash+".png"), side, eye):
            raise ValueError(f"{lash}: the closed lash extends too far below the lid. Check top, separate the lower outline or supply a painted smile_lash PNG")
        # Drop only the temporary raster in this build. Preserve the sampled
        # curve in the saved project so a rebind needs no source drawing.
        guide.unlink()
        cfg["cuts"] = [c for c in cfg["cuts"] if c["name"] != key]
        del eye["smile_lash"]
        eye["smile_seal"] = seal
        if "lid_skin" in eye or "bottom" not in eye:
            continue
        skin = face.get("skin")
        if not skin or skin in files or skin not in {c["name"] for c in cfg["cuts"]}:
            continue
        name = "LidSkin"+side
        target = parts/(name+".png")
        if lid_skin.make(parts/(skin+".png"), side, eye, target):
            with Image.open(target) as image:
                l,t,r,b = image.getbbox()
            if max(r-l,b-t)+12 <= atlas:
                eye["lid_skin"] = name
                cfg.setdefault("files", {})[name] = "parts/"+target.name
                continue
            target.unlink()
        warnings.warn(f"Inspect the skin under the closed {side} eye. A clean lid could not be sampled.")


def flat_drawings(face, parts):
    """Flag a monochrome replacement for textured lashes without modifying supplied art."""
    import numpy as np
    from PIL import Image

    def colors(key, step):
        if not isinstance(key, str) or not key.isascii() or not key.replace("_","").isalnum():
            return 0
        path = parts/(key+".png")
        if not path.is_file():
            return 0
        with Image.open(path) as src:
            box = src.getbbox()
            if not box:
                return 0
            rgba = np.asarray(src.crop(box).convert("RGBA"))
        opaque = rgba[rgba[:,:,3] >= 200, :3]
        return len(np.unique(opaque//step, axis=0))

    return [side for side, eye in face.get("eyes", {}).items()
            if "smile_lash" in eye and "lash" in eye and
            colors(eye["smile_lash"], 1) == 1 and colors(eye["lash"], 16) >= 8]
