#!/usr/bin/env python3
"""Check that the tools needed for production are in place. Installs and changes nothing.

  python3 doctor.py               # what setup prepared, and the Cubism SDK
  python3 doctor.py --compile     # also build small programs with the compiler, Cairo and Core, and the SDK Framework

On Windows use Python 3.12 or later with MSYS2 UCRT64 and run scripts/setup.py.
On macOS and Linux use `sh scripts/setup.sh`.
"""
import argparse
import ctypes
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import toolchain  # noqa: E402

OK, WARN, NG = "OK     ", "WARN   ", "MISSING"
SETUP = ("Follow \"Windows PowerShell\" in the README and run scripts/setup.py" if os.name == "nt"
         else "Run `sh scripts/setup.sh`")
results = []


def report(state, name, detail=""):
    results.append(state)
    print(f"[{state}] {name}" + (f" — {detail}" if detail else ""))


def run(cmd, **kw):
    try:
        return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=600, **kw)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(cmd, 1, "", str(e))


def first_line(text):
    return (text or "").strip().splitlines()[0] if (text or "").strip() else ""


def check_setup():
    conf = toolchain.settings()
    where = toolchain.home()
    report(OK if conf else NG, "Setup", str(where / "config.json") if conf else f"Not run yet. {SETUP}")
    return conf


def check_python(conf):
    py = toolchain.python() or sys.executable
    r = run([py, "-I", "-c", "import sys,PIL,numpy;print(sys.version.split()[0],PIL.__version__,numpy.__version__)"])
    if r.returncode == 0:
        v, pil, np = r.stdout.split()
        report(OK, "Python, Pillow, NumPy", f"{v}, Pillow {pil}, NumPy {np} ({py})")
    else:
        report(NG, "Python, Pillow, NumPy", f"{py} has no Pillow or NumPy. {SETUP}")
    if conf.get("python") and Path(sys.executable).resolve() != Path(conf["python"]).resolve():
        report(WARN, "The Python running this", f"{sys.executable}. Run the scripts with {conf['python']}")


def check_ffmpeg():
    ff = toolchain.ffmpeg()
    if not (Path(ff).is_file() or shutil.which(ff)):
        report(NG, "ffmpeg", f"Not found. {SETUP}")
        return
    report(OK, "ffmpeg", f"{first_line(run([ff, '-version']).stdout)} ({ff})")
    enc = run([ff, "-hide_banner", "-encoders"]).stdout
    report(OK if "libx264" in enc else NG, "libx264 in ffmpeg", "" if "libx264" in enc else
           f"Preview MP4s cannot be made with this ffmpeg. {SETUP}")


def check_cxx(conf, compile_test):
    cxx = toolchain.cxx()
    if not (Path(cxx[0]).is_file() or shutil.which(cxx[0])):
        report(NG, "C++ compiler", f"{cxx[0]} not found. {SETUP}")
        return False
    kind = conf.get("compiler", "system")
    with tempfile.TemporaryDirectory() as tmp:  # zig c++ --version leaves an empty a.o in its folder
        version = first_line(run([*cxx, "--version"], cwd=tmp).stdout)
    report(OK, "C++ compiler", f"{kind}: {version}")
    native = conf.get("native")
    if native:
        prefix = Path(native["prefix"])
        ok = all((prefix / "lib" / a).is_file() for a in ("libcairo.a", "libpixman-1.a", "libpng16.a", "libz.a"))
        report(OK if ok else NG, "libpng and Cairo", str(prefix) if ok else f"Incomplete build in {prefix}. {SETUP}")
        if not ok:
            return False
    else:
        try:
            toolchain.native_flags("libpng", "cairo")
            report(OK, "libpng and Cairo", "from pkg-config")
        except (OSError, subprocess.CalledProcessError):
            report(NG, "libpng and Cairo", f"Not built. {SETUP}")
            return False
    if compile_test:
        src = ('#include <png.h>\n#include <cairo.h>\nint main(){cairo_surface_t*s=cairo_image_surface_create('
               'CAIRO_FORMAT_A8,4,4);cairo_t*c=cairo_create(s);cairo_rectangle(c,0,0,2,2);cairo_fill(c);'
               'int e=cairo_status(c);cairo_destroy(c);cairo_surface_destroy(s);return e||!png_access_version_number();}\n')
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "t.cpp").write_text(src)
            t = toolchain.program(Path(tmp) / "t")
            r = run([*cxx, "-std=c++17", "-O2", "t.cpp", "-o", t, *toolchain.native_flags("libpng", "cairo")], cwd=tmp)
            ok = r.returncode == 0 and run([t]).returncode == 0
            report(OK if ok else NG, "Building with libpng and Cairo", "" if ok else first_line(r.stderr) or SETUP)
    return True


def check_imagegen():
    import imagegen
    name = "Image API for the references (optional)"
    try:
        conf, path = imagegen.settings()
        provider = imagegen.choose(conf)
        spec = imagegen.PROVIDERS[provider]
        url = imagegen.endpoint(conf, spec)
    except ValueError as exc:
        report(WARN, name, f"{exc}. Not needed with Codex (built-in image generation)")
        return
    where = "the environment" if os.getenv(spec["key"]) else path.name
    report(OK, name, f"{provider} at {url}, key from {where} (offline check, each image is billed)")


