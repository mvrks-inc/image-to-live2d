"""Optional iris overlays and pooled tears fitted to the split eye art."""

from pathlib import Path
import re


# All names are per eye. The two sides share the expression parameters.
LAYERS = {
    "dull": {"dull_iris": "DullIris", "dull_pupil": "DullPupil"},
    "star": {"star": "EyeStar"},
    "tears": {"tears": "Tears"},
}
AXES = {
    "dull": ("ParamEyeDull", "ハイライト消し"),
    "star": ("ParamEyeStar", "星目"),
    "tears": ("ParamTears", "涙目"),
}
SPLIT = {"white", "iris", "lash", "top", "corners"}
DETAILS = {"dull": {"pupil", "glint"}, "star": set(), "tears": {"lower", "bottom"}}


def configure(features):
    """Resolve names before the head-turn deformers are assigned."""
    selected = features.get("eye_effects", [])
    if (not isinstance(selected, list) or any(not isinstance(k, str) or k not in LAYERS for k in selected)
            or len(set(selected)) != len(selected)):
        raise ValueError("features.eye_effects must be a list of distinct choices from dull, star, tears")
    if not selected:
        return ()
    eyes = features.get("eyes")
    if not isinstance(eyes, dict) or not eyes or set(eyes) - {"L", "R"}:
        raise ValueError("features.eye_effects needs split eyes")
    required = SPLIT.union(*(DETAILS[k] for k in selected))
    for side, eye in eyes.items():
        if not isinstance(eye, dict) or not required <= eye.keys():
            raise ValueError(f"features.eyes.{side} needs {', '.join(sorted(required))} for these effects")
        for effect in selected:
            for key, stem in LAYERS[effect].items():
                eye.setdefault(key, stem + side)
    return tuple(k for k in AXES if k in selected)


def defaults(face, parts, size, atlas, max_parts):
    """Fit bilateral effects to a new split. Publish only complete, packable artwork."""
    from tempfile import TemporaryDirectory
    import warnings
    from . import eye_shadow

    eyes = face.get("eyes", {})
    if not isinstance(eyes, dict) or set(eyes) != {"L", "R"} or not all(isinstance(v, dict) for v in eyes.values()):
        return
    common = eyes["L"].keys() & eyes["R"].keys()
    if not SPLIT <= common:
        return
    if any(k in eye for eye in eyes.values() for layers in LAYERS.values() for k in layers):
        return
    selected = [k for k in LAYERS if DETAILS[k] <= common]
    candidate = dict(face, eyes={s:dict(v) for s,v in eyes.items()}, eye_effects=selected)
    configure(candidate)
    names = {stem+s for k in selected for stem in LAYERS[k].values() for s in eyes}
    if face.get("skin") and "bottom" in common:
        candidate["eye_shadow"] = "EyeShadow"
        names.add("EyeShadow")
    existing = {p.stem.lower() for p in parts.glob("*.png")}
    if len(existing) + len(names) > max_parts or any(n.lower() in existing for n in names):
        warnings.warn("Skipping default eye effects: not enough free layers or a layer name is in use")
        return
    # Keep incomplete overlays out of the material list if the measurements do not fit.
    with TemporaryDirectory(dir=parts.parent) as temp:
        from PIL import Image
        staging = Path(temp)
        try:
            prepare(candidate, staging, parts)
            if "eye_shadow" in candidate:
                eye_shadow.prepare(candidate, candidate["eye_shadow"], staging, parts, size)
            for name in sorted(names):
                with Image.open(_path(staging, name)) as image:
                    box = image.getbbox()
                    if image.size != size or not box or max(box[2]-box[0], box[3]-box[1])+12 > atlas:
                        raise ValueError(f"{name} does not fit the canvas or atlas")
        except (ValueError, FileNotFoundError) as error:
            warnings.warn(f"Skipping default eye effects: {error}")
            return
        for name in names:
            _path(staging, name).rename(_path(parts, name))
    face.update(candidate)


def _path(folder, name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,39}", name):
        raise ValueError(f"Invalid eye layer name: {name}")
    return folder / (name + ".png")


def _iris_art(kind, eye, original, box):
    """Use the source outline and palette, including any asymmetry between eyes."""
    import numpy as np
    from PIL import Image

    crop = np.asarray(original.crop(box), dtype=np.float32)
    rgb, alpha = crop[:, :, :3], crop[:, :, 3]
    colors = rgb[alpha >= alpha.max() * .65]
    if kind == "dull_pupil":
        # Highlights sometimes span both the reflection and the pupil drawing.
        rgb[:] = .68 * np.percentile(colors, 10, axis=0)
    else:
        left, top, right, bottom = box
        x0, y0 = eye.get("iris_center", ((left + right) / 2, (top + bottom) / 2))
        y, x = np.ogrid[top:bottom, left:right]
        u = (x + .5 - x0) * 2 / (right - left)
        v = (y + .5 - y0) * 2 / (bottom - top)
        if kind == "dull_iris":
            edge = np.clip((np.hypot(u, v) - .79) / .17, 0, 1)
            strength = (.69 + .27 * np.clip(v, -1, 1)) * (1 - .43 * edge)
            # Keep a trace of the painted iris detail under the matte gradient.
            rgb[:] = .82 * strength[:, :, None] * np.median(colors, axis=0) + .18 * rgb
        else:
            # A four-point gleam with a warm rim. Its alpha never exceeds the iris.
            a, b = abs(u - .09 * v), abs(v + .09 * u)
            r = a / .69 + b / .81 + 9.2 * a * b
            center = np.clip((1.13 - r) * 6.9, 0, 1)
            rim = np.clip((1.31 - r) * 4.3, 0, 1)
            glow = np.exp(-2.2 * (a * a + b * b))
            rgb[:] = [255, 176, 70]
            rgb[:] += center[:, :, None] * np.array([0, 78, 156])
            alpha *= np.maximum(rim, glow * .59)
    return Image.fromarray(np.rint(crop).clip(0, 255).astype('uint8'))


