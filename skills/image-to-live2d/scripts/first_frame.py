#!/usr/bin/env python3
"""Compare the original, the default display and the start of the video by eye. Needs Python 3.10+ and ffmpeg."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import toolchain


def record(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return {"file": path.name, "sha256": digest.hexdigest()}


def png(inputs, options, dest):
    cmd = [toolchain.ffmpeg(), "-nostdin", "-v", "error", "-xerror", "-n"]
    for path in inputs:
        cmd.extend(["-protocol_whitelist", "file", "-i", str(path.resolve())])
    subprocess.run([*cmd, *options, "-frames:v", "1", "-update", "1", str(dest)], check=True)
    if not dest.is_file() or not dest.stat().st_size:
        raise ValueError(f"Cannot extract {dest.name}. Check the frame number and the input.")


def compare(paths, dest):
    n = len(paths)
    graph = "".join(
        f"[{i}:v:0]format=rgba,scale=480:480:force_original_aspect_ratio=decrease,"
        f"pad=512:512:-1:-1:color=0xeeeeee,setsar=1[c{i}];" for i in range(n)
    )
    graph += "".join(f"[c{i}]" for i in range(n)) + f"hstack=inputs={n}[row];"
    graph += f"color=white:s={512*n}x512:d=1,format=rgb24[bg];[bg][row]overlay=format=rgb,format=rgb24"
    png(paths, ["-filter_complex", graph], dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "pose", "default", "video", "out"):
        parser.add_argument("--" + key, type=Path, required=key != "pose")
    parser.add_argument("--frame", type=int, help="An extra frame number to extract (0-based)")
    a = parser.parse_args()
    if a.frame is not None and a.frame < 0:
        parser.error("--frame must be an integer of 0 or more.")
    if a.out.exists() or a.out.is_symlink():
        parser.error("--out must be a directory that does not exist yet.")
    inputs = {k: getattr(a, k) for k in ("source", "pose", "default", "video") if getattr(a, k)}
    for path in inputs.values():
        if not path.is_file():
            parser.error(f"Local file not found. {path.name}")

    try:
        index = {"inputs": {k: record(p) for k, p in inputs.items()}}
        a.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=a.out.parent) as tmp:
            cols = {k: p for k, p in inputs.items() if k != "video"}
            frames = {"first": 0}
            if a.frame is not None:
                frames["extra"] = a.frame
            for key, number in frames.items():
                cols[key] = Path(tmp) / ("first.png" if key == "first" else f"frame_{number}.png")
                select = ["-vf", f"select=eq(n\\,{number})"] if number else []
                png([a.video], ["-map", "0:v:0", *select], cols[key])
            sheet = Path(tmp) / "compare.png"
            compare(list(cols.values()), sheet)
            index["columns"] = [
                {"role": k, "file": p.name, **({"frame": frames[k]} if k in frames else {})}
                for k, p in cols.items()
            ]
            index["outputs"] = [record(cols[k]) for k in frames] + [record(sheet)]
            (Path(tmp) / "index.json").write_text(
                json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            a.out.mkdir()
            for path in Path(tmp).iterdir():
                path.rename(a.out / path.name)
    except subprocess.CalledProcessError:
        parser.error("ffmpeg could not process it. Check the input files.")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("From the left: " + " → ".join(cols) + ". No automatic scoring. Check compare.png by eye.")


if __name__ == "__main__":
    main()
