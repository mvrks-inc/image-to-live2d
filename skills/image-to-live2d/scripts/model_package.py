#!/usr/bin/env python3
"""Check, stage or package the runtime files of one Cubism model."""
import argparse
import hashlib
import io
import json
import math
import re
import stat
import sys
import unicodedata
from decimal import Decimal
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_DEFLATED

# Skip strings (including quoted IDs) while checking the older Native number parser.
TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?')
RISK = re.compile(r'\d(?:[}\] \t]|[eE][+-]?\d)')
BUDGET = 1024 ** 3  # Local inspection bound, not a service limit.
NOTICE_STEM = r'(?i)(?:copyright|licen[cs]e|notice|credits)'
NOTICES = re.compile(NOTICE_STEM + r'(?:\.(?:md|txt))?')
NOTICE_CANDIDATE = re.compile(NOTICE_STEM + r'[-_ .][^/]*')


def require(ok, what):
    if not ok:
        raise ValueError(what)


def number(n):
    return type(n) in (float, int) and math.isfinite(n)


def pairs(fields):
    obj = dict(fields)
    require(len(fields) == len(obj), "Duplicate JSON key")
    return obj


def decode(raw):
    def floating(s):
        value = float(s)
        require(math.isfinite(value) and (value or not Decimal(s)), "Number out of range: " + s)
        return value

    return json.loads(raw, object_pairs_hook=pairs, parse_float=floating, parse_constant=floating)


def needs_format(raw):
    if RISK.search(raw) or "\r" in raw or r"\u" in raw:
        for m in TOKEN.finditer(raw):
            v = m.group()
            if v[0] == '"':
                # A literal backslash followed by u (JSON "\\u") is not a Unicode escape.
                if r"\u" in v and any(esc[1] == "u" for esc in re.finditer(r"\\(.)", v)):
                    return True
            elif "e" in v.lower() or not raw.startswith((",", "\n", "\r\n"), m.end()):
                return True
    return False


def formatted(obj, original=None):
    def fixed(m):
        s = m.group()
        if s[0] == '"' or 'e' not in s.lower():
            return s
        return format(Decimal(s), "f")

    raw = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    result = TOKEN.sub(fixed, raw)
    require(r"\u" not in result or not needs_format(result), "Unicode escapes that Cubism cannot read remain")
    if original is not None:
        require(json.loads(result, parse_float=Decimal) == json.loads(original, parse_float=Decimal),
                "Stopped because reformatting would change precision. Check the numbers")
    return result.encode()


def relative(name):
    require(isinstance(name, str) and name and not any(ord(x) < 32 for x in name),
            f"Invalid file reference {name!r}")
    p = PurePosixPath(name)
    require(p.parts and not p.is_absolute() and ".." not in p.parts and "\\" not in name and ":" not in name,
            f"Reference outside the model or invalid path {name!r}")
    return str(p)


def array(value, label):
    require(isinstance(value, list), label + " must be an array")
    return value


def objects(value, label):
    require(all(isinstance(x, dict) for x in array(value, label)), label + ": the elements must be objects")
    return value


def motion_name(entry):
    """Look up a motion by its tag or, for untagged entries, its file name."""
    for key in ("Type", "Tag"):
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return re.sub(r"\.motion3\.json$", "", PurePosixPath(entry["File"]).name, flags=re.I)


def one_model(names):
    found = [n for n in names if n.endswith(".model3.json") and
             "__MACOSX" not in n.split("/") and not PurePosixPath(n).name.startswith("._")]
    require(len(found) == 1, f"Narrow it to one .model3.json. Found: {len(found)}")
    return found[0]


