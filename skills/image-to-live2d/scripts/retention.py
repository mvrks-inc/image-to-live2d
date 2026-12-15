"""Keep recent runs intact and retire verified, reproducible previews from older drafts."""
import argparse
from contextlib import contextmanager, nullcontext
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time
import unicodedata
import zipfile

import toolchain

DAY = 24 * 60 * 60
RECORD = ".live2d-run.json"
PIN = ".live2d-keep"
LOCK = ".live2d-busy"
RUN = re.compile(r"run-[0-9]+")
QA = re.compile(r"qa-[0-9]+(?:[-_][a-zA-Z0-9]+)*")
PREVIEW = re.compile(r"review/(?:clips/[0-9]+\.mp4|faces/[0-9]+\.png|coverage/[0-9]+\.gray\.gz)"
                     r"|strands/(?:full|hair|compare)\.mp4")
STAGE = re.compile(r"review/stage/(?:[\w.-]+/)*[\w.-]+\.(?:moc3|png|motion3\.json|exp3\.json)")
INSPECTION = re.compile(r"face/(?:angles|expressions|detail)/[1-9]\.png|hair/(?:compare|full|held|isolated)\.mp4")


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def normal(s):
    return unicodedata.normalize("NFKC", s).casefold()


def enabled(root, name, files=()):
    path = toolchain.home() / "retention.json"
    if not RUN.fullmatch(root.name) or not name.strip():
        return False
    try:
        cfg = load(path)
    except FileNotFoundError:
        if path.is_symlink():
            return False
        cfg = {}
    except (OSError, ValueError) as exc:
        print(f"Draft cleanup disabled: {exc}", file=sys.stderr)
        return False
    if not isinstance(cfg, dict) or cfg.get("enabled", True) is not True:
        return False
    prefixes = tuple(normal(s) for s in cfg.get("protect_names", []))
    if any(prefix in normal(name) for prefix in prefixes):
        return False
    folders = {root, *(p.parent for p, _ in files)}
    if prefixes and any(normal(s).startswith(prefixes) for folder in folders for s in folder.parts):
        return False
    for entry in cfg.get("protect_paths", []):
        protected = Path(normal(str(Path(entry).expanduser().resolve())))
        if any(Path(normal(str(p))).is_relative_to(protected) for p in (root, *(p for p, _ in files))):
            return False
    return True


def regular(path):
    s = path.lstat()
    if (not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or path.resolve() != path
            or getattr(s, "st_flags", 0) & 0x40000000):
        raise ValueError(f"Not a local regular file: {path}")
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns


def stream_hash(stream):
    checksum = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1 << 20), b""):
        checksum.update(chunk)
    return checksum.hexdigest()


def digest(path):
    before = regular(path)
    with path.open("rb") as f:
        checksum = stream_hash(f)
    if before != regular(path):
        raise ValueError(f"Changed during verification: {path}")
    return checksum


def save(root, data):
    with tempfile.NamedTemporaryFile(dir=root, mode="w", encoding="utf8", delete=False) as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
    Path(f.name).replace(root / RECORD)


@contextmanager
def busy(root):
    """Readers and cleanup take the same exclusive lock. An interrupted lock protects the run."""
    lock = root / LOCK
    lock.mkdir()
    try:
        yield
    finally:
        lock.rmdir()


def auditing(root):
    return busy(root) if (root / RECORD).is_file() else nullcontext()


def snapshot(folder, pattern, locations):
    result = {}
    for location in locations:
        base = folder / location
        if base.is_dir() and base.resolve() == base:
            for path in base.rglob("*"):
                rel = path.relative_to(folder).as_posix()
                if pattern.fullmatch(rel):
                    result[rel] = digest(path)
    return result


def produced(root, references=()):
    """Called only for a fresh production folder, after both contracts have been written."""
    if not RUN.fullmatch(root.name):
        return
    name = load(root / "build/project.json")["name"]
    if not enabled(root, name):
        return
    contract = load(root / "contract.json")
    package, = (root / "build").glob("*-model.zip")
    previews = {k: v for k, v in contract["sha256"].items() if PREVIEW.fullmatch(k)}
    previews.update(snapshot(root, STAGE, ["review/stage"]))
    with busy(root):
        save(root, dict(root=str(root), name=name, created=time.time_ns(), status="pending",
                        contract=digest(root / "contract.json"), package=package.name,
                        zip=contract["sha256"]["build/" + package.name], previews=previews))
    print("Draft cleanup is on. After 24 hours, older reviewed drafts may lose intermediate previews. "
          "The latest two reviewed versions stay intact. Use retention.py RUN --keep to protect a run.")
    sweep(root, apply=True, references=references)


def inspection_started(root):
    if not (root / RECORD).is_file():
        return
    with busy(root):
        data = load(root / RECORD)
        if data["root"] == str(root) and data["status"] != "cleaned":
            data.update(status="pending", reviewed=None, qa=None)
            save(root, data)


def inspection_passed(root, out):
    if not (root / RECORD).is_file() or out.parent != root.parent or not QA.fullmatch(out.name):
        return
    with busy(root):
        data = load(root / RECORD)
        if data["root"] != str(root) or data["status"] != "pending" or not enabled(root, data["name"]):
            return
        report = load(out / "result.json")
        package = report["checks"]["package"]
        if (report["status"] != "needs_review" or report["diagnostic_only"] or report["failures"]
                or report["numeric_ok"] is not True or package["ok"] is not True
                or package["contract_sha256"] != data["contract"] or package["zip_sha256"] != data["zip"]):
            return
        data.update(status="visual_pending", qa=out.name, report=digest(out / "result.json"),
                    images=snapshot(out, INSPECTION, ["face", "hair"]))
        save(root, data)
    print(f"After visual review, mark a superseded draft with retention.py {root} --reviewed. "
          "Reserve --keep for a final delivery or a permanent reference. "
          "Leave temporary comparisons unmarked.")


