#!/usr/bin/env python3
"""Build constrained Bézier curves for Cubism from sparse key poses. Python 3.10+."""

import argparse
import json
import math
import re
import struct
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path


def unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError(f"Duplicate JSON key: {key}")
        data[key] = value
    return data


def read(path):
    obj = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(obj, dict):
        raise ValueError(f"{path}: give a JSON object")
    return obj


def relative(model, ref):
    root = model.parent.resolve()
    if not isinstance(ref, str) or not ref or Path(ref).is_absolute():
        raise ValueError(f"Invalid relative path: {ref}")
    path = (root / ref).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Reference outside the model: {ref}")
    return read(path)


def number(value, name):
    if type(value) not in (int, float) or not math.isfinite(value) or abs(value) > 3.4028234e38:
        raise ValueError(f"{name}: give a finite number that Cubism can handle")
    return value


def f32(value):
    return struct.unpack("f", struct.pack("f", value))[0]


def cubism_json(obj):
    # Some Cubism number parsers cannot read exponent notation or a closing bracket right after a number.
    # Write only the number tokens in fixed-point notation, without changing IDs inside strings.
    data = json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2)
    return re.sub(
        r"(?<= )-?\d+(?:\.\d+)?[eE][+-]?\d+(?=,?\n)",
        lambda m: format(Decimal(m[0]), "f"),
        data,
    )


def rig_info(model, rig):
    obj = read(model)
    refs = obj["FileReferences"]
    bounds = {}
    if rig:
        for item in read(rig)["parameters"]:
            key = item["id"]
            lo, hi = (number(item[n], key) for n in ("minimum", "maximum"))
            if lo > hi or key in bounds:
                raise ValueError(f"{key}: check the range or duplicate IDs")
            bounds[key] = lo, hi
        if not bounds:
            raise ValueError("The rig's parameters are empty")
    if "DisplayInfo" in refs:
        cdi = relative(model, refs["DisplayInfo"])
        ids = {p["Id"] for p in cdi["Parameters"]}
        if len(ids) != len(cdi["Parameters"]):
            raise ValueError("Duplicate parameter IDs in DisplayInfo")
        if not rig:
            print("Note: without --rig, IDs are checked against DisplayInfo only, and value ranges are not checked", file=sys.stderr)
    elif bounds:
        ids = set(bounds)
    else:
        raise ValueError("This model has no DisplayInfo. Give --rig with the parameter list from run_probe.py")
    groups = obj.get("Groups", [])
    lips = [g["Ids"] for g in groups if g["Name"] == "LipSync"]
    if len(lips) > 1:
        raise ValueError("Duplicate LipSync group")
    blocked = set(lips[0] if lips and lips[0] else ["ParamMouthOpenY"])
    for group in groups:
        if group["Name"] == "LipSyncConflictParameters":
            blocked.update(group["Ids"])
    overlap = set()
    for entry in refs.get("Expressions", []):
        overlap.update(p["Id"] for p in relative(model, entry["File"])["Parameters"])
    if refs.get("Physics"):
        for setting in relative(model, refs["Physics"]).get("PhysicsSettings", []):
            overlap.update(p["Destination"]["Id"] for p in setting.get("Output", []))
    return ids, bounds, blocked, overlap


def through_slopes(points):
    """Match speeds across monotone interior keys. Stop at holds, turns and endpoints."""
    secants = [(y-x)/(b-a) for (a, x), (b, y) in zip(points, points[1:])]
    speeds = [0.0] * len(points)
    for i, (u, v) in enumerate(zip(secants, secants[1:]), 1):
        if (u > 0 and v > 0) or (u < 0 and v < 0):
            # The harmonic mean is at most twice the smaller absolute slope.
            speeds[i] = 2 * u * v / (u + v)
    return speeds