def inspect(source, args, packing, *, check=None):
    """Read exact archive member paths without extractall. Stage only runtime references."""
    notes, risks, assets, used, folded = set(), [], {}, set(), set()
    is_zip = isinstance(source, ZipFile)
    if is_zip:
        names = set()
        require(sum(x.file_size for x in source.infolist()) <= BUDGET, "The extracted size exceeds the tool limit of 1 GiB")
        for info in source.infolist():
            name = relative(info.filename)
            require(not stat.S_ISLNK(info.external_attr >> 16), "Link inside the ZIP: " + name)
            if info.is_dir():
                continue
            require(name == info.filename and name not in names, "Duplicate or non-normalized path: " + name)
            names.add(name)
        if not any(n.endswith(".model3.json") and "__MACOSX" not in n.split("/")
                   and not PurePosixPath(n).name.startswith("._") for n in names):
            nested = sorted(n for n in names if n.lower().endswith(".zip")
                            and "__MACOSX" not in n.split("/") and not PurePosixPath(n).name.startswith("._"))
            if nested:
                preferred = [n for n in nested if n.lower().endswith("-model.zip")]
                raise ValueError("The outer ZIP has no .model3.json. Take out the inner model ZIP "
                                 "and check it on its own. Unverified candidates: " + str((preferred or nested)[:8]))
        manifest = one_model(names)
        prefix = manifest[:-len(PurePosixPath(manifest).name)]
        folder = {n[len(prefix):] for n in names if n.startswith(prefix)}
        if prefix:
            notes.add("Has a parent folder. Repacking puts model3 at the top level")
    else:
        path = source
        if path.is_dir():
            path = path / one_model(p.relative_to(path).as_posix() for p in path.rglob("*.model3.json"))
        require(path.is_file() and path.name.endswith(".model3.json"), "The input is a ZIP, a folder or a *.model3.json")
        root = path.parent.resolve()
        manifest = path.name
        folder = {p.name for p in root.iterdir() if p.is_file()}

    size = 0

    def get(ref):
        nonlocal size
        n = relative(ref)
        if n not in assets:
            key = unicodedata.normalize("NFC", n).casefold()
            require(key not in folded, f"Collision by case or Unicode: {n}")
            folded.add(key)
            if is_zip:
                require(n in folder, "Reference not found in the ZIP: " + n)
                data = source.read(prefix + n)
            else:
                p = root
                for part in PurePosixPath(n).parts:
                    p = p / part
                    require(not p.is_symlink(), "Links are not supported: " + n)
                require(p.resolve().is_relative_to(root) and p.is_file(), "Reference not found: " + n)
                require(p.stat().st_size + size <= BUDGET, "Exceeds the tool limit of 1 GiB")
                data = p.read_bytes()
            require(data, "Empty file: " + n)
            size += len(data)
            assets[n] = data
        return assets[n]

    def read(ref):
        n = relative(ref)
        require(n.lower().endswith(".json"), f"Check the extension of the JSON reference: {n}")
        data = get(n)
        try:
            raw = data.decode("utf-8-sig")
            obj = decode(raw)
            require(isinstance(obj, dict), "The JSON root must be an object")
            if data.startswith(b'\xef\xbb\xbf') or needs_format(raw):
                if n not in risks:
                    risks.append(n)
                if packing:
                    assets[n] = formatted(obj, raw)
            return obj
        except ValueError as e:
            raise ValueError(f"{n} — {e}") from e

    model_name = PurePosixPath(manifest).name
    original_manifest = get(model_name)
    model = read(model_name)
    require(model.get("Version") == 3, "Check the Version of model3")
    f = model["FileReferences"]
    require(isinstance(f, dict), "Check FileReferences")
    moc = get(f["Moc"])
    require(len(moc) >= 64 and moc.startswith(b"MOC3"), "Bad moc3 header")
    cdi = read(f["DisplayInfo"]) if "DisplayInfo" in f else {}
    cdi_ids = {p["Id"] for p in objects(cdi.get("Parameters", []), "CDI.Parameters")}
    textures = array(f["Textures"], "Textures")
    require(textures, "Textures is empty")
    for path in textures:
        image = get(path)
        require(path.lower().endswith(".png") and image.startswith(b"\x89PNG\r\n\x1a\n")
                and image[12:16] == b"IHDR" and b"IEND" in image[-32:], f"Check the PNG: {path}")
    for k in ("Physics", "Pose", "UserData", "MotionSync", "ParameterController"):
        if k in f:
            extra = read(f[k])
            if k == "Physics":
                for g in extra.get("PhysicsSettings", []):
                    used.update(i["Source"]["Id"] for i in g.get("Input", []))
                    for item in g.get("Output", []):
                        used.add(item["Destination"]["Id"])
                        require(0 < item["VertexIndex"] < len(g["Vertices"]), f"{f[k]}: VertexIndex out of range")
    unknown = set(f) - {"Moc", "DisplayInfo", "Textures", "Physics", "Pose", "UserData", "MotionSync",
                        "ParameterController", "Expressions", "Motions"}
    # Some extensions register additional JSON files in lists of File references.
    for key in sorted(unknown):
        refs = f[key]
        if isinstance(refs, list) and all(isinstance(e, dict) and ("File" in e or "file" in e) for e in refs):
            for entry in refs:
                read(entry.get("File", entry.get("file")))
            unknown.remove(key)
    if unknown:
        msg = "Check the unknown FileReferences one by one: " + str(sorted(unknown))
        require(not packing, msg)
        notes.add(msg)
    lip = []
    for group in objects(model.get("Groups", []), "Groups"):
        ids = array(group["Ids"], "Groups.Ids")
        if group.get("Target") == "Parameter":
            used.update(ids)
        if group["Name"] == "LipSync":
            lip.append(ids)
    require(len(lip) <= 1, "Duplicate LipSync")
    lips = set(lip[0]) if lip and lip[0] else {"ParamMouthOpenY"}
    if not lip or not lip[0]:
        notes.add("LipSync is missing or empty. Check how the fallback candidate ParamMouthOpenY actually moves")
    used.update(lips)
    motions = f.get("Motions", {})
    require(isinstance(motions, dict), "Check Motions")
    exp_ids, motion_ids, seen = set(), set(), set()
    for ex in objects(f.get("Expressions", []), "Expressions"):
        name = ex["Name"]
        require(isinstance(name, str) and name and name not in seen, f"Expression name empty or duplicated {name!r}")
        seen.add(name)
        exp = read(ex["File"])
        for p in objects(exp["Parameters"], ex["File"]):
            require(number(p["Value"]) and p.get("Blend", "Add") in ("Add", "Multiply", "Overwrite"),
                    "Check the Value / Blend of the expression: " + ex["File"])
            exp_ids.add(p["Id"])

    selectors = set()
    for group, entries in motions.items():
        for entry in objects(entries, group):
            path = relative(entry["File"])
            tag = motion_name(entry)
            selectors.update((path, tag, f"{group}/{tag}"))
            for k in ("FadeInTime", "FadeOutTime"):
                require(k not in entry or number(entry[k]), f"{path} — check {k}")
            require("Loop" not in entry or isinstance(entry["Loop"], bool), f"{path} — Loop must be a boolean")
            if entry.get("Sound"):
                sound = relative(entry["Sound"])
                require(sound.lower().endswith((".wav", ".mp3", ".ogg", ".m4a")), "Check the extension of Sound")
                get(sound)
            try:
                target_ids = exp_ids if group == "Expression" else motion_ids
                target_ids.update(check_motion(read(path), path, notes))
            except (ValueError, KeyError, TypeError) as e:
                raise ValueError(f"{path} — {e}") from e

    if check is not None:
        replacement = check(model, model_name, assets, args, notes, used)
        if replacement is not None:
            require(packing, "Use --pack to convert a manifest")
            formatted(model, original_manifest.decode("utf-8-sig"))
            assets[model_name] = formatted(replacement)
    else:
        for kind, expected, available in (("motion", args.motion, selectors), ("expression", args.expression, seen)):
            missing = set(expected) - available
            require(not missing, f"Required {kind} entries are missing {sorted(missing)}")
    used.update(exp_ids | motion_ids)
    for label, overlap in (("speech overlaps other controls", lips & (exp_ids | motion_ids)),
                           ("IDs shared by expressions and motions; check the composition", exp_ids & motion_ids),
                           ("not in the CDI; check against the MOC", used - cdi_ids if cdi else set())):
        if overlap:
            notes.add(label + " " + ", ".join(sorted(overlap)))

    for name in folder:
        if NOTICES.fullmatch(name):
            get(name)
        elif not is_zip and name not in assets and NOTICE_CANDIDATE.fullmatch(name):
            notes.add(f"Left out {name!r}. Check whether it contains a required notice")
    if is_zip:
        extra = names - {prefix + n for n in assets}
        for n in list(extra):
            if prefix and "/" not in n and NOTICES.fullmatch(n):
                require(n not in assets, "Rights notices duplicated in the parent and next to the model: " + n)
                assets[n] = source.read(n)
                extra.remove(n)
        if extra:
            notes.add(f"{len(extra)} unreferenced files are left out of repacking and extraction. Check terms of use and the like: " + str(sorted(extra)[:6]))
    print(f"{model_name} | moc3 SHA256 {hashlib.sha256(moc).hexdigest()}")
    print(f"expressions {len(seen)} | motions {sum(map(len, motions.values()))} | LipSync {','.join(sorted(lips))}")
    for note in sorted(notes):
        print("note", note)
    if risks:
        print("formatted" if packing else "needs formatting", f"{len(risks)} items. Check number separators, exponent notation, Unicode escapes and BOM", ", ".join(risks[:5]))
    return assets, risks


