#!/usr/bin/env python3
"""Make a copy of a hand library whose skin and line colors match the hands of the original.

The builder already matches each pose to its own resting hand during splitting.
Use this sheet-wide adjustment for a different reference or to prepare a separate
library. Pass the result to equip_hands.py with --library and set match_hand_tone
to false on each arm that should keep the supplied colors.

  python hand_tone.py --source work/input/source.png --project work/input/project.json --out work/hands-lib
  python hand_tone.py --source work/input/source.png --box 196,780,312,940 --box 712,780,834,940 --out work/hands-lib

The hands of the original are found from body.arms.{L,R} (the square between wrist and tip) in project.json, or
given with --box (left, top, right, bottom in the original). Opaque pixels brighter than 150 count
as skin and darker than 110 as lines; the two colors are matched per channel and a third of each
material's own shading is kept. Look at the result next to the original before using it.
"""
import argparse
import json
import math
from pathlib import Path
import shutil

import numpy as np
from PIL import Image

DEFAULT = Path(__file__).resolve().parent.parent / "assets" / "hands"


def boxes_from_project(cfg, size):
    out = []
    for side in ("L", "R"):
        arm = cfg.get("body", {}).get("arms", {}).get(side)
        if not arm or "wrist" not in arm:
            continue
        (wx, wy), (tx, ty) = arm["wrist"], arm.get("tip", arm["wrist"])
        # The hand lies between the wrist and the fingertips; stay off the sleeve beyond the wrist
        cx, cy = (wx + tx) / 2, (wy + ty) / 2
        r = max(math.dist((tx, ty), (wx, wy)) / 2, (arm.get("width") or 0) / 2)
        x0, x1, y0, y1 = cx - r, cx + r, cy - r, cy + r
        out.append((max(0, int(x0)), max(0, int(y0)), min(size[0], int(x1)), min(size[1], int(y1))))
    return out


def tones(px):
    lum = px.mean(1)
    skin, line = px[lum > 150], px[lum < 110]
    if len(skin) < 20 or len(line) < 5:
        raise ValueError("Too few skin or line pixels to match. Give the hands of the original with --box")
    return line.mean(0), np.median(skin, 0)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", type=Path, required=True, help="The original picture")
    p.add_argument("--project", type=Path, help="project.json with body.arms (finds the hands)")
    p.add_argument("--box", action="append", default=[], help="A hand of the original: left,top,right,bottom. Can be given several times")
    p.add_argument("--library", type=Path, default=DEFAULT, help="The hand library to recolor (default: the bundled one)")
    p.add_argument("--out", type=Path, required=True, help="A new folder for the recolored library")
    a = p.parse_args()
    if a.out.exists():
        p.error(f"{a.out} exists. Give a new folder")
    src = np.asarray(Image.open(a.source).convert("RGBA")).astype(float)
    if a.box:
        boxes = [tuple(int(v) for v in b.split(",")) for b in a.box]
    elif a.project:
        boxes = boxes_from_project(json.loads(a.project.read_text(encoding="utf-8-sig")), (src.shape[1], src.shape[0]))
    else:
        p.error("Give --project or --box")
    if not boxes or any(len(b) != 4 or b[0] >= b[2] or b[1] >= b[3] for b in boxes):
        p.error("No usable hand area. Check --box or body.arms in project.json")
    ref = np.concatenate([src[y0:y1, x0:x1].reshape(-1, 4) for x0, y0, x1, y1 in boxes])
    lo_r, hi_r = tones(ref[ref[:, 3] > 250][:, :3])
    a.out.mkdir(parents=True)
    shutil.copy2(a.library / "poses.json", a.out / "poses.json")
    for name in ("hands.png", "signs.png"):
        img = np.asarray(Image.open(a.library / name).convert("RGBA")).astype(float)
        rgb, alpha = img[..., :3], img[..., 3]
        lo_h, hi_h = tones(rgb[alpha > 250])
        lum = rgb.mean(2, keepdims=True)
        t = np.clip((lum - lo_h.mean()) / (hi_h.mean() - lo_h.mean()), -0.5, 1.6)
        base = lo_r + t * (hi_r - lo_r)
        detail = (rgb - (lo_h + t * (hi_h - lo_h))) * 0.35
        img[..., :3] = np.where(alpha[..., None] > 0, np.clip(base + detail, 0, 255), rgb)
        Image.fromarray(img.astype(np.uint8), "RGBA").save(a.out / name)
        print(f"{name}: skin {hi_h.round().tolist()} -> {hi_r.round().tolist()}, lines {lo_h.round().tolist()} -> {lo_r.round().tolist()}")
    print(f"{a.out}  Pass it to equip_hands.py with --library {a.out}")


if __name__ == "__main__":
    main()
