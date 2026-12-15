#!/usr/bin/env python3
"""Render every hand shape of a built model with Cubism Native, and make check.png with the right and left hands side by side."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
import render_motion as render
from build_avatar import name, png
from rigpack import pieces
import toolchain


def pairs(arms):
    """Pair by drawing name. Missing counterparts stay on their own base hand."""
    signs = {s:{name:i for i,name in enumerate(arms[s]["variants"], 1)} for s in "RL"}
    names = [None, *dict.fromkeys([*signs["R"], *signs["L"]])]
    return [(name or "Base", {s:signs[s].get(name, 0) for s in "RL"}) for name in names]


def geometry(project, cfg):
    """From original coordinates, find crop boxes at the same scale for left and right on the SDK's square frame."""
    width, height = png(render.asset(project, cfg["source"]))
    span = max(width, height)
    layout = json.loads((project / "layout.json").read_text(encoding="utf-8"))
    arms = cfg["body"]["arms"]
    rows = pairs(arms)
    centers, boxes = {}, []
    expected = [set() for _ in rows]
    for side in "RL":
        arm = arms[side]
        x, y = arm["wrist"]
        reach = arm.get("width") or math.dist(arm["tip"], arm["wrist"]) * .35
        x0, y0, x1, y1 = x - reach, y - reach, x + reach, y + reach
        groups = pieces.groups_for_arm(arm, side)
        for index, (_, signs) in enumerate(rows):
            stem = groups[signs[side]]
            for mesh in pieces.drawings(stem):
                a, b, c, d = layout[mesh][:4]
                if not (0 <= a < c <= width and 0 <= b < d <= height):
                    raise ValueError("Invalid layer range: " + mesh)
                x0, y0, x1, y1 = min(x0, a), min(y0, b), max(x1, c), max(y1, d)
                expected[index].add("ArtMesh" + mesh)
        centers[side] = ((x0+x1+span-width)/2, (y0+y1+span-height)/2)
        boxes.extend((x1-x0, y1-y0))
    # The same conversion as render.cpp, which fits the original's long side to the center of the square. The box is fixed across every hand shape of both arms.
    fraction = min(1., 1.19 * max(boxes) / span)
    size = min(4096, max(1024, 2 * math.ceil(384 / fraction)))
    edge = min(size, 2 * math.ceil(fraction * size / 2))

    def crop(side):
        x, y = [min(size-edge, max(0, round(v*size/span-edge/2))) for v in centers[side]]
        return f"crop={edge}:{edge}:{x}:{y},scale=384:384:flags=lanczos"

    graph = f"split[r][l];[r]{crop('R')}[a];[l]{crop('L')}[b];[a][b]hstack"
    return rows, expected, size, graph


def render_pairs(args, tmp, project, cfg, art):
    model = render.asset(project, f"export/{art}.model3.json")
    refs = json.loads(model.read_text(encoding="utf-8-sig"))["FileReferences"]
    rows, expected, size, graph = geometry(project, cfg)
    arms = cfg["body"]["arms"]
    known = set.union(*expected)
    if len(known) != 6 * sum(1 + len(arm["variants"]) for arm in arms.values()):
        raise ValueError("Duplicate layer names among the left and right palms and 5 fingers")
    render.textures(model.parent, refs, tmp)
    binary = toolchain.program(tmp / "render")
    source = Path(render.__file__).resolve().with_name("render.cpp")
    core = render.build(args, binary, source)
    env = toolchain.library_env(core)
    cmd = [binary, model, "", "-1", str(size), "30", "1", "0", "-1", "-1", "", "-1"]
    if refs.get("Physics"):
        render.prepare_physics(model.parent, refs, tmp)
        cmd.append("--physics")
    layers = tmp / "layers"
    layers.touch()
    labels = []
    for index, (name, signs) in enumerate(rows):
        pair = [f"ParamSign{s}={signs[s]}" for s in "RL" if arms[s]["variants"]]
        label = f"{name}  R{signs['R']} L{signs['L']}"
        labels.append(label)
        ffmpeg = [toolchain.ffmpeg(), "-v", "error", "-f", "rawvideo", "-video_size", f"{size}x{size}",
                  "-pix_fmt", "rgb24", "-i", "pipe:0", "-filter_complex", graph,
                  "-frames:v", "1", "-update", "1", tmp / f"{index}.png"]
        with subprocess.Popen(cmd+pair, cwd=tmp, env=env, stdout=subprocess.PIPE) as proc:
            try:
                subprocess.run(ffmpeg, stdin=proc.stdout, check=True)
            finally:
                proc.stdout.close()
            if proc.wait():
                raise ValueError(f"SDK rendering failed {index} {label}")
        visible = set()
        for line in layers.read_text(encoding="utf-8").splitlines():
            if not line:
                continue
            _, _, alpha, mesh = line.split(" ", 3)
            if mesh in known:
                if not .999 <= float(alpha) <= 1:
                    raise ValueError(f"{label}: {mesh} has opacity {alpha}")
                visible.add(mesh)
        if visible != expected[index]:
            raise ValueError(f"{label}: the hand shape and what is shown do not match {sorted(visible ^ expected[index])}")
        print(f"{index:02d}  {label}  {len(visible)} meshes", flush=True)
    return labels