def check_motion(clip, path, notes):
    meta = clip["Meta"]
    duration = meta["Duration"]
    require(clip["Version"] == 3 and number(duration) and duration > 0 and number(meta["Fps"])
            and meta["Fps"] > 0, "Check Version / Duration / Fps")
    curves = objects(clip["Curves"], "Curves")
    count, points, ids = 0, len(curves), set()
    if not curves:
        notes.add("Empty curves: " + path)
    for c in curves:
        key = c["Id"]
        require(c["Target"] in ("Parameter", "Model", "PartOpacity"), "Unknown Target")
        if c["Target"] == "Parameter":
            ids.add(key)
        s = array(c["Segments"], "Segments")
        require(len(s) >= 2 and all(map(number, s)), f"{key}: invalid Segments")
        pos, t = 2, s[0]
        while pos < len(s):
            kind = s[pos]
            require(kind in (0, 1, 2, 3), f"{key}: segment type {kind}")
            width = 7 if kind == 1 else 3
            pos += width
            require(pos <= len(s) and s[pos-2] > t, f"{key}: check the segment length or times")
            t = s[pos-2]
            count += 1
            points += width // 2
        if t > duration + 1e-4 or s[0] < 0:
            notes.add("Curve outside the time range: " + path)
    for field, expected in (("CurveCount", len(curves)), ("TotalSegmentCount", count), ("TotalPointCount", points)):
        require(number(meta[field]) and meta[field] == expected, f"{field} is {meta[field]} (measured {expected})")
    return ids


