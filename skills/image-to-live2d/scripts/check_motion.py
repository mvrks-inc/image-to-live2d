#!/usr/bin/env python3
"""Check shoulder, arm, body and fingertip tracks from a rendered audition."""
import argparse
import csv
import json
from math import atan2, ceil, degrees, dist, isfinite
from pathlib import Path

from rigpack.timeline import timeline_rows

REQUIRED = {part + side for side in "LR" for part in ("shoulder", "elbow", "wrist", "tip")}
REQUIRED.update(("waist", "hem", "thigh"))
LIMITS = dict(large_shoulder=.015, length_ratio=.12, length_floor=.004,
              still_floor=.002, thigh_floor=.001, wrist_ratio=.10, body_ratio=.06, target_error=.01,
              wave_seconds=.30, wave_bend_deg=60, wave_width=.02, wave_forearm=.12,
              wave_overflow=.02, wave_return=.03)


def read_json(path):
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(obj, dict):
        raise ValueError(f"The top level of {path.name} must be an object")
    return obj


def read_tracks(path, names, count):
    if count < 1:
        raise ValueError(f"{path.name}: invalid frame count")
    tracks = {name: [None]*count for name in names}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for n, row in enumerate(csv.DictReader(f), 2):
            frame, point = int(row["frame"]), int(row["point"])
            xy = float(row["x"]), float(row["y"])
            if not (0 <= frame < count and 1 <= point <= len(names) and all(map(isfinite, xy))):
                raise ValueError(f"{path.name} line {n}: check the frame, point number and coordinates")
            track = tracks[names[point-1]]
            if track[frame] is not None:
                raise ValueError(f"{path.name} line {n} is duplicated")
            track[frame] = xy
    for name, track in tracks.items():
        if None in track:
            raise ValueError(f"{path.name}: {name} has missing data (frame {track.index(None)})")
    return tracks


def analyze(tracks, goals, size, canvas):
    movement = {}
    for name, track in tracks.items():
        d = [dist(track[0], p) for p in track]
        movement[name] = dict(px=round(max(d), 5), frame=d.index(max(d)))

    issues, lengths, targets = [], {}, []
    def stopped(name, driver, ratio):
        source = movement[driver]
        # Foot planting reduces travel near the thigh relative to the waist and hem.
        floor = LIMITS["thigh_floor" if name == "thigh" else "still_floor"]
        minimum = max(size*floor, ratio*source["px"])
        if source["px"] >= size*LIMITS["large_shoulder"] and movement[name]["px"] < minimum:
            issues.append(dict(check="stopped", point=name, driver=driver, frame=source["frame"],
                               px=movement[name]["px"], min_px=round(minimum, 5)))

    for side in "LR":
        shoulder, elbow, wrist = (joint+side for joint in ("shoulder", "elbow", "wrist"))
        stopped(wrist, shoulder, LIMITS["wrist_ratio"])
        for key, start, end in (("upper"+side, shoulder, elbow), ("fore"+side, elbow, wrist)):
            values = [dist(a, b) for a, b in zip(tracks[start], tracks[end])]
            base = values[0]
            if base <= 1e-6:
                raise ValueError(f"The first positions of {start} and {end} overlap")
            frame = max(range(len(values)), key=lambda i: abs(values[i]-base))
            delta = values[frame]-base
            lengths[key] = dict(base_px=round(base, 5), min_px=round(min(values), 5),
                                max_px=round(max(values), 5), frame=frame,
                                change_pct=round(100*delta/base, 4))
            if abs(delta) > max(base*LIMITS["length_ratio"], size*LIMITS["length_floor"]):
                issues.append(dict(check="length", segment=key, frame=frame,
                                   change_pct=lengths[key]["change_pct"]))

    driver = max(("shoulderL", "shoulderR"), key=lambda k: movement[k]["px"])
    for name in ("waist", "hem", "thigh"):
        stopped(name, driver, LIMITS["body_ratio"])

    scale = size/max(canvas)
    if not isinstance(goals, list):
        raise ValueError("Give the targets of each motion as an array")
    for goal in goals:
        side, frame = goal["side"], goal["frame"]
        if side not in ("L", "R") or type(frame) is not int or not 0 <= frame < len(tracks["waist"]):
            raise ValueError(f"Invalid side or frame number in the target {goal}")
        x, y = goal["goal"]
        if not all(isfinite(v) for v in (x, y)):
            raise ValueError("The fingertip target is not a finite coordinate")
        expected = [size/2 + (v-c/2)*scale for v, c in zip((x, y), canvas)]
        actual = tracks["tip"+side][frame]
        error = dist(actual, expected)
        entry = dict(side=side, frame=frame, goal_px=expected, tip_px=actual,
                     error_px=round(error, 5), error_canvas_px=round(error/scale, 5))
        targets.append(entry)
        if error > size*LIMITS["target_error"]:
            issues.append(dict(check="target", **entry))
    return dict(movement=movement, lengths=lengths, targets=targets, issues=issues)


