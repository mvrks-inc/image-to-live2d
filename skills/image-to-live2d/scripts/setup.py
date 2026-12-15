#!/usr/bin/env python3
"""First-time setup. On Windows run this with Python 3.12 or later and MSYS2 UCRT64 on PATH.
On macOS and Linux run `sh scripts/setup.sh`, which first prepares Python.

What it does, all inside the skill's own folder (AGENT_LIVE2D_HOME, by default ~/.image-to-live2d):
  1. On Windows, uses libpng and Cairo from MSYS2 UCRT64.
     On macOS and Linux, builds them from pinned source releases, checked by SHA-256,
     with your C/C++ compiler (Xcode Command Line Tools on macOS, build-essential on Linux).
  2. Reuses your configured Cubism SDK for Native or copies it from ~/Downloads (the zip, or the folder
     it was extracted into). Use --sdk or --sdk-zip to select a different SDK.
  3. Finds the Cubism SDK for Web in ~/Downloads the same way, if you downloaded it, takes its Core
     (live2dcubismcore.min.js) and builds its Framework into one script with esbuild (pinned, installed on
     first use) for the viewer (viewer.py). Only the viewer needs it.
  4. Writes config.json, which every script reads (scripts/toolchain.py), and runs doctor.py.
Nothing outside that folder is changed. The SDK zips and folders are not moved, changed or sent anywhere.

  sh scripts/setup.sh                       # everything
  sh scripts/setup.sh --sdk-zip PATH.zip    # a zip somewhere else
  sh scripts/setup.sh --sdk DIR             # an SDK you already extracted
  sh scripts/setup.sh --web-only            # only the Core and Framework from the Web SDK zip (for the viewer)
  sh scripts/setup.sh --web-sdk-zip PATH.zip # the Web SDK zip is somewhere else
  sh scripts/setup.sh --check               # only report what is in place
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import toolchain  # noqa: E402

# Pinned source releases, so that every machine cuts the parts with the same Cairo and libpng
# and gets the same pixels.
SOURCES = {
    "zlib": ("https://github.com/madler/zlib/releases/download/v1.3.1/zlib-1.3.1.tar.xz",
             "38ef96b8dfe510d42707d9c781877914792541133e1870841463bfa73f883e32", "zlib-1.3.1"),
    "libpng": ("https://download.sourceforge.net/libpng/libpng-1.6.59.tar.xz",
               "d80dd2a38a37f803cb9b6ac7b14bd6e74ddc3b654780a8380bdf93523fdb4389", "libpng-1.6.59"),
    "pixman": ("https://cairographics.org/releases/pixman-0.46.4.tar.xz",
               "a098c33924754ad43f981b740f6d576c70f9ed1006e12221b1845431ebce1239", "pixman-0.46.4"),
    "cairo": ("https://cairographics.org/releases/cairo-1.18.6.tar.xz",
              "1c767308174337a74694da0f3ec069c271452163a1ef4540964c50c301f157d4", "cairo-1.18.6"),
}
NATIVE_STAMP = 1  # bump when the build recipe below changes

ZLIB_FILES = ["adler32", "compress", "crc32", "deflate", "gzclose", "gzlib", "gzread", "gzwrite",
              "infback", "inffast", "inflate", "inftrees", "trees", "uncompr", "zutil"]
PNG_FILES = ["png", "pngerror", "pngget", "pngmem", "pngpread", "pngread", "pngrio", "pngrtran",
             "pngrutil", "pngset", "pngtrans", "pngwio", "pngwrite", "pngwtran", "pngwutil"]
# Plain C everywhere. These paths only speed up decoding and give the same pixels.
PNG_DEFINES = ["-DPNG_ARM_NEON_OPT=0", "-DPNG_INTEL_SSE_OPT=0", "-DPNG_POWERPC_VSX_OPT=0",
               "-DPNG_MIPS_MSA_OPT=0", "-DPNG_MIPS_MMI_OPT=0", "-DPNG_LOONGARCH_LSX_OPT=0",
               "-DPNG_RISCV_RVV_OPT=0"]
CAIRO_OPTIONS = ["dwrite", "fontconfig", "freetype", "quartz", "tee", "xcb", "xlib", "tests", "lzo",
                 "glib", "spectre", "symbol-lookup"]

# The Core inside the SDK, per the SDK's Core/README.md.
CORES = {
    ("Darwin", "arm64"): "Core/dll/macos/libLive2DCubismCore.dylib",
    ("Darwin", "x86_64"): "Core/dll/macos/libLive2DCubismCore.dylib",
    ("Windows", "x86_64"): "Core/dll/windows/x86_64/Live2DCubismCore.dll",
    ("Linux", "x86_64"): "Core/dll/linux/x86_64/libLive2DCubismCore.so",
    ("Linux", "aarch64"): "Core/dll/experimental/linux/arm64/libLive2DCubismCore.so",
}


def say(msg):
    print(msg, flush=True)


def under_rosetta():
    """True when this process is an x86_64 program translated by Rosetta on an Apple silicon Mac."""
    if platform.system() != "Darwin":
        return False
    try:
        r = subprocess.run(["sysctl", "-n", "sysctl.proc_translated"], capture_output=True, text=True)
    except OSError:
        return False
    return r.stdout.strip() == "1"


def machine():
    m = platform.machine().lower()
    return {"amd64": "x86_64", "aarch64": "aarch64" if platform.system() == "Linux" else "arm64",
            "arm64": "arm64" if platform.system() == "Darwin" else "aarch64"}.get(m, m)


# ---------------------------------------------------------------- downloads

def fetch(name, cache):
    url, sha, _ = SOURCES[name]
    dest = cache / url.rsplit("/", 1)[1]
    if dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest() == sha:
        return dest
    cache.mkdir(parents=True, exist_ok=True)
    say(f"  downloading {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "image-to-live2d-setup"})
    with urllib.request.urlopen(req, timeout=120) as r, tmp.open("wb") as f:
        shutil.copyfileobj(r, f)
    got = hashlib.sha256(tmp.read_bytes()).hexdigest()
    if got != sha:
        tmp.unlink()
        raise SystemExit(f"The download of {name} does not match its pinned SHA-256 ({got}). Not used.")
    tmp.replace(dest)
    return dest


def unpack(archive, into):
    with tarfile.open(archive) as t:
        try:
            t.extractall(into, filter="data")
        except TypeError:
            t.extractall(into)


# ---------------------------------------------------------------- compiler

def compilers(choice, home):
    """(kind, tools) for the chosen compiler. kind is "zig" or "system"; tools maps cc, c++, ar to commands."""
    if choice == "zig":
        import importlib.util
        if importlib.util.find_spec("ziglang") is None:
            uv = os.environ.get("AGENT_LIVE2D_UV")
            if not uv:
                raise SystemExit("Run it as `sh scripts/setup.sh --compiler zig`")
            say("Installing Zig (a C/C++ compiler: a 100 MB download, about 430 MB installed)")
            run([uv, "pip", "install", "--quiet", "--python", sys.executable, "--require-hashes",
                 "--only-binary", ":all:", "-r", HERE / "requirements-zig.txt"])
            subprocess.run([uv, "cache", "clean", "--quiet"], capture_output=True)  # the installed copy stays
            importlib.invalidate_caches()
        # Zig would tune for this machine's CPU; build for the plain baseline of the architecture instead,
        # like the system compilers do by default.
        flags = " -mcpu=baseline" if machine() == "x86_64" else ""
        bindir = home / "bin"
        bindir.mkdir(parents=True, exist_ok=True)
        tools = {}
        for name, tool, extra in (("cc", "cc", flags), ("c++", "c++", flags), ("ar", "ar", ""), ("ranlib", "ranlib", "")):
            path = bindir / f"zig-{name}"
            path.write_text("#!/bin/sh\n"
                            f"export ZIG_GLOBAL_CACHE_DIR='{home / 'cache' / 'zig'}'\n"
                            f"exec '{sys.executable}' -m ziglang {tool}{extra} \"$@\"\n")
            path.chmod(0o755)
            tools[name] = str(path)
        return "zig", tools
    cc = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    cxx = os.environ.get("CXX") or shutil.which("c++") or shutil.which("clang++") or shutil.which("g++")
    if not cc or not cxx or not compiler_works(cc, cxx):
        raise SystemExit("No working C/C++ compiler. On macOS run `xcode-select --install` (Xcode Command Line Tools); "
                         "on Debian/Ubuntu `sudo apt install build-essential`, or your distribution's equivalent. "
                         "Then run setup again. (Without one, `sh scripts/setup.sh --compiler zig` installs Zig; "
                         "its previews can differ very slightly; see docs/troubleshooting.en.md.)")
    return "system", {"cc": cc, "c++": cxx, "ar": shutil.which("ar") or "ar"}


def compiler_works(cc, cxx):
    """macOS has /usr/bin/cc even without the Command Line Tools; it only offers to install them."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "t.cpp"
        src.write_text("#include <vector>\nint main(){std::vector<int> v{1};return v[0]-1;}\n")
        try:
            r = subprocess.run([cxx, "-std=c++17", str(src), "-o", str(Path(tmp) / "t")],
                               capture_output=True, timeout=300, cwd=tmp)
        except (OSError, subprocess.TimeoutExpired):
            return False
        return r.returncode == 0


