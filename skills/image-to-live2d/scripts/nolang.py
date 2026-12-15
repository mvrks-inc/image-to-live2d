#!/usr/bin/env python3
"""Check NoLang compatibility or export a separate ZIP for a NoLang video."""
import sys
from collections import Counter
from pathlib import Path
from subprocess import CalledProcessError
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

import action_metadata
import model_package
from model_package import formatted, needs_format, number, objects, relative, require


EXP = set("happy amused proud sad disappointed angry annoyed fear surprise disgust gentle "
          "excited thinking embarrassed confused tired serious love sweating".split())
ACT = EXP | set("point nod shake_head bow wave clap thumbs_up thumbs_down fist_pump "
                "facepalm head_tilt jump spin shrug emphasize".split())
WEB_LIMIT = 100 * 1024 ** 2


def is_custom_id(value):
    return action_metadata.is_custom_id(value) and value.startswith("custom_") and len(value) <= 64


def declared_id(name, ids):
    """Match an exact ID or its longest prefix before a variant suffix."""
    return max((key for key in ids if name == key or name.startswith(key + "_")), key=len, default=name)


def expression_tag(name, custom_ids=()):
    """Resolve exp3 candidate names with the longest declared ID at an underscore boundary."""
    if not name.startswith("NOLANG_E_"):
        return ""
    rest = name.removeprefix("NOLANG_E_")
    if not rest.startswith("custom_"):
        return rest.split("_", 1)[0]
    return declared_id(rest, custom_ids)


def custom_declarations(model, *, motion=False):
    """Validate one custom namespace without mutating display text or inserting defaults."""
    key = "NolangCustomMotions" if motion else "NolangCustomExpressions"
    entries = model.get(key)
    if entries is None:
        return {}
    version = model.get("NolangSchemaVersion")
    require(number(version) and version == 1, key + " requires NolangSchemaVersion: 1")
    require(isinstance(entries, dict) and len(entries) <= 32, key + " must be an object with up to 32 entries")
    action_metadata.validate_entries(entries, key, motion=motion)
    for tag, spec in entries.items():
        path = f"{key}.{tag}"
        require(is_custom_id(tag), path + ": ID must start with custom_ and fit in 64 characters")
        for lang, label in spec["Label"].items():
            require(len(label.strip()) <= 40, f"{path}.Label.{lang} exceeds 40 characters")
        require("Description" in spec, path + ".Description is required")
        require(len(spec["Description"].strip()) <= 200, path + ".Description exceeds 200 characters")
    return entries


def convert_declarations(output, key):
    """Build separate ID maps for expressions and motions, leaving the source entries intact."""
    if key not in output:
        return {}
    target = "Nolang" + key
    require(target not in output, f"Found both {key} and {target}. Choose one declaration before conversion")
    entries = action_metadata.validate_entries(output.pop(key), key, motion=key == "CustomMotions")
    ids, converted = {}, {}
    for tag, spec in entries.items():
        new = tag if tag.startswith("custom_") else "custom_" + tag
        require(new not in converted, f"{key}: both {new.removeprefix('custom_')} and {new} map to {new}")
        ids[tag] = new
        labels = spec["Label"]
        description = labels.get("en") or labels.get("ja") or next(iter(labels.values()))
        converted[new] = dict(spec)
        converted[new].setdefault("Description", description)
    output[target] = converted
    return ids


def convert_model(model):
    """Translate the model's action names and metadata without editing any runtime assets."""
    output = {"Version": model["Version"], "NolangSchemaVersion": 1, **model}
    if "Pointing" in output:
        require("NolangBody" not in output, "Found both Pointing and NolangBody. Choose one declaration before conversion")
        output["NolangBody"] = output.pop("Pointing")
    faces = convert_declarations(output, "CustomExpressions")
    actions = convert_declarations(output, "CustomMotions")
    refs = output["FileReferences"] = dict(model["FileReferences"])
    groups = refs["Motions"] = dict(refs.get("Motions", {}))
    if "Motion" not in groups:
        groups["Motion"] = groups.pop("Emotion", []) + groups.pop("Gesture", [])
    for group, ids in (("Motion", actions), ("Expression", faces)):
        if group not in groups or not ids:
            continue
        groups[group] = [dict(item) for item in groups[group]]
        for item in groups[group]:
            field = "Tag" if group == "Motion" and item.get("Type") is None else "Type"
            tag = item.get(field)
            if isinstance(tag, str) and tag in ids:
                item[field] = ids[tag]
    if "Expressions" in refs:
        names = set()
        entries = []
        for item in refs["Expressions"]:
            tag = item["Name"]
            if tag.startswith(("NOLANG_E_", "NOLANG_P")):
                name = tag
            elif tag in EXP and tag not in faces:
                name = f"NOLANG_E_{tag}_01"
            else:
                base = declared_id(tag, faces)
                require(base in faces or tag.startswith("custom_"),
                        f"Choose a standard or declared custom expression tag for {tag!r} before conversion")
                name = "NOLANG_E_" + faces.get(base, base) + tag[len(base):]
            require(name not in names, f"Duplicate expression name after conversion: {name}")
            names.add(name)
            entries.append(dict(item, Name=name))
        refs["Expressions"] = entries
    return output