def wave_turns(tips, raised, threshold):
    """Confirm each peak or trough only after a full swing in both directions."""
    turns = []
    previous = -2
    for frame in raised:
        if frame != previous+1:  # Never join swings on opposite sides of a lowered arm.
            low = high = frame
            direction = 0
        previous = frame
        x = tips[frame][0]
        if x < tips[low][0]:
            low = frame
        if x > tips[high][0]:
            high = frame
        if direction != 1 and x-tips[low][0] >= threshold:
            if direction == -1:
                turns.append(dict(frame=low, x_px=tips[low][0], kind="min", confirmed=frame))
            direction, high = 1, frame
        elif direction != -1 and tips[high][0]-x >= threshold:
            if direction == 1:
                turns.append(dict(frame=high, x_px=tips[high][0], kind="max", confirmed=frame))
            direction, low = -1, frame
    return turns


def wave_arm(tracks, side, size, fps):
    shoulder, elbow, wrist, tip = (tracks[k+side] for k in ("shoulder", "elbow", "wrist", "tip"))
    raised, bends, heights = [], [], []
    for i, (s, e, w) in enumerate(zip(shoulder, elbow, wrist)):
        ux, uy = e[0]-s[0], e[1]-s[1]
        vx, vy = w[0]-e[0], w[1]-e[1]
        # Angle between successive directed segments, with 0 degrees at extension.
        bend = degrees(atan2(abs(ux*vy-uy*vx), ux*vx+uy*vy))
        bends.append(bend)
        heights.append(s[1]-w[1])
        if w[1] < min(s[1], e[1]) and bend >= LIMITS["wave_bend_deg"]-1e-9:
            raised.append(i)

    needed = ceil(fps*LIMITS["wave_seconds"])
    threshold = max(size*LIMITS["wave_width"], dist(elbow[0], wrist[0])*LIMITS["wave_forearm"])
    turns = wave_turns(tip, raised, threshold)
    overflow = [max(0, -x, x-size, -y, y-size) for x, y in tip]
    max_out = max(overflow)
    end = {k: dist(points[0], points[-1]) for k, points in
           (("elbow", elbow), ("wrist", wrist), ("tip", tip))}
    issues = []
    if len(raised) < needed:
        issues.append(dict(check="wave_pose", side=side, frame=heights.index(max(heights)),
                           frames=len(raised), min_frames=needed))
    elif not turns:
        issues.append(dict(check="wave_turn", side=side, frame=raised[0], min_px=round(threshold, 5)))
    if max_out > size*LIMITS["wave_overflow"]:
        issues.append(dict(check="wave_bounds", side=side, frame=overflow.index(max_out),
                           px=round(max_out, 5), max_px=size*LIMITS["wave_overflow"]))
    farthest = max(end, key=end.get)
    if end[farthest] > size*LIMITS["wave_return"]:
        issues.append(dict(check="wave_return", side=side, frame=len(tip)-1, point=farthest+side,
                           px=round(end[farthest], 5), max_px=size*LIMITS["wave_return"]))
    report = dict(side=side, ok=not issues, fps=fps, raised_frames=len(raised),
                  min_frames=needed, raised_seconds=round(len(raised)/fps, 5),
                  raised_indices=raised, max_bend_deg=round(max(bends), 5),
                  max_wrist_above_shoulder_px=round(max(heights), 5),
                  turn_threshold_px=round(threshold, 5), turns=turns,
                  max_overflow_px=round(max_out, 5), overflow_frame=overflow.index(max_out),
                  end_delta_px={k: round(v, 5) for k, v in end.items()})
    return report, issues