# ---------------------------------------------------------------- native libraries

def run(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if r.returncode:
        sys.stderr.write(r.stdout[-4000:] + r.stderr[-4000:])
        raise SystemExit(f"Failed: {' '.join(map(str, cmd[:6]))} ...")
    return r


def static_lib(tools, srcdir, files, cflags, out, objdir):
    objdir.mkdir(parents=True, exist_ok=True)
    objs = []
    for f in files:
        obj = objdir / (f + ".o")
        run([tools["cc"], "-O2", "-fPIC", *cflags, "-c", srcdir / (f + ".c"), "-o", obj], cwd=objdir)
        objs.append(obj)
    if out.exists():
        out.unlink()
    run([tools["ar"], "rcs", out, *objs], cwd=objdir)


def pc_file(prefix, name, version, libs, cflags="", requires=""):
    d = prefix / "lib/pkgconfig"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.pc").write_text(
        f"prefix={prefix}\nlibdir=${{prefix}}/lib\nincludedir=${{prefix}}/include\n\n"
        f"Name: {name}\nDescription: {name}\nVersion: {version}\nRequires: {requires}\n"
        f"Libs: -L${{libdir}} {libs}\nCflags: -I${{includedir}} {cflags}\n")


def meson(tools, src, build, prefix, options, kind):
    env = os.environ.copy()
    env.update(CC=tools["cc"], CXX=tools["c++"], AR=tools["ar"],
               PKG_CONFIG=str(Path(sys.executable).with_name("pkgconf")),
               PKG_CONFIG_PATH=str(prefix / "lib/pkgconfig"), PKG_CONFIG_LIBDIR=str(prefix / "lib/pkgconfig"))
    if "ranlib" in tools:
        env["RANLIB"] = tools["ranlib"]
    bindir = Path(sys.executable).parent
    env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")
    where = build.parent  # compiler probes may leave files in the current folder
    run([bindir / "meson", "setup", build, src, "--prefix", prefix, "--libdir", "lib",
         "--buildtype", "release", "--default-library", "static", "--wrap-mode", "nodownload", *options], env=env, cwd=where)
    run([bindir / "meson", "compile", "-C", build], env=env, cwd=where)
    run([bindir / "meson", "install", "-C", build, "--quiet"], env=env, cwd=where)


