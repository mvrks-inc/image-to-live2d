#!/usr/bin/env python3
"""Preview one motion or a given pose locally with Cubism Native."""

import argparse
import csv
import gzip
import json
import math
from pathlib import Path
import struct
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from run_probe import build
from model_package import motion_name
import toolchain


def asset(root, ref):
    path = (root / ref).resolve(strict=True)
    if Path(ref).is_absolute() or not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"Reference outside the model or invalid: {ref}")
    return path


def prepare_physics(root, refs, tmp):
    ref = refs.get("Physics")
    if not isinstance(ref, str) or not ref.strip():
        raise ValueError("--physics needs FileReferences.Physics in the model")
    path = asset(root, ref)
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    meta, settings = data["Meta"], data["PhysicsSettings"]
    if data.get("Version") != 3 or not isinstance(settings, list) or not settings:
        raise ValueError("Physics must be non-empty Version 3 settings")

    def number(v):
        if type(v) not in (float, int) or not math.isfinite(v) or abs(v) > 3.4e38:
            raise ValueError("Physics has invalid numbers")
        return v

    # Cubism allocates arrays from Meta, then fills them using the actual lists.
    if not 0 <= number(meta.get("Fps", 0)) <= 1000:
        raise ValueError("The Fps of Physics is outside the preview range")
    for force in ("Gravity", "Wind"):
        for axis in ("X", "Y"):
            number(meta["EffectiveForces"][force][axis])
    counts = dict(PhysicsSettingCount=len(settings), TotalInputCount=0, TotalOutputCount=0, VertexCount=0)
    for setting in settings:
        inputs, outputs, vertices = setting["Input"], setting["Output"], setting["Vertices"]
        if not all(isinstance(v, list) and v for v in (inputs, outputs, vertices)):
            raise ValueError("Input, Output and Vertices of Physics must be non-empty arrays")
        counts["TotalInputCount"] += len(inputs)
        counts["TotalOutputCount"] += len(outputs)
        counts["VertexCount"] += len(vertices)
        for kind in ("Position", "Angle"):
            n = setting["Normalization"][kind]
            if not number(n["Minimum"]) <= number(n["Default"]) <= number(n["Maximum"]):
                raise ValueError("Invalid normalization range in Physics")
        for v in vertices:
            for key in ("Mobility", "Delay", "Acceleration", "Radius"):
                number(v[key])
            for axis in ("X", "Y"):
                number(v["Position"][axis])
        for rows, key in ((inputs, "Source"), (outputs, "Destination")):
            for row in rows:
                target = row[key]
                if (target["Target"] != "Parameter" or not isinstance(target["Id"], str)
                        or not target["Id"] or "\x00" in target["Id"]
                        or row["Type"] not in ("X", "Y", "Angle") or type(row["Reflect"]) is not bool
                        or not 0 <= number(row["Weight"]) <= 100):
                    raise ValueError(f"Invalid {key} or input/output settings in Physics")
        for row in outputs:
            number(row["Scale"])
            if type(row["VertexIndex"]) is not int or not 1 <= row["VertexIndex"] < len(vertices):
                raise ValueError("Invalid VertexIndex in Physics")
    for key, value in counts.items():
        if type(meta[key]) is not int or meta[key] != value:
            raise ValueError(f"Meta.{key} of Physics does not match the array counts")
    # Some SDK parsers require a comma or newline after every number.
    snapshot = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)
    (tmp / "physics3.json").write_text(snapshot, encoding="utf-8")
    print(f"Physics {ref}  {len(settings)} settings", file=sys.stderr)


def motion(root, refs, tag):
    if tag is None:
        return "", -1, 0
    matches = []
    for group, entries in refs.get("Motions", {}).items():
        for i, item in enumerate(entries):
            kind = motion_name(item)
            if tag and (tag == item["File"] or (kind and tag in (kind, f"{group}/{kind}"))):
                matches.append((group, i, item))
    if len(matches) != 1:
        raise ValueError(f"{tag} matches {len(matches)}. Give a unique name, group/name or File")
    group, i, item = matches[0]
    path = asset(root, item["File"])
    duration = float(json.loads(path.read_text(encoding="utf-8-sig"))["Meta"]["Duration"])
    if not 0 < duration <= 3600:
        raise ValueError("The motion to preview must be longer than 0 seconds and at most 1 hour")
    print(f"{group}[{i}] {item['File']}  {duration:g} s", file=sys.stderr)
    return group, i, duration


def textures(root, refs, tmp):
    pixels = 0
    with (tmp / "textures").open("w") as manifest:
        for i, ref in enumerate(refs["Textures"]):
            with asset(root, ref).open("rb", buffering=0) as source:
                header = source.read(24)
                if len(header) != 24 or not header.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
                    raise ValueError(f"Give a PNG image: {ref}")
                w, h = struct.unpack(">II", header[16:])
                pixels += w*h
                if min(w, h) < 1 or pixels > 67108864:
                    raise ValueError("Invalid texture size, or the total exceeds 8192² pixels")
                source.seek(0)
                raw = tmp / f"{i}.rgba"
                subprocess.run([toolchain.ffmpeg(), "-v", "error", "-f", "image2pipe", "-c:v", "png",
                                "-i", "pipe:0", "-frames:v", "1", "-pix_fmt", "rgba",
                                "-f", "rawvideo", raw], stdin=source, check=True)
                if raw.stat().st_size != w*h*4:
                    raise ValueError(f"Failed to decode the texture: {ref}")
                print(w, h, file=manifest)


