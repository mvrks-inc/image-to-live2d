#!/usr/bin/env python3
"""Make a local, self-contained comparison from selected frames of short preview videos."""
import argparse
import base64
from collections import defaultdict
import json
import math
from pathlib import Path
import subprocess
import tempfile
import toolchain


def grab(path, numbers):
    if not path.is_file() or path.suffix.lower() not in {".mp4", ".mov", ".webm", ".mkv"}:
        raise ValueError(f"Give a short local video {path.name}")
    base = ["-v", "error", "-protocol_whitelist", "file,pipe"]
    frames = toolchain.frame_times(path, ("-protocol_whitelist", "file,pipe"))
    ordered = sorted(numbers)
    if ordered[-1] >= len(frames):
        raise ValueError(f"The last frame of {path.name} is F{len(frames)-1}")
    with tempfile.TemporaryDirectory() as work:
        select = "+".join(f"eq(n,{n})" for n in ordered)
        subprocess.run([toolchain.ffmpeg(), "-nostdin", *base, "-i", str(path), "-map", "0:v:0",
                        "-vf", f"select='{select}'", "-fps_mode", "passthrough", "-q:v", "2",
                        "-start_number", "0", "frame-%06d.jpg"], check=True, cwd=work)
        return {
            n: {"t": frames[n],
                "data": base64.b64encode((Path(work)/f"frame-{i:06d}.jpg").read_bytes()).decode("ascii")}
            for i, n in enumerate(ordered)
        }


def create(spec, dest):
    if dest.exists() or dest.suffix.lower() != ".html":
        raise ValueError("--out must be an unused .html file name")
    obj = json.loads(spec.read_text(encoding="utf-8-sig"))
    todo = defaultdict(set)
    paths = {}
    if not obj["cases"]:
        raise ValueError("cases needs scenes to compare")
    for case in obj["cases"]:
        path = (spec.parent / case.pop("video")).resolve(strict=True)
        case["name"] = path.name
        case["source"] = paths.setdefault(path, len(paths))
        values = case["frames"]
        if not isinstance(values, list) or not values or not all(type(x) is int and x >= 0
                for x in [*values, case["ref"], case["at"]]) or case["at"] not in values:
            raise ValueError("frames must be an array of 0-based frame numbers that includes at, with ref given")
        case["frames"] = sorted(set(values))
        box = case.get("focus", [0, 0, 1, 1])
        x, y, w, h = box
        if not all(math.isfinite(v) for v in box) or min(x,y) < 0 or min(w,h) <= 0 or max(x+w,y+h) > 1.000001:
            raise ValueError("focus must be [left, top, width, height] on screen, from 0 to 1")
        case["focus"] = box
        for key in ("label", "title", "seen", "cause", "fix"):
            if not isinstance(case[key], str) or not case[key].strip():
                raise ValueError(f"Fill in {key}")
        todo[path].update([case["ref"], *values])
    obj["images"] = [grab(p, todo[p]) for p in paths]
    template = Path(__file__).with_name("review.html.in").read_text(encoding="utf-8")
    payload = json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    with dest.open("x", encoding="utf-8") as out:
        out.write(template.replace("<!--REVIEW_DATA-->", payload, 1))
    print(f"{len(obj['cases'])} scenes, {sum(map(len,todo.values()))} frames → {dest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        create(args.spec, args.out)
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