def build_native(home, kind, tools):
    tag = f"{platform.system().lower()}-{machine()}-{kind}"
    prefix = home / "native" / tag
    stamp = prefix / "stamp.json"
    want = {"recipe": NATIVE_STAMP, "sources": {k: v[2] for k, v in SOURCES.items()}, "compiler": kind}
    if stamp.is_file() and json.loads(stamp.read_text()) == want:
        say(f"[ok] libpng and Cairo already built ({prefix})")
        return prefix
    say(f"Building zlib, libpng, pixman and Cairo with the {kind} compiler (a few minutes, once)")
    if prefix.exists():
        shutil.rmtree(prefix)
    cache = home / "cache" / "sources"
    with tempfile.TemporaryDirectory(prefix="al2d-build-", dir=home) as tmp:
        tmp = Path(tmp)
        for name in SOURCES:
            unpack(fetch(name, cache), tmp)
        src = {k: tmp / v[2] for k, v in SOURCES.items()}
        (prefix / "lib").mkdir(parents=True)
        (prefix / "include").mkdir(parents=True)
        say("  zlib")
        static_lib(tools, src["zlib"], ZLIB_FILES, ["-DHAVE_UNISTD_H", "-DHAVE_STDARG_H"],
                   prefix / "lib/libz.a", tmp / "o-zlib")
        for h in ("zlib.h", "zconf.h"):
            shutil.copy2(src["zlib"] / h, prefix / "include" / h)
        pc_file(prefix, "zlib", "1.3.1", "-lz")
        say("  libpng")
        shutil.copy2(src["libpng"] / "scripts/pnglibconf.h.prebuilt", src["libpng"] / "pnglibconf.h")
        static_lib(tools, src["libpng"], PNG_FILES, [*PNG_DEFINES, "-I", prefix / "include"],
                   prefix / "lib/libpng16.a", tmp / "o-png")
        for h in ("png.h", "pngconf.h", "pnglibconf.h"):
            shutil.copy2(src["libpng"] / h, prefix / "include" / h)
        pc_file(prefix, "libpng16", "1.6.59", "-lpng16", requires="zlib")
        pc_file(prefix, "libpng", "1.6.59", "-lpng16", requires="zlib")
        say("  pixman")
        meson(tools, src["pixman"], tmp / "b-pixman", prefix,
              ["-Dtests=disabled", "-Ddemos=disabled", "-Dgtk=disabled", "-Dlibpng=disabled",
               "-Dopenmp=disabled", "-Dtimers=false"], kind)
        say("  cairo")
        meson(tools, src["cairo"], tmp / "b-cairo", prefix,
              [f"-D{o}=disabled" for o in CAIRO_OPTIONS] + ["-Dpng=enabled", "-Dzlib=disabled",
                                                           "-Dgtk_doc=false"], kind)
    stamp.write_text(json.dumps(want, indent=1))
    say(f"[ok] libpng and Cairo built ({prefix})")
    return prefix


