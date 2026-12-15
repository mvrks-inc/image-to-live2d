#!/usr/bin/env python3
"""Write a read-only viewer page for a finished model, to show it to the user.

  "$PY" "$SKILL/scripts/viewer.py" work/delivery/NAME-model.zip --out work/review-01/viewer.html

The input is a model ZIP, a .model3.json, or a folder with one .model3.json. The page is one
HTML file that opens with a double click: the .moc3, textures, expressions, gestures, physics and
display info are embedded (compressed), and the user switches expressions and gestures and moves
parameters with sliders in the browser. Nothing is saved.

It needs the user's own Cubism SDK for Web, set up with `sh scripts/setup.sh --web-only`: its Core
(live2dcubismcore.min.js) and its Framework, which setup builds into one script (framework.js).
Neither is copied into the page; the page loads both from their paths on this computer, and the
Framework does all the playing and drawing.
"""
import argparse
import base64
import gzip
import html
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import toolchain  # noqa: E402
import viewer_catalog  # noqa: E402

SCRIPTS = ("stage.js", "app.js")   # order matters: app.js starts the page
MAX_TOTAL = 512 * 1024 * 1024
WEB_SDK_PAGE = "https://www.live2d.com/en/sdk/download/web/"


class Stop(Exception):
    pass


def safe_ref(ref):
    """A relative path inside the model, as the model files write it."""
    if not isinstance(ref, str) or not ref or "\\" in ref or ":" in ref or ref.startswith("/"):
        raise Stop(f"Invalid file reference {ref!r} in the model")
    parts = PurePosixPath(ref).parts
    if ".." in parts or "." in parts:
        raise Stop(f"File reference outside the model: {ref}")
    return str(PurePosixPath(*parts))


class Source:
    """Reads files of one model from a ZIP or a folder, by path relative to the model root."""

    def __init__(self, path):
        path = Path(path).expanduser()
        self.zip = None
        if path.is_file() and path.suffix.lower() == ".zip":
            self.zip = zipfile.ZipFile(path)
            names = [n for n in self.zip.namelist() if not n.endswith("/")]
            manifests = [n for n in names if n.lower().endswith(".model3.json") and "__MACOSX" not in n]
            self.names = set(names)
        elif path.is_file() and path.name.lower().endswith(".model3.json"):
            self.root = path.parent
            manifests = [path.name]
        elif path.is_dir():
            self.root = path
            manifests = sorted(p.relative_to(path).as_posix() for p in path.rglob("*.model3.json"))
        else:
            raise Stop(f"{path} is not a model ZIP, a .model3.json or a folder")
        if len(manifests) != 1:
            raise Stop(f"{path} must hold exactly one .model3.json (found {len(manifests)})")
        self.manifest = manifests[0]
        self.base = str(PurePosixPath(self.manifest).parent)
        self.base = "" if self.base == "." else self.base + "/"
        self.total = 0

    def read(self, name):
        if self.zip:
            if name not in self.names:
                raise Stop(f"{name} is referenced but not in the ZIP")
            data = self.zip.read(name)
        else:
            p = (self.root / name).resolve()
            if not p.is_relative_to(self.root.resolve()) or not p.is_file():
                raise Stop(f"{name} is referenced but missing")
            data = p.read_bytes()
        self.total += len(data)
        if self.total > MAX_TOTAL:
            raise Stop("The model is larger than the viewer takes (512 MB)")
        return data


def referenced(settings):
    """Every file the .model3.json points to that the viewer uses."""
    refs = settings.get("FileReferences")
    if not isinstance(refs, dict) or not isinstance(refs.get("Moc"), str):
        raise Stop("The .model3.json has no FileReferences.Moc")
    textures = refs.get("Textures")
    if not isinstance(textures, list) or not textures:
        raise Stop("The .model3.json has no Textures")
    files = [refs["Moc"], *textures]
    for key in ("Physics", "Pose", "DisplayInfo"):
        if isinstance(refs.get(key), str) and refs[key]:
            files.append(refs[key])
    for e in refs.get("Expressions") or []:
        files.append(e.get("File"))
    for group in (refs.get("Motions") or {}).values():
        for e in group:
            files.append(e.get("File"))
    out = []
    for f in files:
        f = safe_ref(f)
        if f not in out:
            out.append(f)
    return out


def web_file(given, env, key):
    value = given or os.environ.get(env) or toolchain.settings().get(key)
    if not value:
        return None
    path = Path(value).expanduser().resolve()
    return path if path.is_file() else None


