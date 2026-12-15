#!/usr/bin/env python3
"""Inspect full-body preview edges, moving temples and isolated finger layers."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import zlib
import toolchain

from rigpack.timeline import timeline_rows

# The neutral matte used by render.cpp, before video encoding.
MATTE = 244
EDGES = ("top", "bottom", "left", "right")
DIGITS = ("Thumb", "Index", "Middle", "Ring", "Little")


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows(path, delimiter=","):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=delimiter))


def require(test, message):
    if not test:
        raise ValueError(message)


def video(run):
    review = run / "review"
    meta = load(review / "index.json")
    size = int(meta["size"])
    with (review / "timeline.tsv").open(encoding="utf-8-sig", newline="") as stream:
        clips = list(timeline_rows(stream))
    require(64 <= size <= 4096 and clips, "Invalid preview size or sections")
    total = 0
    for clip in clips:
        require(re.fullmatch(r"clips/[0-9]+\.mp4", clip["clip"]), "Check the preview references")
        if clip["Type"] == "shake_head" and "coverage" in meta:
            clip["alpha_sha256"] = meta["coverage"][Path(clip["clip"]).stem+".gray.gz"]
        require(int(clip["start_frame"]) == total and int(clip["frames"]) > 0, "The preview sections are not continuous")
        total += int(clip["frames"])
    require(total == meta["frames"], "The frame counts of the preview and the index do not match")
    return review, size, clips


def decode(path, filters, fmt, length, count):
    cmd = [toolchain.ffmpeg(), "-nostdin", "-v", "error", "-xerror", "-i", str(path.resolve()),
           "-filter_complex", filters, "-pix_fmt", fmt, "-f", "rawvideo", "pipe:1"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        try:
            for frame in range(count):
                data = proc.stdout.read(length)
                require(len(data) == length, f"{path.name} F{frame}: not enough pixels")
                yield data
            require(not proc.stdout.read(1), path.name + ": the size or frame count does not match")
            require(proc.wait() == 0, path.name + ": cannot be decoded")
        finally:
            proc.stdout.close()


def frame_edges(run):
    review, size, clips = video(run)
    require(not load(run / "build/project.json")["body"].get("cropped"),
            "The whole-body margins cannot be judged for a deliberately cropped model")
    band = max(2, round(size / 30))
    # Put each outer edge first, then move inwards by one row at a time.
    filters = (f"format=gray,split=4[t][b][l][r];"
               f"[t]crop=iw:{band}:0:0[T];[b]crop=iw:{band}:0:ih-{band},vflip[B];"
               f"[l]crop={band}:ih:0:0,transpose=clock[L];"
               f"[r]crop={band}:ih:iw-{band}:0,transpose=cclock[R];"
               "[T][B][L][R]vstack=inputs=4")
    n = size * band
    lut = bytes(int(abs(v-MATTE) >= 32) for v in range(256))
    margins = dict.fromkeys(EDGES, band)
    hits, failures = [], []
    total = 0
    for clip in clips:
        path = review / clip["clip"]
        frames = int(clip["frames"])
        for frame, raw in enumerate(decode(path, filters, "gray", n*4, frames)):
            total += 1
            mask = raw.translate(lut)
            for i, edge in enumerate(EDGES):
                start = i*n
                pos = mask.find(b"\x01", start, start+n)
                if pos < 0:
                    continue
                margins[edge] = min(margins[edge], (pos-start)//size)
                if pos < start + size and mask.find(b"\x01\x01", start, start+size) >= 0:
                    hits.append(dict(clip=clip["clip"], motion=clip["Type"], frame=frame,
                                     edge=edge, pixels=mask.count(b"\x01", start, start+size)))
    for edge in EDGES:
        events = [e for e in hits if e["edge"] == edge]
        if events:
            first = events[0]
            failures.append(f"{edge} contact in {len(events)} frames, first at {first['clip']} F{first['frame']}")
    return dict(frames=total, margin_cap_px=band, min_margin_px=margins, hits=hits), failures


def islands(points):
    """8-connected components in image coordinates, including diagonal cuts."""
    pool = set(points)
    while pool:
        queue = [pool.pop()]
        for x, y in queue:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    p = (x+dx, y+dy)
                    if p in pool:
                        pool.remove(p)
                        queue.append(p)
        yield queue


def bounds(group):
    x, y = zip(*group)
    return [min(x), min(y), max(x)+1, max(y)+1]


def distance(point, finger):
    """Distance to the nearest segment, measured in this finger's radii."""
    chain = [finger["root"], *finger.get("joints", []), finger["tip"]]
    best = math.inf
    for a, b in zip(chain, chain[1:]):
        vx, vy = b[0]-a[0], b[1]-a[1]
        dx, dy = point[0]-a[0], point[1]-a[1]
        t = min(1, max(0, (dx*vx+dy*vy) / (vx*vx+vy*vy or 1)))
        best = min(best, math.hypot(dx-t*vx, dy-t*vy))
    return best / finger["radius"]


