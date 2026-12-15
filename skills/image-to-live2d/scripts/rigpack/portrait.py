"""Fit a horizontal head turn to three level views. All x's are in image space."""
from math import isfinite
from .acting import _ramp as smooth

SIDES = ("left", "right")

def require(ok, msg):
    if not ok:
        raise ValueError("body.portrait: "+msg)

def row(p, name, n):
    v = p.get(name)
    require(isinstance(v,list) and len(v)==n and all(type(x) in (float,int) and isfinite(x) and x>=0 for x in v),
            f"{name} must be {n} x coordinates on the image")
    require(v[0] < v[1], name+": check the neck width")
    if n==7:
        require(v[3]<v[4]<v[5]<v[6],name+": the eye ends must go from left to right")
    return v

def level(p):
    if "views" not in p:
        return p
    return {key:[*v["neck"][:2],v["jaw"][0],*(x for x,y in v["eyes"])]
            for key,v in zip(("left","front","right"),p["views"][3:6])}

def offsets(p):
    """Common translation and zoom cancel independently in every view."""
    p=level(p)
    views = {}
    for name in ("front",*SIDES):
        l,r,*xs = row(p,name,7)
        views[name]=[(x-(l+r)/2)/(r-l) for x in xs]
    out = {}
    for side,sign in zip(SIDES,(-1,1)):
        vals=[a-b for a,b in zip(views[side],views["front"])]
        require(sign*vals[0]>=0 and sign*sum(vals[1:])>0,side+": check again the direction of the chin and both eyes and the neck width")
        out[side]=vals
    return out

def corners(cfg):
    eyes = cfg["features"]["eyes"]
    if "views" in cfg["body"].get("portrait",{}):
        return [(eyes[s]["lash"],x,y) for s in "RL" for x,y in eyes[s]["corners"]]
    return [(cfg["features"].get("skin",cfg["markers"]["jaw"][0]),x,y) for s in "RL" for x,y in eyes[s]["corners"]]

def register(cfg):
    b=cfg["body"]
    if "portrait" not in b:
        return
    require(isinstance(b["portrait"],dict),"Register the measurement table")
    # Recompute from the measured eye positions on every build.
    anchors=corners(cfg)
    b["portrait"]["corners"]=[[x,y] for _,x,y in anchors]
    for k,point in zip(("eyeR0","eyeR1","eyeL0","eyeL1"),anchors):
        cfg["markers"][k]=list(point)

    # Resolve parents while preparing the input. Re-export uses this saved group.
    guide=b["portrait"]
    if guide.get("hairline") is False:return
    if "views" not in guide:
        require("hairline" not in guide,"hairline needs the 9 direction views")
        return
    spec=guide.get("hairline",{})
    require(isinstance(spec,dict),"hairline needs a layer group or false")
    if "sides" in spec:return
    roles=cfg.get("hair_roles",{})
    fixed={k for t in guide.get("tracks",[]) for k in t["layers"]}
    inset=set()
    left,_,_,right=guide["corners"]
    for lock in cfg.get("hair",[]):
        key=lock["layer"]
        if "attach_to" in lock:fixed.add(key)
        elif roles.get(key)=="wisp" and "root" in lock:
            x,y=lock["root"]
            if left[0]<=x<=right[0] and y<=max(left[1],right[1]):inset.add(key)
    def independent(key):
        ratio=b.get("yaw_layers",{}).get(key,1)
        return key not in fixed and type(ratio) in (int,float) and ratio>0
    roots=[k for k in cfg["order"] if k in roles and independent(k)]
    sides=any(roles[k]=="side" for k in roots)
    if "hairline" not in guide:
        if not sides and not any(roles[k]=="bangs" for k in roots):return
        spec["layers"]=[k for k in roots if roles[k]=="bangs" or k in inset]
        guide["hairline"]=spec
    if sides:
        layers=spec.get("layers")
        require(isinstance(layers,list),"hairline.layers needs a list of head layers")
        spec["sides"]=True
        layers.extend(k for k in roots if k not in layers and roles[k] in ("side","wisp","rear","accessory"))

