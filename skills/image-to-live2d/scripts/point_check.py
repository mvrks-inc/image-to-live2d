"""Check pointing data against a model built by this skill or a live Cubism Core."""
import math
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import toolchain


def _require(ok, message):
    if not ok:
        raise ValueError("Pointing: " + message)


def _name(key):
    _require(isinstance(key, str) and key and key == key.strip() and key.isprintable(),
             f"Invalid ID {key!r}")
    return key


def _number(x):
    return type(x) in (float, int) and -3.4028235e38 <= x <= 3.4028235e38


def _fields(value, expected, path, *, strict, optional=()):
    _require(isinstance(value, dict), f"{path} must be an object")
    _require(not expected - value.keys(), f"{path} is missing required items {expected - value.keys()}")
    if strict:
        expected = expected.union(optional)
        _require(not value.keys() - expected, f"{path} has unknown items {value.keys() - expected}")


def _weights(items, path):
    _require(isinstance(items, list) and items, f"{path} must be a non-empty array of vertices and weights")
    weights = {}
    for pair in items:
        _require(isinstance(pair, list) and len(pair) == 2, f"{path} must be an array of [vertex number, weight]")
        i, w = pair
        _require(type(i) is int and i >= 0 and i not in weights, f"{path}: invalid or duplicate vertex number")
        _require(_number(w) and 0 <= w <= 1, f"{path}: weight out of range")
        weights[i] = w
    _require(abs(math.fsum(weights.values()) - 1) <= 1e-6, f"{path}: the weights must sum to 1")
    return {i: w for i, w in weights.items() if w}


def _check_axes(point, *, strict):
    _fields(point, set(), "declaration", strict=strict, optional={"Eyes", "Arms"})
    if "Eyes" in point:
        eyes = point["Eyes"]
        _require(isinstance(eyes, list) and len(eyes) == 2 and len(set(map(_name, eyes))) == 2,
                 "Give Eyes two different iris mesh IDs, left and right")
    if "Arms" not in point:
        return
    arms = point["Arms"]
    _require(isinstance(arms, list) and arms, "Arms must be a non-empty array")
    for i, arm in enumerate(arms):
        key = f"Arms[{i}]"
        _fields(arm, {"Params", "Finger", "Hand"}, key, strict=strict)
        params, hand, finger = arm["Params"], arm["Hand"], arm["Finger"]
        _require(isinstance(params, dict) and params, f"Give the arm axes in {key}.Params")
        for pid, span in params.items():
            _name(pid)
            _require(isinstance(span, list) and len(span) == 2 and all(map(_number, span)) and span[0] < span[1],
                     f"{key}.Params.{pid} must be minimum, then maximum")
        _require(isinstance(hand, dict), f"{key}.Hand must be an object")
        for pid, value in hand.items():
            _name(pid)
            _require(pid not in params and _number(value), f"{key}.Hand.{pid} must be a fixed value separate from the arm axes")
        _fields(finger, {"Mesh", "Root", "Tip"}, key + ".Finger", strict=strict)
        _name(finger["Mesh"])
        root = _weights(finger["Root"], key + ".Finger.Root")
        tip = _weights(finger["Tip"], key + ".Finger.Tip")
        _require(root != tip, f"The root and tip of {key}.Finger are the same")


