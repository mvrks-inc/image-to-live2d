"""Fit timed hand gestures to the delivery rig without changing the production motions."""
from collections import defaultdict
from math import dist, pi, sin

from gesture_tracks import TRACKS
from make_motion import make_motion, read, rig_info, through_slopes
from rigpack import contact, encore, pieces, point_axis, score, target, whole

EXTRAS = ('excited', 'think', 'thumbs_up', 'fist_pump', 'thumbs_up_wink')
_HORIZONTAL = {'AngleX', 'AngleZ', 'BodyAngleX', 'Turn', 'Lean', 'EyeBallX', 'BrowAsymmetry'}
_JOINTS = ('Arm', 'Elbow', 'Wrist')
_FACE = ('Eye', 'Brow', 'MouthForm', 'MouthSize', 'Joy', 'Cheek')


class Unavailable(ValueError):
    """This gesture cannot be fitted to the supplied controls or artboard."""


def automatic(selection, full, tags, actions_json, acting_set):
    """Use the same automatic selection when equipping and exporting a new model."""
    return not (selection or full or tags == 'standard' or actions_json or acting_set is False)


def drawings(tag):
    return {name for _, name in TRACKS[tag][1]['SignL'] if name is not None}


def _axis(name, side, direction):
    """Resolve the performing arm separately from its on-screen direction."""
    if name.startswith(('EyeL', 'EyeR')) and name != 'EyeLight' and direction < 0:
        name = 'Eye' + ('L' if name[3] == 'R' else 'R') + name[4:]
    elif name.endswith(('L','R')) and side == 'R':
        name = name[:-1] + ('R' if name[-1] == 'L' else 'L')
    return 'Param' + name, direction if name in _HORIZONTAL or name.startswith(_JOINTS) else 1


def _keys(tag, side, arm, direction, params, limits):
    length, tracks = TRACKS[tag]
    selectors = [None, *arm['variants']]
    unit = arm.get('projection_unit', 1)
    curves = {}
    # Express the held bearings relative to the measured resting arm. Leave
    # small preparatory movements and the return to neutral unchanged.
    upper, fore, _ = score._orientation(arm, direction)
    offset = {'ArmL': 84 - upper, 'ElbowL': upper - fore - 2}
    for name, keys in tracks.items():
        pid, sign = _axis(name, side, direction)
        if pid not in params:
            continue
        lo, hi, neutral = params[pid]
        if name[:-1] in limits and name.endswith('L'):
            a, b = limits[name[:-1]]
            lo, hi = max(a, lo), min(b, hi)
        values = [(0, neutral)]
        for frame, value in keys:
            if name == 'SignL':
                value = selectors.index(value)
                if not lo <= value <= hi:
                    raise Unavailable('Hand selector outside the rig range on ' + side)
                frame -= .5
            else:
                if name in offset:
                    value += offset[name] * min(1, abs(value) / (40 if name == 'ArmL' else 75))
                if name in ('DepthL', 'ForeshortenL'):
                    value *= unit / 100
                value = min(hi, max(lo, sign * value))
            values.append((frame, value))
        values.append((length, neutral))
        curves[pid] = values
    return curves


def _rows(curves, length):
    """Sample the same monotone cubics and stepped drawings used by make_motion."""
    rows = [defaultdict(float) for _ in range(length + 1)]
    for pid, keys in curves.items():
        if pid.startswith('ParamSign'):
            for i, row in enumerate(rows):
                row[pid] = int(next(v for t, v in reversed(keys) if t <= i))
        else:
            slopes = through_slopes(keys)
            for i, row in enumerate(rows):
                row[pid] = score._sample(keys, i, slopes)
    return rows


def _progress(t):
    """Integrate a cosine velocity ramp, with zero speed at both ends."""
    ramp = .29
    if t > .5:
        return 1 - _progress(1-t)
    if t < ramp:
        return .5*(t - ramp*sin(pi*t/ramp)/pi)/(1-ramp)
    return (t - .5*ramp)/(1-ramp)


