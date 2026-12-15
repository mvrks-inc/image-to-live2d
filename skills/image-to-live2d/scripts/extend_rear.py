"""Extend visible hair texture into the opaque area behind the shoulders."""
import argparse
import json
from math import isfinite
from pathlib import Path
import shutil
import subprocess
import tempfile

from build_avatar import name
from rigpack import limb
import toolchain


def plan(project, available):
    body = project["body"]
    neck = body["neck"]
    roles = project["hair_roles"]
    order = project["order"]
    cloth = [body.get("trunk", "Body"), neck.get("layer", "Neck")]
    cloth.extend(limb.layers(arm, side)[0] for side, arm in body.get("arms", {}).items())
    cloth = [k for k in cloth if k in order and k in available]
    if not cloth:
        raise ValueError("Provide the split torso, neck or shoulder layers")
    # Only paint under layers that actually cover the hair in draw order.
    limit = min(order.index(k) for k in cloth)
    rear = [k for k in order[:limit] if roles.get(k) == "rear" and k in available]
    if not rear:
        raise ValueError("Place classified rear hair behind the torso and shoulders")
    occluders = [project["features"]["skin"]]
    occluders.extend(k for k in roles if k not in rear)
    cover = [k for k in occluders if k in available and k not in cloth]
    if not cover or occluders[0] not in cover:
        raise ValueError("Provide the split face layer")
    frame = [*neck["jaw"], *body["head"][2:]]
    if len(frame) != 4 or any(type(x) not in (int, float) or not isfinite(x) for x in frame):
        raise ValueError("Measure the jaw position and head bounds on the canvas")
    return [*map(str, frame), str(len(cloth)), str(len(cover)), *map(name, cloth+cover+rear)]


def extend(project, parts, out):
    cfg = json.loads(project.read_text(encoding="utf-8"))
    source = (project.parent/cfg["source"]).resolve(strict=True)
    root = parts.resolve(strict=True)
    dest = out.resolve()
    if dest.exists() or out.is_symlink() or root in dest.parents:
        raise ValueError("Choose a new folder outside the input layers")
    files = [p for p in root.glob("*.png") if p.is_file() and not p.is_symlink()]
    args = plan(cfg, {p.stem for p in files})
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        work = Path(folder)
        temp = work/"parts"
        temp.mkdir()
        for path in files:
            shutil.copyfile(path, temp/path.name)
        exe = toolchain.program(work/"extend")
        subprocess.run([*toolchain.cxx(), "-std=c++17", "-O2", Path(__file__).resolve().with_suffix(".cpp"),
                        "-o", exe, *toolchain.native_flags("libpng")], check=True)
        subprocess.run([exe, source, temp, *args], check=True)
        dest.mkdir()
        for path in temp.glob("*.png"):
            toolchain.publish_temp(path, dest/path.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--parts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        extend(args.project, args.parts, args.out)
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
