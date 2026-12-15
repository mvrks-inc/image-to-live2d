#!/usr/bin/env python3
"""Separate the visible torso and arms for an art check before the pointing trial."""
import argparse
from pathlib import Path

from inspect_axes import asset, require
from make_motion import read
from rigpack import binary, features, limb, pieces


def plates(cfg, size, build):
    """Yield (part, canvas, path) for neutral artwork only, in painter order."""
    sides = {}
    hidden = set(cfg.get('hidden', []))
    hidden.update(features.source_hidden(cfg['features']))
    for side, arm in cfg['body']['arms'].items():
        owned = set(limb.surfaces(arm, side).values())
        if 'library' in arm:
            owned.update(pieces.drawings(pieces.hand(arm, side)))
        for base in arm.get('variants', {}).values():
            hidden.update(pieces.drawings(base) if 'library' in arm else [base])
        drape = arm.get('drape') or {}
        if 'raised' in drape and not (drape.get('profile') and (build / 'neutral' / (drape['raised']+'.png')).is_file()):
            owned.discard(drape['raised'])
            hidden.add(drape['raised'])
        require(not owned.intersection(sides), 'Split the parts of both arms')
        sides.update(dict.fromkeys(owned, side))
    # Before texture packing, order.txt does not yet exist. Resolve @face
    # using the same visibility and naming rules as build_avatar.py.
    face = []
    features.build(cfg['features'], binary.Project(*size),
                   lambda key, *args, **kwargs: face.append(key), -1)
    for item in cfg['order']:
        for name in face if item == '@face' else (item,):
            if name in hidden:
                continue
            file = pieces.key(name) + '.png'
            folder = 'neutral' if (build/'neutral'/file).is_file() else 'parts'
            yield name, sides.get(name, 'torso'), asset(build, folder + '/' + file)


def inspect(build, out):
    from PIL import Image
    build = build.resolve(strict=True)
    cfg = read(build / 'project.json')
    with Image.open(asset(build, cfg['source'])) as image:
        size = image.size
    layers = {key: Image.new('RGBA', size) for key in ('torso','L','R')}
    for name, side, path in plates(cfg, size, build):
        with Image.open(path) as img:
            require(img.size == size, f'The size differs from the original {name}')
            layers[side].alpha_composite(img.convert('RGBA'))
    require(all(img.getbbox() for img in layers.values()), 'The torso and both arms need opaque pixels')
    out.mkdir(parents=True, exist_ok=False)
    for side, img in layers.items():
        img.save(out / (side + '.png'))
    print('Compare the original with torso.png, and the character\'s left arm L.png and right arm R.png.')
    print('This is for comparing the split materials. Check the actual display and the sleeve deformation in the SDK motion previews.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('build', type=Path, help='The output of build_avatar.py --split-only, or a whole-body output')
    parser.add_argument('--out', type=Path, required=True)
    try:
        args = parser.parse_args()
        inspect(args.build, args.out)
    except (ImportError, KeyError, OSError, ValueError) as e:
        parser.error(str(e))
