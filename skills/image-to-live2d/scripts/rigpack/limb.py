"""One arm: the painted surfaces it owns and the one way its elbow bends.

Every arm feature that adds a surface or takes over the elbow is declared
here, so the builder, the reviews and the wardrobe read the same answer.
"""

ROLES = ('shoulder', 'sleeve', 'hand')


def layers(arm, side):
    """The three standard surfaces: upper arm, forearm and hand."""
    return [arm.get('layers', {}).get(k, k.title()+side) for k in ROLES]


def direction(arm, body):
    """1 when the arm is on the screen right of the chest, -1 on the left."""
    return 1 if arm['shoulder'][0] > body['shoulder'][0] else -1


def cuff(arm):
    return (arm.get('armhole') or {}).get('cuff')


def surfaces(arm, side):
    """Every layer the arm owns by role, including those of its sleeve."""
    owned = dict(zip(ROLES, layers(arm, side)))
    if cuff(arm):
        owned.update(lining=cuff(arm)['lining'], upper=cuff(arm)['upper'])
    drape = arm.get('drape') or {}
    owned.update({role: drape[key] for role, key in (('drape', 'layer'), ('raised', 'raised')) if key in drape})
    return owned


def cloth(arm, side):
    """Surfaces painted as garment. A forearm inside an open cuff is skin."""
    skin = {'hand', 'upper'} | ({'sleeve'} if cuff(arm) else set())
    return [layer for role, layer in surfaces(arm, side).items() if role not in skin]


def elbow(arm):
    """rigid: the forearm turns as drawn. flex: the measured ends of the upper
    arm and forearm round off (elbow.py). drape: hanging cloth swings on its
    own control (whole.py). cuff: an open sleeve rolls back and the bare
    forearm passes in front of it (sleeves.py)."""
    if arm.get('drape'):
        return 'drape'
    if cuff(arm):
        return 'cuff'
    return 'flex' if arm.get('elbow_profile') else 'rigid'
