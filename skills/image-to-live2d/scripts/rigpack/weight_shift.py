"""Balance a measured torso between the resting feet during a turn."""
from math import atan2, degrees, dist, hypot, pi
from . import whole as w
from .acting import X, Y, Z, TURN, LIFT, BREATH, _ramp


def limit(x):
    return min(1., max(-1., x))


def spring(samples, hz, damping, fps):
    """Integrate a damped spring with the implicit midpoint rule, in seconds."""
    omega = 2*pi*hz
    dt = 1/fps
    k = (omega*dt)**2/4
    c = omega*damping*dt
    x = samples[0]
    speed = 0.
    out = [x]
    for a, b in zip(samples, samples[1:]):
        mid = (speed + dt*omega**2*((a+b)/2-x)/2)/(1+c+k)
        x += dt*mid
        speed = 2*mid-speed
        out.append(x)
    return out


def torso(body, samples, fps):
    """Find a support shift and a separate turn of the rib cage above it."""
    if not body.get('torso_projection'):
        raise ValueError("Weight transfer needs body.torso_projection")
    width = dist(*(body['arms'][s]['shoulder'] for s in 'LR'))
    length = dist(body['waist'], body['shoulder'])
    hip_unit, rise_unit = w.waist_scale(body)
    lean_unit = .17*body['head'][2]
    yaw = [limit(p.get(X, 0)/20) for p in samples]
    pitch = [limit(p.get(Y, 0)/12) for p in samples]
    roll = [limit(p.get(Z, 0)/20) for p in samples]
    ribs = spring(yaw, 2.25, .74, fps)
    tilt = spring(roll, 2.5, .84, fps)
    nod = spring(pitch, 2.7, .83, fps)
    # The pelvis only commits to a sustained look. Let it lag the change
    # in direction and pass through the old stance as the chest returns.
    support = spring([.87*x+.25*z for x,z in zip(ribs,tilt)], 1.36, .79, fps)
    fabric = spring(support, 1.58, .58, fps)
    pelvis = [limit(.061*width*x/hip_unit) for x in support]
    vertical = spring([.018*length*y-.009*length*h*h
                       for y,h in zip(nod,pelvis)], 2., .75, fps)
    controls = []
    for i,p in enumerate(samples):
        yaw_rate = yaw[i]-ribs[i]
        bend = ribs[i]-support[i]
        # Rest the upper body over the load, with the shoulder line
        # counterbalancing the hip slope. Retain the artist's breathing.
        lean = (.78*hip_unit*pelvis[i] + length*(.034*ribs[i]+.085*tilt[i]+.021*bend))
        controls.append({
            TURN: 10*limit(.85*ribs[i]+.075*yaw_rate),
            LIFT: 0., BREATH: p.get(BREATH,0.), w.LEAN: limit(lean/lean_unit),
            w.HIP: pelvis[i], w.RISE: limit(-vertical[i]/rise_unit),
            w.CLOTH: limit(.90*(fabric[i]-support[i])),
            w.TWIST: limit(.17*support[i]+.09*bend+.75*tilt[i]),
            w.SHRUG: limit(.25*nod[i]+.24*(pitch[i]-nod[i])+.12*yaw_rate**2)})
    return controls


def integrate(body, frames, head, fps=30.):
    """Blend a movement of attention into an authored accent before solving IK."""
    chain = torso(body,head,fps)
    weights = {TURN:.35, w.LEAN:.47, w.HIP:.65, w.RISE:.29,
               w.CLOTH:.62, w.TWIST:.48, w.SHRUG:.41}
    # Gesture tracks already contain a chest accent. Only add the sustained
    # part of the turn so quick reversals stay mainly in the neck.
    attention = spring([p[TURN] for p in chain], 1.45, .88, fps)
    for p, turn in zip(chain, attention):
        p[TURN] = turn
    end = len(frames)-1
    for i,(row, move) in enumerate(zip(frames,chain)):
        release = _ramp(0, min(end/2,.28*fps), end-i)
        for axis,amount in weights.items():
            row[axis] += amount*(move[axis]*release-row[axis])


def pendulum(body, arm, frames, fps=30., release=False):
    """Swing a loose arm from the moving socket with successively softer joints."""
    if body.get('articulated_arms'):
        from .arm_swing import solve
        return solve(body, arm, frames, fps, release)
    sign = w.arm_side(arm,body)
    x,y = arm['shoulder']
    upper = dist((x,y), arm['elbow'])
    fore = dist(arm['elbow'],arm['wrist'])
    reach = upper+fore
    dx,dy = arm['wrist'][0]-x,arm['wrist'][1]-y
    # An elbow distance gives a scale-independent pendulum period.
    frequency = 1.6*(body['head'][3]/reach)**.5
    def crossing(p):
        u,v = w.anchor(body, arm, p)
        return ((u-x)*dy-(v-y)*dx)/max(.5*reach,hypot(dx,dy))
    base = [crossing(p) for p in frames]
    trail = spring(base, frequency, .77, fps)
    hands = spring(trail, frequency*1.42, .68, fps)
    tilt = spring([p[TURN]/10 for p in frames], 2.05, .69, fps)
    end = len(frames)-1
    result = []
    for i,p in enumerate(frames):
        q = tilt[i]
        yaw = p[TURN]/10
        # The nearer forearm swings slightly clear of the flank. A far
        # arm loses projected length and the cuff turns after the wrist.
        pressure = max(0., -sign*q)
        drift = degrees(atan2(base[i]-trail[i],reach))
        swing = drift*(.54 if sign*drift>0 else .92)
        elbow = degrees(atan2(trail[i]-hands[i],reach))
        arc = (.47*sign*q*q - .95*sign*pressure)
        controls = (swing+arc, .65*elbow-sign*(.8*pressure+.48*abs(yaw-q)),
                    .80*elbow+.94*(q-yaw), -.018*q*q-.027*sign*q)
        mix = _ramp(0,min(.28*fps,end/2),end-i) if release else 1.
        result.append(tuple(mix*x for x in controls))
    return result
