"""Check the trunk and arms in the 5 one-shot motions with the SDK's projected coordinates. Whole-body previews are 30 fps."""
from math import atan2, degrees, dist, hypot, isfinite
from pathlib import Path

from check_motion import read_json, read_tracks
from rigpack.timeline import timeline_rows

TAGS = ("nod", "head_tilt", "shake_head", "emphasize", "excited")
GESTURES = {"emphasize": 25, "excited": 45}
HOLD = 5


def _delta(a, b):
    return a[0]-b[0], a[1]-b[1]


def _angle(v):
    if not hypot(*v):
        raise ValueError("Tracking points of the joints or both shoulders overlap")
    return degrees(atan2(v[1], v[0]))


def _relative(angles):
    # Measure from neutral, including when a mirrored limb crosses the ±180° seam.
    return [(a-angles[0]+180) % 360-180 for a in angles]


def _span(values):
    return max(values)-min(values)


def _held(values):
    return max(min(values[i:i+HOLD]) for i in range(len(values)-HOLD+1))


def _arm(tracks, side):
    shoulder, elbow, wrist = (tracks[k+side] for k in ("shoulder", "elbow", "wrist"))
    length = dist(shoulder[0], elbow[0])+dist(elbow[0], wrist[0])
    bends = _relative([_angle(_delta(w, e))-_angle(_delta(e, s))
                       for s, e, w in zip(shoulder, elbow, wrist)])
    offsets = [_delta(w, s) for w, s in zip(wrist, shoulder)]
    travel = [100*dist(p, offsets[0])/length for p in offsets]
    # Require a sustained elbow change and wrist displacement on the same arm and frames.
    held = _held([abs(a) if p >= 10 else 0 for a, p in zip(bends, travel)])
    return dict(elbow_deg=round(_span(bends), 4), wrist_pct=round(max(travel), 4),
                held_deg=round(held, 4))


def _measure(tracks):
    left, right, waist = (tracks[k] for k in ("shoulderL", "shoulderR", "waist"))
    mid = [((l[0]+r[0])/2, (l[1]+r[1])/2) for l, r in zip(left, right)]
    lengths = [dist(s, w) for s, w in zip(mid, waist)]
    if len(mid) < HOLD or min(lengths) <= 0:
        raise ValueError("The length from the shoulders to the waist, or the number of tracked frames, is not enough")
    roll = _relative([_angle(_delta(l, r)) for l, r in zip(left, right)])
    shared = []
    for s, w in zip(mid, waist):
        a, b = _delta(s, mid[0]), _delta(w, waist[0])
        # Smaller displacement projected onto the larger one. Opposed travel earns zero.
        dot = a[0]*b[0]+a[1]*b[1]
        shared.append(max(0, dot)/max(hypot(*a), hypot(*b), 1e-9))
    return dict(frames=len(mid), torso_base_px=round(lengths[0], 4),
                torso_range_px=round(_span(lengths), 4), stretch_pct=round(100*_span(lengths)/lengths[0], 4),
                shoulder_deg=round(_span(roll), 4), shared_pct=round(100*_held(shared)/lengths[0], 4),
                arms={side: _arm(tracks, side) for side in "LR"})


def evaluate(review_path):
    """Read the five named clips, independent of reel order, character and resolution."""
    review = Path(review_path)
    names = read_json(review/"markers.json")["points"]
    needed = {"waist"} | {k+s for s in "LR" for k in ("shoulder", "elbow", "wrist")}
    if len(set(names)) != len(names) or not needed <= set(names):
        raise ValueError("Tracking points of the shoulders, elbows, wrists or waist are duplicated or missing")
    metrics = {}
    with (review/"timeline.tsv").open(encoding="utf-8-sig", newline="") as stream:
        for row in timeline_rows(stream):
            tag = row["Type"]
            if tag not in TAGS:
                continue
            if tag in metrics:
                raise ValueError(f"A motion appears twice in the preview: {tag}")
            csv_path = review/"tracks"/(Path(row["clip"]).stem+".csv")
            metrics[tag] = _measure(read_tracks(csv_path, names, int(row["frames"])))
    missing = set(TAGS)-metrics.keys()
    if missing:
        raise ValueError(f"Motions missing from the preview: {sorted(missing)}")
    return metrics


def _value(metrics, tag, key):
    try:
        m = metrics[tag]
        values = [m["arms"][s][key] for s in "LR"] if key == "held_deg" else [m[key]]
        if all(type(v) in (int, float) and isfinite(v) and v >= 0 for v in values):
            return max(values)
    except (KeyError, TypeError, OverflowError):
        pass
    raise ValueError(f"{tag} {key}: invalid measurement")


def require(metrics, baseline_metrics=None):
    """Apply absolute limits, tightened by a previous measurement when available."""
    issues = []
    for tag in TAGS:
        stretch = _value(metrics, tag, "stretch_pct")
        limit = 4
        if baseline_metrics is not None:
            limit = min(limit, _value(baseline_metrics, tag, "stretch_pct")+1.5)
        if stretch > limit:
            issues.append(f"{tag} torso stretch {stretch:.2f}% (limit {limit:.2f}%)")
        floors = [("shared_pct", "same-direction movement of the shoulders and waist", "%", .5, .4)]
        if tag == "head_tilt":
            floors.append(("shoulder_deg", "change of shoulder tilt", "°", .5, .4))
        if tag in GESTURES:
            floors.append(("held_deg", "elbow angle change with wrist movement", "°", GESTURES[tag], .6))
        for key, label, unit, minimum, ratio in floors:
            value = _value(metrics, tag, key)
            if baseline_metrics is not None:
                minimum = max(minimum, ratio*_value(baseline_metrics, tag, key))
            if value < minimum:
                issues.append(f"{tag} {label} {value:.2f}{unit} (at least {minimum:.2f}{unit})")
    if issues:
        raise ValueError("Check the whole-body linkage: " + "; ".join(issues))