def check_compatibility(model, model_name, assets, args, notes, used):
    """Check the service metadata. Return a new manifest only for explicit conversion."""
    converted = None
    if getattr(args, "convert", None):
        model = converted = convert_model(model)
    f = model["FileReferences"]
    require("DisplayInfo" in f, "NoLang requires DisplayInfo")
    require("NolangBody" not in f, "Put NolangBody at the root of model3")
    if "NolangBody" in model:
        import point_check
        moc = assets[relative(f["Moc"])]
        measured = point_check.validate(model, moc)
        body = model["NolangBody"]
        if "Arms" not in body or "Eyes" not in body:
            notes.add("NolangBody does not have both Arms and Eyes")
        if getattr(args, "sdk", None):
            # Use the exact bytes inspected or about to be packed, including for ZIPs.
            with TemporaryDirectory(prefix="nolang-point-") as tmp:
                local = Path(tmp) / model_name
                payload = local.parent / relative(f["Moc"])
                payload.parent.mkdir(parents=True, exist_ok=True)
                payload.write_bytes(moc)
                local.write_bytes(formatted(model) if converted is not None else assets[model_name])
                report = point_check.probe(local, args.sdk, args.core)
            print(f"NolangBody Core: checked {len(report['arms'])} pointing poses and {len(body.get('Eyes', []))} irises")
            for row in report["arms"]:
                print(f"NolangBody Core {row['mesh']} vertices {row['vertices']} "
                      f"opacity {row['opacity']:.4g} finger length {row['length']:.2f}px")
        elif measured:
            notes.add("Checked the NolangBody IDs, vertices and ranges statically. The hand shape display and finger length are checked with --sdk"
                      if "Arms" in body else "Checked the NolangBody declarations and references statically")
        elif body:
            raise ValueError("The NolangBody references cannot be checked statically for this MOC format. Add --sdk")
    if f.get("NolangAnimatedExpressions"):
        notes.add("Check the NolangAnimatedExpressions extension separately. Not counted as normal expression candidates")
    scales = set()
    for scale in objects(model.get("NolangMotionParameterScales") or [], "NolangMotionParameterScales"):
        key = scale.get("Id", scale.get("id"))
        val = scale.get("Scale", scale.get("scale"))
        require(isinstance(key, str) and key.strip() and key.strip() not in scales
                and number(val) and 0 <= val <= 1, "NolangMotionParameterScales: duplicate ID or out of range")
        scales.add(key.strip())
    used.update(scales)
    motions = f.get("Motions", {})
    current = "NolangSchemaVersion" in model
    if current:
        v = model["NolangSchemaVersion"]
        require(number(v) and v == 1 and "Motion" in motions and not ({"Gesture", "Emotion"} & motions.keys()),
                "NolangSchemaVersion must be the number 1, the Motion array is required, and it cannot be mixed with the old Emotion/Gesture")
    else:
        require("Motion" not in motions, "Motions.Motion needs the top-level NolangSchemaVersion (the number 1)")
    custom_faces = custom_declarations(model)
    custom_actions = custom_declarations(model, motion=True)
    faces, action, idle = [], [], []
    for ex in f.get("Expressions", []):
        name = ex["Name"]
        if name.startswith("NOLANG_E_"):
            tag = expression_tag(name, custom_faces)
            require(tag in EXP or tag in custom_faces, f"Unknown or undeclared expression {name}")
            faces.append(tag)
        elif not name.startswith("NOLANG_P"):
            notes.add(f"Not assigned to an expression tag: {name}")

    for group, entries in motions.items():
        for entry in entries:
            path = entry["File"]
            tag = entry.get("Type") if entry.get("Type") is not None else entry.get("Tag")
            if group == "Idle":
                if tag not in ("S", "L", "SL", "LS"):
                    notes.add(f"S/L/SL are recommended for the idle Type: {path}")
                idle.append(str(tag))
            elif group == "Expression":
                # A motion3 in Expression is an animated face. Its Type has no Tag fallback.
                tag = entry.get("Type")
                require(isinstance(tag, str) and (tag in EXP or tag in custom_faces),
                        f"Missing, unknown or undeclared moving expression Type {tag!r} ({path})")
                faces.append(tag)
            elif group in ("Motion", "Gesture", "Emotion"):
                require(isinstance(tag, str) and (tag in ACT or tag in custom_actions),
                        f"Missing, unknown or undeclared motion Type {tag!r} ({path})")
                action.append(tag)
            else:
                notes.add("Group not assigned to NoLang one-shot motions: " + group)

    for key, declared, tags in (("NolangCustomExpressions", custom_faces, faces),
                                ("NolangCustomMotions", custom_actions, action)):
        unused = declared.keys() - set(tags)
        require(not unused, f"{key} has unused declarations {sorted(unused)}")
    if not idle:
        notes.add("No idles of its own. It relies on the default behavior, so preview speaking and listening")
    if not action:
        notes.add("No one-shot motions that can be called explicitly")
    if not faces:
        notes.add("No switchable expressions")
    for kind, expect, tags in (("motion", args.motion, action), ("expression", args.expression, faces)):
        missing = set(expect) - set(tags)
        require(not missing, f"Required {kind} tags are missing {sorted(missing)}")
        dup = [k for k, v in Counter(tags).items() if v > 1]
        if dup:
            notes.add(f"Several {kind} candidates share a tag; the same acting is not guaranteed every time {dup}")
    if getattr(args, "v1", False) and not current:
        groups = dict(motions)
        groups["Motion"] = groups.pop("Emotion", []) + groups.pop("Gesture", [])
        converted = dict(model, NolangSchemaVersion=1, FileReferences=dict(f, Motions=groups))
        current = True

    print("NoLang", "v1" if current else "old format")
    print(f"idles {len(idle)} {','.join(idle)}")
    if custom_faces or custom_actions:
        print(f"custom expressions {len(custom_faces)} | custom motions {len(custom_actions)}")
    print("one-shots", " ".join(action) or "—")
    print("expressions", " ".join(faces) or "—")
    return converted


