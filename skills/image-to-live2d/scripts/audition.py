#!/usr/bin/env python3
"""Reopen the distribution ZIP and make comparison images, section videos and a joined preview from standalone SDK playback.

produce.py, check_motion.py and the other checks read the TSV files it writes (timeline.tsv, pairs.tsv,
faces.tsv, check.tsv), so their column names are part of the file format."""
import argparse
import contextlib
import shutil
import csv
import json
import math
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import zipfile

sys.dont_write_bytecode = True
import render_motion
from first_frame import record
from action_metadata import expression_id, held_expressions
from model_package import BUDGET, motion_name, one_model
import toolchain
from rigpack.timeline import FIELDS as TIMELINE_FIELDS

HERE = Path(__file__).resolve().parent
FPS = 30


def script(name, *args, log=None):
    cmd = [sys.executable, "-B", HERE/name, *args]
    if not log:
        subprocess.run(cmd, check=True)
        return
    with log.open("x", encoding="utf-8") as stream:
        result = subprocess.run(cmd, stdout=stream, stderr=subprocess.STDOUT)
    text = log.read_text(encoding="utf-8", errors="replace")
    print(text if result.returncode or not text.strip() else text.splitlines()[-1], flush=True)
    if result.returncode:
        raise ValueError(f"{name} exited with {result.returncode}. See {log}")


def selection(refs, requests):
    rows = []
    for group, entries in refs.get("Motions", {}).items():
        for entry in entries:
            rows.append((group, motion_name(entry), entry["File"]))
    if requests:
        chosen = []
        for tag in requests:
            matches = [r for r in rows if tag in (r[1], r[0]+"/"+r[1], r[2])]
            if len(matches)>1 and all(r[:2]==("Motion","point") for r in matches):
                chosen.extend(matches)
                continue
            if len(matches) != 1:
                raise ValueError(f"Motion {tag} matches {len(matches)} entries. Give a unique name, group/name or File")
            chosen.extend(matches)
        return chosen
    if not rows:
        raise ValueError("A preview reel needs at least one motion")
    # Preserve model order within each section of the reel.
    def section(row):
        group, tag, _ = row
        if group.lower() == "idle":
            return 2 if tag == "S" else 0
        return 1
    return sorted(rows, key=section)


def frames(path):
    return toolchain.frame_count(path)


def table(path, rows):
    with path.open("x", encoding="utf-8", newline="") as f:
        csv.writer(f, delimiter="\t").writerows(rows)


def representative_pairs(names, motions):
    """Cover each held expression and single action, preferring their intended uses."""
    assets = HERE.parent / "assets"
    preferred = json.loads((assets/"preview-pairs.json").read_text(encoding="utf-8"))
    aliases = json.loads((assets/"custom-actions.json").read_text(encoding="utf-8"))["motions"]
    # Assign a distinct name to each preferred motion before filling gaps.
    # Keep file references in the rows even when two motions share a tag.
    unused = list(names)
    picks = [None] * len(motions)
    by_tag = {}
    for name in names:
        by_tag.setdefault(expression_id(name), name)
    def preferred_name(tag):
        source = aliases.get(tag, {}).get("From", tag)
        return by_tag.get(preferred.get(source))
    for i, (tag, _, _) in enumerate(motions):
        name = preferred_name(tag)
        if name in unused:
            picks[i] = name
            unused.remove(name)
    for i, (tag, _, _) in enumerate(motions):
        if picks[i] is None:
            name = preferred_name(tag)
            picks[i] = unused.pop(0) if unused else (name if name in names else names[i % len(names)])
    rows = [(name, *motion) for name, motion in zip(picks, motions)]
    rows.extend((name, *motions[i % len(motions)]) for i, name in enumerate(unused))
    return rows


def pair_plan(package, requests, *, sample=False):
    """Derive the expected selection from the original ZIP, not the rendered clips."""
    with zipfile.ZipFile(package) as archive:
        if sum(i.file_size for i in archive.infolist()) > BUDGET:
            raise ValueError("The extracted size of the ZIP exceeds the limit")
        model = one_model(archive.namelist())
        refs = json.loads(archive.read(model))["FileReferences"]
        skipped = sum(len(entries) for group, entries in refs.get("Motions", {}).items()
                      if group.lower() == "expression")
        if skipped:
            print(f"Note: playing the {skipped} moving expressions in Motions.Expression together with one-shots is not covered by the combination previews.",
                  file=sys.stderr)
        names = held_expressions(refs)
        motions = []
        for group, tag, ref in selection(refs, requests):
            if group.lower() in ("idle", "expression"):
                continue
            path = (PurePosixPath(model).parent / ref).as_posix()
            duration = float(json.loads(archive.read(path))["Meta"]["Duration"])
            motions.append((tag, ref, math.ceil(duration * FPS - 1e-8)))
    if not names or not motions:
        raise ValueError("Combination previews need held expressions and one-shot motions")
    if len(set(motions)) != len(motions):
        raise ValueError("The one-shots for the combination previews are duplicated")
    if len(set(names)) != len(names):
        raise ValueError("The held expression names are duplicated")
    if sample:
        return representative_pairs(names, motions)
    return [(name, tag, ref, n) for name in names for tag, ref, n in motions]


