#!/usr/bin/env python3
"""Make a standalone HTML file that compares AI pose references with given preview frames."""
import argparse
import base64
from collections import defaultdict
import json
import math
from pathlib import Path
import subprocess
import sys
import toolchain

sys.dont_write_bytecode = True
from review_frames import grab


def require(condition, message):
    if not condition:
        raise ValueError(message)


def box(values):
    require(isinstance(values, list) and len(values) == 4 and
            all(type(v) in (int, float) and math.isfinite(v) for v in values),
            "The display range must be 4 numbers [left, top, width, height]")
    x, y, w, h = values
    require(min(x, y) >= 0 and min(w, h) > 0 and max(x+w, y+h) <= 1.000001,
            "The display range must be 0 to 1 so that it fits on screen")
    return values


def strings(obj, *keys):
    for k in keys:
        require(isinstance(obj[k], str) and obj[k].strip(), f"Give a description in {k}")
    return {k: obj[k] for k in keys}


def sheet(path):
    require(path.is_file(), "Give the grid image file")
    raw = path.read_bytes()
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        kind = "png"
    elif raw.startswith(b"\xff\xd8\xff"):
        kind = "jpeg"
    else:
        raise ValueError(f"The grid must be a PNG or JPEG {path.name}")
    return f"data:image/{kind};base64," + base64.b64encode(raw).decode("ascii")


def frames(path, picks):
    require(path.is_file() and path.suffix.lower() in {".mp4", ".mov", ".webm", ".mkv"},
            "The preview must be a short local video")
    n = toolchain.frame_count(path, ("-protocol_whitelist", "file,pipe"))
    require(max(picks) < n, f"The last frame of {path.name} is F{n-1}")
    return grab(path, {i for p in picks for i in range(max(p-2, 0), min(p+3, n))})


def create(spec, dest):
    require(dest.suffix.lower() == ".html" and not dest.exists() and not dest.is_symlink(),
            "--out must be an unused .html file name")
    spec = spec.resolve(strict=True)
    src = json.loads(spec.read_text(encoding="utf-8-sig"))
    require(isinstance(src["cases"], list) and src["cases"], "cases needs at least one scene to compare")
    data = {k: src.get(k, "") for k in ("title", "intro", "footer")}
    require(all(isinstance(v, str) for v in data.values()), "title, intro and footer must be strings")
    data["cases"] = []
    sheets, videos, todo = {}, {}, defaultdict(set)
    for case in src["cases"]:
        cols, rows = case["cols"], case["rows"]
        require(all(type(i) is int and i > 0 for i in (cols, rows)), "cols and rows must be positive integers")
        grid = (spec.parent / case["grid"]).resolve(strict=True)
        video = (spec.parent / case["video"]).resolve(strict=True)
        item = dict(**strings(case, "label"), stages=[], cols=cols, rows=rows,
                    grid=sheets.setdefault(grid, len(sheets)), video=videos.setdefault(video, len(videos)),
                    grid_name=grid.name, video_name=video.name,
                    video_box=box(case.get("video_box", [0, 0, 1, 1])))
        require(isinstance(case["stages"], list) and case["stages"], "stages needs at least one pose")
        for step in case["stages"]:
            cell, frame = step["cell"], step["frame"]
            require(type(cell) is int and 1 <= cell <= cols*rows, f"cell must be an integer from 1 to {cols*rows}")
            require(type(frame) is int and frame >= 0, "frame must be an integer of 0 or more")
            row, col = divmod(cell-1, cols)
            rect = box(step.get("box", [col/cols, row/rows, 1/cols, 1/rows]))
            item["stages"].append(dict(**strings(step, "label", "seen", "fix"),
                                       cell=cell, frame=frame, box=rect))
            todo[video].add(frame)
        initial = case.get("initial_cell", item["stages"][0]["cell"])
        cells = [s["cell"] for s in item["stages"]]
        require(type(initial) is int and initial in cells, "initial_cell must be a cell in stages")
        item["start"] = cells.index(initial)
        data["cases"].append(item)
    data["sheets"] = [sheet(p) for p in sheets]
    data["videos"] = [frames(p, todo[p]) for p in videos]
    template = Path(__file__).with_name("compare_grid.html.in").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    with dest.open("x", encoding="utf-8") as out:
        out.write(template.replace("<!--GRID_DATA-->", payload.replace("<", r"\u003c"), 1))
    print(f"{len(sheets)} reference sheets, {len(videos)} previews, "
          f"{sum(len(c['stages']) for c in data['cases'])} poses → {dest}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("spec", type=Path, help="JSON describing the poses to compare")
    cli.add_argument("--out", required=True, type=Path, help="A new HTML file")
    args = cli.parse_args()
    try:
        create(args.spec, args.out)
    except (KeyError, TypeError, ValueError, OverflowError, OSError, subprocess.CalledProcessError) as exc:
        cli.error(str(exc))
