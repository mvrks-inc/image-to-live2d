#!/usr/bin/env python3
"""Assemble registered RGBA plates back to front, then verify the saved PSD's pixel layers.

  python layers.py --source original.png --out NEW_DIR [--normalized-reference | --retain NAME ... [--inside NAME]] \\
      "Back=back.png" "Front=front.png" ...

The composite, the --retain colors, report.json and the bytes of layers.psd follow JavaScript exactly:
PNGs are read as pngjs 7.0.0 reads them, layers.psd is written byte for byte as ag-psd 34.2.6 writes it,
per-pixel arithmetic is done in doubles in the same order as JavaScript, and Math.round is reproduced exactly.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import sys

import numpy as np
from PIL import Image

USAGE = ('python layers.py --source original.png --out NEW_DIR [--normalized-reference | --retain NAME ... '
         '[--inside NAME]] "Back=back.png" "Front=front.png" ...')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def jsround(x):
    """JavaScript Math.round on float64 arrays: the nearest integer, halves toward +infinity."""
    f = np.floor(x)
    return f + ((x - f) >= 0.5)


# ---------------------------------------------------------------- PNG

def load(file):
    data = Path(file).read_bytes()
    if len(data) > 24 and data[24] > 8:
        raise ValueError(f"{file} has more than 8 bits per channel. Check the color depth.")
    with Image.open(file) as im:
        im.load()
        trns = im.mode in ("L", "RGB", "I") and "transparency" in im.info
        rgba = np.asarray(im.convert("RGBA")).copy()
    if trns:
        # pngjs clears all four channels of a pixel that matches the tRNS color
        rgba[rgba[..., 3] == 0] = 0
    height, width = rgba.shape[:2]
    alpha = rgba[..., 3]
    shown = alpha >= 20
    visible = int(shown.sum())
    clear = int(alpha.size - visible)
    if not visible or not clear:
        raise ValueError(f"{file} is empty or has no transparent margin. Leave out backgrounds and white grounds.")
    ys, xs = np.nonzero(shown)
    info = {"file": os.path.basename(file), "sha256": sha(data), "width": width, "height": height,
            "visible": visible, "clear": clear,
            "boundsInclusive": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]}
    return info, rgba


# ---------------------------------------------------------------- pixels

def overlay(dst, src):
    """Source-over of src onto dst (both H×W×4 uint8), in place."""
    a = src[..., 3]
    m = a != 0
    alpha = a[m].astype(np.float64)
    d = dst[m].astype(np.float64)
    s = src[m].astype(np.float64)
    retained = d[:, 3] * (1 - alpha / 255)
    total = alpha + retained
    out = np.empty_like(d)
    for c in range(3):
        out[:, c] = jsround((s[:, c] * alpha + d[:, c] * retained) / total)
    out[:, 3] = jsround(total)
    dst[m] = np.clip(out, 0, 255).astype(np.uint8)


def retain(src, mix, layers, selected, window):
    """Inverse source-over. Give a source pixel to ONE exposed child, keeping the
    backing art and all alpha masks. Do not copy through a foreign foreground."""
    s_a, x_a = src[..., 3], mix[..., 3]
    active = (s_a != 0) & (x_a != 0)
    if window is not None:
        active &= ~(window[..., 3] < 128)
    through = np.ones(s_a.shape)
    mixa = x_a.astype(np.float64)
    for name, data in reversed(layers):
        a = data[..., 3]
        here = active & (a != 0)
        if not here.any():
            continue
        if name not in selected:
            active &= ~here
            continue
        weight = through * a / np.where(here, mixa, 1)
        take = here & (weight >= 0.5)
        if take.any():
            w = weight[take]
            for c in range(3):
                delta = jsround((src[..., c][take].astype(np.float64) - mix[..., c][take]) / w)
                data[..., c][take] = np.clip(data[..., c][take] + delta, 0, 255).astype(np.uint8)
        active &= ~take
        go = here & ~take
        through = np.where(go, through * (1 - a / 255), through)
        stop = go & (through < 0.5 * mixa / 255)
        active &= ~stop


def compare(src, dst):
    sh, sw = src.shape[:2]
    h, w = dst.shape[:2]
    rows = np.floor((np.arange(h) + 0.5) * sh / h).astype(np.int64)
    cols = np.floor((np.arange(w) + 0.5) * sw / w).astype(np.int64)
    s = src[rows][:, cols].reshape(-1, 4).astype(np.float64)
    d = dst.reshape(-1, 4).astype(np.float64)
    a, b = s[:, 3] / 255, d[:, 3] / 255
    keep = (a != 0) | (b != 0)
    s, d, a, b = s[keep], d[keep], a[keep], b[keep]
    union = int(((a > 0.5) | (b > 0.5)).sum())
    both = int(((a > 0.5) & (b > 0.5)).sum())
    diff = np.abs(a - b)
    for c in range(3):
        diff = diff + np.abs(s[:, c] * a - d[:, c] * b) / 255
    quarter = diff / 4
    error = float(np.add.accumulate(quarter)[-1]) if quarter.size else 0.0
    weight = float(np.add.accumulate(np.maximum(a, b))[-1]) if a.size else 0.0
    high = int((quarter > 0.14).sum())
    mean = error / weight if weight else (math.nan if error == 0 else math.copysign(math.inf, error))
    return {"silhouetteIoU": both / union if union else None, "meanPremultipliedError": mean, "highErrorPixels": high}


# ---------------------------------------------------------------- PSD (the bytes ag-psd 34.2.6 writes)

def packbits(plane):
    """ag-psd's writeDataRLE for one channel: row byte counts (uint16) and PackBits rows."""
    h, w = plane.shape
    counts, body = [], bytearray()
    for y in range(h):
        v = plane[y]
        raw = v.tobytes()
        if w >= 3:
            triple = np.flatnonzero((v[:-2] == v[1:-1]) & (v[1:-1] == v[2:]))
        else:
            triple = np.empty(0, dtype=np.int64)
        starts = np.flatnonzero(v[1:] != v[:-1]) + 1
        row = bytearray()
        i, t, r = 0, 0, 0
        nt, nr = len(triple), len(starts)
        while i < w:
            while t < nt and triple[t] < i:
                t += 1
            if t < nt and triple[t] == i:
                while r < nr and starts[r] <= i:
                    r += 1
                end = int(starts[r]) if r < nr else w
                n = min(128, end - i)
                row.append((1 - n) & 255)
                row.append(raw[i])
            else:
                nxt = int(triple[t]) if t < nt else w
                n = min(128, nxt - i)
                row.append(n - 1)
                row += raw[i:i + n]
            i += n
        counts.append(len(row))
        body += row
    return struct.pack(f">{h}H", *counts) + bytes(body)