def checkpoint_pair(target, previous, identity, draw):
    """Reuse only a completed SDK render under an identical set of inputs."""
    memo=target.with_suffix('.json')
    reused=False
    if previous:
        src=previous/'pairs'/target.name
        info=src.with_suffix('.json')
        if src.is_file() and info.is_file() and not (src.is_symlink() or info.is_symlink()):
            try:
                cached=json.loads(info.read_text(encoding='utf-8'))
                if (isinstance(cached,dict) and cached.get('inputs')==identity
                    and cached.get('clip')==record(src)):
                    shutil.copyfile(src,target)
                    reused=record(target)==cached['clip']
                    if not reused:target.unlink()
            except (ValueError,FileNotFoundError):
                pass
    if not reused:draw()
    data=dict(inputs=identity,clip=record(target))
    temp=memo.with_suffix('.part')
    temp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
    temp.replace(memo)
    return reused


def pair_report(out, plan, requests):
    rows = [["expression", "motion", "frames", "clip"]]
    items = []
    for i, (name, tag, ref, expected) in enumerate(plan, 1):
        file = f"pairs/{i:03d}.mp4"
        path = out/file
        if path.is_symlink() or not path.is_file() or frames(path) != expected:
            raise ValueError(f"{file} is missing, a link, or has the wrong frame count")
        rows.append([name, tag, str(expected), file])
        items.append(dict(expression=name, motion=tag, reference=ref, frames=expected,
                          file=file, sha256=record(path)["sha256"]))
    if {p.name for p in (out/"pairs").glob("*.mp4")} != {Path(row[-1]).name for row in rows[1:]}:
        raise ValueError("The list of pairs videos does not match what was previewed")
    with (out/"pairs.tsv").open("r", encoding="utf-8", newline="") as stream:
        if list(csv.reader(stream, delimiter="\t")) != rows:
            raise ValueError("The expressions, motions, frame counts and previews in pairs.tsv do not match the ZIP")
    return dict(selection=requests, count=len(items), frames=sum(x["frames"] for x in items),
                table=record(out/"pairs.tsv"), clips=items)


def verify_pairs(package, out, *, sample=False):
    saved = json.loads((out/"index.json").read_text(encoding="utf-8"))
    key = "sample_pairs" if sample else "pairs"
    if key not in saved or ("pairs" in saved and "sample_pairs" in saved):
        raise ValueError("The preview scope differs or there is no record. Use --verify-sample for the representative pairs and --verify-pairs for all pairs")
    if saved["package"]["sha256"] != record(package)["sha256"] or saved["fps"] != FPS:
        raise ValueError("Does not match the ZIP or frame rate at preview time")
    requests = saved[key]["selection"]
    actual = pair_report(out, pair_plan(package, requests, sample=sample), requests)
    if saved[key] != actual:
        raise ValueError("The combination videos or list do not match the record at preview time")
    scope = "chosen one-shots" if requests else "all one-shots"
    if sample:
        scope += ", representative pairs only"
    print(f"Held expressions × {scope}: {actual['count']} pairs, {actual['frames']} frames. The ZIP, list and videos match.")


def checks(out):
    events = json.loads((out/"events.json").read_text(encoding="utf-8"))
    rows = [["motion_file", "kind", "time_s", "mesh", "flipped_triangles"]]
    for clip in events["clips"]:
        for kind, title in [("reversed_triangles","flip"), ("draw_order","draw_order"), ("visibility","visibility")]:
            for mark in clip[kind]:
                rows.append([clip["file"], title, mark["seconds"], mark["id"], mark.get("count","")])
    table(out/"check.tsv", rows)
    n = sum(row[1]=="flip" for row in rows)
    print(f"{len(rows)-1} places to check across all motions ({n} flip candidates). See check.tsv. Measured before physics.", flush=True)