def verify(root, data):
    qa = data["qa"]
    package = data["package"]
    if (data["root"] != str(root) or not QA.fullmatch(qa) or Path(package).name != package
            or not package.endswith("-model.zip")):
        raise ValueError("The run location has changed")
    out = root.parent / qa
    archive = root / "build" / package
    for path, expected in ((root / "contract.json", data["contract"]),
                           (root / "build/contract.json", data["contract"]),
                           (out / "result.json", data["report"]), (archive, data["zip"])):
        if digest(path) != expected:
            raise ValueError(f"Changed since inspection: {path}")
    hashes = load(root / "contract.json")["sha256"]
    for rel in ("build/project.json", "build/source.png", "build/layers.psd"):
        if digest(root / rel) != hashes[rel]:
            raise ValueError(f"Source changed since inspection: {rel}")
    if load(root / "build/project.json")["name"] != data["name"]:
        raise ValueError("The project name has changed")
    return out, archive


def candidates(root, data):
    out, archive = verify(root, data)
    if os.path.lexists(out / PIN):
        return []
    result = []
    with zipfile.ZipFile(archive) as z:
        for folder, files in [(root, data["previews"]), (out, data["images"])]:
            for rel, expected in files.items():
                path = folder / rel
                stage = folder == root and STAGE.fullmatch(rel)
                allowed = PREVIEW if folder == root else INSPECTION
                if (".." in Path(rel).parts or not (stage or allowed.fullmatch(rel))
                        or path.resolve() != path or not path.is_relative_to(folder)):
                    raise ValueError(f"Unexpected preview: {rel}")
                stamp = regular(path)
                if digest(path) != expected:
                    raise ValueError(f"Edited preview: {path}")
                if stage:
                    with z.open(rel[len("review/stage/"):]) as f:
                        if stream_hash(f) != expected:
                            raise ValueError(f"The ZIP does not contain the same data: {rel}")
                result.append((path, stamp))
    return result


def sweep(current, apply=False, references=()):
    """Only consider registered siblings with the same model name in the same folder."""
    state = load(current / RECORD)
    name = state["name"]
    if state["root"] != str(current) or not enabled(current, name):
        return
    runs = []
    for root in current.parent.glob("run-*"):
        if not RUN.fullmatch(root.name) or root.resolve() != root or not (root / RECORD).is_file():
            continue
        regular(root / RECORD)
        data = load(root / RECORD)
        if (data["root"] == str(root) and data["name"] == name
                and data["status"] in ("reviewed", "kept") and enabled(root, name)):
            runs.append((data["created"], root))
    total = 0
    active = [Path(p).resolve() for p in references if p]
    for _, root in sorted(runs, reverse=True)[2:]:
        if any(p.is_relative_to(root) for p in active):
            continue
        if os.path.lexists(root / PIN) or os.path.lexists(root / LOCK):
            continue
        try:
            with busy(root):
                data = load(root / RECORD)
                if (data["status"] != "reviewed" or data["name"] != name or
                        not 0 < data["reviewed"] <= time.time() - DAY):
                    continue
                files = candidates(root, data)
                if not files or not enabled(root, name, files):
                    continue
                size = sum(stamp[2] for _, stamp in files)
                if apply:
                    if any(regular(p) != st for p, st in files):
                        continue
                    qa_pin = root.parent / data["qa"] / PIN
                    for path, stamp in files:
                        if regular(path) != stamp or os.path.lexists(root / PIN) or os.path.lexists(qa_pin):
                            raise ValueError("Files changed during cleanup")
                        path.unlink()
                    data.update(status="cleaned", removed_bytes=size, cleaned=time.time())
                    save(root, data)
                total += size
                print("Removed" if apply else "Would remove", len(files), "preview files from", root)
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as e:
            print(f"Skipped {root}: {e}", file=sys.stderr)
    if total or not apply:
        print(f"{'Removed' if apply else 'Eligible'}: {total / 1e6:.1f} MB of files "
              "(disk space may be smaller with compression or shared blocks)")


def optional(fn, *args):
    try:
        fn(*args)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, zipfile.BadZipFile) as e:
        print(f"Skipped draft cleanup: {e}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--reviewed", action="store_true", help="Visual checks passed. This is a disposable draft.")
    mode.add_argument("--keep", action="store_true", help="Always keep this run intact.")
    mode.add_argument("--apply", action="store_true", help="Apply the same rules as automatic cleanup now.")
    args = parser.parse_args()
    root = args.run.resolve(strict=True)
    if not RUN.fullmatch(root.name) or not (root / RECORD).is_file():
        print("This run is not managed. Nothing to remove.")
        return
    if not args.keep and not enabled(root, load(root / RECORD)["name"]):
        print("Draft cleanup is disabled for this run.")
        return
    if args.keep or args.reviewed:
        with busy(root):
            data = load(root / RECORD)
            if args.keep:
                if not os.path.lexists(root / PIN):
                    (root / PIN).touch(exist_ok=False)
                if data["status"] in ("visual_pending", "reviewed"):
                    data.update(status="kept")
                    save(root, data)
                print("Keeping", root)
                return
            if os.path.lexists(root / PIN) or data["status"] != "visual_pending":
                raise ValueError("Only unpinned drafts that passed the full inspection can be marked reviewed")
            verify(root, data)
            data.update(status="reviewed", reviewed=time.time())
            save(root, data)
    sweep(root, apply=args.reviewed or args.apply)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