# ---------------------------------------------------------------- SDK

def sdk_root(folder):
    """The folder that holds Framework/ and Core/ inside an extracted SDK, or None."""
    for cand in [folder, *sorted(p for p in folder.iterdir() if p.is_dir())] if folder.is_dir() else []:
        if (cand / "Framework/src/CubismFramework.hpp").is_file() and (cand / "Core/include/Live2DCubismCore.h").is_file():
            return cand
    return None


def label(src):
    """The SDK's name from its zip or folder, such as CubismSdkForNative-5-r.5."""
    return src.name.removesuffix(".zip")


def find_sdk(given, kind="Native"):
    """The zip given, or the one SDK in ~/Downloads: a zip or the folder it was extracted into.
    When both are there for the same SDK, the zip is used."""
    if given:
        path = Path(given).expanduser()
        if not path.is_file():
            raise SystemExit(f"{path} does not exist")
        return path
    found = {}
    for p in sorted((Path.home() / "Downloads").glob(f"CubismSdkFor{kind}-*"), key=Path.is_dir):  # zips first
        if not p.is_symlink() and (p.is_dir() or (p.is_file() and p.suffix == ".zip")):
            found.setdefault(label(p), p)
    if len(found) > 1:
        option = "--sdk-zip" if kind == "Native" else "--web-sdk-zip"
        raise SystemExit(f"Several {kind} SDKs in ~/Downloads ({', '.join(sorted(found))}). "
                         f"Leave only one there, or choose a zip with {option} PATH")
    return next(iter(found.values()), None)