def line(knots,x):
    if x<=knots[0][0] or x>=knots[-1][0]:
        return 0.
    for (a,u),(b,v) in zip(knots,knots[1:]):
        if x<=b:
            return u+(v-u)*(x-a)/(b-a)
    raise ValueError("nonfinite coordinate")

class Fit:
    def __init__(self,b):
        p=b["portrait"]
        cx,cy,w,h=b["head"]
        jaw,jy=b["neck"]["jaw"]
        l,r=row(p,"neck",2)
        eyes=p["corners"]
        require(len(eyes)==4,"The eyes must be registered")
        xs=[x for x,y in eyes]
        ey=sum(y for x,y in eyes)/4
        require(cx-w < xs[0] < xs[1] < xs[2] < xs[3] < cx+w and cy-h < ey < jy < cy+h,
                "Use an original facing front where both eyes and the chin can be read")
        self.levels=(cy-h,ey,jy,cy+h)
        self.knots={}
        for side,values in offsets(p).items():
            chin,*dx=[(r-l)*d for d in values]
            # Both horizontal maps must be monotone. Their convex blend then
            # preserves order at every interpolated y, including asymmetric art.
            eye=[(cx-w,0),*zip(xs,dx),(cx+w,0)]
            lower=[(cx-w,0),(min(jaw,l),chin),(max(jaw,r),chin),(cx+w,0)]
            for curve in (eye,lower):
                require(all(b>a and b+v>a+u for (a,u),(b,v) in zip(curve,curve[1:])),
                        side+": the matching points cross. Check again the measurements, hidden eye corners and the reference's direction")
            self.knots[side]=(eye,lower)

    def shift(self,x,y,angle):
        if angle==0:
            return 0.
        top,eyes,jaw,bottom=self.levels
        if not top<y<bottom:
            return 0.
        eye,lower=self.knots["left" if angle<0 else "right"]
        f=smooth(eyes,jaw,y)
        # Hold the measured endpoint rather than extrapolate occluded features.
        strength=min(1,abs(angle)/20)
        return strength*((1-f)*smooth(top,eyes,y)*line(eye,x)+f*smooth(bottom,jaw,y)*line(lower,x))

def compare(p, sample):
    """Input is chin, throat, four canthi in source pixels read from the runtime."""
    targets=offsets(p)
    a,b=row(p,"neck",2)
    def local(v):
        j,c,*eyes=v
        require(len(eyes)==4 and all(isfinite(x) for x in v),"Bad SDK measurement")
        return [(x-c)/(b-a) for x in (j,*eyes)]
    p=level(p)
    neutral=local(sample["front"])
    result={}
    for side in SIDES:
        measured=[i-j for i,j in zip(local(sample[side]),neutral)]
        goal=targets[side]
        # Quantization of a chin/canthus and both neck edges is propagated
        # across neutral and turn. A quarter of travel allows stylistic variation.
        widths=[b-a]+[p[s][1]-p[s][0] for s in ("front",side)]
        noise=sum(1/w for w in widths)
        axes={"jaw":lambda v:v[0], "eye_screen_left":lambda v:(v[1]+v[2])/2,
              "eye_screen_right":lambda v:(v[3]+v[4])/2,
              "width_screen_left":lambda v:v[2]-v[1],
              "width_screen_right":lambda v:v[4]-v[3]}
        results={}
        for key,fn in axes.items():
            want,got=fn(goal),fn(measured)
            width=key.startswith("width")
            # Width change depends on four corners across two views.
            floor=(2 if width else 1)*noise
            allowed=max(floor,abs(want)/4)
            ok=abs(got-want)<=allowed and (abs(want)<=floor or want*got>0)
            results[key]=dict(target=want,measured=got,tolerance=allowed,ok=ok)
            if abs(want)<=floor:
                results[key]["review"]="within_measurement_noise"
        result[side]=results
    return {"ok":all(r["ok"] for view in result.values() for r in view.values()),"unit":"neck_width","measurements":result}
