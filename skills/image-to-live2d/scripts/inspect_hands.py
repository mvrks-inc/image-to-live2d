"""Check the display of left and right hand shapes and each finger's curl axis individually with Cubism Core."""
import ctypes as ct
from itertools import product
import json
from math import hypot, isfinite
from pathlib import Path
import subprocess
import sys

from inspect_axes import F, I, PTR, U, V, asset, buffer, require

DIGITS = ("Thumb", "Index", "Middle", "Ring", "Little")


def _inspect(manifest, core, arms):
    refs = json.loads(manifest.read_text(encoding="utf-8-sig"))["FileReferences"]
    moc = asset(manifest.parent, refs["Moc"])

    def api(name, result, *args):
        fn = getattr(core, "csm"+name)
        fn.argtypes, fn.restype = args, result
        return fn

    # Keep the two aligned buffers alive until the last Core query.
    size = moc.stat().st_size
    raw, ptr = buffer(size)
    data = moc.read_bytes()
    require(len(data) == size >= 64 and data.startswith(b"MOC3"), "Check the MOC header")
    ct.memmove(ptr, data, size)
    del data
    require(api("HasMocConsistency", I, V, U)(ptr, size), "Check the MOC consistency or the Core version")
    obj = api("ReviveMocInPlace", V, V, U)(ptr, size)
    require(obj, "Failed to load the MOC")
    size = api("GetSizeofModel", U, V)(obj)
    ram, ptr = buffer(size)
    model = api("InitializeModelInPlace", V, V, V, U)(obj, ptr, size)
    require(model, "Failed to initialize the model")

    def get(name, result):
        return api("Get"+name, result, V)(model)

    def indices(kind):
        n = get(kind+"Count", I)
        names = get(kind+"Ids", PTR(ct.c_char_p))
        ids = {names[i].decode("utf-8"): i for i in range(n)}
        require(len(ids) == n, f"Duplicate {kind} IDs")
        return ids

    meshes, params = indices("Drawable"), indices("Parameter")
    low, neutral, high = [get("Parameter"+key+"Values", PTR(F))[:len(params)]
                          for key in ("Minimum", "Default", "Maximum")]
    values = get("ParameterValues", PTR(F))
    counts = get("DrawableVertexCounts", PTR(I))
    scale = F()
    api("ReadCanvasInfo", None, V, V, V, V)(model, (F*2)(), (F*2)(), ct.byref(scale))
    require(isfinite(scale.value) and scale.value > 0, "Invalid PixelsPerUnit")
    update = api("UpdateModel", None, V)
    reset = api("ResetDrawableDynamicFlags", None, V)
    hands, layers = {}, set()
    for side in "LR":
        arm = arms[side]
        base = arm.get("layers", {}).get("hand", "Hand"+side)
        variants = arm.get("variants")
        if variants is None:
            variants = {name: name+side for name in arm.get("library", {})}
        shapes = [("default", base), *variants.items()]
        if len(shapes) > 1 or "ParamSign"+side in params:
            j = params["ParamSign"+side]
            require(low[j] == neutral[j] == 0 and high[j] == len(shapes)-1,
                    f"ParamSign{side} does not match the number of hand shapes")
        hands[side] = []
        for sign, (name, layer) in enumerate(shapes):
            ids = ["ArtMesh"+layer+d for d in ("", *DIGITS)]
            for key in ids:
                require(key in meshes and key not in layers and counts[meshes[key]] >= 3,
                        f"Hand meshes missing or duplicated {key}")
                layers.add(key)
            hands[side].append(dict(sign=sign, name=name, visible=ids, curl_px={}))

    def pose(left, right, curl=None):
        for i, value in enumerate(neutral):
            values[i] = value
        for side, shape in (("L", left), ("R", right)):
            if shape["sign"]:
                values[params["ParamSign"+side]] = shape["sign"]
        if curl:
            j = params[curl]
            values[j] = max((low[j], high[j]), key=lambda v: abs(v-neutral[j]))
        reset(model)
        update(model)
        flags = get("DrawableDynamicFlags", PTR(ct.c_ubyte))
        opacity = get("DrawableOpacities", PTR(F))
        require(all(map(isfinite, opacity[:len(meshes)])), "Non-finite mesh opacity")
        visible = {m for m, i in meshes.items() if flags[i] & 1 and opacity[i] > 1e-6}
        expected = set(left["visible"]+right["visible"])
        wrong = (visible & layers) ^ expected
        require(not wrong, f"Hand shape display does not match L={left['sign']} R={right['sign']} {sorted(wrong)}")
        return len(visible)

    def vertices(key):
        i = meshes[key]
        return get("DrawableVertexPositions", PTR(PTR(F)))[i][:2*counts[i]]

    # Check every pair for unintended cross-hand switches. Test one axis at a
    # time with the other hand at rest, caching only selected digit vertices.
    for left, right in product(hands["L"], hands["R"]):
        visible = pose(left, right)
        if not left["sign"] and not right["sign"]:
            visible_default = visible
        if left["sign"] and right["sign"]:
            continue
        rest = {m: vertices(m) for shape in (left, right) for m in shape["visible"][1:]}
        for side, shape, other in (("L", left, right), ("R", right, left)):
            if other["sign"]:
                continue
            for digit, mesh in zip(DIGITS, shape["visible"][1:]):
                curl = "ParamCurl"+digit+side
                pose(left, right, curl)
                before, after = rest[mesh], vertices(mesh)
                delta = [b-a for a, b in zip(before, after)]
                require(all(map(isfinite, delta)), f"Invalid displacement of {mesh}")
                px = scale.value*max(map(hypot, delta[::2], delta[1::2]))
                require(px > 1e-5, f"{mesh} does not move with {curl}")
                shape["curl_px"][digit] = round(px, 5)
    return dict(drawables=len(meshes), visible_default=visible_default, parts=list(indices("Part")),
                combinations=len(hands["L"])*len(hands["R"]), hands=hands)


def check(model_path, core_path, cfg):
    """Return measured drawable counts, Part IDs and per-shape curl displacements in canvas px."""
    # A damaged model can abort the native runtime even after its consistency
    # check. Run a single Core process for the entire matrix of poses.
    try:
        result = subprocess.run([sys.executable, "-B", Path(__file__).resolve(), model_path, core_path],
                                input=json.dumps(cfg["body"]["arms"], allow_nan=False),
                                text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=120)
    except (OSError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"Check the files and settings needed by the hand SDK check {exc}") from exc
    if result.returncode:
        raise ValueError(f"The hand SDK check failed (exit code {result.returncode}) {result.stderr.strip()}")
    for line in result.stdout.splitlines():
        if line.startswith("HANDS "):
            return json.loads(line[6:])
    raise ValueError("There is no result from the hand SDK check")


if __name__ == "__main__":
    try:
        model_path, core_path = (Path(p).resolve(strict=True) for p in sys.argv[1:])
        report = _inspect(model_path, ct.CDLL(str(core_path)), json.load(sys.stdin))
        print("HANDS "+json.dumps(report, allow_nan=False))
    except (OSError, ValueError, AttributeError, KeyError, TypeError, IndexError, ct.ArgumentError) as exc:
        sys.exit(str(exc))