def _builder_tables(data):
    """Read just the columns written by rigpack.binary.Project.save. Other layouts need Core."""
    if (len(data) < 2176 or data[:64] != b"MOC3\x03" + bytes(59)
            or data[64+102*4:1984] != bytes(1984-64-102*4)):
        return None
    offsets = struct.unpack_from("<102I", data, 64)
    if offsets[:3] != (1984, 2112, 2176):
        return None
    counts = struct.unpack_from("<32I", data, 1984)
    nmesh, nparam = counts[4:6]
    if counts[18:20] != (1, nmesh) or any(counts[20:]):
        return None
    _require(all(i % 64 == 0 and i <= j for i, j in zip(offsets, offsets[1:]))
             and offsets[-1] + 128 <= len(data), "Check the mesh and axis tables of a MOC exported by this skill")

    def column(index, fmt, count):
        start, end = offsets[index:index+2]
        size = struct.calcsize("<"+fmt) * count
        _require(end - start == (size + 63)//64 * 64, "Invalid parameter count or vertex table in the MOC")
        return (item for item, in struct.iter_unpack("<"+fmt, memoryview(data)[start:start+size]))

    def ids(index, count):
        return (_name(k.rstrip(b"\0").decode("ascii")) for k in column(index, "64s", count))

    meshes = dict(zip(ids(33, nmesh), column(43, "i", nmesh)))
    params = dict(zip(ids(50, nparam), zip(column(52, "f", nparam), column(51, "f", nparam))))
    _require(len(meshes) == nmesh and len(params) == nparam, "Duplicate IDs in the MOC")
    return params, meshes


def _against(point, params, meshes):
    for eye in point.get("Eyes", ()):
        _require(meshes.get(eye, 0) > 0, f"The Eyes mesh does not exist: {eye}")
    for arm in point.get("Arms", ()):
        for pid, (lo, hi) in list(arm["Params"].items()) + [(k, (v, v)) for k, v in arm["Hand"].items()]:
            _require(pid in params, f"The parameter does not exist: {pid}")
            a, b = params[pid]
            # Model values are float32. Round incoming JSON numbers to Core's precision.
            low, high = struct.unpack("<ff", struct.pack("<ff", lo, hi))
            _require(a <= low <= high <= b, f"{pid} is outside the model's range [{a}, {b}]")
        finger = arm["Finger"]
        name = finger["Mesh"]
        _require(meshes.get(name, 0) > 0, f"The index finger mesh does not exist: {name}")
        for index, _ in finger["Root"] + finger["Tip"]:
            _require(index < meshes[name], f"{name}: vertex number out of range {index}")


def pointing(model):
    """Read the current or previous spelling without discarding conflicting measurements."""
    if "Pointing" in model and "NolangBody" in model:
        _require(model["Pointing"] == model["NolangBody"], "Conflicting pointing declarations")
    return model.get("Pointing", model.get("NolangBody"))


def validate(model_dict, moc_bytes=None):
    """Return True after static MOC checks, False for schema only and None when absent."""
    if "NolangBody" not in model_dict:
        return None
    version = model_dict.get("NolangSchemaVersion")
    _require(type(version) in (int, float) and version == 1,
             "model3 needs NolangSchemaVersion: 1 at the top level")
    return validate_geometry(model_dict["NolangBody"], moc_bytes, strict=True)


def validate_geometry(point, moc_bytes=None, *, strict=False):
    """Check the axes and vertices needed for measurement, independently of the file version."""
    _check_axes(point, strict=strict)
    tables = _builder_tables(moc_bytes) if moc_bytes is not None else None
    if tables is None:
        return False
    _against(point, *tables)
    return True


def _measure(point, output):
    params, meshes, arms, canvas = {}, {}, [], []
    for line in output.splitlines():
        kind, *fields = line.split("\t")
        if kind == "CANVAS":
            canvas = list(map(float, fields))
        elif kind == "PARAM":
            pid, lo, hi = fields
            params[pid] = float(lo), float(hi)
        elif kind == "MESH":
            mesh, count = fields
            meshes[mesh] = int(count)
        elif kind == "ARM":
            texture, alpha = fields
            arms.append(dict(texture=int(texture), opacity=float(alpha), xy=[], uv=[]))
        elif kind == "V":
            x, y, u, v = map(float, fields)
            arms[-1]["xy"].append([x, y])
            arms[-1]["uv"].append([u, v])
    _require(len(canvas) == 2 and len(arms) == len(point.get("Arms", ())), "Core measurements are missing")
    _against(point, params, meshes)
    for record, arm in zip(arms, point.get("Arms", ())):
        f = arm["Finger"]
        mesh = f["Mesh"]
        _require(len(record["xy"]) == meshes[mesh], f"{mesh}: the vertex count differs from the measured count")
        _require(0 < record["opacity"] <= 1, f"{mesh} is not visible with Hand applied")
        for role in ("Root", "Tip"):
            record[role.lower()] = [math.fsum(record["xy"][i][k]*w for i, w in f[role]) for k in (0, 1)]
        length = math.dist(record["root"], record["tip"])
        _require(math.isfinite(length) and length > 1e-6, f"{mesh}: the finger length is 0")
        record.update(mesh=mesh, vertices=meshes[mesh], length=length)
    return dict(canvas=canvas, arms=arms)


def probe(model_path, sdk, core, objects=None):
    """Measure the declared, otherwise resting hands with the supplied Native SDK.

    All positions are in canvas pixels, origin at the top left. 'uv' retains
    Core's bottom-left origin. No Framework objects are needed for this test.
    """
    from model_package import decode, relative
    path = Path(model_path).resolve(strict=True)
    model = decode(path.read_text(encoding="utf-8-sig"))
    point = pointing(model)
    if point is None:
        return {}
    moc = (path.parent / relative(model["FileReferences"]["Moc"])).resolve(strict=True)
    _require(moc.is_relative_to(path.parent) and moc.is_file(), "Check the MOC reference")
    validate_geometry(point)
    request = [str(len(point.get("Arms", ())))]
    for arm in point.get("Arms", ()):
        request.extend([arm["Finger"]["Mesh"], str(len(arm["Hand"]))])
        for k, v in arm["Hand"].items():
            request.extend([k, str(v)])
    lib = Path(core).resolve(strict=True)
    header = Path(sdk).resolve(strict=True) / "Core/include/Live2DCubismCore.h"
    _require(header.is_file() and lib.is_file(), "Give the Cubism Native SDK headers and the Core")
    env = toolchain.library_env(lib)
    source = Path(__file__).resolve().with_name("point_probe.cpp")
    with TemporaryDirectory(prefix="point-check-") as tmp:
        binary = toolchain.program(Path(tmp).resolve()/"point_probe")
        cmd = [*toolchain.cxx(), "-std=c++17", "-O1", "-I", header.parent, source, lib, "-o", binary]
        subprocess.run(cmd, cwd=tmp, check=True)
        result = subprocess.run([binary, moc], cwd=tmp, env=env, input="\n".join(request)+"\n",
                                text=True, capture_output=True)
    _require(not result.returncode, f"The Core measurement failed ({result.returncode}) {result.stderr.strip()}")
    return _measure(point, result.stdout)