def fragments(pixels, name, fingers):
    own = fingers[name]
    outside = [(x, y) for x, y in pixels if distance((x+.5, y+.5), own) > 1.5]
    for other, f in fingers.items():
        if other == name:
            continue
        r = f["radius"]
        near = [(x, y) for x, y in outside
                if math.dist((x+.5, y+.5), f["root"]) > 2*r
                and distance((x+.5, y+.5), f) < 1.15]
        for group in islands(near):
            box = bounds(group)
            if len(group) >= max(5, .6*r*r) and math.dist(box[:2], box[2:]) >= 2*r:
                yield dict(finger=name, neighbor=other, pixels=len(group), box=box)


def finger_fragments(run):
    build = run / "build"
    arms = load(build / "project.json")["body"]["arms"]
    w, h = load(run / "review/markers.json")["canvas"]
    require(min(w, h) > 0 and w*h <= 17000000, "Invalid canvas size")
    hits, counts, failures = [], {}, []
    for side in ("L", "R"):
        arm = arms[side]
        base = arm.get("layers", {}).get("hand", "Hand"+side)
        require(re.fullmatch("[A-Za-z][A-Za-z0-9_]*", base), "Invalid hand layer name")
        fingers = arm["fingers"]
        require(set(fingers) == set(DIGITS), side + ": the 5 fingers of the normal hand must be measured")
        for name, finger in fingers.items():
            r = finger["radius"]
            require(r >= 1 and math.dist(finger["root"], finger["tip"]) > 2*r,
                    side + name + ": the finger length or resolution is not enough")
        for name in DIGITS:
            layer = base + name
            path = build / "parts" / (layer + ".png")
            with path.open("rb") as f:
                require(f.read(24)[16:] == struct.pack(">II", w, h), layer + ": the PNG size does not match")
            alpha, = decode(path, "format=rgba,alphaextract", "gray", w*h, 1)
            mask = alpha.translate(bytes(int(a >= 128) for a in range(256)))
            require(0 < mask.count(1) < w*h/2, layer + ": check the transparent PNG of the normal hand")
            pixels = [divmod(m.start(), w)[::-1] for m in re.finditer(b"\x01", mask)]
            counts[layer] = len(pixels)
            finger = fingers[name]
            require(any(math.dist((x+.5, y+.5), finger["tip"]) <= 1.5*finger["radius"]
                        for x,y in pixels), layer + ": the fingertips do not match the measurements")
            require(any(all(distance(p, other) > 1.5 for key, other in fingers.items() if key != name)
                        for p in [*finger.get("joints", []), finger["tip"]]),
                    layer + ": the measurements overlap other fingers, so the finger areas cannot be told apart")
            for event in fragments(pixels, name, fingers):
                hits.append(dict(side=side, layer=layer, **event))
                failures.append(f"{layer} has a candidate fragment of {event['neighbor']}, {event['pixels']}px")
    return dict(opaque_pixels=counts, hits=hits), failures