def check_web(conf):
    name = "Cubism SDK for Web (optional, for the viewer)"
    core = os.environ.get("CUBISM_WEB_CORE") or conf.get("web_core")
    framework = os.environ.get("CUBISM_WEB_FRAMEWORK") or conf.get("web_framework")
    if core and Path(core).is_file() and framework and Path(framework).is_file():
        report(OK, name, f"{conf.get('web_sdk_version', '')}: Core and built Framework ({Path(framework).parent})")
    else:
        report(WARN, name, "Only viewer.py needs it. Download the Cubism SDK for Web zip from "
               "https://www.live2d.com/en/sdk/download/web/, leave it in ~/Downloads and run setup with --web-only")


SDK_HINT = ("Download the Cubism SDK for Native zip from https://www.live2d.com/en/sdk/download/native/ "
            "(you agree to Live2D's license there), leave it in ~/Downloads. " + SETUP)


def check_sdk(sdk, core, compile_test):
    if not sdk and not core:
        report(NG, "Cubism SDK for Native", f"Not set up. {SDK_HINT}")
        return
    if not sdk or not core:
        report(NG, "Cubism SDK for Native", "Give both --sdk and --core, or neither")
        return
    sdk, core = Path(sdk).expanduser(), Path(core).expanduser()
    fw = sdk / "Framework/src/CubismFramework.hpp"
    header = sdk / "Core/include/Live2DCubismCore.h"
    report(OK if fw.is_file() else NG, "SDK Framework", str(fw) if fw.is_file() else
           f"{fw} does not exist. The SDK root contains Framework and Core. {SDK_HINT}")
    report(OK if header.is_file() else NG, "SDK Core header", str(header) if header.is_file() else f"{header} does not exist")
    if not core.is_file():
        report(NG, "Core library", f"{core} does not exist")
        return
    system = platform.system()
    shared = {"Darwin": ".dylib", "Linux": ".so", "Windows": ".dll"}.get(system, ".so")
    suffix = core.suffix.lower()
    if suffix != shared:
        why = ("is a static library. The hand and axis checks load a shared library" if suffix == ".a"
               else f"is not a {shared}")
        report(NG, "Core library", f"{core} {why}; use the {shared} in the SDK (setup picks it)")
        return
    report(OK, "Core library", str(core))
    try:
        ctypes.CDLL(str(core.resolve()))
        report(OK, "Loading Core (from Python)")
    except OSError as e:
        report(NG, "Loading Core (from Python)", f"{e}. Check that the Core fits your OS and CPU")
    if compile_test and fw.is_file() and header.is_file():
        src = ('#include <Live2DCubismCore.h>\n#include <cstdio>\nint main(){unsigned v=csmGetVersion();'
               'std::printf("%u.%u.%u",(v>>24)&255,(v>>16)&255,v&65535);return 0;}\n')
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "t.cpp").write_text(src)
            t = toolchain.program(Path(tmp) / "t")
            r = run([*toolchain.cxx(), "-std=c++17", "-I", header.parent, "t.cpp", core.resolve(), "-o", t], cwd=tmp)
            if r.returncode != 0:
                report(NG, "Linking with Core", first_line(r.stderr) or "Failed. Check that the Core fits your OS and CPU")
                return
            r = run([t], env=toolchain.library_env(core.resolve()))
            report(OK if r.returncode == 0 else NG, "Linking with Core",
                   f"Core {r.stdout.strip()}" if r.returncode == 0 else first_line(r.stderr))
            if r.returncode == 0:
                check_framework(sdk, core)


UNDEFINED = re.compile(r'^\s*"(.+)", referenced from:|undefined reference to [`\'](.+)\'')


def check_framework(sdk, core):
    """Build the SDK check program with the same Framework sources as the previews (run_probe.py)."""
    import run_probe
    with tempfile.TemporaryDirectory() as tmp:
        args = argparse.Namespace(sdk=sdk, core=core, objects=None)
        try:
            run_probe.build(args, toolchain.program(Path(tmp).resolve() / "probe"), capture=True)
        except subprocess.CalledProcessError as e:
            log = (e.stderr or "") + (e.stdout or "")
            missing = sorted({m.group(1) or m.group(2) for m in map(UNDEFINED.search, log.splitlines()) if m})
            if missing:
                detail = ("The Framework of this SDK needs sources that the skill does not compile "
                          "(framework_units in scripts/run_probe.py). Undefined: " + "; ".join(missing[:5]) +
                          (f" and {len(missing) - 5} more" if len(missing) > 5 else "") +
                          ". Use SDK 5-r.5 (Cubism Core 6.0.1), the checked version, or report it with the SDK version")
            else:
                detail = first_line(next((line for line in log.splitlines() if "error" in line), log)) or "Failed"
            report(NG, "Building the Framework", detail)
            return
        except (OSError, ValueError) as e:
            report(NG, "Building the Framework", str(e))
            return
    report(OK, "Building the Framework", f"{len(run_probe.framework_units(sdk / 'Framework/src'))} sources")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sdk", help="Root of the Cubism SDK for Native (default: the one setup found)")
    p.add_argument("--core", help="The Core shared library for your OS and CPU (default: the one setup picked)")
    p.add_argument("--compile", action="store_true", help="Also build small programs to check")
    a = p.parse_args()
    print(f"{platform.system()} {platform.machine()}")
    conf = check_setup()
    check_python(conf)
    check_ffmpeg()
    check_cxx(conf, a.compile)
    check_sdk(toolchain.sdk(a.sdk), toolchain.core(a.core), a.compile)
    check_imagegen()
    check_web(conf)
    missing = results.count(NG)
    print()
    if missing:
        print(f"{missing} missing. Follow the hints above, then run this again.")
        return 1
    print("Everything needed is in place.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
