#!/usr/bin/env python3
"""Check each mesh's drawing, texture, draw order and opacity in the --layers CSV."""

import argparse
import csv
import sys
from itertools import groupby


def ranges(frames):
    """Group consecutive frame numbers."""
    for _, group in groupby(enumerate(frames), key=lambda pair: pair[1] - pair[0]):
        values = [frame for _, frame in group]
        yield str(values[0]) if len(values) == 1 else f"{values[0]}-{values[-1]}"


def check(stream, frames, meshes):
    rows = csv.DictReader(stream, strict=True)
    required = {"frame", "mesh", "texture", "render_order", "opacity"}
    headers = rows.fieldnames or []
    if any(headers.count(key) != 1 for key in required):
        raise ValueError("Required columns are missing or duplicated. The required columns are " + ", ".join(sorted(required)))

    records = {name: {} for name in meshes}
    for row in rows:
        if None in row or any(not row[key] for key in required):
            raise ValueError(f"CSV line {rows.line_num}: invalid number of columns or values")
        try:
            frame = int(row["frame"])
        except ValueError as exc:
            raise ValueError(f"CSV line {rows.line_num}: frame={row['frame']!r} is not an integer") from exc
        name = row["mesh"]
        where = f"{name} frame={frame}"
        if not 0 <= frame < frames:
            yield f"{where} is outside the checked range 0-{frames - 1}"
        elif name in records:
            if frame in records[name]:
                yield f"{where} is duplicated"
                continue
            try:
                records[name][frame] = int(row["texture"]), int(row["render_order"])
                opacity = float(row["opacity"])
            except ValueError as exc:
                raise ValueError(f"CSV line {rows.line_num} {where}: invalid number. {exc}") from exc
            if opacity != 1.0:
                yield f"{where} opacity={row['opacity']} (expected 1)"

    for name, values in records.items():
        missing = ", ".join(ranges(f for f in range(frames) if f not in values))
        if missing:
            yield f"{name} is missing from the drawn meshes at frame={missing}"
        if values:
            first = min(values)
            for frame, pair in values.items():
                for key, actual, expected in zip(("texture", "render_order"), pair, values[first]):
                    if actual != expected:
                        yield f"{name} frame={frame} {key}={actual} ({expected} at frame={first})"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path", metavar="CSV", help="The output file of --layers")
    parser.add_argument("--frames", required=True, type=int, help="The expected total number of frames. The first is 0")
    parser.add_argument("--mesh", required=True, nargs="+", help="The mesh IDs to check")
    args = parser.parse_args()
    if args.frames < 1:
        parser.error("--frames must be a positive integer")

    failed = False
    try:
        with open(args.csv_path, encoding="utf-8-sig", newline="") as stream:
            for issue in check(stream, args.frames, args.mesh):
                print(f"NG  {issue}", file=sys.stderr)
                failed = True
    except (ValueError, csv.Error, OSError) as exc:
        parser.error(f"Failed to read {args.csv_path}. {exc}")
    if failed:
        return 1
    print(f"OK  drawn in all {args.frames} frames, texture and render_order constant, opacity=1  "
          + ", ".join(dict.fromkeys(args.mesh)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