def point_tracks(review, clip, markers, names):
    path = review / "tracks" / (Path(clip["clip"]).stem + ".csv")
    keys = {markers["points"].index(k)+1:k for k in names}
    n = int(clip["frames"])
    track = {k:{} for k in names}
    for item in rows(path):
        key = keys.get(int(item["point"]))
        if key:
            t = int(item["frame"])
            require(t not in track[key] and float(item["opacity"]) > .5, key + ": invalid tracking record")
            track[key][t] = float(item["x"]), float(item["y"])
    require(all(set(m) == set(range(n)) for m in track.values()), "Tracking point records are missing")
    return track


def movement(review, clip, markers):
    track = point_tracks(review, clip, markers, ("jaw","throat"))
    jaw = track["jaw"]
    dx = [jaw[t][0]-track["throat"][t][0] for t in range(len(jaw))]
    return [(x, y, dx[t]-dx[0]) for t, (x, y) in sorted(jaw.items())]


def coverage_frames(path, size, count, digest=None):
    if digest is not None:
        sha = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda:stream.read(1<<20), b""):
                sha.update(block)
        require(sha.hexdigest() == digest, "The preview's composite alpha does not match the index")
    with gzip.open(path, "rb") as stream:
        for t in range(count):
            frame = stream.read(size*size)
            require(len(frame) == size*size, f"F{t}: not enough pixels in the composite alpha")
            yield frame
        require(not stream.read(1), "The composite alpha has more pixels than the preview")


def patches(raw, rect, x, y, width, sign, alpha=False):
    """Find matte-like islands close to the temporal corner, excluding open background."""
    x0, y0, stride, _ = rect
    r = round(width*.5)
    cx, cy = round(x), round(y)
    bright = {}
    for j in range(cy-r, cy+r+1):
        for i in range(cx-r, cx+r+1):
            offset = (j-y0)*stride + i-x0
            if alpha:
                if raw[offset] < 144:
                    bright[i,j] = raw[offset] < 96
                continue
            start = offset*3
            rgb = raw[start:start+3]
            lo, hi = min(rgb), max(rgb)
            if lo >= MATTE-32 and hi-lo <= 32 and abs(sum(rgb)/3-MATTE) <= 24:
                bright[i,j] = lo >= MATTE-14 and hi-lo <= 22
    if len(bright) > .5*(2*r+1)**2:
        if alpha:
            raise ValueError("Most of the area near the eye corners is transparent. Check the face position and the tracking points")
        raise ValueError("Over half of the area near the eye corners is close to the background color, so gaps cannot be told apart")
    for group in islands(bright):
        if len(group) < max(3, .004*width*width) or not any(bright[p] for p in group):
            continue
        if any(abs(i-cx) == r or abs(j-cy) == r for i,j in group):
            continue
        u = (sum(i for i,j in group)/len(group)-x)*sign/width
        v = (sum(j for i,j in group)/len(group)-y)/width
        if -.14 <= u <= .35 and abs(v) <= .4:
            yield (u, v), dict(pixels=len(group), box=bounds(group))