def check_links(folder):
    """Refuse an extracted SDK whose links lead outside it, as `..` in a zip is refused."""
    for parent, dirs, files in os.walk(folder):
        for name in dirs + files:
            path = Path(parent, name)
            if path.is_symlink() and not path.resolve().is_relative_to(folder.resolve()):
                raise SystemExit(f"Unsafe link in {folder}: {path.relative_to(folder)}")


class Folder:
    """An extracted SDK folder, read like a zip (namelist and read)."""

    def __init__(self, root):
        check_links(root)
        self.root = root

    def namelist(self):
        return [Path(parent, name).relative_to(self.root).as_posix()
                for parent, _, files in os.walk(self.root) for name in files]

    def read(self, name):
        return (self.root / name).read_bytes()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def installed_sdk(folder):
    """Only reuse an extracted SDK that has the Core for this computer."""
    core = CORES.get((platform.system(), machine()))
    if core and (folder / core).is_file() and sdk_root(folder) == folder:
        return folder
    return None


def extract_sdk(src, home):
    """Extract the SDK zip, or copy the extracted SDK folder, into sdk/ in the tool folder."""
    if src.is_dir():
        dest = home / "sdk" / src.name
    else:
        with src.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        dest = home / "sdk" / f"{label(src)}-{digest[:16]}"
        if installed_sdk(dest):
            return dest
    say(f"{'Copying' if src.is_dir() else 'Extracting'} {src} into {dest}")
    tmp = Path(tempfile.mkdtemp(prefix=".extract-", dir=home))
    try:
        if src.is_dir():
            check_links(src)
            shutil.copytree(src, tmp, dirs_exist_ok=True)
        else:
            with zipfile.ZipFile(src) as z:
                for info in z.infolist():
                    target = (tmp / info.filename).resolve()
                    if not str(target).startswith(str(tmp.resolve()) + os.sep):
                        raise SystemExit(f"Unsafe path in the zip: {info.filename}")
                z.extractall(tmp)
                for info in z.infolist():
                    mode = (info.external_attr >> 16) & 0o777
                    if mode:
                        (tmp / info.filename).chmod(mode | 0o200)
        inner = sdk_root(tmp)
        if not inner:
            raise SystemExit(f"{src} does not look like the Cubism SDK for Native: it needs "
                             "Framework/src/CubismFramework.hpp and Core/include/Live2DCubismCore.h")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            shutil.rmtree(dest)
        inner.replace(dest)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)
    return sdk_root(dest)


def pick_core(root):
    rel = CORES.get((platform.system(), machine()))
    if not rel:
        raise SystemExit(f"This setup does not know the Core for {platform.system()} {machine()}. "
                         "Give it with CUBISM_CORE")
    core = root / rel
    if not core.is_file():
        raise SystemExit(f"{core} is not in this SDK. Check that it is the Cubism SDK for Native")
    return core


def sdk_version(root):
    header = root / "Core/include/Live2DCubismCore.h"
    for line in header.read_text(errors="replace").splitlines():
        if "csmGetVersion" in line:
            break
    changelog = root / "CHANGELOG.md"
    if changelog.is_file():
        for line in changelog.read_text(errors="replace").splitlines():
            if line.startswith("## ["):
                return line[3:].strip()
    return root.name