def parser(description, *, motion="require motion names, group/name or file paths", expression="require full expression names"):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("input", type=Path, help="ZIP / *.model3.json / export folder")
    p.add_argument("--pack", type=Path, help="build a new, formatted runtime ZIP")
    p.add_argument("--stage", type=Path, help="copy runtime references to a NEW directory for SDK checks")
    p.add_argument("--motion", nargs="+", default=[], help=motion)
    p.add_argument("--expression", nargs="+", default=[], help=expression)
    return p


def run(args, inspector):
    for dest in (args.pack, args.stage):
        require(not dest or not (dest.exists() or dest.is_symlink()), f"Protecting the existing output {dest}")
    if args.input.suffix.lower() == ".zip":
        with ZipFile(args.input) as z:
            assets, risks = inspector(z, args, bool(args.pack))
    else:
        assets, risks = inspector(args.input, args, bool(args.pack))
    if args.pack:
        require(args.pack.suffix.lower() == ".zip", "The output must be a .zip")
        buf = io.BytesIO()
        with ZipFile(buf, "w") as z:
            for name, data in sorted(assets.items()):
                z.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED, compresslevel=6)
        with ZipFile(buf) as z:
            require(not z.testzip() and all(z.read(k) == v for k, v in assets.items()), "Error rereading the ZIP")
        with args.pack.open("xb") as out:
            out.write(buf.getbuffer())
        print("ZIP", args.pack, len(assets), "files | SHA256", hashlib.sha256(buf.getbuffer()).hexdigest())
    if args.stage:
        from asset_storage import write_new
        export = args.input.resolve().parent / "export" if args.input.name.endswith("-model.zip") else None
        args.stage.mkdir(mode=0o700)
        for name, data in assets.items():
            ref = relative(name)
            p = args.stage / ref
            p.parent.mkdir(parents=True, exist_ok=True)
            write_new(p, data, export=export / ref if export else None)
        print("for verification:", args.stage)
    if risks and not args.pack:
        print("Compatibility risk. --pack <new name>.zip can format it into a separate file.")
        return 2
    print("Static checks complete. Check playback and appearance with the SDK.")
    return 0


def main():
    return run(parser(__doc__).parse_args(), inspect)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, KeyError, AttributeError, BadZipFile,
            RuntimeError, OverflowError, NotImplementedError) as exc:
        print("check error:", exc, file=sys.stderr)
        sys.exit(1)