def inspect(source, args, packing):
    return model_package.inspect(source, args, packing, check=check_compatibility)


AUTO = Path("<setup>")


def main():
    parser = model_package.parser(__doc__, motion="require specific motion tags", expression="require specific expression tags")
    parser.add_argument("--convert", type=Path, metavar="NEW.zip",
                        help="write a separate NoLang ZIP from this skill's model, keeping the source unchanged")
    parser.add_argument("--v1", action="store_true", help="convert legacy action groups on --pack")
    parser.add_argument("--sdk", type=Path, nargs="?", const=AUTO, help="Measure NolangBody with the Cubism Native SDK. "
                        "Alone, uses the SDK setup found; or give its root")
    parser.add_argument("--core", type=Path, help="The Core library that comes with the same SDK (default: the one setup picked)")
    args = parser.parse_args()
    if args.convert:
        require(not args.pack and not args.v1, "Use --convert on its own without --pack or --v1")
        args.pack = args.convert
    if args.sdk or args.core:
        import toolchain
        args.sdk = toolchain.sdk(None if args.sdk == AUTO else args.sdk)
        args.core = toolchain.core(args.core)
        require(bool(args.sdk) and bool(args.core), "Set up the SDK (scripts/setup.sh) or give --sdk DIR and --core FILE")
    require(not args.v1 or args.pack, "Use --v1 together with --pack")
    status = model_package.run(args, inspect)
    for path in (args.input, args.pack):
        if path and path.suffix.lower() == ".zip" and path.stat().st_size > WEB_LIMIT:
            print(f"note: {path.name} is over 100 MiB. Check the limit of the registration screen")
    return status


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, KeyError, AttributeError, BadZipFile,
            RuntimeError, OverflowError, NotImplementedError, CalledProcessError) as exc:
        print("check error:", exc, file=sys.stderr)
        sys.exit(1)
