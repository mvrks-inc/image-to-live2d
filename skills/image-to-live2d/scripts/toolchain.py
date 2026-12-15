"""Where the tools are. `setup.py` writes the settings; every script reads them from here.

Each value is looked up in this order:
  1. An environment variable (for people who want to override): AGENT_LIVE2D_FFMPEG, CXX,
     CUBISM_SDK, CUBISM_CORE.
  2. `config.json` that setup wrote in the skill's own folder (AGENT_LIVE2D_HOME, by default
     ~/.image-to-live2d).
  3. What is on PATH (ffmpeg, c++, pkg-config).

Standard library only, so that any Python can import it.
"""
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import subprocess

_CACHE = {}


def home():
    """The skill's own folder for its tools, the SDK and settings."""
    override = os.environ.get("AGENT_LIVE2D_HOME")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".image-to-live2d"


def settings():
    path = home() / "config.json"
    key = (str(path), path.stat().st_mtime_ns if path.is_file() else 0)
    if _CACHE.get("key") != key:
        value = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        _CACHE.update(key=key, value=value)
    return _CACHE["value"]


def python():
    """The Python that setup prepared (with Pillow and NumPy), if any."""
    value = settings().get("python")
    return value if value and Path(value).is_file() else None


def ditto():
    """macOS system utility for transparent filesystem compression."""
    return "/usr/bin/ditto"


def ffmpeg():
    """The ffmpeg to run (a path or a command name)."""
    value = os.environ.get("AGENT_LIVE2D_FFMPEG") or settings().get("ffmpeg")
    if value and Path(value).is_file():
        return value
    return shutil.which("ffmpeg") or "ffmpeg"


def cxx():
    """The C++ compiler command as a list, e.g. ["c++"] or [python, "-m", "ziglang", "c++", ...]."""
    if os.environ.get("CXX"):
        return shlex.split(os.environ["CXX"])
    value = settings().get("cxx")
    return list(value) if value else ["c++"]


def native_flags(*libs):
    """Compiler and linker flags for libpng and Cairo (the ones setup built, or pkg-config's)."""
    native = settings().get("native")
    if native and not os.environ.get("AGENT_LIVE2D_PKG_CONFIG"):
        prefix = Path(native["prefix"])
        flags = ["-I", str(prefix / "include"), "-I", str(prefix / "include" / "cairo")]
        archives = {"cairo": ["libcairo.a", "libpixman-1.a"], "libpng": ["libpng16.a"]}
        for lib in libs:
            flags += [str(prefix / "lib" / a) for a in archives[lib]]
        flags += [str(prefix / "lib" / "libz.a")]
        if "cairo" in libs and platform.system() == "Linux":
            flags += ["-lpthread", "-lm"]
        return flags
    return shlex.split(subprocess.check_output(["pkg-config", "--cflags", "--libs", *libs], text=True))


def sdk(value=None):
    """Root of the Cubism SDK for Native (contains Framework and Core), or None."""
    value = value or os.environ.get("CUBISM_SDK") or settings().get("sdk")
    return Path(value).expanduser() if value else None


def core(value=None):
    """The Core shared library for this OS and CPU, or None."""
    value = value or os.environ.get("CUBISM_CORE") or settings().get("core")
    return Path(value).expanduser() if value else None


def need_sdk(a):
    """Fill a.sdk and a.core from the settings when they were not given. Stops with a hint if missing."""
    a.sdk, a.core = sdk(getattr(a, "sdk", None)), core(getattr(a, "core", None))
    if not a.sdk or not a.core:
        command = "python scripts/setup.py" if os.name == "nt" else "scripts/setup.sh"
        raise ValueError("The Cubism SDK is not set up. Put the SDK zip in ~/Downloads and run "
                         f"{command} (or give --sdk and --core)")
    return a


def library_env(core_path, env=None):
    """The environment for running a program linked with Core (finds the shared library)."""
    env = dict(os.environ if env is None else env)
    core_path = Path(core_path)
    if core_path.suffix.lower() == ".dll":
        # Windows loads a linked DLL from PATH in the child process.
        folder = str(core_path.resolve().parent)
        env["PATH"] = folder + (os.pathsep + env["PATH"] if env.get("PATH") else "")
    elif core_path.suffix == ".dylib":
        env["DYLD_LIBRARY_PATH"] = str(core_path.parent)
    elif ".so" in core_path.suffixes:
        env["LD_LIBRARY_PATH"] = str(core_path.parent)
    return env


def program(path):
    """The file the compiler writes for `-o path`: Windows adds `.exe`."""
    path = Path(path)
    return path.with_name(path.name + ".exe") if os.name == "nt" else path


def publish_temp(source, target):
    """Publish a temporary file on the same volume without replacing an existing file."""
    if os.name == "nt":
        # Windows rename refuses existing destinations and works without hard links.
        os.rename(source, target)
    else:
        os.link(source, target)


def frame_times(path, extra=()):
    """Decode every video frame of the first video stream and return its time in seconds.

    The same numbers ffprobe gives for `frame=best_effort_timestamp_time` (printed with %f),
    and the same count as `-count_frames`/`nb_read_frames`. Uses only ffmpeg.
    """
    cmd = [ffmpeg(), "-nostdin", "-v", "error", *extra, "-copyts", "-i", str(path), "-map", "0:v:0",
           "-fps_mode", "passthrough", "-enc_time_base:v", "demux", "-f", "framemd5", "-"]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    num, den, times = 1, 1, []
    for line in out.splitlines():
        if line.startswith("#tb 0:"):
            num, den = map(int, line.split(":", 1)[1].strip().split("/"))
        elif line and not line.startswith("#"):
            cols = [c.strip() for c in line.split(",")]
            if cols[0] == "0":
                times.append(float("%f" % (int(cols[2]) * (num / den))))
    return times


def frame_count(path, extra=()):
    """The number of decoded frames of the first video stream (ffprobe -count_frames)."""
    return len(frame_times(path, extra))
