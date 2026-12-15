"""Project relaxed links and let the wrist and hanging fabric trail the elbow."""
from cmath import phase, rect
from math import atan2, degrees, dist, radians, sqrt
from . import whole as w, ribcage
from .acting import TURN, _ramp
from .weight_shift import spring


def bearing(link, dx, limit):
    """Rotate in the plane of the drawing, preserving each painted length."""
    angle = degrees(phase((link+dx)/link))
    return min(limit,max(-limit,angle))


def solve(body, arm, frames, fps, release=False):
    """Project a shallow bend in depth around the moving shoulder.

    Work in the screen plane after projection. Measure the residual of a
    spring following each joint in world space, then recover local angles.
    """
    s,e,h=(complex(*arm[k]) for k in ('shoulder','elbow','wrist'))
    a,b=e-s,h-e
    sign=w.arm_side(arm,body)
    ball=[complex(*w.anchor(body,arm,p)) for p in frames]
    theta=[ribcage.projection(p[TURN]) for p in frames]
    rate=sqrt(body['head'][3]/(abs(a)+abs(b)))
    elbow_x=[]; wrist_x=[]
    for anchor,(dcos,sine) in zip(ball,theta):
        # At rest the elbow sits behind the chest; the hand comes forward.
        x=anchor.real+a.real*(1+dcos)-.095*abs(a)*sine
        elbow_x.append(x)
        wrist_x.append(x+b.real*(1+dcos)+.248*abs(b)*sine)
    elbow=spring(elbow_x,2.85*rate,.79,fps)
    wrist=spring(wrist_x,1.95*rate,.72,fps)
    palm=spring(wrist,2.7*rate,.76,fps)
    out=[]
    for i,(dcos,sine) in enumerate(theta):
        # The near arm grows in projection, the far one recedes.
        scale=1-.066*sign*sine+.032*dcos
        x=elbow_x[i]+.64*(elbow[i]-elbow_x[i])
        upper=bearing(a*scale,x-ball[i].real-a.real*scale,5.)
        pivot=ball[i]+scale*a*rect(1.,radians(upper))
        goal=wrist[i]+.17*(wrist_x[i]-wrist[i])
        # Leave some space between the resting cuff and the flank.
        gap=sign*(goal-ball[i].real)
        clearance=.65*max(0.,sign*(h-s).real)
        if gap<clearance:
            goal+=.84*sign*(clearance-gap)
        lower=bearing(b*scale,goal-pivot.real-b.real*scale,8.)
        trail=degrees(atan2(wrist[i]-palm[i],abs(b)))
        hand=.68*trail-.32*lower
        fade=_ramp(0,min(.28*fps,(len(frames)-1)/2),len(frames)-1-i) if release and len(frames)>1 else 1.
        out.append(tuple(fade*v for v in (upper,lower-upper,hand,scale-1)))
    return out


def hang(body,arm,frames,angles,fps):
    """Compensate upper arm rotation around the actual moving elbow."""
    d=arm['drape']
    # Folded lining has its own transition and can be visibly sewn to the cuff.
    if d.get('raised') or d.get('seam') or d.get('profile'):
        return [0.]*len(frames)
    a=complex(*arm['elbow'])-complex(*arm['shoulder'])
    length=d.get('length',2*dist(arm['elbow'],arm['wrist']))
    if type(length) not in (int,float) or not 0<length<float('inf'):
        raise ValueError("Give a positive finite hanging sleeve length")
    pivot=[w.anchor(body,arm,p)[0]+(a*rect(1.,radians(v))).real
           for p,v in zip(frames,angles)]
    trail=spring(pivot,2.25*sqrt(body['head'][3]/length),.72,fps)
    return [max(-10,min(10,-angle+.67*degrees(atan2(x-u,length))))
            for x,u,angle in zip(pivot,trail,angles)]
