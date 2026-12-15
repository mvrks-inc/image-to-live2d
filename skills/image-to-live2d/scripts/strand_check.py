#!/usr/bin/env python3
"""Render the whole motion and the hair curves alone with Cubism, and examine the visible change."""

import argparse
from contextlib import redirect_stdout
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from inspect_axes import asset, inspect, require
from make_motion import read
from render_motion import motion
import toolchain


PREFIXES = ("ParamHair", "ParamEnd", "ParamTuft", "ParamTemple", "ParamCurlEnd",
            "ParamBangs", "ParamFringe", "ParamAhoge", "ParamPonytail", "ParamStrand")
EXTRA = {"ParamArc", "ParamSwish", "ParamGust"}


def measure(path, size, expected):
    # Keep the first frame as reference. Compare decoded luma before stacking.
    graph = ("[0:v]format=gray,split[all][ref];[ref]trim=end_frame=1[first];"
             "[all][first]blend=all_mode=difference:repeatlast=1")
    command = [toolchain.ffmpeg(), "-v", "error", "-i", path, "-filter_complex", graph,
               "-an", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"]
    pixels = size * size
    threshold = bytes(int(i >= 16) for i in range(256))
    changed = []
    with subprocess.Popen(command, stdout=subprocess.PIPE) as proc:
        try:
            while frame := proc.stdout.read(pixels):
                require(len(frame) == pixels, "The difference images are cut off partway")
                changed.append(frame.translate(threshold).count(1))
        finally:
            proc.stdout.close()
        require(proc.wait() == 0 and len(changed) == expected, "The number of difference frames does not match the rendering settings")
    peak = max(changed)
    return dict(peak_pixels=peak, peak_percent=100*peak/pixels, peak_frame=changed.index(peak),
                frames_with_change=sum(n > 0 for n in changed), changed_pixels=changed)


def check(a, tmp):
    model = a.model.resolve(strict=True)
    refs = read(model)["FileReferences"]
    group, index, duration = motion(model.parent, refs, a.motion)
    clip = refs["Motions"][group][index]["File"]
    curves = read(asset(model.parent, clip))["Curves"]
    require(all(c["Target"] == "Parameter" for c in curves),
            "Cannot separate the hair curves. The motion has curves other than Parameter")
    ids = {c["Id"] for c in curves}
    require(ids, "The motion has no curves")
    outputs = set()
    if refs.get("Physics"):
        settings = read(asset(model.parent, refs["Physics"]))["PhysicsSettings"]
        outputs = {o["Destination"]["Id"] for s in settings for o in s["Output"]}
    elif a.physics:
        raise ValueError("--physics needs FileReferences.Physics in the model")
    with redirect_stdout(io.StringIO()):
        axes = inspect(argparse.Namespace(model=model, core=a.core, all_vertices=True, id=None))["axes"]
    defaults = {k: v["default"] for k, v in axes.items()}
    missing = (ids | outputs | set(a.id or [])) - defaults.keys()
    require(not missing, f"IDs not in the model: {sorted(missing)}")
    selected = set(a.id) if a.id else {i for i in defaults if i.startswith(PREFIXES) or i in EXTRA}
    hair = ids & selected
    locks = [flag for i in sorted(ids-hair) for flag in ("--set", f"{i}={defaults[i]}")]
    render = [sys.executable, Path(__file__).with_name("render_motion.py"), model,
              "--sdk", a.sdk, "--core", a.core, "--motion", a.motion,
              "--size", str(a.size), "--fps", str(a.fps)]
    if a.objects:
        render += ["--objects", a.objects]
    full, isolated = tmp / "full.mp4", tmp / "hair.mp4"
    subprocess.run([*render, *(["--physics"] if a.physics else []), "--out", full], check=True)
    subprocess.run([*render, *locks, "--out", isolated], check=True)
    frames = math.ceil(duration*a.fps - 1e-8)
    stats = measure(isolated, a.size, frames)
    graph = "[0:v]pad=iw+8:ih:0:0:color=0x293046[left];[left][1:v]hstack=shortest=1"
    subprocess.run([toolchain.ffmpeg(), "-v", "error", "-n", "-i", full, "-i", isolated,
                    "-filter_complex", graph, "-an", "-c:v", "libx264", "-crf", "15",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp / "compare.mp4"], check=True)
    if not hair:
        reason = "needs checking: there are no hair curves. Check custom IDs and physics outputs"
    elif frames < 2:
        reason = "needs checking: only 1 frame, so it cannot be compared"
    elif not stats["peak_pixels"]:
        reason = "needs checking: with the hair curves alone it may look still"
    else:
        reason = "changes found: check by eye the direction, lag and return of the hair tips and overlaps with the face"
    report = dict(model=model.name, motion=clip, seconds=duration, fps=a.fps, size=a.size, frames=frames,
                  physics_left=a.physics, physics_right=False, curve_ids=sorted(ids),
                  hair_axes=sorted(selected), hair_curves=sorted(hair), physics_outputs=sorted(outputs),
                  hair_physics_outputs=sorted(selected & outputs), shared_outputs=sorted(hair & outputs),
                  fixed_defaults={i: defaults[i] for i in sorted(ids-hair)},
                  luma_threshold=16, **stats, review=reason)
    (tmp / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
                                     + "\n", encoding="utf-8")
    text = "\n".join([
        f"{model.name}  {clip}  {frames} frames  {a.fps} fps",
        f"left: the whole motion (physics {'on' if a.physics else 'off'})  right: hair curves only (physics off)",
        "candidate hair axes: " + (", ".join(sorted(selected)) or "none"),
        "hair curves: " + (", ".join(sorted(hair)) or "none"),
        "candidate hair physics outputs: " + (", ".join(sorted(selected & outputs)) or "none"),
        "in both curves and physics outputs: " + (", ".join(sorted(hair & outputs)) or "none"),
        f"frame with the largest difference from the first on the right: F{stats['peak_frame']} ({stats['peak_frame']/a.fps:.3f} s)",
        f"luminance difference of 16 or more: {stats['peak_pixels']} pixels ({stats['peak_percent']:.5f}% of the screen)",
        reason,
        "The difference also includes compression and the deformation of other parts. It does not judge whether the hair looks natural.",
    ])
    (tmp / "report.txt").write_text(text + "\n", encoding="utf-8")
    a.out.mkdir()
    for path in tmp.iterdir():
        toolchain.publish_temp(path, a.out / path.name)
    print(text)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("model", type=Path)
    p.add_argument("--sdk", type=Path, default=toolchain.sdk())
    p.add_argument("--core", type=Path, default=toolchain.core())
    p.add_argument("--objects", type=Path)
    p.add_argument("--motion", required=True, help="Type, group/Type or File")
    p.add_argument("--physics", action="store_true", help="Turn on physics only for the whole motion on the left")
    p.add_argument("--id", action="append", help="Give hair IDs explicitly, replacing the automatic selection. Can be given several times")
    p.add_argument("--size", type=int, default=768)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--out", type=Path, required=True, help="A new folder")
    a = p.parse_args()
    try:
        require(a.sdk and a.core, "Set up the SDK (scripts/setup.sh) or give --sdk and --core")
        require(not a.out.exists() and not a.out.is_symlink(), "Give an unused output")
        with tempfile.TemporaryDirectory(prefix=".strand-", dir=a.out.parent) as temp:
            check(a, Path(temp).resolve())
    except (OSError, TypeError, ValueError, AttributeError, KeyError, OverflowError,
            subprocess.SubprocessError) as error:
        p.error(str(error))


if __name__ == "__main__":
    main()
