#!/usr/bin/env python3
"""Regression checks of the generated hand shapes, joints and fingertips. Give a measured build as the argument."""
import argparse
from copy import deepcopy
from pathlib import Path

from check_sheets import sequence, require
from make_motion import read
from rigpack import encore


PEAKS = {"think":"Chin", "present":"Offer", "fist_pump":"Fist", "thumbs_up":"Good", "point":"Point", "love":"Mini", "shrug":"Offer"}


def check(build, tag):
    body = read(build/"project.json")["body"]
    side = body.get("wave_side", "L")
    arm = body["arms"][side]
    canvas = read(build/"markers.json")["canvas"]
    rig = {p["id"]:p for p in read(build/"ranges.json")["parameters"]}
    motion = encore.generate(build, tag)
    meta = motion["Meta"]
    require(not meta["Loop"] and meta["Fps"] == 30, "Check the 30 fps one-shot motion")
    frames = round(meta["Duration"]*meta["Fps"])
    rows = [{} for _ in range(frames+1)]
    for curve in motion["Curves"]:
        key, data = curve["Id"], curve["Segments"]
        axis = rig[key]
        require(data[1] == data[-1] == axis["default"], key+" does not return to its initial value")
        step = key in ("ParamSignL", "ParamSignR")
        if step:
            require(curve.get("FadeInTime")==curve.get("FadeOutTime")==0, key+" has fades")
        stride, mode = (3,2) if step else (7,1)
        require(all(k==mode for k in data[2::stride]), key+": check the interpolation mode")
        for idx in range(2,len(data),stride):
            for value in data[idx+2:idx+stride:2]:
                require(axis["minimum"]<=value<=axis["maximum"], key+": value out of range")
        # Sparse head/hair tracks are irrelevant to the forward arm calculation.
        if len(data)==2+frames*stride:
            for i,r in enumerate(rows):
                require(abs(data[i*stride]-i/30)<1e-5, key+": check the frame times")
                r[key] = data[i*stride+1]
    key = "ParamSign"+side
    swaps = ["rest",*arm["variants"]]
    path = [swaps[r[key]] for r in rows]
    peak = PEAKS[tag]
    grip = [r.get("ParamGrip"+side,0) for r in rows]
    spans = sequence(path,"rest",peak,grip)
    middle = "Side" if tag in ("shrug","present") else "Relax"
    expected = ["rest",middle,peak,middle,"rest"]
    if middle=="Relax" and "grip_length" in arm:
        expected = ["rest",peak,"rest"]
        middle = peak
    require([k["name"] for k in spans]==expected, tag+": check the transition")
    encore._check_hand(body,side,arm,rows,canvas)
    # Even a brief off-screen fingertip must fail.
    broken = deepcopy(arm)
    broken["library"][middle]["bones"][2][6] += max(canvas)*1000
    try:
        encore._check_hand(body,side,broken,rows,canvas)
    except ValueError as ex:
        require(middle+" Middle came close to the screen edge" in str(ex), "Check the failure caused by the middle finger of the displayed hand")
    else:
        raise ValueError("The check passed even with the displayed hand's fingertip off screen")
    print(build.name,tag,frames,"frames", " → ".join(f"{s['name']}({s['start']})" for s in spans))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path, nargs="+")
    parser.add_argument("--motion", action="append", choices=PEAKS, help="Production name. Can be given several times. If left out, every motion")
    args = parser.parse_args()
    for root in args.build:
        for action in args.motion or PEAKS:
            check(root,action)
    print("The motion data checks passed. Check the SDK rendering, outfit overlaps and actual fingertip positions in the previews.")