def _chin(body, arm, side, direction, curves, hold, params):
    """Preserve an accurate authored pose. Otherwise fit a single safe bend."""
    unit = arm.get('projection_unit', 1)
    jaw = body['neck']['jaw']
    width = body['head'][2]
    tip = pieces.geometry(arm, 'Chin')[0]['Index']['tip']
    anchor = whole.anchor(body, arm, hold)
    ref = [hold['Param'+key+side] for key in _JOINTS]
    depth = hold['ParamDepth'+side] / unit
    goal = jaw[0] + direction * .025 * width, jaw[1]
    if dist(target.forward(arm, ref, anchor=anchor, finger=tip, depth=depth), goal) < .065 * width:
        return
    try:
        pose = contact.chin(body, arm, side, direction, params, hold)
    except ValueError as error:
        raise Unavailable(str(error)) from error

    # Use the same clock on all joints. Clear the torso on the way up
    # and unwind the same path on release. Keep the hand swaps and gaze.
    length = TRACKS['think'][0]
    tracks = defaultdict(list)
    for frame in (*range(29), *range(57, length+1)):
        u = _progress(min(frame/28, (length-frame)/(length-57)))
        arc = sin(pi*u)**2 if 0 < u < 1 else 0.
        f, d = pose['shorten'], pose['depth']
        values = {
            'Arm': pose['arm']*u - direction*6*arc,
            'Elbow': pose['elbow']*u,
            'Wrist': pose['wrist']*u - direction*6*arc,
            'Depth': unit*(d*u - (.075 + .4*min(0., d))*arc),
            'Foreshorten': unit*(f*u + (.29 - .38*f)*arc),
            'UpperShorten': unit*pose['upper_shorten']*u,
            'UpperIn': unit*direction*pose['upper_turn']*u,
        }
        for name, value in values.items():
            pid = 'Param'+name+side
            if pid in params:
                lo, hi, neutral = params[pid]
                if frame in (0, length):
                    value = neutral
                tracks[pid].append((frame, min(hi, max(lo, value))))
    curves.update(tracks)


class Gestures:
    """Resolve named drawings, mirrored controls and speech exclusions once per ZIP."""

    def __init__(self, build):
        self.model, = (build/'export').glob('*.model3.json')
        self.rig = build/'ranges.json'
        self.body = read(build/'project.json')['body']
        self.canvas = read(build/'markers.json')['canvas']
        ids, _, blocked, _ = rig_info(self.model, self.rig)
        available = ids - blocked - {'ParamMouthOpenY'}
        self.params = {p['id']: (p['minimum'], p['maximum'], p['default'])
                       for p in read(self.rig)['parameters']
                       if p['id'] in available}

    def generate(self, tag, point_side=None):
        side = point_side or self.body.get('wave_side','L')
        arm = self.body['arms'][side]
        direction = whole.arm_side(arm, self.body)
        missing = drawings(tag) - (arm.get('variants', {}).keys() & arm.get('library', {}).keys())
        if missing:
            raise Unavailable(f'Missing hand shapes on {side}: {sorted(missing)}')
        needed = {'Param'+name+side for name in (*_JOINTS, 'Sign', 'Depth')}
        needed.update(('ParamEyeLOpen', 'ParamEyeROpen'))
        if not needed <= self.params.keys():
            raise Unavailable(f'Missing controls: {sorted(needed - self.params.keys())}')
        if tag == 'think' and not self.body.get('neck',{}).get('jaw'):
            raise Unavailable('Missing jaw measurement')
        limits = {}
        if tag == 'point':
            limits = {k.title():v for k,v in point_axis.target_limits(arm, direction).items()}
        length = TRACKS[tag][0]
        curves = _keys(tag, side, arm, direction, self.params, limits)
        rows = _rows(curves, length)
        if tag == 'think':
            _chin(self.body, arm, side, direction, curves, rows[33], self.params)
            rows = _rows(curves, length)
        try:
            encore._check_hand(self.body, side, arm, rows, self.canvas)
        except ValueError as error:
            raise Unavailable(str(error)) from error
        frames = defaultdict(dict)
        for pid, keys in curves.items():
            for frame, value in keys:
                frames[frame][pid] = value
        spec = dict(fps=30, interpolation='smooth', poses=[
            dict(t=i/30, **frames[i]) for i in sorted(frames)])
        face = {pid for pid in curves if pid.removeprefix('Param').startswith(_FACE)}
        return make_motion(self.model, spec, self.rig, reported=face.copy()), face
