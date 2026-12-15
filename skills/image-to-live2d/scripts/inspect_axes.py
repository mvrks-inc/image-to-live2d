#!/usr/bin/env python3
"""Measure drawable changes at single-axis extremes with a local Cubism Core."""
import argparse
import ctypes as ct
import json
import math
from pathlib import Path, PureWindowsPath
import struct
import subprocess
import sys
import toolchain

V, F, I, U, PTR = ct.c_void_p, ct.c_float, ct.c_int, ct.c_uint, ct.POINTER


def require(ok, message):
    if not ok:
        raise ValueError(message)


def asset(root, ref):
    require(isinstance(ref, str) and ref and not PureWindowsPath(ref).anchor
            and '\\' not in ref and ':' not in ref and '..' not in Path(ref).parts,
            f"Invalid relative reference {ref!r}")
    p = (root / ref).resolve(strict=True)
    require(p.is_relative_to(root) and p.is_file(), f"Reference outside the model: {ref}")
    return p


def alpha_plane(path):
    with path.open('rb') as f:
        header = f.read(24)
    require(len(header) == 24 and header.startswith(b'\x89PNG\r\n\x1a\n') and
            header[12:16] == b'IHDR', f"Not a PNG image: {path.name}")
    w, h = struct.unpack('>II', header[16:24])
    require(0 < w <= 16384 and 0 < h <= 16384 and w*h <= 8192**2,
            "The texture is outside the checked range. Use --all-vertices if needed")
    # Decode one PNG via stdin. Never interpret model-provided strings as URLs.
    with path.open('rb') as f:
        data = subprocess.check_output([
            toolchain.ffmpeg(), '-v', 'error', '-f', 'image2pipe', '-c:v', 'png', '-i', 'pipe:0',
            '-frames:v', '1', '-vf', 'format=rgba,alphaextract', '-pix_fmt', 'gray',
            '-f', 'rawvideo', 'pipe:1'], stdin=f, timeout=90)
    require(len(data) == w*h, f"Failed to read the alpha: {path.name}")
    return w, h, data


def buffer(size):
    require(0 < size <= 512*1024**2, "The MOC or model is outside the tool's range")
    block = ct.create_string_buffer(size + 63)
    return block, V((ct.addressof(block) + 63) & ~63)