def _tear_art(side, eye, size):
    """Trace the lower lid, with a larger pool toward the outer corner."""
    import numpy as np
    from PIL import Image
    from .features import _points

    (left, _), (right, _) = _points(eye["corners"], "corners", pair=True)
    edge = _points(eye["bottom"], "bottom")
    width = right - left
    lo = max(left, edge[0][0])
    hi = min(right, edge[-1][0])
    if lo >= hi:
        raise ValueError("The lower lid must run between the eye corners")
    x0, x1 = max(0, int(lo)), min(size[0], int(hi) + 1)
    y0 = max(0, int(min(p[1] for p in edge) - width * .1))
    y1 = min(size[1], int(max(p[1] for p in edge) + width * .35) + 1)
    if x0 >= x1 or y0 >= y1:
        raise ValueError("The lower lid falls outside the canvas")
    # Supersample the thin white rim without allocating a full-size extra canvas.
    k = 4
    y, x = np.ogrid[y0*k:y1*k, x0*k:x1*k]
    x = (x + .5) / k
    unit = width / 32
    u = (x - (lo + hi) / 2) / unit * (1 if side == "L" else -1) - 1.4
    v = ((y + .5) / k - np.interp(x, *zip(*edge))) / unit
    tip = 6.23 if side == "R" else 5.23
    pool = np.exp(-((u - tip) / 3.65) ** 2)
    depth = np.sqrt(np.maximum(0, 1 - ((u - .41) / 10.57) ** 2))
    depth *= 3.26 + (4.86 if side == "R" else 3.35) * pool
    rim = -1.30 + .24 * np.sin(.73 * u)
    t = (v - rim) / np.maximum(.001, depth)
    fog = np.clip(depth * np.minimum(t, 1 - t) * 2.5, 0, 1)
    rgba = np.zeros(t.shape + (4,), dtype=np.float32)

    def stroke(color, opacity):
        weight = np.clip(opacity, 0, 1)[:, :, None]
        rgba[:] *= 1 - weight
        rgba[:] += weight * np.array((*color, 1))

    stroke((174, 214, 244), .69 * fog)
    stroke((119, 185, 234), .68 * fog * np.exp(-26 * (t - .35) ** 2))
    stroke((255, 254, 254), .87 * fog * np.exp(-89 * (t - .85) ** 2))
    stroke((255, 252, 251), .62 * fog * np.exp(-43 * (t - .07) ** 2))
    stroke((255, 255, 255), 1.5 * np.exp(-.64 * (u - tip) ** 2 - 2.94 * (v - .42) ** 2))
    stroke((255, 255, 255), 1.7 * np.exp(-1.14 * (u - tip + 2.13) ** 2 - 4.54 * (v + .21) ** 2))
    rgba = rgba.reshape(y1-y0, k, x1-x0, k, 4).mean(axis=(1, 3))
    rgba[:, :, :3] /= np.maximum(rgba[:, :, 3:], 1e-6)
    rgba[:, :, 3] *= 255
    return (x0, y0), Image.fromarray(np.rint(rgba).clip(0, 255).astype('uint8'))


def prepare(features, parts, override=None):
    """Write missing full-canvas effect layers into a fresh build's parts folder."""
    selected = configure(features)
    if not selected:
        return
    from PIL import Image

    parts = Path(parts)
    source = Path(override) if override is not None else parts
    for side, eye in features["eyes"].items():
        for effect in selected:
            for kind in LAYERS[effect]:
                if _path(source, eye[kind]).is_file():
                    continue
                original = eye["pupil" if kind == "dull_pupil" else "iris"]
                with Image.open(_path(source, original)) as image:
                    layer = image.convert("RGBA")
                box = layer.getbbox()
                if not box:
                    raise ValueError(f"Cannot fit an eye effect to empty layer {original}")
                canvas = Image.new("RGBA", layer.size)
                if kind == "tears":
                    position, patch = _tear_art(side, eye, layer.size)
                else:
                    position, patch = box[:2], _iris_art(kind, eye, layer, box)
                if not patch.getbbox():
                    raise ValueError(f"Check the measurements for {eye[kind]}: generated layer is empty")
                canvas.paste(patch, position)
                with _path(parts, eye[kind]).open("xb") as dest:
                    canvas.save(dest, format="PNG")
