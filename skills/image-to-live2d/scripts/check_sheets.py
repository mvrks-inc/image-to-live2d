#!/usr/bin/env python3
"""Detect duplicate references, a mixed-up original, and missing in-between hand shapes on the real model."""
import argparse
import csv
import hashlib
import itertools
import json
import subprocess
from pathlib import Path

from build_avatar import png
from rigpack import pieces, visibility
import toolchain
from rigpack.timeline import timeline_rows

PEAKS = {"wave": "Palm", "emphasize": "Point", "excited": "Peace"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, desc):
    if not ok:
        raise ValueError(desc)


def same_art(original, canvas):
    """Allow only a centered expansion with fully transparent margins."""
    w,h,a = original
    W,H,b = canvas
    dx,dy = (W-w)//2,(H-h)//2
    require(len(a)==4*w*h and len(b)==4*W*H, "Invalid RGBA pixel count")
    require(dx>=0 and dy>=0 and dx+dy>0 and (W-w,H-h)==(2*dx,2*dy),
            "Only transparent margins of equal width can be added to the left and right or top and bottom of the original")
    for y in range(H):
        row=b[4*W*y:4*W*(y+1)]
        if not dy<=y<dy+h:
            require(not any(row[3::4]), "The added top or bottom margin contains drawing")
            continue
        if dx:
            require(not (any(row[3:4*dx:4]) or any(row[4*(dx+w)+3::4])),
                    "The added left or right margin contains drawing")
        left=a[4*w*(y-dy):4*w*(y-dy+1)]
        right=row[4*dx:4*(dx+w)]
        if left!=right:
            # RGB values of fully transparent pixels are not visible.
            require(left[3::4]==right[3::4] and
                    all(left[i:i+3]==right[i:i+3] for i in range(0,4*w,4) if left[i+3]),
                    f"Pixels of the original were changed at y={y-dy}")
    return dict(x=dx,y=dy,width=W,height=H)


def rgba(path):
    w,h=png(path)
    result=subprocess.run([toolchain.ffmpeg(),"-nostdin","-v","error","-xerror","-i",str(path),
                           "-frames:v","1","-pix_fmt","rgba","-f","rawvideo","pipe:1"],
                          stdout=subprocess.PIPE,check=True)
    return w,h,result.stdout


def sequence(names, neutral, peak, grip=()):
    rows = []
    for name, group in itertools.groupby(names):
        start = rows[-1]["end"] + 1 if rows else 0
        rows.append(dict(name=name, start=start, end=start+len(list(group))-1))
    labels = [s["name"] for s in rows]
    require(labels and labels[0] == labels[-1] == neutral, "Check the return to idle")
    require(labels.count(peak) == 1, f"Check the continuous key moment of {peak}")
    k = labels.index(peak)
    if labels == [neutral,peak,neutral] and grip:
        # The SDK can show a stepped key one frame after the curve time.
        # A two-drawing turn must narrow and reopen on both sides of each swap.
        require(len(grip)>=len(names) and grip[0]==grip[-1]==0, "Check the resting grip")
        for switch in (rows[1]["start"],rows[2]["start"]):
            require(any(i>=1 and grip[i-1]==grip[i]==1 for i in (switch-1,switch)),
                    "The grip must match on both drawings at the switch")
        for span in rows:
            values=grip[span["start"]:span["end"]+1]
            require(0 in values and any(0<v<1 for v in values), "Ease the grip into and out of each drawing")
        return rows
    require(k >= 2 and len(rows)-1-k >= 2 and neutral not in labels[1:-1],
            "In-between hand shapes are needed on the way there and back")
    require(all(s["end"] > s["start"] for s in rows[1:-1]), "A hand shape is shown for only 1 frame")
    return rows


def playback(run, peaks):
    review = run/"review"
    cfg = load(run/"build/project.json")
    visibility.check(cfg, review)
    idx = {s:i+1 for i,s in enumerate(load(review/"markers.json")["points"])}
    result = {}
    with (review/"timeline.tsv").open(encoding="utf-8-sig") as f:
        clips = list(timeline_rows(f))
    for n, clip in enumerate(clips, 1):
        tag = clip["Type"]
        if tag not in PEAKS:
            continue
        peak = peaks[tag]
        sides = [s for s,c in cfg["actions"][tag].items()
                 if any(t.get("variant") == peak for t in c.get("shapes", []))]
        require(sides, tag+": set the key moment")
        frames = int(clip["frames"])
        side_data = {}
        for side in sides:
            arm = cfg["body"]["arms"][side]
            base = pieces.hand(arm,side)
            keys = {idx["ink"+side+name+"Index"]:name for name,_ in visibility.live_sets(cfg,side)}
            active = [None]*frames
            with (review/f"tracks/{n:03d}.csv").open(encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    key = int(row["point"])
                    if key not in keys or float(row["opacity"]) <= .98:
                        continue
                    frame = int(row["frame"])
                    require(active[frame] is None, tag+": more than one hand shape is visible")
                    active[frame] = keys[key]
            require(all(active),tag+": hand shape records are missing")
            try:
                grip=[]
                if any(g.get("grip") for g in cfg["actions"][tag][side].get("shapes",[])):
                    curves=load(review/"stage"/clip["file"])["Curves"]
                    grip=next((c["Segments"][1::7] for c in curves if c["Id"]=="ParamGrip"+side),[])
                side_data[side] = sequence(active, base, arm["variants"][peak], grip)
            except ValueError as e:
                raise ValueError(f"{tag}/{side} {e}") from e
        result[tag] = {"clip":clip["clip"],"offset":int(clip["start_frame"]),"hands":side_data}
    require(result.keys() == PEAKS.keys(), "The 3 target motions are missing")
    return result


def check(folder, source, run=None):
    notes = load(folder/"notes.json")
    digest = sha(source)
    require(digest == notes["source_sha256"], "The adoption record and the original differ")
    seen = {digest}
    sheets = {}
    for key in ("angles","expressions",*PEAKS):
        p = folder/(key+".png")
        w,h = png(p)
        subprocess.run([toolchain.ffmpeg(),"-nostdin","-v","error","-xerror","-i",str(p),
                        "-frames:v","1","-f","null","-"],check=True)
        code = sha(p)
        require(code not in seen, key+": duplicates another reference or the original")
        seen.add(code)
        require(isinstance(notes[key],str) and notes[key].strip(), key+": no adoption record")
        sheets[key] = dict(width=w,height=h,sha256=code,decisions=notes[key])
    result = dict(source_sha256=digest, sheets=sheets, visual="pending")
    if run:
        canvas=run/"build/source.png"
        result["canvas_sha256"]=sha(canvas)
        if result["canvas_sha256"]!=digest:
            result["padding"]=same_art(rgba(source),rgba(canvas))
        result["playback"] = playback(run, dict(PEAKS,**notes.get("peaks",{})))
        result["reel_sha256"] = sha(run/"review/reel.mp4")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--source",type=Path,required=True)
    p.add_argument("--run",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    try:
        result = check(a.folder,a.source,a.run)
        txt = json.dumps(result,indent=2,ensure_ascii=False)
        if a.out:
            with a.out.open("x",encoding="utf-8") as f:
                f.write(txt+"\n")
        print(txt)
    except (ValueError,KeyError,TypeError,IndexError,OSError,subprocess.CalledProcessError) as e:
        p.exit(1,"Check the references and motions: "+str(e)+"\n")
