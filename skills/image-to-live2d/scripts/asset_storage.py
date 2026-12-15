"""Write new model files without changing the bytes seen by the SDK."""
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

import toolchain


def _clone(source, target):
    """Create an independent copy-on-write file or leave the normal writer to do it."""
    if sys.platform == "darwin":
        import ctypes
        clonefile = ctypes.CDLL(None).clonefile
        clonefile.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32]
        # CLONE_NOFOLLOW. A staged file must never be a link back to the editable model.
        return clonefile(os.fsencode(source), os.fsencode(target), 1) == 0
    if sys.platform.startswith("linux"):
        import fcntl
        if hasattr(fcntl, "FICLONE"):
            with source.open("rb") as src, target.open("xb") as dst:
                fcntl.ioctl(dst, fcntl.FICLONE, src.fileno())
            return True
    return False


def _matches(path, data):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != len(data):
        return False
    view = memoryview(data)
    with path.open("rb") as stream:
        for offset in range(0, len(view), 1 << 20):
            if stream.read(1 << 20) != view[offset:offset + (1 << 20)]:
                return False
        return not stream.read(1)


def _reuse(source, target, data):
    try:
        info = source.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_size != len(data)
                or getattr(info, "st_flags", 0) & 0x40000000
                or source.absolute() != source.resolve()):
            return False
        if not _clone(source, target) or target.samefile(source):
            return False
        return _matches(target, data)
    except (AttributeError, OSError, RuntimeError):
        return False


def _compress(folder, data):
    """Ask macOS for transparent compression, keeping only a smaller, exact copy."""
    raw, compact = folder / "raw", folder / "compressed"
    raw.write_bytes(data)
    result = subprocess.run([toolchain.ditto(), "--hfsCompression", "--norsrc", "--noextattr",
                             "--noacl", raw, compact], stderr=subprocess.DEVNULL, timeout=30)
    if (result.returncode == 0 and compact.stat().st_blocks < raw.stat().st_blocks
            and _matches(compact, data)):
        return compact
    return raw


def write_new(path, data, *, export=None):
    """The ZIP or serializer is authoritative. Only publish verified files to unused paths."""
    compress = sys.platform == "darwin" and path.suffix.lower() == ".moc3" and len(data) >= 1 << 20
    reuse = export is not None and len(data) >= 65536 and sys.platform.startswith(("darwin", "linux"))
    if compress or reuse:
        try:
            with TemporaryDirectory(dir=path.parent) as scratch:
                folder = Path(scratch)
                candidate = folder / "clone"
                if reuse and _reuse(export, candidate, data):
                    toolchain.publish_temp(candidate, path)
                    return
                if compress:
                    toolchain.publish_temp(_compress(folder, data), path)
                    return
        except FileExistsError:
            raise
        except (OSError, subprocess.TimeoutExpired):
            # Sandboxes and some filesystems disallow clones, compression or hard links.
            pass
    with path.open("xb") as stream:
        stream.write(data)