WEB_CORE = "Core/live2dcubismcore.min.js"
WEB_STAMP = 1  # bump when the Framework build below changes


def ensure_esbuild():
    """The esbuild executable (pinned in requirements-web.txt), installed into the skill's Python on first use."""
    import importlib
    import importlib.util
    if importlib.util.find_spec("esbuild_bin") is None:
        say("Installing esbuild (builds the Web Framework for the viewer: a 5 MB download, about 11 MB installed)")
        uv = os.environ.get("AGENT_LIVE2D_UV")
        cmd = ([uv, "pip", "install", "--quiet", "--python", sys.executable] if uv
               else [sys.executable, "-m", "pip", "install", "--quiet"])
        run(cmd + ["--require-hashes", "--only-binary", ":all:", "-r", HERE / "requirements-web.txt"])
        if uv:
            subprocess.run([uv, "cache", "clean", "--quiet"], capture_output=True)
        importlib.invalidate_caches()
    import esbuild_bin
    return esbuild_bin.find_esbuild_bin(), esbuild_bin.__version__


def install_web(src, home):
    """Take the Core for Web from a Cubism SDK for Web zip or extracted folder, and build its Framework
    into one script.

    The Framework's TypeScript sources and shaders are copied into a temporary folder and bundled with
    esbuild into web/<SDK name>/framework.js (the global L2VFramework). Nothing else of the SDK is kept.
    Returns (path of live2dcubismcore.min.js, path of framework.js, SDK version)."""
    try:
        z = Folder(src) if src.is_dir() else zipfile.ZipFile(src)
    except zipfile.BadZipFile:
        raise SystemExit(f"{src} is not a zip file")
    with z:
        names = z.namelist()
        cores = [n for n in names if n.endswith("/" + WEB_CORE) or n == WEB_CORE]
        if not cores:
            raise SystemExit(f"{src} does not look like the Cubism SDK for Web: it needs {WEB_CORE}")
        prefix = min(cores, key=len)[: -len(WEB_CORE)]
        version = label(src)
        if prefix + "CHANGELOG.md" in names:
            for line in z.read(prefix + "CHANGELOG.md").decode("utf-8", "replace").splitlines():
                if line.startswith("## ["):
                    version = line[3:].strip()
                    break
        root = home / "web" / label(src)
        dest = root / "Core"
        dest.mkdir(parents=True, exist_ok=True)
        for name in ("live2dcubismcore.min.js", "LICENSE.md", "README.md", "CHANGELOG.md"):
            src = prefix + "Core/" + name
            if src in names:
                tmp = dest / (name + ".part")
                tmp.write_bytes(z.read(src))
                tmp.replace(dest / name)

        sources = [n for n in names if not n.endswith("/") and (
            (n.startswith(prefix + "Framework/src/") and n.endswith(".ts")) or
            (n.startswith(prefix + "Framework/Shaders/WebGL/") and n.endswith((".vert", ".frag"))))]
        if not any(n.endswith("/live2dcubismframework.ts") for n in sources):
            raise SystemExit(f"{src} has no Framework/src (the Cubism Web Framework) inside")
        entry = (HERE / "viewer" / "framework-entry.js").read_text(encoding="utf-8")
        esbuild, esbuild_version = ensure_esbuild()
        digest = hashlib.sha256()
        for n in sorted(sources):
            digest.update(n.encode() + b"\0" + z.read(n))
        want = {"stamp": WEB_STAMP, "esbuild": esbuild_version, "sources": digest.hexdigest(),
                "entry": hashlib.sha256(entry.encode()).hexdigest()}
        out, stamp = root / "framework.js", root / "framework.stamp.json"
        if out.is_file() and stamp.is_file() and json.loads(stamp.read_text()) == want:
            return dest / "live2dcubismcore.min.js", out, version

        say(f"Building the Cubism Web Framework {version} with esbuild {esbuild_version}")
        tmp = Path(tempfile.mkdtemp(prefix=".web-build-", dir=home))
        try:
            shaders = []
            for n in sources:
                rel = PurePosixPath(n[len(prefix):])
                if ".." in rel.parts:
                    raise SystemExit(f"Unsafe path in the zip: {n}")
                target = tmp.joinpath(*rel.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(n))
                if rel.parts[1] == "Shaders":
                    shaders.append(rel)
            # The Framework fetches its shaders by URL at run time; the viewer answers those requests
            # from this table, so the page also works when opened from a file.
            lines = [entry]
            for k, rel in enumerate(sorted(shaders)):
                lines.append(f"import shader{k} from './{rel.as_posix()}';")
            lines.append("export const shaders = {" + ", ".join(
                f"{json.dumps(rel.name)}: shader{k}" for k, rel in enumerate(sorted(shaders))) + "};")
            (tmp / "entry.js").write_text("\n".join(lines) + "\n", encoding="utf-8")
            banner = (f"/* Cubism Web Framework from the Cubism SDK for Web {version}, built on this computer for "
                      "the image-to-live2d viewer. Copyright(c) Live2D Inc. All rights reserved. Use of this "
                      "source code is governed by the Live2D Open Software license that can be found at "
                      "https://www.live2d.com/eula/live2d-open-software-license-agreement_en.html. */")
            run([esbuild, tmp / "entry.js", "--bundle", "--format=iife", "--global-name=L2VFramework",
                 "--platform=browser", "--target=es2017", "--loader:.vert=text", "--loader:.frag=text",
                 "--log-level=error", f"--banner:js={banner}", f"--outfile={tmp / 'framework.js'}"])
            (tmp / "framework.js").replace(out)
            if prefix + "Framework/LICENSE.md" in names:
                (root / "Framework-LICENSE.md").write_bytes(z.read(prefix + "Framework/LICENSE.md"))
            stamp.write_text(json.dumps(want))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return dest / "live2dcubismcore.min.js", out, version


