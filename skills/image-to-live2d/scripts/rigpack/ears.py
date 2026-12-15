"""Independent ear flicks in degrees, layered under the posed head and hair."""
from math import dist, hypot, radians

from .acting import _point, _ramp, _turn


def validate(cfg):
    """Check the source-space pivots and the separate paintings for each ear."""
    ears = cfg['body'].get('ears', {})
    if not isinstance(ears, dict) or not set(ears) <= {'L', 'R'}:
        raise ValueError('body.ears takes the character sides L and R')
    seen = set()
    for side, item in ears.items():
        layer = item.get('layer') if isinstance(item, dict) else None
        if (not isinstance(layer, str) or layer == '@face' or layer in seen
                or layer not in cfg['order']):
            raise ValueError(f'Give body.ears.{side} a separate layer in order')
        seen.add(layer)
        if dist(_point(item, 'root'), _point(item, 'tip')) < 2:
            raise ValueError(f'Measure distinct root and tip points in body.ears.{side}')
    return ears


def _bind(model, part, parent, side, item, tilt):
    x, y = item['root']
    length = dist(item['root'], item['tip'])
    up_x, up_y = _turn(0, -1, radians(tilt))
    axis = 'ParamEar'+side
    sign = 1 if side == 'R' else -1
    tx, ty = item['tip']
    # A narrow, nearly vertical ear still needs the full angle at its tip.
    outer = min(.42, sign*((tx-x)*up_y-(ty-y)*up_x)/length)
    model.param(axis, [-15, -7.5, 0, 7.5, 15], 0, '右耳' if side == 'R' else '左耳')

    def move(i, j, p):
        dx, dy = i-x, j-y
        # Lock the join under the hair. Bound the angular gradient even
        # across the wider corners of the grid, away from the ear itself.
        scale = max(length, hypot(dx, dy))
        height = (dx*up_x+dy*up_y)/scale
        outward = sign*(dx*up_y-dy*up_x)/scale
        # The inner edge is tucked behind the crown. Keep that edge covered
        # as the tip folds outwards and the silhouette becomes wider.
        weight = _ramp(0, .56, height)*_ramp(outer-.5, outer, outward)
        if not weight or not p[axis]:
            return i, j
        u, v = _turn(dx, dy, radians(sign*p[axis])*weight)
        return x+u, y+v

    r = 1.5*length
    return model.warp('WarpEar'+side, parent, part, [axis],
                      (x-r, y-r, 2*r, 2*r), 48, 48, move)


def install(model, part, cfg, root, parents, branches):
    """Keep the layer's existing depth, tracked or physical parent."""
    for side, item in validate(cfg).items():
        layer = item['layer']
        if layer in branches:
            raise ValueError(f'Use a separate head layer for body.ears.{side}')
        parents[layer] = _bind(model, part, parents.get(layer, root), side, item,
                               cfg['body'].get('tilt', 0))