def pascal(text, pad):
    name = bytes(ord(ch) if ord(ch) < 128 else 63 for ch in text)
    if len(name) > 255:
        raise ValueError("String too long")
    out = bytes([len(name)]) + name
    while len(out) % pad:
        out += b"\0"
    return out


def utf16(text):
    """JavaScript strings are UTF-16; write the code units and their count."""
    units = text.encode("utf-16-be")
    return struct.pack(">I", len(units) // 2) + units


def section(data, pad, total=False):
    padded = data + b"\0" * (-len(data) % pad)
    return struct.pack(">I", len(padded) if total else len(data)) + padded


def write_psd(width, height, canvas, layers):
    global_alpha = bool((canvas[..., 3] != 255).any())
    out = bytearray(b"8BPS" + struct.pack(">H6xHIIHH", 1, 3 + global_alpha, height, width, 8, 3))
    out += section(b"", 1)
    groups = struct.pack(f">{len(layers)}H", *[0] * len(layers))
    enabled = bytes([1] * len(layers))
    resources = (b"8BIM" + struct.pack(">H", 1026) + pascal("", 2) + section(groups, 2) +
                 b"8BIM" + struct.pack(">H", 1072) + pascal("", 2) + section(enabled, 2))
    out += section(resources, 1)
    records, channel_data = bytearray(), bytearray()
    for name, data in layers:
        chans = [(-1, data[..., 3]), (0, data[..., 0]), (1, data[..., 1]), (2, data[..., 2])]
        encoded = [(cid, packbits(np.ascontiguousarray(p))) for cid, p in chans]
        records += struct.pack(">iiiiH", 0, 0, height, width, len(encoded))
        for cid, enc in encoded:
            records += struct.pack(">hI", cid, 2 + len(enc))
        records += b"8BIM" + b"norm" + bytes([255, 0, 0x08, 0])
        extra = section(b"", 4, True) + section(b"", 1) + pascal(name[:255], 4)
        extra += b"8BIM" + b"luni" + section(utf16(name), 4, True)
        records += section(extra, 1)
        for cid, enc in encoded:
            channel_data += struct.pack(">H", 1) + enc
    info = struct.pack(">h", -len(layers) if global_alpha else len(layers)) + records + channel_data
    lmi = section(info, 4, True) + section(b"", 1)
    out += section(lmi, 2)
    comp = canvas
    if global_alpha:
        pa = canvas[..., 3]
        semi = (pa != 0) & (pa != 255)
        if semi.any():
            comp = canvas.copy()
            a = pa[semi].astype(np.float64) / 255
            ra = 255 * (1 - a)
            for c in range(3):
                comp[..., c][semi] = np.trunc(canvas[..., c][semi].astype(np.float64) * a + ra).astype(np.uint8)
    out += struct.pack(">H", 1)
    planes = [packbits(np.ascontiguousarray(comp[..., c])) for c in range(4 if global_alpha else 3)]
    out += b"".join(p[:2 * height] for p in planes) + b"".join(p[2 * height:] for p in planes)
    return bytes(out)


def unpackbits(buf, pos, counts, width):
    rows = []
    for n in counts:
        row, end = bytearray(), pos + n
        while pos < end:
            c = buf[pos]
            pos += 1
            if c < 128:
                row += buf[pos:pos + c + 1]
                pos += c + 1
            elif c > 128:
                row += bytes([buf[pos]]) * (257 - c)
                pos += 1
        if len(row) != width:
            raise ValueError("Rereading the PSD: a row has the wrong length.")
        rows.append(bytes(row))
    return b"".join(rows), pos


def reread(psd, width, height, layers):
    """Read back the layer records and channels that write_psd wrote, and check them."""
    if psd[:4] != b"8BPS" or struct.unpack(">II", psd[14:22]) != (height, width):
        raise ValueError("Rereading the PSD: the size or number of layers does not match.")
    p = 26
    for _ in range(2):
        p += 4 + struct.unpack(">I", psd[p:p + 4])[0]
    p += 4 + 4
    count = abs(struct.unpack(">h", psd[p:p + 2])[0])
    p += 2
    if count != len(layers):
        raise ValueError("Rereading the PSD: the size or number of layers does not match.")
    recs = []
    for _ in range(count):
        top, left, bottom, right, n = struct.unpack(">iiiiH", psd[p:p + 18])
        p += 18
        chans = [struct.unpack(">hI", psd[p + 6 * k:p + 6 * k + 6]) for k in range(n)]
        p += 6 * n
        flags = psd[p + 10]
        extra = struct.unpack(">I", psd[p + 12:p + 16])[0]
        q = p + 16
        q += 4 + struct.unpack(">I", psd[q:q + 4])[0]
        q += 4 + struct.unpack(">I", psd[q:q + 4])[0]
        q += (1 + psd[q] + 3) // 4 * 4
        if psd[q:q + 8] != b"8BIMluni":
            raise ValueError("Rereading the PSD: the position, name or pixels differ.")
        ulen = struct.unpack(">I", psd[q + 12:q + 16])[0]
        name = psd[q + 16:q + 16 + 2 * ulen].decode("utf-16-be")
        p += 16 + extra
        recs.append((top, left, bottom, right, chans, flags, name))
    for (top, left, bottom, right, chans, flags, name), (want, data) in zip(recs, layers):
        planes = {}
        for cid, length in chans:
            if struct.unpack(">H", psd[p:p + 2])[0] != 1:
                raise ValueError(f"Rereading the PSD: the position, name or pixels differ. {want}")
            counts = struct.unpack(f">{height}H", psd[p + 2:p + 2 + 2 * height])
            planes[cid], end = unpackbits(psd, p + 2 + 2 * height, counts, width)
            if end != p + length:
                raise ValueError(f"Rereading the PSD: the position, name or pixels differ. {want}")
            p = end
        rgba = np.stack([np.frombuffer(planes[c], np.uint8).reshape(height, width) for c in (0, 1, 2, -1)], -1)
        if (name != want or top or left or (bottom, right) != (height, width) or flags & 2 or
                sha(rgba.tobytes()) != sha(data.tobytes())):
            raise ValueError(f"Rereading the PSD: the position, name or pixels differ. {want}")


# ---------------------------------------------------------------- JSON as JavaScript writes it

def js_number(x):
    """Number.prototype.toString / JSON.stringify for a float (shortest round-trip digits)."""
    if isinstance(x, bool) or x is None:
        return json.dumps(x)
    if isinstance(x, int):
        return str(x)
    if not math.isfinite(x):
        return "null"
    if x == 0:
        return "0"
    r = repr(abs(x))
    m, _, e = r.partition("e")
    whole, _, frac = m.partition(".")
    digits = whole + frac
    n = len(whole) + (int(e) if e else 0)
    stripped = digits.lstrip("0")
    n -= len(digits) - len(stripped)
    digits = stripped.rstrip("0") or "0"
    k = len(digits)
    if k <= n <= 21:
        s = digits + "0" * (n - k)
    elif 0 < n <= 21:
        s = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        s = "0." + "0" * (-n) + digits
    else:
        exp = n - 1
        s = digits[0] + ("." + digits[1:] if k > 1 else "") + "e" + ("+" if exp >= 0 else "-") + str(abs(exp))
    return ("-" if x < 0 else "") + s


def js_json(obj, indent=None, level=0):
    pad = "" if indent is None else "\n" + " " * (indent * (level + 1))
    end = "" if indent is None else "\n" + " " * (indent * level)
    sep = ":" if indent is None else ": "
    if isinstance(obj, dict):
        if not obj:
            return "{}"
        items = [json.dumps(k, ensure_ascii=False) + sep + js_json(v, indent, level + 1) for k, v in obj.items()]
        return "{" + pad + ("," + pad).join(items) + end + "}"
    if isinstance(obj, (list, tuple)):
        if not obj:
            return "[]"
        return "[" + pad + ("," + pad).join(js_json(v, indent, level + 1) for v in obj) + end + "]"
    if isinstance(obj, str):
        return json.dumps(obj, ensure_ascii=False)
    return js_number(obj)


# ---------------------------------------------------------------- main

def run(argv):
    p = argparse.ArgumentParser(usage=USAGE, add_help=False)
    p.add_argument("--source")
    p.add_argument("--out")
    p.add_argument("--normalized-reference", action="store_true")
    p.add_argument("--retain", action="append")
    p.add_argument("--inside")
    p.add_argument("--help", action="store_true")
    p.add_argument("layers", nargs="*")
    opt = p.parse_args(argv)
    if opt.help:
        print(USAGE)
        return
    if not opt.source or not opt.out or not opt.layers:
        raise ValueError(USAGE)
    if os.path.lexists(opt.out):
        raise ValueError("The output already exists. Give a new directory name.")
    source_info, source = load(opt.source)
    layers, infos, names, warnings = [], [], set(), []
    hashes = {source_info["sha256"]}
    canvas = None
    for arg in opt.layers:
        eq = arg.find("=")
        name = arg[:eq].strip() if eq > 0 else ""
        if eq < 1 or not name or name in names:
            raise ValueError("Empty or duplicate layer name. " + USAGE)
        names.add(name)
        info, pixels = load(arg[eq + 1:])
        h, w = pixels.shape[:2]
        if canvas is None:
            canvas = np.zeros_like(pixels)
        if (w, h) != (canvas.shape[1], canvas.shape[0]):
            raise ValueError(name + " differs in size from the other layers. Layers are not scaled individually.")
        if info["sha256"] in hashes:
            warnings.append(name + ": the PNG is identical to the original or another layer. Check for duplicates.")
        hashes.add(info["sha256"])
        layers.append((name, pixels))
        infos.append(info)
    height, width = canvas.shape[:2]
    ref = source_info
    scaled = ref["width"] != width or ref["height"] != height
    if scaled:
        msg = f"Original {ref['width']}×{ref['height']}, layers {width}×{height}. "
        if abs((ref["width"] * height) / (ref["height"] * width) - 1) > 0.002:
            raise ValueError(msg + "The aspect ratios differ too much to compare.")
        if not opt.normalized_reference:
            raise ValueError(msg + "If the composition is the same, --normalized-reference normalizes the comparison only.")
        warnings.append(msg + "An approximation referring to the original with nearest-neighbor sampling. "
                        "The PSD keeps the layers' size.")
    for _, pixels in layers:
        overlay(canvas, pixels)
    if opt.inside and not opt.retain:
        raise ValueError(USAGE)
    if opt.retain:
        chosen = list(dict.fromkeys(opt.retain))
        if scaled or opt.normalized_reference:
            raise ValueError("Materials with the same size and position as the original are required.")
        if opt.inside and opt.inside not in names:
            raise ValueError("Check the layer name that limits the area.")
        for n in chosen:
            if n not in names or re.search(r"[\\/\0]", n):
                raise ValueError("Check the layer names to output. " + n)
        window = next((px for nm, px in layers if nm == opt.inside), None) if opt.inside else None
        retain(source, canvas, layers, set(chosen), window)
        os.mkdir(opt.out, 0o700)
        for name, pixels in layers:
            if name in chosen:
                path = os.path.join(opt.out, name + ".png")
                with open(path, "xb") as f:
                    Image.fromarray(pixels, "RGBA").save(f, "PNG")
        print(js_json({"retained": chosen, "warnings": warnings}))
        return
    metrics = compare(source, canvas)
    psd = write_psd(width, height, canvas, layers)
    reread(psd, width, height, layers)
    report = {"source": ref, "comparison": "normalized-nearest" if scaled else "pixel", "metrics": metrics,
              "warnings": warnings,
              "layersBackToFront": [{"name": name, **info} for (name, _), info in zip(layers, infos)],
              "verifiedPsdSha256": sha(psd)}
    os.mkdir(opt.out, 0o700)

    def write(name, data):
        fd = os.open(os.path.join(opt.out, name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)

    write("layers.psd", psd)
    write("report.json", (js_json(report, 2) + "\n").encode("utf-8"))
    print(js_json({"layers": len(layers), "width": width, "height": height, "metrics": metrics,
                   "warnings": warnings}, 2))


if __name__ == "__main__":
    try:
        run(sys.argv[1:])
    except (ValueError, OSError) as err:
        print(err, file=sys.stderr)
        sys.exit(1)
