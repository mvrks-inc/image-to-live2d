"""Opt-in wardrobe variants. Only edit registered texture slots on a copy."""
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from . import limb

# Color ramps for cloth, trim and lines, indexed by the original shading.
_RAMPS = {
    'green': (
        '110f28 1b2749 195564 32958e 90d3c2 d6f7e3 fffdf8',
        '160d25 1e203c 303967 556a9b 94adc7 c7e8e2 fcf6df',
        'ffe3a1'),
    'pink': (
        '220e29 502043 974566 d67183 f4aaab ffdcd1 ffffed',
        '180c27 350e36 721841 b73455 e86164 f7b69a fff7d5',
        'fff0b6'),
    'navy': (
        '09071c 17112d 25214e 303b76 5564a1 919bc8 f6f0ff',
        '190d28 4c2434 a25634 d9954c f9c97a ffe5ac fff8e0',
        'ffdb91'),
}


def available() -> dict:
    return {
        'green': 'Green outfit with blue trim and pale gold lines',
        'pink': 'Pale pink outfit with red trim and pale gold lines',
        'navy': 'Navy outfit with orange-gold trim and gold lines',
        'custom': 'Give PNGs of outfit parts redrawn within the same outline',
    }


def _garments(config):
    body = config['body']
    names = [body.get('trunk', 'Body')]
    for name in body.get('sections', {}):
        if name.lower().startswith(('dress', 'skirt', 'coat', 'shirt', 'jacket', 'belt', 'obi', 'cape', 'pants')):
            names.append(name)
    for side, arm in body.get('arms', {}).items():
        names.extend(limb.cloth(arm, side))
    hair = {h['layer'] for h in config.get('hair', [])}
    return [n for n in dict.fromkeys(names) if n and n not in hair]


def _dye(tile, kind, pattern, pos, width, mask):
    import numpy as np
    from PIL import Image

    def curve(stops):
        colors = np.array([list(bytes.fromhex(c)) for c in stops.split()], dtype=np.float32)
        return np.stack([np.interp(y, (0, 39, 78, 122, 170, 215, 255), c)
                         for c in colors.T], axis=-1).astype(np.float32)

    def smooth(value, lo, hi):
        z = np.clip((value-lo)/(hi-lo), 0, 1)
        return z*z*(3-2*z)

    def blend(a, b, weight):
        return a + (b-a)*weight[..., None]

    rgba = np.array(tile)
    rgb = rgba[..., :3].astype(np.float32)
    r, g, b = rgb.transpose(2, 0, 1)
    y = .25*r + .57*g + .18*b
    cloth, trim, thread = _RAMPS[kind]
    metal = np.array(list(bytes.fromhex(thread)), dtype=np.float32)
    # Pixels clearly redder than green and bluer than red take the trim ramp, and
    # bright pixels greener than red take the line color. The rest is base fabric.
    accent = smooth((r-g)/(r+4), .38, .55) * smooth((r-b)/(r+4), -.39, -.08)
    light = smooth(g-r, 3, 36) * smooth(y, 115, 199)
    dyed = blend(curve(cloth), curve(trim), accent)
    dyed = blend(dyed, metal, light*.9)
    if pattern == 'diamond':
        # Source coordinates keep phase across adjacent packed UV islands.
        iy, ix = np.ogrid[:tile.height, :tile.width]
        size = max(18., width / 25.)
        x, z = (ix+pos[0])/size, (iy+pos[1])/(size*1.32)
        a, d = np.abs((x+z+.5)%1-.5), np.abs((x-z+.5)%1-.5)
        stitch = 1-smooth(np.minimum(a, d)*size, .20, 1.5)
        knot = 1-smooth(np.maximum(a, d)*size, 1.5, 3.2)
        sheen = smooth(y, 50, 152) * (1-accent) * (1-light)
        dyed = blend(dyed, metal, (.22*stitch+.38*knot)*sheen)
    # Preserve warm skin and gold on mixed arm layers by default. An explicit
    # per-pixel mask takes precedence for other palettes or mixed materials.
    if mask is None:
        amount = np.maximum(smooth(b-r, -15, 3), smooth(b-g, 15, 33))
    else:
        amount = np.asarray(mask, dtype=np.float32)/255
    amount = amount * (rgba[..., 3] != 0)
    rgba[..., :3] = np.clip(np.rint(blend(rgb, dyed, amount)), 0, 255).astype(np.uint8)
    return Image.fromarray(rgba)