def sheet(art, labels, tmp, target):
    """Lay the left-right pairs out at 1:1 on one page, with labels in the margins.

    The pair images are copied pixel for pixel. The labels use Pillow's built-in font
    (only the look of the label letters depends on the font).
    """
    from PIL import Image, ImageDraw, ImageFont
    n = len(labels)
    page = Image.new("RGB", (1664, 164 + (n+1)//2 * 454), (255, 255, 255))
    draw = ImageDraw.Draw(page)
    rgb = lambda v: (v >> 16, (v >> 8) & 255, v & 255)

    def text(x, y, s, size, color, maxw):
        font = ImageFont.load_default(size)
        width = draw.textlength(s, font=font)
        if width > maxw:
            font = ImageFont.load_default(size * maxw / width)
        draw.text((x, y), s, font=font, fill=rgb(color), anchor="ls")

    ink, accent, sub = 0x2D203A, 0x894078, 0x655A72
    text(44, 67, f"{art}    /    Hand poses", 41, ink, 1010)
    text(44, 118, "ParamSignR and ParamSignL     /     0 = Base     /     Character's right and left", 23, sub, 1190)
    text(1290, 66, "Cubism Native SDK", 27, accent, 326)
    for i, label in enumerate(labels):
        x, y = 44 + (i % 2) * 804, 155 + (i // 2) * 454
        draw.rectangle([x, y, x + 771, y + 1], fill=rgb(0xDCCFE0))
        text(x, y + 36, f"{i:02d}", 26, accent, 50)
        text(x + 60, y + 36, label, 26, ink, 208)
        text(x + 291, y + 36, "RIGHT", 21, sub, 85)
        text(x + 399, y + 36, "LEFT", 21, sub, 85)
        with Image.open(tmp / f"{i}.png") as pair:
            if pair.size != (768, 384):
                raise ValueError(f"Unexpected pair image size {pair.size}")
            pair = pair.convert("RGB")
            page.paste(pair.crop((0, 0, 384, 384)), (x, y + 50))
            page.paste(pair.crop((384, 0, 768, 384)), (x + 388, y + 50))
    page.save(target)


def run(args):
    project = args.project.resolve(strict=True)
    cfg = json.loads((project / "project.json").read_text(encoding="utf-8-sig"))
    art = name(cfg.get("name", "Avatar"))
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out.resolve() / "check.png"
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"Will not overwrite an existing image {target}")
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        tmp = Path(folder)
        labels = render_pairs(args, tmp, project, cfg, art)
        sheet(art, labels, tmp, tmp / "check.png")
        toolchain.publish_temp(tmp / "check.png", target)
    print(f"{target}  {len(labels)} left-right pairs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="The build folder made by build_avatar.py")
    parser.add_argument("--out", type=Path, required=True, help="Output folder for check.png")
    parser.add_argument("--sdk", type=Path, default=toolchain.sdk(), help="Root of the Cubism Native SDK (default: the one setup found)")
    parser.add_argument("--core", type=Path, default=toolchain.core(), help="The matching Core library (default: the one setup picked)")
    parser.add_argument("--objects", type=Path, help="Existing Framework objects (optional)")
    try:
        run(parser.parse_args())
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