def temple_gaps(run):
    review, size, clips = video(run)
    turns = [c for c in clips if c["Type"] == "shake_head"]
    require(len(turns) == 1, "Prepare one section of head-shake preview")
    clip = turns[0]
    markers = load(review / "markers.json")
    path = review / "coverage" / (Path(clip.get("clip","")).stem+".gray.gz")
    alpha = path.is_file()
    require(alpha or "alpha_sha256" not in clip, "The composite alpha recorded in the preview is missing")
    eye_ids = {f"eye{s}{k}" for s in "LR" for k in (0,1)}
    eye_track = None
    if eye_ids.intersection(markers["points"]):
        require(eye_ids <= set(markers["points"]), "Tracking points of the left and right eye corners are missing")
        eye_track = point_tracks(review, clip, markers, eye_ids)
    scale = size / max(markers["canvas"])
    project = load(run / "build/project.json")
    eyes = project["features"]["eyes"]
    track = movement(review, clip, markers)
    _, jx, jy = markers["values"][markers["points"].index("jaw")]
    centers = {k:sum(a for a,b in eyes[k]["corners"])/2 for k in ("L","R")}
    require(centers["L"] != centers["R"], "Cannot tell the left and right eyes apart")
    windows = {}
    ranges = []
    for side in centers:
        sign = 1 if centers[side] > min(centers.values()) else -1
        corners = eyes[side]["corners"]
        ex, ey = max(corners, key=lambda p:p[0]*sign)
        width = math.dist(*corners)*scale
        require(width >= 12, f"{side}: the eye width is under 12px. Make the preview larger")
        if eye_track:
            outer = eye_track[f"eye{side}{int(sign>0)}"]
            inner = eye_track[f"eye{side}{int(sign<0)}"]
            require(all(math.dist(outer[t], inner[t]) >= 4 for t in outer), "The eye width after deformation is too small")
            frames = [(*outer[t], -sign*shift/width) for t,(_,_,shift) in enumerate(track)]
        else:
            frames = [(x+(ex-jx)*scale, y+(ey-jy)*scale, -sign*shift/width) for x,y,shift in track]
        if not alpha:
            require(any(min(a[2], b[2]) >= .1 for a,b in zip(frames, frames[1:])),
                    f"The head shake on the {side} side is too short or small to judge exposure over 2 consecutive frames")
        windows[side] = (sign, width, frames)
        r = round(width*.5)
        for x,y,_ in frames:
            ranges.extend([(round(x)-r, round(y)-r), (round(x)+r, round(y)+r)])
    x0,y0,x1,y1 = bounds(ranges)
    require(min(x0,y0) >= 0 and max(x1,y1) <= size, "The eye-corner check area is off screen")
    rect = x0,y0,x1-x0,y1-y0
    filters = f"format=rgb24,crop={rect[2]}:{rect[3]}:{x0}:{y0}"
    base, candidates = {}, {"L":{}, "R":{}}
    if alpha:
        rect = 0,0,size,size
        stream = coverage_frames(path, size, len(track), clip.get("alpha_sha256"))
    else:
        stream = decode(review/clip["clip"], filters, "rgb24", rect[2]*rect[3]*3, len(track))
    for t,raw in enumerate(stream):
        for side,(sign,width,frames) in windows.items():
            x,y,turn = frames[t]
            if t == 0:
                base[side] = [p for p,_ in patches(raw, rect, x,y,width,sign,alpha)]
            elif alpha or turn >= .1:
                for pos, event in patches(raw, rect, x,y,width,sign,alpha):
                    if all(math.dist(pos,p) > .16 for p in base[side]):
                        candidates[side].setdefault(t, []).append((pos,event))
    hits, failures = [], []
    for side, by_frame in candidates.items():
        for t, patches_here in by_frame.items():
            for pos, event in patches_here:
                if any(math.dist(pos,p) <= .22 for s in (t-1,t+1) for p,_ in by_frame.get(s, [])):
                    hits.append(dict(side=side, frame=t, **event))
        frames = sorted({e["frame"] for e in hits if e["side"] == side})
        if frames:
            failures.append(f"{side} eye corner: candidate background gaps in {len(frames)} frames, first at {clip['clip']} F{frames[0]}")
    tested = {s:sum(alpha or turn >= .1 for x,y,turn in frames[1:]) for s,(_,_,frames) in windows.items()}
    return dict(clip=clip["clip"], frames=len(track), tested_frames=tested, hits=hits,
                source="alpha" if alpha else "rgb", tracking="eye" if eye_track else "jaw"), failures


def inspect(run: Path):
    checks, failures = {}, []
    for check in (frame_edges, temple_gaps, finger_fragments):
        key = check.__name__
        try:
            details, errors = check(Path(run))
            status = "fail" if errors else "pass"
        except (OSError, ValueError, LookupError, ArithmeticError, TypeError, AttributeError,
                csv.Error, struct.error, subprocess.SubprocessError, EOFError, zlib.error) as exc:
            details, errors, status = {}, [f"Cannot judge: {exc}"], "unverified"
        checks[key] = dict(status=status, **details)
        if errors:
            checks[key]["issues"] = errors
            failures.extend(f"{key} {err}" for err in errors)
    return dict(ok=not failures, failures=failures, checks=checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = inspect(args.run)
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    if args.out:
        with args.out.open("x", encoding="utf-8") as f:
            f.write(text+"\n")
    print(text)
    raise SystemExit(0 if report["ok"] else 1)