def check(directory):
    markers = read_json(directory/"markers.json")
    size, canvas, names = (markers[k] for k in ("size", "canvas", "points"))
    if (not isinstance(names, list) or len(set(names)) != len(names)
            or not all(isinstance(name, str) and name for name in names) or not REQUIRED <= set(names)):
        raise ValueError("Point names in markers.json are missing or duplicated")
    if len(canvas) != 2 or not all(isfinite(v) and v > 0 for v in (size, *canvas)):
        raise ValueError("size and the canvas width and height must be positive numbers")
    path = directory/"goals.json"
    goals = read_json(path) if path.exists() else {}
    clips = []
    with (directory/"timeline.tsv").open(encoding="utf-8-sig", newline="") as f:
        for row in timeline_rows(f):
            tag, clip, count = row["Type"], row["clip"], int(row["frames"])
            path = directory/"tracks"/(Path(clip).stem+".csv")
            tracks = read_tracks(path, names, count)
            # Follow the index with ink on screen, even during a hand swap.
            for side in 'LR':
                candidates={i+1 for i,name in enumerate(names) if name.startswith('ink'+side) and name.endswith('Index')}
                if not candidates:continue
                selected={}
                with path.open(encoding='utf-8-sig',newline='') as f:
                    for row2 in csv.DictReader(f):
                        q=int(row2['point'])
                        if q in candidates and float(row2['opacity'])>.98:
                            frame=int(row2['frame'])
                            if frame in selected:raise ValueError('More than one index finger is shown')
                            selected[frame]=tracks[names[q-1]][frame]
                if len(selected)!=count:raise ValueError(f'{tag}: the finger disappears when the hand shape switches')
                tracks['tip'+side]=[selected[i] for i in range(count)]
            data = analyze(tracks, goals.get(tag, []), size, canvas)
            if tag == "wave":
                manifest = directory/"index.json"
                fps = read_json(manifest).get("fps", 30) if manifest.exists() else 30
                if not isfinite(fps) or fps <= 0:
                    raise ValueError("The preview fps must be a positive number")
                sides = sorted({t["side"] for t in data["targets"]}) or ["L", "R"]
                # A single arm must satisfy all criteria. Never combine left and right scores.
                report, issues = min((wave_arm(tracks, side, size, fps) for side in sides),
                                     key=lambda r: (len(r[1]), -r[0]["raised_frames"], -len(r[0]["turns"])))
                data["wave"] = dict(report, candidate_sides=sides)
                data["issues"].extend(issues)
            clips.append(dict(type=tag, clip=clip, frames=count, **data))
    if not clips:
        raise ValueError("timeline.tsv has no motions")
    failures = sum(len(c["issues"]) for c in clips)
    return dict(ok=failures == 0, failures=failures, size=size, canvas=canvas, limits=LIMITS,
                targets_checked=sum(len(c["targets"]) for c in clips),
                unused_goal_types=sorted(set(goals)-{c["type"] for c in clips}), clips=clips)


def main():
    parser = argparse.ArgumentParser(description="Check arm stretching, wrist and lower-body stopping, fingertip errors, and the raised hand and wave")
    parser.add_argument("review_dir", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = check(args.review_dir)
    except (OSError, KeyError, TypeError, ValueError, OverflowError, csv.Error) as exc:
        report = dict(ok=False, input_error=str(exc))
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    if "input_error" in report:
        print(f"Check input error: {report['input_error']}")
        return 2
    for clip in report["clips"]:
        for issue in clip["issues"]:
            print(clip["type"], clip["clip"], issue)
    if report["unused_goal_types"]:
        print("targets not in the preview:", ", ".join(report["unused_goal_types"]))
    print(f"{len(report['clips'])} motions, {report['targets_checked']} targets, {report['failures']} to check. {args.out}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