def render(a, *, point_weights=None):
    coverage = getattr(a, "coverage", None)
    if coverage is not None:
        if coverage.exists() or coverage.is_symlink():
            raise FileExistsError(f"Will not overwrite an existing file: {coverage}")
        if not coverage.name.endswith(".gray.gz") or not coverage.parent.is_dir():
            raise ValueError("--coverage takes a new .gray.gz inside an existing folder")
    if not a.sdk or not a.core:
        raise ValueError("Set up the SDK (scripts/setup.sh) or give --sdk and --core")
    if a.out.exists() or a.out.is_symlink():
        raise FileExistsError(f"Will not overwrite an existing file: {a.out}")
    if not a.out.parent.is_dir():
        raise FileNotFoundError(a.out.parent)
    png = a.out.suffix.lower() == ".png"
    if not png and (a.out.suffix.lower() != ".mp4" or a.at is not None or not a.motion):
        raise ValueError("An MP4 needs --motion. The output for --at or the initial pose is a PNG")
    if not (64 <= a.size <= 2048 and a.size % 2 == 0 and 1 <= a.fps <= 120):
        raise ValueError("--size must be an even number from 64 to 2048, and --fps an integer from 1 to 120")
    keys = {}
    for pair in a.set:
        key, _, value = pair.partition("=")
        if not key or key in keys or not math.isfinite(float(value)):
            raise ValueError(f"Invalid or duplicated setting: {pair}")
        keys[key] = float(value)
    model = a.model.resolve(strict=True)
    refs = json.loads(model.read_text(encoding="utf-8-sig"))["FileReferences"]
    group, index, duration = motion(model.parent, refs, a.motion)
    at = a.at if a.at is not None else 0
    if not 0 <= at <= duration:
        raise ValueError(f"--at must be 0 to {duration:g} seconds")
    switch, group2, index2 = -1, "", -1
    if a.then:
        when = float(a.then[1])
        if png or not 0 < when <= duration:
            raise ValueError("--then is only for MP4. Give a time after the start, up to the end of the first motion")
        switch = math.ceil(when * a.fps - 1e-8)
        if switch < 1:
            raise ValueError("Put the switch at the second frame or later")
        group2, index2, length = motion(model.parent, refs, a.then[0])
        duration = switch / a.fps + length
        print(f"Switch at F{switch} / {switch / a.fps:g} s", file=sys.stderr)
    expr = -1
    if a.expression is not None:
        matches = [i for i, item in enumerate(refs.get("Expressions", []))
                   if item["Name"] == a.expression]
        if len(matches) != 1:
            raise ValueError("Give a unique Name from Expressions")
        expr = matches[0]
        asset(model.parent, refs["Expressions"][expr]["File"])
    frames = 1 if png else math.ceil(duration * a.fps - 1e-8)
    size = a.size * 2
    with tempfile.TemporaryDirectory(prefix=".preview-", dir=a.out.parent) as scratch:
        tmp = Path(scratch).resolve()
        if a.physics:
            prepare_physics(model.parent, refs, tmp)
        for stage in ("pre_default", "post_default"):
            resets = getattr(a, stage, None)
            if resets:
                if any(not k or any(c.isspace() or c=="\0" for c in k) for k in resets):
                    raise ValueError("Invalid axis ID")
                (tmp/(stage+"s")).write_text("".join(k+"\n" for k in resets))
        if a.only:
            if any(not name.strip() or any(c in name for c in "\r\n\0") for name in a.only):
                raise ValueError("Invalid mesh ID")
            (tmp / "only").write_text("".join(name + "\n" for name in a.only), encoding="utf-8")
        if a.layers:
            (tmp / "layers").touch()
        if coverage is not None:
            (tmp / "coverage.gray").touch()
        if a.point:
            if point_weights is not None:
                (tmp / "point_weights").touch()
            with (tmp / "points").open("w", encoding="utf-8") as stream:
                for mesh, x, y in a.point:
                    if (not mesh or any(c.isspace() for c in mesh) or
                            not all(0 <= float(v) < a.size for v in (x, y))):
                        raise ValueError(f"Point outside the initial image, or invalid mesh ID {mesh} {x} {y}")
                    print(mesh, float(x), float(y), file=stream)
        binary = toolchain.program(tmp / "render")
        textures(model.parent, refs, tmp)
        core = build(a, binary, Path(__file__).resolve().with_name("render.cpp"))
        env = toolchain.library_env(core)
        cmd = [binary, model, group, str(index), str(size), str(a.fps), str(frames), str(at)]
        cmd.extend([str(expr), str(switch), group2, str(index2)])
        if a.physics:
            cmd.append("--physics")
        cmd.extend(f"{key}={value}" for key, value in keys.items())
        result = tmp / ("preview.png" if png else "preview.mp4")
        codec = ["-frames:v", "1", "-update", "1"] if png else [
            "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        encode = [toolchain.ffmpeg(), "-v", "error", "-f", "rawvideo", "-video_size", f"{size}x{size}",
                  "-pix_fmt", "rgb24", "-framerate", str(a.fps), "-i", "pipe:0",
                  "-vf", f"scale={a.size}:{a.size}:flags=lanczos", *codec, result]
        with subprocess.Popen(cmd, cwd=tmp, env=env, stdout=subprocess.PIPE) as proc:
            try:
                status = subprocess.run(encode, stdin=proc.stdout).returncode
            finally:
                proc.stdout.close()
            if proc.wait() or status or not result.is_file() or not result.stat().st_size:
                raise ValueError("The preview failed. Check the SDK and ffmpeg diagnostics")
        if a.layers:
            table = csv.writer(sys.stdout, lineterminator="\n")
            table.writerow(["frame", "seconds", "mesh", "texture", "render_order", "opacity"])
            frame = 0
            with (tmp / "layers").open(encoding="utf-8") as trace:
                for line in trace:
                    if line == "\n":
                        frame += 1
                        continue
                    tex, order, alpha, mesh = line.rstrip("\n").split(" ", 3)
                    table.writerow([frame, round(at+frame/a.fps, 7), mesh, tex, order, alpha])
            if frame != frames:
                raise ValueError("The drawing list is incomplete")
        if a.point:
            if point_weights is not None:
                rows = [list(map(float, row.split())) for row in (tmp / "point_weights").read_text().splitlines()]
                if len(rows) != frames or any(len(row) != len(a.point) for row in rows):
                    raise ValueError("The composite contribution of the tracking points is incomplete")
                point_weights.extend(rows)
            with (tmp / "trace").open() as trace:
                table = csv.writer(sys.stdout, lineterminator="\n")
                table.writerow(["frame", "seconds", "point", "mesh", "x", "y", "opacity"])
                for frame in range(frames):
                    for i, (mesh, _, _) in enumerate(a.point):
                        x, y, alpha = map(float, trace.readline().split())
                        table.writerow([frame, round(at+frame/a.fps, 7), i+1, mesh, x, y, alpha])
        if coverage is not None:
            raw = tmp / "coverage.gray"
            if raw.stat().st_size != a.size*a.size*frames:
                raise ValueError("Invalid pixel count of the composite alpha")
            packed = tmp / "coverage.gray.gz"
            with raw.open("rb") as src, gzip.GzipFile(str(packed), "wb", compresslevel=3, mtime=0) as dst:
                shutil.copyfileobj(src, dst, 1<<20)
            toolchain.publish_temp(packed, coverage)
        toolchain.publish_temp(result, a.out)
    print(f"{a.out}  {a.size}×{a.size}  {frames} frames", file=sys.stderr if a.point or a.layers else sys.stdout)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help="Extracted .model3.json")
    parser.add_argument("--sdk", type=Path, default=toolchain.sdk(), help="Root of the Cubism Native SDK (default: the one setup found)")
    parser.add_argument("--core", type=Path, default=toolchain.core(), help="The matching Core library (default: the one setup picked)")
    parser.add_argument("--objects", type=Path, help="Directory of existing Framework objects")
    parser.add_argument("--motion", help="Name (Type, Tag or file stem), group/name or File. Omit for the initial pose as a PNG")
    parser.add_argument("--then", nargs=2, metavar=("TAG", "SECONDS"), help="In an MP4, start the next motion at the given second")
    parser.add_argument("--expression", help="The full Name from Expressions. Holds one expression")
    parser.add_argument("--physics", action="store_true", help="Read FileReferences.Physics and apply physics from the start")
    parser.add_argument("--set", action="append", default=[], metavar="ID=VALUE", help="Override in every frame. Can be given several times")
    parser.add_argument("--post-default", action="append", metavar="ID", help="Return the given axes to their defaults after physics, then render. For diagnosis")
    parser.add_argument("--only", action="append", metavar="MESH", help="Render only the given meshes. Can be given several times")
    trace = parser.add_mutually_exclusive_group()
    trace.add_argument("--layers", action="store_true", help="Print what is drawn in each frame to standard output as CSV")
    trace.add_argument("--point", action="append", nargs=3, metavar=("MESH", "X", "Y"),
                        help="Track points on the initial PNG and print CSV to standard output. Can be given several times")
    parser.add_argument("--at", type=float, help="Time for the PNG, in seconds. Default 0")
    parser.add_argument("--out", type=Path, required=True, help="A new .mp4 or .png")
    parser.add_argument("--coverage", type=Path, help="Record the composite alpha in a new .gray.gz")
    parser.add_argument("--size", type=int, default=768, help="Side of the square in pixels")
    parser.add_argument("--fps", type=int, default=30)
    try:
        render(parser.parse_args())
    except subprocess.CalledProcessError as e:
        parser.error(f"{e.cmd[0]} failed (exit code {e.returncode})")
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as e:
        parser.error(str(e))