def page(source, core, framework, title):
    title = title.strip()
    if title.casefold() == "live2d":
        title = ""
    settings_bytes = source.read(source.manifest)
    settings = json.loads(settings_bytes.decode("utf-8-sig"))
    files = {source.manifest: settings_bytes}
    for ref in referenced(settings):
        files[source.base + ref] = source.read(source.base + ref)
    moc = files[source.base + safe_ref(settings["FileReferences"]["Moc"])]
    if moc[:4] != b"MOC3":
        raise Stop("The .moc3 does not start with MOC3")
    assets, ids = [], {}
    for k, (name, data) in enumerate(files.items()):
        ids[name] = f"f{k}"
        packed = base64.b64encode(gzip.compress(data, compresslevel=6, mtime=0)).decode("ascii")
        assets.append(f'<script type="application/octet-stream" id="f{k}">{packed}</script>')
    cdi_ref = (settings.get("FileReferences") or {}).get("DisplayInfo")
    cdi = None
    if isinstance(cdi_ref, str) and source.base + safe_ref(cdi_ref) in files:
        try:
            cdi = json.loads(files[source.base + safe_ref(cdi_ref)].decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError):
            cdi = None
    manifest = {"title": title, "model3": source.manifest, "files": ids, "core": str(core),
                "framework": str(framework), "catalog": viewer_catalog.catalog(settings, cdi)}
    script = "\n".join((HERE / "viewer" / name).read_text(encoding="utf-8") for name in SCRIPTS)
    if "</script" in script.lower():
        raise Stop("viewer scripts must not contain a closing script tag")
    template = (HERE / "viewer" / "viewer.html.in").read_text(encoding="utf-8")
    fields = {
        "MANIFEST": json.dumps(manifest, ensure_ascii=False).replace("<", r"\u003c"),
        "ASSETS": "\n".join(assets),
        "CORE_URL": html.escape(core.as_uri(), quote=True),
        "FRAMEWORK_URL": html.escape(framework.as_uri(), quote=True),
        "NOLANG_LOGO": (HERE / "viewer" / "nolang-logo.svg").read_text(encoding="utf-8").strip(),
        "PAGE_TITLE": html.escape(f"{title} — Avatar Viewer" if title else "Avatar Viewer"),
        "TITLE": html.escape(title),
        "SCRIPT": script,
    }
    return re.sub(r"@([A-Z_]+)@", lambda match: fields[match[1]], template)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("model", help="A model ZIP, a .model3.json, or a folder with one .model3.json")
    p.add_argument("--out", required=True, help="The HTML file to write (a new file)")
    p.add_argument("--core", help="live2dcubismcore.min.js, if not the one setup recorded")
    p.add_argument("--framework", help="The Framework that setup built (framework.js), if not the recorded one")
    p.add_argument("--title", help="The name shown in the page (default: the .model3.json name)")
    a = p.parse_args(argv)
    out = Path(a.out).expanduser()
    try:
        core = web_file(a.core, "CUBISM_WEB_CORE", "web_core")
        framework = web_file(a.framework, "CUBISM_WEB_FRAMEWORK", "web_framework")
        if not core or not framework:
            command = "python scripts\\setup.py --web-only" if os.name == "nt" else "sh scripts/setup.sh --web-only"
            raise Stop("The Cubism SDK for Web (its Core and the built Framework) is not set up, so no viewer was "
                       "written. Ask the user to download "
                       f"the Cubism SDK for Web zip from {WEB_SDK_PAGE} (they accept Live2D's license there), "
                       f"leave it in ~/Downloads, and run `{command}`. Until then, show the existing previews "
                       "(reel.mp4, pairs/, first/compare.png); do not write a page by hand.")
        if out.exists():
            raise Stop(f"{out} already exists. Give a new file name")
        if not out.parent.is_dir():
            raise Stop(f"{out.parent} does not exist")
        source = Source(a.model)
        title = a.title or PurePosixPath(source.manifest).name[: -len(".model3.json")]
        text = page(source, core, framework, title)
    except (Stop, zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError) as e:
        print(f"viewer: {e}", file=sys.stderr)
        return 2
    fd, tmp = tempfile.mkstemp(prefix=".viewer-", suffix=".html", dir=out.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        toolchain.publish_temp(tmp, out)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    print(f"Wrote {out} ({out.stat().st_size / 1e6:.1f} MB). The user opens it with a double click; "
          f"it loads the Core and the Framework from {framework.parent}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