def setup_web(a, conf, home):
    if a.web_sdk_zip or not all(conf.get(k) and Path(conf[k]).is_file() for k in ("web_core", "web_framework")):
        src = find_sdk(a.web_sdk_zip, "Web")
        if not src:
            say("[--] The Cubism SDK for Web was not found (no CubismSdkForWeb-*.zip or its extracted folder in "
                "~/Downloads). Only the viewer (viewer.py) needs it. Download it from "
                "https://www.live2d.com/en/sdk/download/web/ (you agree to Live2D's license there), leave the zip "
                "or the extracted folder in ~/Downloads, and run setup again with --web-only.")
            return False
        core, framework, version = install_web(src, home)
        conf.update(web_core=str(core), web_framework=str(framework), web_sdk_version=version)
    say(f"[ok] Cubism SDK for Web {conf.get('web_sdk_version', '')}: Core and Framework for the viewer "
        f"({Path(conf['web_framework']).parent})")
    return True


def setup_native(a, conf, home):
    conf["python"] = sys.executable
    import imageio_ffmpeg
    conf["ffmpeg"] = imageio_ffmpeg.get_ffmpeg_exe()
    say(f"[ok] Python {platform.python_version()}, Pillow, NumPy, ffmpeg ({conf['ffmpeg']})")

    kind = a.compiler or conf.get("compiler") or DEFAULT_COMPILER
    if platform.system() == "Windows":
        # UCRT64 supplies a matching g++, pkg-config, libpng and Cairo.
        if kind != "system":
            raise SystemExit("On Windows use the MSYS2 UCRT64 compiler with --compiler system")
        compiler = shutil.which("g++")
        if not compiler or not shutil.which("pkg-config"):
            raise SystemExit("Add the MSYS2 UCRT64 bin directory to PATH")
        conf["cxx"] = [compiler]
        conf.pop("native", None)  # use pkg-config instead of the Unix static archives
    else:
        kind, tools = compilers(kind, home)
        conf["cxx"] = [tools["c++"]]
        conf["native"] = {"prefix": str(build_native(home, kind, tools))}
    conf["compiler"] = kind

    root = None
    if a.sdk:
        root = sdk_root(Path(a.sdk).expanduser().resolve())
        if not root:
            raise SystemExit(f"{a.sdk} has no Framework/src and Core/include")
    elif not a.sdk_zip and conf.get("sdk"):
        root = installed_sdk(Path(conf["sdk"]))
    if not root:
        src = find_sdk(a.sdk_zip)
        if src:
            root = extract_sdk(src, home)
    if root:
        conf["sdk"] = str(root)
        conf["core"] = str(pick_core(root))
        conf["sdk_version"] = sdk_version(root)
        say(f"[ok] Cubism SDK {conf['sdk_version']} ({root}), Core {conf['core']}")
    else:
        say("[--] The Cubism SDK for Native was not found (no CubismSdkForNative-*.zip or its extracted folder "
            "in ~/Downloads). Download it from https://www.live2d.com/en/sdk/download/native/ (you agree to "
            "Live2D's license there), leave the zip or the extracted folder in ~/Downloads, and run setup again. "
            "An SDK elsewhere can be given with --sdk-zip PATH or --sdk DIR.")


