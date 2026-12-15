#!/usr/bin/env python3
"""Produce a whole-body model, preview the distribution ZIP and run the numeric checks. Whether the drawing and acting pass is checked by eye separately."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import zipfile

sys.dont_write_bytecode = True
import check_motion
import performance
import joints
import inspect_hands
from rigpack import visibility, limb, pieces
from rigpack.timeline import timeline_rows
from audition import script, selection
from first_frame import record
import toolchain
import retention
from inspect_axes import asset, require
from make_motion import read
from action_metadata import expression_id
from point_check import pointing
from rigpack import digits, hair, whole

TAGS = {"Idle": {"L", "S"}, "Motion": {"wave", "nod", "head_tilt", "shake_head", "emphasize", "excited"}}
ALL = set.union(*TAGS.values())


def structure(cfg):
    whole.stage(cfg)
    b = cfg["body"]
    require(sorted(cfg.get("motions", ALL)) == sorted(ALL), "Whole-body production needs the 2 idles and the 6 one-shots")
    require(not cfg.get("hair") or 0 < cfg.get("physics_weight", hair.DEFAULT_WEIGHT) <= 100, "Hair strands need physics")
    axes = {whole.HIP, whole.RISE, whole.CLOTH, whole.LEAN, whole.TWIST, whole.SHRUG}
    sections = b.get("sections", {})
    require({"LegL","LegR","Dress","Neck"} <= sections.keys(), "Split the neck, outfit and left and right legs from the torso")
    require(b.get("marker_layers",{}).get("hem")=="Dress" and b["marker_layers"].get("thigh") in ("LegL","LegR"),
            "Track the hem and thigh on the layers after splitting")
    require(all({"iris","white","lash","pupil","glint","lower"} <= cfg["features"]["eyes"][side].keys()
                for side in "LR") and {"tongue","rim"} <= cfg["features"]["mouth"].keys(), "Split the inside of the eyes and mouth")
    layers = [b.get("trunk","Body"),*sections]
    slots=[]
    options, goals = ["throat"], []
    for s in joints.pins(cfg):
        d=b["arms"][s]["drape"]
        axes.update(["ParamCrease"+s,"ParamGather"+s])
        options.append(s+"/crease")
        if d.get("profile"):
            options.append(s+"/continuous")
            layers.append(d["raised"])
    for side, arm in b["arms"].items():
        require(set(arm["fingers"])==set(pieces.FINGERS) and isinstance(arm.get("library"),dict),
                side+": split the normal hand into the palm and 5 fingers, and set library to {} even on a side with no variants")
        for pos,(style,d) in enumerate(arm["library"].items(),1):
            slots.append(f"{side}/{pos}/{style}")
        require(len({(d['sheet'],tuple(d['box'])) for d in arm["library"].values()})==len(arm["library"]),
                side+": detected padding with the same hand shape")
        layers.extend(v for k, v in limb.surfaces(arm, side).items() if k != "raised")
        if "armhole" in arm:
            options.append(side+"/armhole")
            if limb.cuff(arm):
                options.append(side+"/cuff")
        layers.extend(pieces.drawings(pieces.hand(arm,side))[1:])
        axes.update(whole.axis(k, side) for k in whole.AXES)
        axes.update(digits.pose(arm, side, "rest"))
        if arm.get("drape"):
            axes.add("ParamDrape"+side)
            if "raised" in arm["drape"]:
                axes.add("ParamFold"+side)
                options.append(side+"/drape/"+arm["drape"]["raised"])
        options.extend(side+"/"+k for k in ("backing", "cuff_follow") if arm.get(k, True))
        options.extend(f"{side}/{k}/{v}" for k, v in arm.get("variants", {}).items())
    for tag, cues in cfg.get("actions", {}).items():
        require(tag in ALL and cues.keys() <= {"L", "R"}, f"Check the gesture name and side: {tag}")
        for side, cue in cues.items():
            goals.extend([tag+"/"+side]*len(cue.get("targets", [])))
            for shape in cue.get("shapes", []):
                if "variant" in shape:
                    require(shape["variant"] in b["arms"][side]["library"],
                            f"Register the hand shape {shape['variant']} needed by {tag}/{side}")
    gestures=[tag+"/"+side+"/"+s["variant"] for tag,cues in cfg.get("actions",{}).items()
              for side,c in cues.items() for s in c.get("shapes",[]) if "variant" in s]
    require(all(any(k.startswith(tag+"/") for k in gestures) for tag in ("excited","emphasize")),
            "Choose hand shapes suited to emphasis and delight")
    return dict(slots=sorted(slots), gestures=sorted(gestures), body=sorted(layers), controls=sorted(axes), options=sorted(options), explicit=sorted(goals),
                strands=sorted(lock["name"]+"/"+lock["layer"] for lock in cfg.get("hair", [])))


def preserve_hair(before, after):
    """The motion ID is stable. Splitting its artwork may move it to a new layer."""
    def mapping(items):
        table={}
        for item in items:
            name,sep,layer=item.partition("/")
            require(name and sep and layer and name not in table,"Invalid mapping between hair strands and drawing layers")
            table[name]=layer
        return table
    old,now=mapping(before),mapping(after)
    require(old.keys()<=now.keys(),f"Hair strands from last time are missing {sorted(old.keys()-now.keys())}")
    origins={}
    for name,layer in old.items():
        dest=now[name]
        require(origins.setdefault(dest,layer)==layer, "Strands that were independent last time were merged into one surface: "+dest)
        if layer!=dest:
            require(dest not in old.values(),"Reassigned to another strand's layer: "+name)
            print(f"Check where strand {name} moved: {layer} → {dest}", file=sys.stderr)

def preserve(current, baselines, ranges=None, eyes=None):
    for old in baselines:
        require(old["schema"] in (1,2) and old["numeric"] is True, "The baseline contract.json is invalid")
        for key, values in current.items():
            if key=="strands":
                preserve_hair(old["features"].get(key,[]),values)
                continue
            previous = old["features"].get(key,[])
            if key == "expressions":
                # Compare the same cues across builds with different export names.
                previous = map(expression_id, previous)
                values = map(expression_id, values)
            lost = Counter(previous) - Counter(values)
            if key == "layers" and eyes:
                # An ink stroke can become a measured pose on the very same
                # upper lash. Never waive the check for a supplied drawing.
                for side, (guide, lash) in old.get("ink_guides", {}).items():
                    eye = eyes.get(side, {})
                    if (guide in lost and lash in values and eye.get("lash") == lash
                            and eye.get("smile_seal") and "smile_lash" not in eye):
                        print(f"Check the closed pose of {lash} against {guide}", file=sys.stderr)
                        del lost[guide]
            if key=="gestures":
                # Replacing an intermediate pose should preserve the action, side and slots.
                def sides(xs):return {x.rsplit("/",1)[0] for x in xs}
                require(not sides(old["features"].get(key,[]))-sides(values),"The hand acting from last time is missing")
            elif key=="options":
                critical=[k for k in lost if k.split("/")[-1] not in ("backing","cuff_follow")]
                require(not critical,f"Options from last time are missing {critical}")
            else:
                require(not lost, f"{key} decreased since last time {dict(lost)}")
            if lost:print(f"Compare by eye: {key} changed {dict(lost)}",file=sys.stderr)
        if ranges is not None:
            for key, (lo, hi) in old["ranges"].items():
                require(key in ranges and ranges[key][0] <= lo and ranges[key][1] >= hi,
                        f"A parameter was removed or its range narrowed: {key}")


def verify_package(build, review, index):
    package, = build.glob("*-model.zip")
    require(index["package"] == record(package), "The preview's input ZIP does not match")
    stage = review/"stage"
    with zipfile.ZipFile(package) as z:
        names = z.namelist()
        for root in (stage, build/"export"):
            files = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
            require(sorted(names) == files, f"The ZIP and {root.name} differ")
        for name in names:
            data = z.read(name)
            require(data == asset(stage, name).read_bytes(), f"The ZIP and the preview do not match: {name}")
            # Packing normalizes floating-point notation for older Cubism readers.
            src = asset(build/"export", name)
            same = json.loads(data) == read(src) if name.endswith(".json") else data == src.read_bytes()
            require(same, f"The ZIP and the editable source do not match: {name}")
    first = read(review/"first/index.json")
    video = record(review/"reel.mp4")
    require(index["reel"] == video and first["inputs"] == dict(
        source=record(build/"source.png"), default=record(review/"default.png"), video=video),
        "The SHA-256 of the original, default display and preview do not match")
    require(first["outputs"] == [record(review/"first"/n) for n in ("first.png", "compare.png")],
            "The first frame or the comparison image does not match")
    model, = stage.glob("*.model3.json")
    return model


def runtime_meshes(build, model, cfg):
    """Compare the packaged mesh table with the source layers and generated covers."""
    from point_check import _builder_tables
    layout = read(build/"layout.json")
    meshes = {"ArtMesh"+key for key in layout}
    tables = _builder_tables(asset(model.parent, read(model)["FileReferences"]["Moc"]).read_bytes())
    require(tables is not None, "The exported mesh table could not be read")
    _, actual = tables
    helpers = {}
    if cfg["body"].get("portrait", {}).get("occlusion"):
        # Rebuild the bindings from the measured outlines. Don't accept
        # arbitrary additional IDs even if they share a generated prefix.
        from build_avatar import register, bind, png
        from copy import deepcopy
        rig, part, layers, _ = register(deepcopy(cfg), *png(build/"source.png"))
        require(layers.keys() == layout.keys(), "The source drawings and layout do not match")
        bind(rig, part, layers, layout, cfg.get("atlas", 2048))
        helpers = {m.name: m.nv for m in rig.meshes[len(layers):]}
    require(meshes.isdisjoint(helpers) and actual.keys() == meshes | helpers.keys()
            and all(actual[name] == count for name, count in helpers.items()),
            "The source layers and generated covers do not match the packaged meshes")
    return sorted(layout), sorted(helpers)


def probe(build, review, clips, faces, features, strands, cfg, model):
    log = (review/"probe.log").read_text(encoding="utf-8").splitlines()
    require(log[-1] == f"RESULT expressions={faces}/{faces} motions={len(clips)}/{len(clips)}",
            "The SDK's load counts of expressions and motions do not match")
    rig = read(review/"rig.json")["parameters"]
    ranges = {p["id"]: [p["minimum"], p["maximum"]] for p in rig}
    layers, helpers = runtime_meshes(build, model, cfg)
    if helpers:
        features["generated_meshes"] = helpers
    require(any(re.fullmatch(rf"CORE \d+ parameters={len(ranges)} drawables={len(layers)+len(helpers)}", line)
                for line in log), "The SDK's axis and part counts do not match")
    spec = {p["id"]: p for p in read(build/"ranges.json")["parameters"]}
    require(len(rig) == len(ranges) and spec.keys() == ranges.keys() and all(
        math.isclose(p[k], spec[p["id"]][k], rel_tol=1e-6) for p in rig for k in ("minimum", "maximum", "default")),
        "The parameters of the SDK and the editable source do not match")
    events = read(review/"events.json")["clips"]
    plays = [line for line in log if line.startswith("PLAY ")]
    expected = sorted(path for _, _, path in clips)
    require(sorted(c["file"] for c in events) == sorted(p.split()[1] for p in plays) == expected,
            "The SDK's playback records are missing or duplicated")
    active = set()
    required = {"ArtMesh"+k for k in features["body"]+[s.split("/")[1] for s in features["strands"]]}
    for clip in events:
        path = clip["file"]
        require(not clip["reversed_triangles"], f"{path} has flipped triangles. See review/check.tsv")
        moved = {m["id"] for m in clip["movement"] if m["delta"] > 0}
        require(required <= moved, f"Meshes that do not move in {path}: {sorted(required-moved)}")
        line = next(p for p in plays if p.split()[1] == path)
        changed = {k for k, lo, hi in re.findall(r" (\w+)=\[([^,]+),([^\]]+)\]", line)
                   if float(lo) < float(hi)}
        curves = {c["Id"] for c in read(asset(review/"stage", path))["Curves"] if c["Target"] == "Parameter"}
        require(strands <= changed <= curves <= ranges.keys(), f"{path}: the hair strands, curves and axes in playback do not match")
        active.update(changed)
    missing = set(features["controls"]) - active
    require(not missing, f"Axes that do not move in the SDK: {sorted(missing)}")
    features.update(layers=layers, active=sorted(active))
    return ranges


def tracks(build, review, index, clips, cfg, features):
    goals, marks = read(build/"goals.json"), read(build/"markers.json")
    require(read(review/"goals.json") == goals and read(review/"markers.json") == dict(marks, size=index["size"]),
            "The tracking points and targets of the editable source and the preview do not match")
    targets = [tag+"/"+g["side"] for tag, items in goals.items() for g in items]
    require("wave/"+cfg["body"].get("wave_side", "L") in targets, "There is no fingertip target for the wave")
    for tag, cues in cfg.get("actions", {}).items():
        for side, cue in cues.items():
            for g in cue.get("targets", []):
                require(any((t["side"], t["frame"], t["goal"]) == (side, g["frame"], g["goal"])
                            for t in goals.get(tag, [])), f"A given fingertip target was not recorded: {tag}/{side}")
    with (review/"timeline.tsv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(timeline_rows(stream))
    require([(r["group"], r["Type"], r["file"]) for r in rows] == clips, "Preview every gesture")
    count = 0
    for i, row in enumerate(rows, 1):
        path = f"clips/{i:03d}.mp4"
        require(row["clip"] == path and asset(review, path).stat().st_size and int(row["start_frame"]) == count,
                f"Check the section video and start frame: {path}")
        duration = read(asset(review/"stage", row["file"]))["Meta"]["Duration"]
        frames = math.ceil(duration*30-1e-8)
        require(int(row["frames"]) == frames, f"The frame count does not match the gesture length: {path}")
        count += frames
    require(index["fps"] == 30 and index["frames"] == count, "Check the total number of preview frames")
    report = check_motion.check(review)
    issues = [c["type"]+"/"+i["check"] for c in report["clips"] for i in c["issues"]]
    require(report["ok"] and not issues and not report["unused_goal_types"]
            and report["targets_checked"] == len(targets), f"Motion anomalies or targets not reached {issues}. See review/movement.json")
    require(json.loads(json.dumps(report, allow_nan=False)) == read(review/"movement.json"),
            "The re-measured result differs from movement.json")
    features.update(targets=sorted(targets), points=sorted(marks["points"]))
    return marks["canvas"]


def close(a, b, tol=1e-6):
    """Equal structure, with floats equal up to rounding.

    The math library differs between platforms in the last bits, so a record
    made on Linux and checked again on macOS must not need exact floats.
    """
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k], tol) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        return (type(a) in (int, float) and type(b) in (int, float)
                and math.isclose(a, b, rel_tol=tol, abs_tol=tol))
    return a == b


def check_point(build, model, result):
    """Re-measure the actual atlas, tied to the package the SDK loaded."""
    from rigpack import point_axis
    from point_check import validate_geometry
    obj=read(model)
    declaration=pointing(obj)
    validate_geometry(declaration,asset(model.parent,obj["FileReferences"]["Moc"]).read_bytes())
    require(result["package"]==record(next(build.glob("*-model.zip"))), "The finger point check and the ZIP do not match")
    audit=point_axis.audit_build(build,declaration,result["core"])
    require(len(audit["arms"])==len(declaration["Arms"]), "Finger point check records are missing")
    return audit


def contract_hashes(root, files):
    return {p.relative_to(root).as_posix(): record(p)["sha256"] for p in files}


def audit(root, baselines):
    build, review = root/"build", root/"review"
    cfg, index = read(build/"project.json"), read(review/"index.json")
    metrics=performance.evaluate(review)
    performance.require(metrics)
    for previous in baselines:
        if "performance" in previous:performance.require(metrics,previous["performance"])
    features = structure(cfg)
    model = verify_package(build, review, index)
    refs = read(model)["FileReferences"]
    clips = selection(refs, None)
    faces = [e["Name"] for e in refs["Expressions"]]
    require({g: {m["Type"] for m in items} for g, items in refs["Motions"].items()} == TAGS
            and len(clips) == index["motions"] == len(ALL), "Check the 2 idles and 6 one-shots")
    require(len(set(faces)) == len(faces) == index["expressions"] > 0, "Check the number of expressions")
    features.update(motions=sorted(tag for _, tag, _ in clips), expressions=sorted(faces))
    locks = hair.attached(cfg)
    strands = {pid for lock in locks for pid in hair.ids(lock)}
    require(index["physics"] is bool(locks) and bool(refs.get("Physics")) == bool(locks), "Physics was not given")
    ranges = probe(build, review, clips, len(faces), features, strands, cfg, model)
    canvas = tracks(build, review, index, clips, cfg, features)
    if locks:
        physics = read(asset(model.parent, refs["Physics"]))
        require(physics == hair.physics(locks, max(canvas), cfg.get("physics_weight", hair.DEFAULT_WEIGHT)), "The hair strands' physics settings do not match")
        info = read(root/"strands/report.json")
        require(info["model"] == model.name and info["motion"] == next(p for _, t, p in clips if t == "wave")
                and info["size"] == index["size"] and info["fps"] == 30
                and info["physics_left"] and not info["physics_right"]
                and set(info["hair_curves"]) == set(info["physics_outputs"]) == strands
                and info["frames"]>=2 and 0 <= info["peak_percent"] <= 100, "Check the hair strands' preview, physics and records")
    features["physics"] = sorted(strands)
    joints_report=joints.evaluate(cfg,review)
    seen=visibility.check(cfg,review)
    rig=read(root/"hands.json")
    require(rig["drawables"]==len(features["layers"])+len(features.get("generated_meshes", ())) and rig["package"]==index["package"], "The hand readback and the ZIP do not match")
    for side,a in cfg["body"]["arms"].items():
        hands=rig["hands"][side]
        require([v["name"] for v in hands]==["default",*a["variants"]],side+": hand shapes missing or reordered")
        require(all(len(v["visible"])==6 and set(v["curl_px"])==set(pieces.FINGERS)
                    and min(v["curl_px"].values())>0 for v in hands),side+": check the independent control of the fingers")
        textures=[tuple(record(build/"parts"/(n+".png"))["sha256"] for n in pieces.drawings(base))
                  for base in pieces.groups_for_arm(a,side)]
        require(len(textures)==len(set(textures)),side+": duplicated hand shapes")
    features["parts"]=sorted(rig["parts"])
    preserve(features, baselines, ranges, cfg["features"]["eyes"])
    files = [build/"project.json", build/"source.png", build/"layers.psd", next(build.glob("*-model.zip")),
             review/"reel.mp4", review/"expressions.png", *(review/p for p in ("probe.log", "events.json", "movement.json")),
             *(review/f"clips/{i+1:03d}.mp4" for i in range(len(clips))),
             *(review/f"faces/{i+1:03d}.png" for i in range(len(faces)))]
    if locks:
        files.extend(root/"strands"/f for f in ("report.json", "full.mp4", "hair.mp4", "compare.mp4"))
    files.extend([root/"hands.json",root/"hands/check.png",build/"composite.png",build/"layout.json",
                  build/"markers.json", build/"goals.json",build/"ink.txt",review/"default.png",review/"first/compare.png",
                  review/"markers.json",review/"timeline.tsv",*sorted((review/"tracks").glob("*.csv")),
                  *sorted((build/"parts").glob("*.png")),*sorted((build/"poses").glob("*.json"))])
    if not cfg["body"].get("presplit"):
        files.extend({asset(build,d["sheet"]) for a in cfg["body"]["arms"].values() for d in a["library"].values()})
    files.extend(sorted((build/"neutral").glob("*.png")))
    if pointing(read(model)) is not None:
        result=read(build/"point.json")
        require(close(result["measurement"],check_point(build,model,result)), "The finger point recheck does not match")
        files.append(build/"point.json")
    elif (build/"point.json").exists():
        raise ValueError("There is no declaration matching the finger point check")
    coverage=sorted((review/"coverage").glob("*.gray.gz"))
    if coverage or index.get("coverage") or cfg['body'].get('portrait'):
        require(len(coverage)==1 and {p.name:record(p)['sha256'] for p in coverage}==index.get("coverage"),
                "The head-shake transparency data is missing or does not match")
        files.extend(coverage)
    hashes = contract_hashes(root, files)
    return dict(schema=2, joints=joints_report, performance=metrics, visibility=seen, numeric=True, visual="pending", features=features, ranges=ranges, sha256=hashes)


def baseline(file):
    old=read(file)
    if old.get("schema")==1:
        for parent in (file.parent,file.parent.parent):
            review=parent/"review"
            if (review/"timeline.tsv").is_file() and (review/"reel.mp4").is_file() and (
                record(review/"reel.mp4")["sha256"]==old["sha256"].get("review/reel.mp4")):
                old["performance"]=performance.evaluate(review)
                break
    elif "performance" not in old:
        raise ValueError("There is no measurement record from last time")
    from rigpack import smile_lids
    old.pop("ink_guides", None)
    digest = old.get("sha256", {}).get("build/project.json")
    for project in (file.parent/"build/project.json", file.parent/"project.json"):
        if digest and project.is_file() and record(project)["sha256"] == digest:
            old["ink_guides"] = smile_lids.guides(read(project))
            break
    return old


def run(a):
    root = (a.audit_run or a.out).resolve()
    build, review = root/"build", root/"review"
    contracts = (root/"contract.json", build/"contract.json")
    baselines = [baseline(p) for p in a.baseline]
    if a.audit_run:
        with retention.auditing(root):
            result = audit(root, baselines)
            for path in contracts:
                require(read(path) == result, f"{path} differs from the current outputs")
    else:
        auto = a.project.resolve().with_name("contract.json")
        if auto.exists():
            baselines.append(baseline(auto))
        cfg = read(a.project)
        preserve(structure(cfg), baselines)
        source = record(a.project.resolve().parent/cfg["source"])
        root.mkdir(parents=True, exist_ok=False)
        script("build_avatar.py", a.project, "--out", build, *(["--parts", a.parts] if a.parts else []))
        require(source["sha256"] == record(build/"source.png")["sha256"], "The original changed during production")
        sdk = ["--sdk", a.sdk, "--core", a.core, "--size", str(a.size)]
        if a.objects:
            sdk.extend(["--objects", a.objects])
        spec,= (build/"export").glob("*.model3.json")
        fresh=read(build/"project.json")
        from rigpack import point_axis
        expected=sum(1 for _ in point_axis.hands(fresh["body"]))
        decl=pointing(read(spec))
        require(len((decl or {}).get("Arms",[]))==expected,"The number of pointing hand shapes and declarations do not match")
        if decl:
            import point_check
            result={"package":record(next(build.glob("*-model.zip"))),
                    "core":point_check.probe(spec,a.sdk,a.core,a.objects)}
            result["measurement"]=check_point(build,spec,result)
            (build/"point.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
        report=inspect_hands.check(spec,a.core,fresh)
        report["package"]=record(next(build.glob("*-model.zip")))
        (root/"hands.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
        script("hand_sheet.py",build,"--out",root/"hands","--sdk",a.sdk,"--core",a.core,
               *(["--objects",a.objects] if a.objects else []))
        if cfg.get("hair"):
            sdk.append("--physics")
        package, = build.glob("*-model.zip")
        script("audition.py", package, "--source", build/"source.png", "--project", build, "--out", review, *sdk)
        if cfg.get("hair"):
            model, = (review/"stage").glob("*.model3.json")
            script("strand_check.py", model, "--motion", "wave", "--out", root/"strands", *sdk)
        result = audit(root, baselines)
        for path in contracts:
            with path.open("x", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
                f.write("\n")
        retention.optional(retention.produced, root, [a.project, a.parts, *a.baseline])
    print(f"Numeric checks passed. {len(result['ranges'])} axes. The drawing and acting need checking by eye.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, nargs="?")
    for name in ("out", "sdk", "core", "parts", "objects", "audit-run"):
        parser.add_argument("--"+name, type=Path)
    parser.add_argument("--size", type=int, help="Side of the preview (default 960 px)")
    parser.add_argument("--baseline", type=Path, action="append", default=[], help="An earlier contract.json. Can be given several times")
    args = parser.parse_args()
    if args.audit_run:
        if any((args.project, args.out, args.sdk, args.core, args.parts, args.objects)) or args.size is not None:
            parser.error("For a re-audit, give only --audit-run and, if needed, --baseline")
    elif not all((args.project, args.out)):
        parser.error("Production needs project.json and --out")
    elif not all((toolchain.sdk(args.sdk), toolchain.core(args.core))):
        parser.error("Set up the SDK (scripts/setup.sh) or give --sdk and --core")
    elif args.size is None:
        args.size = 960
    elif not 64 <= args.size <= 2048 or args.size % 2:
        parser.error("--size must be an even number from 64 to 2048")
    if not args.audit_run:
        args.sdk, args.core = toolchain.sdk(args.sdk), toolchain.core(args.core)
    try:
        run(args)
    except (ValueError, TypeError, AttributeError, KeyError, IndexError, OSError, OverflowError,
            csv.Error, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        sys.exit(f"Numeric checks not complete: {exc}")
