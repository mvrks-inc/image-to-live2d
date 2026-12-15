"""Generate a soft underpainting for one eyelid from the surrounding face."""
from math import ceil, floor
from pathlib import Path


def _smooth(a, b, value):
    import numpy as np
    t = np.clip((value-a)/(b-a), 0., 1.)
    return t*t*(3-2*t)


def _swatch(face, x, y, rx, ry):
    """A small opaque, internally consistent sample. Ignore stray hair or ink."""
    import numpy as np
    box = (floor(x-rx), floor(y-ry), ceil(x+rx), ceil(y+ry))
    patch = np.asarray(face.crop(box))
    rgb = patch[patch[:, :, 3] >= 240, :3]
    if len(rgb) < max(5, patch.shape[0]*patch.shape[1]*.55):
        return None
    center = np.median(rgb, axis=0)
    if np.median(np.linalg.norm(rgb-center, axis=1)) > 28:
        return None
    return center


def _paint(face, side, corners, top, bottom):
    import numpy as np
    from PIL import Image
    from .features import _sample

    width, height = face.size
    if any(not (0 <= x <= width and 0 <= y <= height)
           for path in (corners, top, bottom) for x, y in path):
        return None
    left, right = corners[0][0], corners[1][0]
    w = right-left
    if w < 12 or any(abs(line[i][0]-corners[i][0]) > .16*w
                     for i in (0, -1) for line in (top, bottom)):
        return None
    if any(not top[i][1]-.16*w <= corners[i][1] <= bottom[i][1]+.16*w for i in (0, -1)):
        return None
    mid = (left+right)*.5
    t, b = _sample(top, mid), _sample(bottom, mid)
    h = b-t
    if not .08*w <= h <= w:
        return None
    if any(not 0 <= _sample(bottom, x)-_sample(top, x) <= w for x, _ in [*top, *bottom]):
        return None

    sign = 1 if side == "L" else -1
    bridge = _swatch(face, mid-sign*.67*w, b-.18*h, .08*w, .13*w)
    cheek = _swatch(face, mid, b+.16*w, .22*w, .08*w)
    upper = _swatch(face, mid, t+.14*h, .19*w, .08*w)
    if any(c is None for c in (bridge, cheek, upper)):
        return None
    if np.linalg.norm(bridge-cheek) > 75 or np.linalg.norm(bridge-upper) > 90:
        return None

    # Use distance to both traced rims. A vertical falloff misses steep inner corners.
    outline = [*top, *reversed(bottom), top[0]]
    x0 = max(0, floor(min(x for x, y in outline)-.24*w))
    x1 = min(width, ceil(max(x for x, y in outline)+.24*w))
    y0 = max(0, floor(min(y for x, y in outline)-.24*w))
    y1 = min(height, ceil(max(y for x, y in outline)+.24*w))
    x = np.arange(x0, x1, dtype=np.float32)+.5
    y = np.arange(y0, y1, dtype=np.float32)[:, None]+.5
    inside = ((x >= left) & (x <= right) & (y >= np.interp(x, *zip(*top))) &
              (y <= np.interp(x, *zip(*bottom))))
    skin = np.asarray(face.crop((x0, y0, x1, y1)))
    if not inside.any() or np.mean(skin[:, :, 3][inside] >= 240) < .8:
        return None
    distance = np.where(inside, 0., w).astype(np.float32)
    for (ax, ay), (bx, by) in zip(outline, outline[1:]):
        dx, dy = bx-ax, by-ay
        if dx or dy:
            f = np.clip(((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy), 0., 1.)
            np.minimum(distance, np.hypot(x-ax-f*dx, y-ay-f*dy), out=distance)
    u, v = sign*(x-mid)/w, (y-t)/h
    inner = _smooth(-.17, -.42, u)*_smooth(.12, .46, v)
    alpha = 1-_smooth(.054+.074*inner, .176+.05*inner, distance/w)
    # Keep dark strands and outlines at the margins of the opening.
    rgb = skin[:, :, :3].astype(np.float32)
    deviation = np.minimum(np.linalg.norm(rgb-bridge, axis=2), np.linalg.norm(rgb-cheek, axis=2))
    # A pale sclera remnant can be far from the sampled skin, especially on a dark face.
    pale = _smooth(224, 248, np.min(rgb, axis=2))
    alpha *= (1-(1-pale)*_smooth(72, 145, deviation))*(skin[:, :, 3]/255.)
    if np.mean(alpha[inside]) < .8:
        return None

    blush = _smooth(-.6, .04, u)*(.20+.69*_smooth(.36, 1.26, v))
    shade = .78*(1-_smooth(.06, .59, v))*(.36+.64*_smooth(-.59, -.08, u))
    color = bridge+(cheek-bridge)*blush[:, :, None]
    color += (upper-color)*shade[:, :, None]
    patch = np.zeros_like(skin)
    patch[:, :, 3] = np.rint(255*alpha)
    keep = patch[:, :, 3] != 0
    patch[keep, :3] = np.rint(color[keep])
    layer = Image.new("RGBA", face.size)
    layer.paste(Image.fromarray(patch), (x0, y0))
    return layer


def make(face_path, side, eye, target):
    """Write a new transparent PNG only when both contours and skin samples are reliable."""
    from PIL import Image
    from .features import _points

    target = Path(target)
    if side not in ("L", "R") or not isinstance(eye, dict) or target.exists():
        return False
    try:
        corners = _points(eye.get("corners"), "corners", True)
        top = _points(eye.get("top"), "top")
        bottom = _points(eye.get("bottom"), "bottom")
        with Image.open(face_path) as source:
            layer = _paint(source.convert("RGBA"), side, corners, top, bottom)
    except (OSError, ValueError, OverflowError, Image.DecompressionBombError):
        return False
    if layer is None:
        return False
    try:
        with target.open("xb") as stream:
            layer.save(stream, format="PNG")
    except FileExistsError:
        return False
    return True