def make_motion(model, spec, rig, reported=None):
    ids, bounds, blocked, overlap = rig_info(model, rig)
    extra = spec.keys() - {"fps", "loop", "poses", "interpolation"}
    if extra:
        raise ValueError(f"Unsupported input items: {sorted(extra)}")
    mode = spec.get("interpolation", "ease")
    if mode not in ("ease", "smooth"):
        raise ValueError("interpolation must be ease or smooth")
    fps = number(spec.get("fps", 30), "fps")
    loop = spec.get("loop", False)
    poses = spec["poses"]
    if f32(fps) <= 0 or type(loop) is not bool:
        raise ValueError("fps must be positive, and loop true or false")
    if not isinstance(poses, list) or len(poses) < 2:
        raise ValueError("poses must be an array that includes the start and end")
    tracks = defaultdict(list)
    prev = None
    for pose in poses:
        if not isinstance(pose, dict) or len(pose) < 2:
            raise ValueError("Give t and parameters in each pose")
        t = number(pose["t"], "t")
        if (prev is None and t != 0) or (prev is not None and f32(t) <= f32(prev)):
            raise ValueError("t must start at 0 seconds and increase with no duplicates")
        prev = t
        for key, v in pose.items():
            if key == "t":
                continue
            number(v, key)
            if key not in ids or (rig and key not in bounds):
                raise ValueError(f"{key}: the ID is not in DisplayInfo or the given rig")
            if key in blocked:
                raise ValueError(f"{key}: leave it out, because it is used by LipSync or the conflict reset during speech")
            if rig:
                lo, hi = bounds[key]
                if not lo <= v <= hi:
                    raise ValueError(f"{key}={v} is outside {lo} to {hi}")
            tracks[key].append((t, v))
    duration = poses[-1]["t"]
    for key in sorted(tracks.keys() & overlap):
        if reported is not None:
            if key in reported:
                continue
            reported.add(key)
        print(f"Note: {key} overlaps an expression or physics output. Check combined playback", file=sys.stderr)
    curves = []
    n = steps = 0
    for key, points in tracks.items():
        if points[0][0] != 0 or points[-1][0] != duration:
            raise ValueError(f"{key}: needs a value in both the first and the last pose")
        if loop and points[0][1] != points[-1][1]:
            raise ValueError(f"{key}: make the start and end values of the loop the same")
        seg = list(points[0])
        slopes = through_slopes(points) if mode == "smooth" else [0] * len(points)
        for i, ((a, x), (b, y)) in enumerate(zip(points, points[1:])):
            if key in ('ParamSignL','ParamSignR'):
                # Discrete selectors must never interpolate through unrelated drawings.
                seg.extend([2,b,y])
                n += 1
                steps += 1
                continue
            # Keep the time controls at thirds for Cubism restricted Béziers.
            dt = (b - a) / 3
            c1 = x + slopes[i] * dt if slopes[i] else x
            c2 = y - slopes[i+1] * dt if slopes[i+1] else y
            seg.extend([1, a + dt, c1, b - dt, c2, b, y])
            n += 1
        curve = {"Target": "Parameter", "Id": key, "Segments": seg}
        if key in ('ParamSignL','ParamSignR','ParamHandTurnL','ParamHandTurnR','ParamGripL','ParamGripR'):
            # The profile and the stepped drawing switch share the same timing,
            # including during the clip's fade in and release.
            curve.update(FadeInTime=0.0, FadeOutTime=0.0)
        curves.append(curve)
    fade = min(0.15, duration * 0.15)
    meta = {
        "Duration": duration, "Fps": fps, "Loop": loop, "AreBeziersRestricted": True,
        "CurveCount": len(curves), "TotalSegmentCount": n, "TotalPointCount": len(curves) + 3 * n - 2 * steps,
        "UserDataCount": 0, "TotalUserDataSize": 0, "FadeInTime": fade, "FadeOutTime": fade,
    }
    return {"Version": 3, "Meta": meta, "Curves": curves, "UserData": []}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Extracted .model3.json")
    parser.add_argument("poses", type=Path, help="JSON with the times and each parameter value")
    parser.add_argument("output", type=Path, help="A new .motion3.json")
    parser.add_argument("--rig", type=Path, help="Check IDs and value ranges against the JSON read back from the MOC3")
    args = parser.parse_args()
    try:
        if not args.output.name.endswith(".motion3.json"):
            raise ValueError("The output name must end in .motion3.json")
        motion = make_motion(args.model, read(args.poses), args.rig)
        raw = cubism_json(motion)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as fp:
            fp.write(raw + "\n")
        print(f"{args.output}  {motion['Meta']['Duration']} s, {len(motion['Curves'])} curves")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, IndexError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    main()