def audition(a):
    if not zipfile.is_zipfile(a.zip) or not a.source.is_file():
        raise ValueError("Give the distribution ZIP and the original to compare with")
    if not 64 <= a.size <= 2048 or a.size%2:
        raise ValueError("--size must be an even number from 64 to 2048")
    sample = getattr(a, "sample_pairs", False)
    pairs = sample or getattr(a, "pairs", False)
    previous=getattr(a,"resume_pairs",None)
    if previous and (not pairs or not (previous/"pairs").is_dir()):
        raise ValueError("--resume-pairs needs --sample-pairs or --pairs and the previous preview directory")
    if pairs and a.project:
        raise ValueError("Run the combination previews separately from --project tracking")
    out = a.out.absolute()
    out.mkdir(parents=True, exist_ok=False)
    stage = out/"stage"
    package = record(a.zip)
    script("model_package.py", a.zip.resolve(), "--stage", stage, log=out/"stage.log")
    if package != record(a.zip):
        raise ValueError("The ZIP changed during extraction")
    model, = stage.rglob("*.model3.json")
    refs = json.loads(model.read_text(encoding="utf-8-sig"))["FileReferences"]
    playlist = selection(refs, a.motion)
    if pairs:
        plan = pair_plan(a.zip, a.motion, sample=sample)
    if a.physics and not refs.get("Physics"):
        raise ValueError("--physics was given but the model has no Physics")
    track=None
    if a.project:
        src=a.project
        if not (src/a.zip.name).is_file():
            copies=list(src.glob('*-model.zip'))
            if len(copies)!=1:raise ValueError('Give the original export folder')
            original=copies[0]
        else:original=src/a.zip.name
        if record(original)['sha256']!=package['sha256'] or record(src/'source.png')['sha256']!=record(a.source)['sha256']:
            raise ValueError('The preview model or the original does not match the project')
        track=json.loads((src/'markers.json').read_text())
        track['size']=a.size
        (out/'markers.json').write_text(json.dumps(track,indent=2))
        shutil.copyfile(src/'goals.json',out/'goals.json')
        (out/'tracks').mkdir()
        w,h=track['canvas']
        def screen(v,c):return (v-c/2)*a.size/max(w,h)+a.size/2
        points=[("ArtMesh"+layer,screen(x,w),screen(y,h)) for layer,x,y in track['values']]
    sdk = ["--sdk", a.sdk, "--core", a.core]
    if a.objects:
        sdk.extend(["--objects", a.objects])
    script("run_probe.py", model, *sdk, "--rig-out", out/"rig.json", "--events-out", out/"events.json",
           log=out/"probe.log")
    checks(out)
    timeline = [TIMELINE_FIELDS]
    faces = [["expression", "image"]]
    offset = 0
    concat = ["ffconcat version 1.0"]
    (out/"clips").mkdir()
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        # Compile the exact bundled renderer once. Every clip starts a fresh process.
        binary = toolchain.program(Path(tmp) / "render")
        build = render_motion.build
        core = build(a, binary, HERE/"render.cpp")

        def reuse(args, target, source):
            if os.name == "nt":
                shutil.copyfile(binary, target)
            else:
                os.link(binary, target)
            return core

        def draw(name, motion=None, expression=None, physics=False, coverage=None):
            opts = argparse.Namespace(**vars(a))
            opts.coverage = coverage
            opts.model, opts.out, opts.motion = model, out/name, motion
            opts.expression, opts.physics, opts.fps = expression, physics, FPS
            opts.then = opts.only = opts.point = opts.at = None
            opts.layers, opts.set = False, []
            if track and motion:
                opts.point=points
                with (out/'tracks'/(Path(name).stem+'.csv')).open('x') as f,contextlib.redirect_stdout(f):
                    render_motion.render(opts)
            else:render_motion.render(opts)

        render_motion.build = reuse
        try:
            draw("default.png")
            for i, (group, tag, ref) in enumerate(playlist, 1):
                path = f"clips/{i:03d}.mp4"
                alpha = None
                if tag == "shake_head":
                    (out/"coverage").mkdir(exist_ok=True)
                    alpha = out/"coverage"/f"{i:03d}.gray.gz"
                draw(path, motion=ref, physics=a.physics, coverage=alpha)
                clip = render_motion.asset(model.parent, ref)
                duration = float(json.loads(clip.read_text(encoding="utf-8-sig"))["Meta"]["Duration"])
                count = frames(out/path)
                if count != math.ceil(duration*FPS-1e-8):
                    raise ValueError(f"The frame count of {path} does not match the motion length")
                timeline.append([f"{offset/FPS:.6f}", f"{(offset+count)/FPS:.6f}", offset, count,
                                 group, tag, ref, path])
                concat.extend([f"file {path}", f"duration {count/FPS:.9f}"])
                offset += count
            if refs.get("Expressions"):
                (out/"faces").mkdir()
                for i, entry in enumerate(refs["Expressions"], 1):
                    path = f"faces/{i:03d}.png"
                    draw(path, expression=entry["Name"])
                    faces.append([entry["Name"], path])
                table(out/"faces.tsv", faces)
                if pairs:
                    (out/"pairs").mkdir()
                    matrix=[["expression","motion","frames","clip"]]
                    common=dict(zip=package["sha256"],size=a.size,fps=FPS,physics=a.physics,
                                renderer=record(binary)["sha256"],core=record(core)["sha256"],
                                driver=record(HERE/"render_motion.py")["sha256"],
                                audition=record(Path(__file__))["sha256"])
                    reused=0
                    for expression,tag,ref,n in plan:
                        file=f"pairs/{len(matrix):03d}.mp4"
                        identity=dict(common,expression=expression,tag=tag,ref=ref,frames=n)
                        reused+=checkpoint_pair(out/file,previous,identity,
                            lambda:draw(file,motion=ref,expression=expression,physics=a.physics))
                        matrix.append([expression,tag,n,file])
                    print(f"Reused {reused} of {len(plan)} combination previews")
                    table(out/"pairs.tsv",matrix)
        finally:
            render_motion.build = build
    if len(faces)>1:
        cols = min(4, len(faces)-1)
        rows = math.ceil((len(faces)-1)/cols)
        subprocess.run([toolchain.ffmpeg(),"-nostdin","-n","-v","error","-xerror","-start_number","1","-i","faces/%03d.png",
                        "-vf",f"scale=384:384:flags=lanczos,tile={cols}x{rows}:padding=2:color=gray",
                        "-frames:v","1","-update","1","expressions.png"], cwd=out, check=True)
    (out/"concat.txt").write_text("\n".join(concat)+"\n", encoding="utf-8")
    subprocess.run([toolchain.ffmpeg(),"-nostdin","-n","-v","error","-xerror","-f","concat","-safe","1","-i","concat.txt",
                    "-c","copy","-movflags","+faststart","reel.mp4"], cwd=out, check=True)
    if frames(out/"reel.mp4") != offset:
        raise ValueError("The frame count after joining does not match the total")
    table(out/"timeline.tsv", timeline)
    script("first_frame.py", "--source", a.source.resolve(), "--default", out/"default.png",
           "--video", out/"reel.mp4", "--out", out/"first")
    manifest = dict(package=package, reel=record(out/"reel.mp4"), physics=a.physics, size=a.size,
                    frames=offset, fps=FPS, motions=len(playlist), expressions=len(faces)-1)
    if (out/"coverage").is_dir():
        manifest["coverage"] = {p.name:record(p)["sha256"] for p in sorted((out/"coverage").glob("*.gray.gz"))}
    if pairs:
        if record(a.zip) != package:
            raise ValueError("The ZIP changed during the combination previews")
        manifest["sample_pairs" if sample else "pairs"] = pair_report(out, plan, a.motion)
        if sample:
            print(f"Representative previews only: {len(plan)} pairs. To check every combination, use --pairs.")
    (out/"index.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    if track:script("check_motion.py",out,"--out",out/"movement.json")
    print(f"{out/'reel.mp4'}  {len(playlist)} sections, {offset/FPS:g} seconds. Look at the comparison images and each section yourself.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    for flag in ("source", "sdk", "core", "objects", "out"):
        parser.add_argument("--"+flag, type=Path)
    parser.add_argument("--project",type=Path,help="The output directory of build_avatar. Tracks the body and fingertips in the actual rendering")
    parser.add_argument("--size", type=int, default=768)
    parser.add_argument("--motion", nargs="+", help="Name (Type, Tag or file stem), group/name or File, in playback order")
    parser.add_argument("--physics", action="store_true", help="Turn on the model's physics in the section videos")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample-pairs", action="store_true", help="Representative previews that include each held expression and each one-shot at least once")
    mode.add_argument("--pairs", action="store_true", help="Preview every combination of expression × chosen one-shot motion separately")
    parser.add_argument("--resume-pairs",type=Path,metavar="DIR",help="Reuse combinations completed under the same conditions from the previous preview folder")
    mode.add_argument("--verify-sample", type=Path, metavar="DIR", help="Check the ZIP against existing representative previews again")
    mode.add_argument("--verify-pairs", type=Path, metavar="DIR", help="Check the ZIP against existing previews of all combinations again")
    try:
        args = parser.parse_args()
        if args.verify_pairs or args.verify_sample:
            if args.out or args.project or args.motion or args.physics or args.resume_pairs:
                parser.error("Run the recheck in the form ZIP --verify-sample DIR or ZIP --verify-pairs DIR")
            verify_pairs(args.zip, args.verify_sample or args.verify_pairs, sample=bool(args.verify_sample))
        else:
            args.sdk, args.core = toolchain.sdk(args.sdk), toolchain.core(args.core)
            if not (args.source and args.out):
                parser.error("The preview needs --source and --out")
            if not (args.sdk and args.core):
                parser.error("Set up the SDK (scripts/setup.sh) or give --sdk and --core")
            audition(args)
    except subprocess.CalledProcessError as exc:
        parser.error(f"{exc.cmd[0]} failed with exit code {exc.returncode}")
    except (OSError, KeyError, TypeError, ValueError, AttributeError, OverflowError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