# ---------------------------------------------------------------- main

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sdk-zip", help="The Cubism SDK for Native zip, if it is not in ~/Downloads")
    p.add_argument("--sdk", help="An SDK you already extracted (the folder with Framework and Core)")
    p.add_argument("--compiler", choices=("system", "zig"), default=os.environ.get("AGENT_LIVE2D_COMPILER"),
                   help="system (default: Xcode Command Line Tools, build-essential) or zig (installed on request; "
                        "previews can differ very slightly)")
    p.add_argument("--web-sdk-zip", help="The Cubism SDK for Web zip (for the viewer), if it is not in ~/Downloads")
    p.add_argument("--web-only", action="store_true",
                   help="Only set up the Core and Framework from the Web SDK zip (for the viewer); skip the rest")
    p.add_argument("--check", action="store_true", help="Only run doctor.py")
    p.add_argument("--print-home", action="store_true", help="Show the tool folder without installing anything")
    a = p.parse_args()
    if a.print_home:
        print(toolchain.home())
        return 0
    if under_rosetta():
        raise SystemExit("This Python runs under Rosetta on an Apple silicon Mac. "
                         "Run the setup without Rosetta: arch -arm64 sh scripts/setup.sh")
    home = toolchain.home()
    if a.check:
        return subprocess.call([sys.executable, HERE / "doctor.py"])
    home.mkdir(parents=True, exist_ok=True)
    conf = dict(toolchain.settings())
    if not a.web_only:
        setup_native(a, conf, home)
    try:
        web_ok = setup_web(a, conf, home)
    except (SystemExit, OSError, ValueError, RuntimeError, ImportError, zipfile.BadZipFile) as exc:
        say(f"[--] Web SDK setup failed: {exc}")
        web_ok = False
    if a.web_only and not web_ok:
        return 1
    path = home / "config.json"
    path.write_text(json.dumps(conf, indent=2) + "\n", encoding="utf-8")
    say(f"Settings written to {path}\n")
    if a.web_only:
        return 0
    if a.web_sdk_zip and not web_ok:
        return 1
    return subprocess.call([sys.executable, HERE / "doctor.py", "--compile"])


# The system compiler is the default. Zig makes the same model files, but its previews can differ very
# slightly from the system compiler's (docs/troubleshooting.en.md), so it is used only on request.
DEFAULT_COMPILER = "system"

if __name__ == "__main__":
    sys.exit(main())