def inspect(args):
    manifest = args.model.resolve(strict=True)
    refs = json.loads(manifest.read_text(encoding='utf-8-sig'))['FileReferences']
    moc = asset(manifest.parent, refs['Moc'])
    textures = refs['Textures']
    require(isinstance(textures, list) and textures, "Give PNGs in Textures")
    images = [asset(manifest.parent, ref) for ref in textures]
    core = ct.CDLL(str(args.core.resolve(strict=True)))

    def api(name, restype, *types):
        fn = getattr(core, 'csm' + name)
        fn.argtypes, fn.restype = types, restype
        return fn

    n = moc.stat().st_size
    require(n >= 64, "The MOC is too small")
    # Keep both aligned backing buffers alive throughout Core access.
    raw, ptr = buffer(n)
    data = moc.read_bytes()
    require(len(data) == n and data.startswith(b'MOC3'), "Check the MOC header")
    ct.memmove(ptr, data, n)
    require(api('HasMocConsistency', I, V, U)(ptr, n), "Check the MOC consistency or the Core version")
    obj = api('ReviveMocInPlace', V, V, U)(ptr, n)
    require(obj, "Failed to load the MOC")
    n = api('GetSizeofModel', U, V)(obj)
    ram, ptr = buffer(n)
    model = api('InitializeModelInPlace', V, V, V, U)(obj, ptr, n)
    require(model, "Failed to initialize the model")

    def get(s, typ):
        return api('Get' + s, typ, V)(model)

    def names(kind):
        count = get(kind + 'Count', I)
        ids = get(kind + 'Ids', PTR(ct.c_char_p))
        result = [ids[i].decode('utf-8') for i in range(count)]
        require(len(set(result)) == count, f'Duplicate {kind} IDs')
        return result

    params, meshes = names('Parameter'), names('Drawable')
    requested = set(args.id or params)
    require(requested <= set(params), f"Undefined IDs {sorted(requested - set(params))}")
    bounds = [get('Parameter' + key + 'Values', PTR(F))[:len(params)]
              for key in ('Minimum', 'Default', 'Maximum')]
    low, neutral, high = bounds
    values = get('ParameterValues', PTR(F))
    canvas, origin, scale = (F*2)(), (F*2)(), F()
    api('ReadCanvasInfo', None, V, V, V, V)(model, canvas, origin, ct.byref(scale))
    ppu = scale.value
    require(math.isfinite(ppu) and ppu > 0, 'Invalid PixelsPerUnit')
    nv = get('DrawableVertexCounts', PTR(I))[:len(meshes)]
    tex = get('DrawableTextureIndices', PTR(I))[:len(meshes)]
    uv = get('DrawableVertexUvs', PTR(PTR(F)))
    require(all(0 <= k < len(images) for k in tex), 'Texture number out of range')
    selected = [range(n) for n in nv]
    if not args.all_vertices:
        for k in sorted(set(tex)):
            width, height, alpha = alpha_plane(images[k])
            for i, ti in enumerate(tex):
                if ti != k:
                    continue
                chosen = []
                coords = uv[i]
                for j in range(nv[i]):
                    u, v = coords[2*j], coords[2*j+1]
                    require(math.isfinite(u) and math.isfinite(v), 'Non-finite UV')
                    if not (0 <= u <= 1 and 0 <= v <= 1):
                        continue
                    # Cubism UV origin is bottom left, PNG row 0 is the top.
                    x = min(width-1, int(u * width))
                    y = min(height-1, int((1-v) * height))
                    if alpha[y*width + x] >= 128:
                        chosen.append(j)
                selected[i] = chosen
            del alpha

    update = api('UpdateModel', None, V)

    def evaluate(index=None, endpoint=None):
        for j, val in enumerate(neutral):
            values[j] = endpoint if j == index else val
        update(model)
        positions = get('DrawableVertexPositions', PTR(PTR(F)))
        op = get('DrawableOpacities', PTR(F))
        order = get('DrawableDrawOrders', PTR(I))
        for i, indices in enumerate(selected):
            xy = positions[i]
            yield [(xy[2*j], xy[2*j+1]) for j in indices], op[i], order[i]

    base = list(evaluate())
    report = {'core': api('GetVersion', U)(), 'canvasPx': list(canvas), 'pixelsPerUnit': ppu,
              'selection': 'all' if args.all_vertices else 'PNG alpha >= 128 at vertex UV',
              'drawables': {}, 'axes': {}}
    for i, name in enumerate(meshes):
        report['drawables'][name] = dict(texture=tex[i], vertices=nv[i], sampled=len(selected[i]),
                                        opacity=base[i][1], drawOrder=base[i][2])
        if not selected[i]:
            print(f'Note {name}: no matching vertices. The displacement is null. Check again with --all-vertices if needed', file=sys.stderr)

    for j, name in enumerate(params):
        if name not in requested:
            continue
        axis = report['axes'][name] = {'default': neutral[j]}
        for key, end in [('min', low[j]), ('max', high[j])]:
            rows = {}
            for i, (pts, opacity, order) in enumerate(evaluate(j, end)):
                ref, a, z = base[i]
                peak = None
                if pts:
                    squared = 0.0
                    for (x, y), (x0, y0) in zip(pts, ref):
                        d = (x-x0)**2 + (y-y0)**2
                        require(math.isfinite(d), 'Non-finite vertex displacement')
                        squared = max(squared, d)
                    peak = round(ppu*math.sqrt(squared), 5)
                rows[meshes[i]] = dict(maxShiftPx=peak, opacityDelta=round(opacity-a, 7),
                                       drawOrderDelta=order-z)
            axis[key] = dict(value=end, changes=rows)
            top = sorted(((d['maxShiftPx'], k) for k, d in rows.items() if d['maxShiftPx']),
                         reverse=True)[:4]
            print(f"{name} {key}={end:g}", *(f"{k} {v:.2f}px" for v, k in top))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('model', type=Path, help='The extracted *.model3.json')
    p.add_argument('--core', type=Path, default=toolchain.core(), help='A trusted local Cubism Core shared library (default: the one setup picked)')
    p.add_argument('--out', required=True, type=Path, help='A new output *.json')
    p.add_argument('--id', nargs='+', action='extend', help='Parameter IDs to inspect (all axes if left out)')
    p.add_argument('--all-vertices', action='store_true', help='Check every vertex, transparent margins included (no ffmpeg needed)')
    args = p.parse_args()
    if not args.core:
        p.error('Set up the SDK (scripts/setup.sh) or give --core')
    try:
        require(args.out.suffix.lower() == '.json' and not args.out.is_symlink() and
                not args.out.exists(), 'Give an unused .json as the output')
        result = json.dumps(inspect(args), ensure_ascii=False, allow_nan=False, indent=2)
        with args.out.open('x', encoding='utf-8') as f:
            f.write(result + '\n')
    except (ValueError, TypeError, KeyError, AttributeError, OSError, subprocess.SubprocessError) as e:
        p.error(str(e))


if __name__ == '__main__':
    main()
