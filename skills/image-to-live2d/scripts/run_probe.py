#!/usr/bin/env python3
"""Build and run the one-shot Cubism Native probe with a locally supplied SDK."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import toolchain


# Framework sources that only some SDK versions have; each is added when the SDK has it
OPTIONAL_UNITS = (
    "Model/CubismModelMultiplyAndScreenColor",  # 5-r.5 and later: CubismModel.cpp uses it
    "Rendering/csmBlendMode",
)


def framework_units(src, objects=None):
    """The Framework sources the previews and checks compile, or their objects in `objects`."""
    units = [src / (s + ".cpp") for s in (
        "CubismFramework", "CubismDefaultParameterId", "CubismModelSettingJson",
        "Model/CubismMoc", "Model/CubismModel",
    )]
    for group in ("Effect", "Id", "Math", "Motion", "Physics", "Type", "Utils"):
        units.extend(sorted(p for p in (src / group).glob("*.cpp") if not p.name.startswith("._")))
    for name in OPTIONAL_UNITS:
        unit = src / (name + ".cpp")
        if unit.is_file() and (not objects or (objects / (unit.stem + ".o")).is_file()):
            units.append(unit)
    if objects:
        units = [objects / (f.stem + ".o") for f in units]
    return units


def build(args, binary, source=None, capture=False):
    if not args.sdk or not args.core:
        raise ValueError("Set up the SDK (scripts/setup.sh) or give --sdk and --core")
    sdk = args.sdk.resolve(strict=True)
    src = sdk / "Framework/src"
    core = args.core.resolve(strict=True)
    if not (src / "CubismFramework.hpp").is_file() or not (sdk / "Core/include").is_dir():
        raise ValueError("--sdk must be a directory that contains Framework/src and Core/include")
    units = framework_units(src, args.objects.resolve(strict=True) if args.objects else None)
    opts = ["-std=c++17", "-O1", "-ffunction-sections", "-fdata-sections",
            "-I", sdk / "Core/include", "-I", src, "-I", src / "Model"]
    if sys.platform == "win32":
        # MinGW resolves the unused GPU Dispose hook before section GC.
        opts.append("-flto")
    link = "-Wl,-dead_strip" if sys.platform == "darwin" else "-Wl,--gc-sections"
    source = source or Path(__file__).resolve().with_name("probe.cpp")
    subprocess.run([*toolchain.cxx(), *opts, source, *units, core, link, "-o", binary],
                   cwd=binary.parent, check=True, capture_output=capture, text=capture or None)
    return core


def event(clip, line):
    _, mesh, kind, frame, amount, before, after = line.split("\t")
    frame = int(frame)
    at = round(frame * clip["duration"] / (clip["samples"] - 1), 6)
    row = dict(id=mesh, frame=frame, seconds=at)
    if kind == "movement":
        row["delta"] = float(amount)
        if clip["canvas_width"] > 0:
            row["canvas_width_pct"] = round(100 * float(amount) / clip["canvas_width"], 6)
    elif kind == "opacity":
        row.update(delta=float(amount), before=float(before), after=float(after))
    elif kind == "reversed_triangles":
        row.update(count=int(amount), texture=int(before), bounds_xyxy=list(map(float, after.split(","))))
    else:
        row.update(changes=int(amount), before=int(before), after=int(after))
    clip[kind].append(row)


def run(args):
    path = args.model.resolve(strict=True)
    dests = [d for d in (args.rig_out, args.events_out) if d]
    if len({d.resolve() for d in dests}) != len(dests):
        raise ValueError("Use separate outputs")
    for dest in dests:
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(f"Will not overwrite an existing file {dest}")
        if not dest.parent.is_dir():
            raise FileNotFoundError(dest.parent)
    refs = json.loads(path.read_text(encoding="utf-8-sig"))["FileReferences"]
    expected = (len(refs.get("Expressions", [])), sum(map(len, refs.get("Motions", {}).values())))
    with tempfile.TemporaryDirectory(prefix="cubism-probe-") as tmp:
        binary = toolchain.program(Path(tmp).resolve() / "probe")
        core = build(args, binary)
        env = toolchain.library_env(core)
        cmd = [binary, path] + (["--events"] if args.events_out else [])
        result = subprocess.run(cmd, cwd=tmp, env=env, stdout=subprocess.PIPE, text=True)
    params, summary, events = [], "", []
    for line in result.stdout.splitlines():
        if line.startswith("PARAM\t"):
            _, name, low, high, default = line.split("\t")
            params.append(dict(id=name, minimum=float(low), maximum=float(high), default=float(default)))
        elif line.startswith("CLIP\t") and args.events_out:
            _, name, duration, steps, width = line.split("\t")
            events.append(dict(file=name, duration=float(duration), samples=int(steps) + 1,
                               canvas_width=float(width), movement=[], opacity=[],
                               visibility=[], draw_order=[], reversed_triangles=[]))
        elif line.startswith("MARK\t") and args.events_out and events:
            event(events[-1], line)
        else:
            print(line)
            if line.startswith("RESULT "):
                summary = line
    if result.returncode:
        raise ValueError(f"The SDK check failed (exit code {result.returncode})")
    faces, clips = expected
    if summary != f"RESULT expressions={faces}/{faces} motions={clips}/{clips}":
        raise ValueError("The counts in the manifest and the SDK do not match")
    if args.events_out:
        if len(events) != clips:
            raise ValueError("The number of measured motions does not match the number of references")
        for clip in events:
            for kind in ("movement", "opacity"):
                clip[kind].sort(key=lambda x: -x["delta"])
            for kind in ("visibility", "draw_order"):
                clip[kind].sort(key=lambda x: x["frame"])
            clip["reversed_triangles"].sort(key=lambda x: -x["count"])
        data = json.dumps({"clips": events}, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        with args.events_out.open("x", encoding="utf-8") as out:
            out.write(data + "\n")
    if args.rig_out:
        data = json.dumps({"parameters": params}, indent=2, ensure_ascii=False, allow_nan=False)
        with args.rig_out.open("x", encoding="utf-8") as out:
            out.write(data + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load the MOC and expressions with Cubism Native and play every motion on its own")
    parser.add_argument("model", type=Path, help="Extracted .model3.json")
    parser.add_argument("--sdk", type=Path, default=toolchain.sdk(), help="Root of the Cubism Native SDK (default: the one setup found)")
    parser.add_argument("--core", type=Path, default=toolchain.core(), help="The matching Core library (default: the one setup picked)")
    parser.add_argument("--objects", type=Path, help="Optional. Location of a set of existing Framework objects")
    parser.add_argument("--rig-out", type=Path, help="Optional. Path of a new file for the MOC parameter table")
    parser.add_argument("--events-out", type=Path, help="Optional. New JSON that saves frame-by-frame check candidates per mesh")
    try:
        run(parser.parse_args())
    except subprocess.CalledProcessError:
        sys.exit("The SDK build failed. Check the combination of Core, Framework and CPU")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        sys.exit(f"ERROR {exc}")