def apply(build: Path, export: Path, option: dict) -> None:
    """Apply one variant to a copy of build/export. Never repack or change UVs."""
    from PIL import Image, ImageChops

    build, export = Path(build), Path(export)
    if export.resolve() == (build/'export').resolve():
        raise ValueError('The original export cannot be changed. Give a working copy')
    if not isinstance(option, dict) or set(option) - {'kind', 'layers', 'parts', 'pattern', 'masks'}:
        raise ValueError('Check the outfit settings. The usable items are kind, layers, parts, pattern and masks')
    kind = option.get('kind')
    if not isinstance(kind, str) or kind not in available():
        raise ValueError('Choose the outfit from ' + ', '.join(available()))
    layout = json.loads((build/'layout.json').read_text(encoding='utf-8'))
    config = json.loads((build/'project.json').read_text(encoding='utf-8'))
    parts = option.get('parts', {})
    masks = option.get('masks', {})
    pattern = option.get('pattern', 'none')
    if kind == 'custom':
        if not isinstance(parts, dict) or not parts or set(option) != {'kind', 'parts'}:
            raise ValueError('custom needs the layer IDs and the paths of the redrawn PNGs in parts')
        layers = list(parts)
    else:
        layers = option.get('layers', [n for n in _garments(config) if n in layout])
        if 'parts' in option or pattern not in ('none', 'diamond'):
            raise ValueError('parts is only for custom, and pattern must be none or diamond')
    if not isinstance(layers, list) or not layers or not all(
            isinstance(k, str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,38}', k) and k in layout for k in layers):
        raise ValueError('Give outfit layer IDs from layout.json in layers or parts')
    if len(layers) != len(set(layers)) or not isinstance(masks, dict) or not set(masks) <= set(layers):
        raise ValueError('Check for duplicate outfit layers or the targets of masks')

    def artwork(path, size, mode):
        if not isinstance(path, (str, Path)) or not Path(path).is_file():
            raise ValueError(f'Outfit PNG not found. {path}')
        with Image.open(path, formats=['PNG']) as image:
            if image.size != size or image.mode != mode or image.n_frames != 1:
                raise ValueError(f'{path}: give a still PNG of {size[0]}×{size[1]}, {mode}')
            return image.copy()

    pages = {}
    changed = False
    for name in layers:
        l, t, r, b, u, v, page = layout[name]
        if not all(isinstance(i, int) for i in layout[name]) or min(l, t, u, v, page) < 0:
            raise ValueError(f'{name}: invalid coordinates in layout.json')
        path = export/f'atlas{page}.png'
        if path not in pages:
            if path.is_symlink() or path.samefile(build/'export'/path.name):
                raise ValueError(f'{path}: an independent working copy of the atlas is required')
            with Image.open(path, formats=['PNG']) as atlas:
                pages[path] = atlas.convert('RGBA')
        atlas = pages[path]
        with Image.open(build/'parts'/f'{name}.png', formats=['PNG']) as source:
            size = source.size
            box = (l, t, r, b)
            if (source.getchannel('A').getbbox() != box or
                    u+r-l > atlas.width or v+b-t > atlas.height):
                raise ValueError(f'{name}: the material and the area in layout.json do not match')
            tile = source.crop(box)
            if tile.tobytes() != atlas.crop((u, v, u+r-l, v+b-t)).tobytes():
                raise ValueError(f'{name}: the original material and the atlas do not match. Use an unchanged copy')
            if kind == 'custom':
                new = artwork(parts[name], size, 'RGBA')
                diff = ImageChops.difference(new.getchannel('A'), source.getchannel('A'))
                if diff.getbbox():
                    raise ValueError(f'{name}: it spills over, has missing bits or is shifted. Keep the original transparency')
                # Keep hidden edge RGB intact for bilinear filtering.
                visible = tile.getchannel('A').point(lambda a: 255 if a else 0)
                result = Image.composite(new.crop(box), tile, visible)
            else:
                mask = artwork(masks[name], size, 'L').crop(box) if name in masks else None
                result = _dye(tile, kind, pattern, (l, t), size[0], mask)
        changed |= result.tobytes() != tile.tobytes()
        atlas.paste(result, (u, v))
    if not changed:
        raise ValueError('The outfit did not change. Check the target layers and masks')
    # Validate the whole set before touching any destination file.
    with TemporaryDirectory(dir=export) as temp:
        for path, atlas in pages.items():
            atlas.save(Path(temp)/path.name)
        for path in pages:
            (Path(temp)/path.name).replace(path)
