"""Transfer weight from the belt to two planted feet in a front-facing pose."""
from .acting import _ramp as ramp
from .whole import HIP, RISE, CLOTH, waist_scale


def lower(b, x, y, p, dx, dy):
    """Continue the existing belt transform through the pelvis, knees and ankles."""
    bx, by = b['waist']
    floor = b.get('floor', by)
    if y <= by or b.get('cropped', True) or floor <= by:
        return x+dx, y+dy
    leg = floor-by
    height = (y-by)/leg
    # Leave enough room above the shoe for interpolation through the parent grids.
    if height >= .82:
        return x, y
    hip, rise = p[HIP], p[RISE]
    width, head_height = b['head'][2:]
    span = min(head_height, by-b['shoulder'][1])
    travel, lift = waist_scale(b)
    side = 2*ramp(-.32*width, .32*width, x-bx)-1
    pelvis = ramp(0., .145, height)

    # Two overlapping leg chains meet at the pelvis. The loaded knee stays
    # nearer the ankle. The free knee follows the hip farther inward. With
    # the bias below .75 both curves remain monotone from hip to ankle.
    t = max(0., (height-.145)/(.82-.145))
    fall = 1-t*t*(3-2*t)
    flex = 4*t*t*(1-t)*(1-t)
    # Interpolate the same three hip keys as the exported warp.
    reach = min(.025*leg, travel)
    weight = reach*hip
    u = weight*fall - .68*side*abs(weight)*flex

    # Let the unloaded side of the pelvis drop while the weight-bearing
    # leg straightens. Use the projected arc of the hip about the feet.
    bank = min(.046*span, .008*leg)*side*hip
    sink = reach*abs(weight)/(2*.675*leg)
    v = (lift*rise+sink-bank)*fall
    v += .42*bank*flex

    # The front of the belt turns ahead of its edges. Let an independent
    # garment settle on its own axis so it cannot pull the legs after it.
    hem = min(b.get('hem', by+.31*leg), by+.46*leg)
    drape = 1-ramp(hem-.09*leg, max(hem+.08*leg, by+.2*leg), y)
    across = min(1., abs(x-bx)/(.67*width))
    u += .22*weight*(1-across*across)*drape
    separate = any('swing' in spec and by <= spec.get('pivot', by) < b.get('hem', floor)
                   for spec in b.get('sections', {}).values())
    if not separate:
        u += .024*width*p[CLOTH]*ramp(by, max(by+.01*leg, hem), y)*drape
    if pelvis >= 1.:
        return x+u, y+v
    return x+dx+pelvis*(u-dx), y+dy+pelvis*(v-dy)
