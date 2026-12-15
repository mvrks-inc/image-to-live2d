"""Build a soft skin shadow from the lower lids, or reuse a painted layer."""
from pathlib import Path


def prepare(face, key, parts, source, size):
    if not face.get("skin"):
        raise ValueError("features.eye_shadow needs the skin layer for clipping")
    path = Path(parts) / (key + ".png")
    if path.exists() or (source and (Path(source) / path.name).exists()):
        return
    import numpy as np
    from PIL import Image
    from .features import _points

    eyes = face.get("eyes", {})
    if not all(s in eyes and "bottom" in eyes[s] for s in "RL"):
        raise ValueError("Supply the eye_shadow layer or measure both lower lids")
    lids = [_points(eyes[s]["bottom"], f"eyes.{s}.bottom") for s in "RL"]
    centers = sorted(((lid[0][0] + lid[-1][0]) * .5, max(y for x, y in lid)) for lid in lids)
    (lx, ly), (rx, ry) = centers
    gap = rx - lx
    if gap < 2:
        raise ValueError("The lower lids must be separated for eye_shadow")
    width, height = size
    center = (lx + rx) * .5
    x0, x1 = max(0, int(center - 1.85*gap)), min(width, int(center + 1.85*gap) + 1)
    y0, y1 = max(0, int(min(ly,ry) - 2.1*gap)), min(height, int(max(ly,ry) + .35*gap) + 1)
    if x0 >= x1 or y0 >= y1:
        raise ValueError("Measure the eye_shadow anchors on the model canvas")
    x = (np.arange(x0, x1, dtype=np.float32) + .5 - center) / gap
    y = np.arange(y0, y1, dtype=np.float32)[:, None] + .5
    v = (y - (ly + (ry - ly)*np.clip(x+.5, 0, 1))) / gap
    def smooth(t):
        t = np.clip(t, 0, 1)
        return t*t*(3-2*t)
    # The edge rises over the bridge of the nose. Coordinates follow eye spacing.
    edge = .17 - .142*np.exp(-.5*(x/.27)**2) + .023*smooth((abs(x)-.5)/.36)
    a = (.205 + .026*smooth((-.28-v)/.77)) * smooth((edge-v+.037)/.074)
    a *= smooth((v+2)/.18) * smooth((1.8-abs(x))/.18)
    rgba = np.zeros((height, width, 4), dtype=np.uint8)
    region = rgba[y0:y1, x0:x1]
    region[:, :, 3] = np.rint(255*a).astype(np.uint8)
    region[region[:, :, 3] != 0, :3] = (141, 70, 57)
    Image.fromarray(rgba).save(path)
