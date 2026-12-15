"""Transfer paired landmarks from a direction sheet to independent Cubism surfaces."""
from math import dist, isfinite, sqrt
from .acting import X, Y, _ramp
from .portrait import require, row

EXTENT={X:20,Y:12}

def keys(axis):
    end=EXTENT[axis]
    return [-30,-end,0,end,30]

def pair(a):
    return isinstance(a,list) and len(a)==2 and all(type(v) in (float,int) and isfinite(v) for v in a)

def validate(g,cell=None):
    views=g.get("views")
    require(isinstance(views,list) and len(views)==9,"views must be 9 frames in row order from the top left of the reference")
    for i,v in enumerate(views):
        label=f"views[{i}] "
        require(isinstance(v,dict),label+"needs a measurement table")
        for key,n in (("eyes",4),("mouth",2),("irises",2)):
            require(isinstance(v.get(key),list) and len(v[key])==n and all(map(pair,v[key])),label+key)
            xs=[x for x,y in v[key]]
            require(all(x<y for x,y in zip(xs,xs[1:])),label+key+" must go from screen left to right")
        require(pair(v.get("jaw")) and pair(v.get("nose")),label+"jaw, nose")
        left,right,y=row(v,'neck',3)
        a,b=row(v,'cheeks',2)
        if cell:
            coords=[*v['eyes'],*v['mouth'],*v['irises'],v['nose'],v['jaw'],(left,y),(right,y),(a,y),(b,y)]
            require(all(0<=x<cell[0] and 0<=z<cell[1] for x,z in coords),label+"measure with the top left of each frame as the origin")
    require(isinstance(g.get('source'),dict),"Register positions on the production canvas in source")
    row(g['source'],'cheeks',2)
    if "crown" in g:
        crown=g["crown"]
        def height(z):
            return type(z) in (int,float) and isfinite(z) and z>=0
        require(isinstance(crown,dict) and height(crown.get("source")),
                "crown.source is the height of the top of the head on the production canvas")
        tops=crown.get("views")
        require(isinstance(tops,list) and len(tops)==9 and all(map(height,tops)),
                "crown.views is the height of the top of the head in the 9 frames")
        for v,top in zip(views,tops):
            require(top<min(y for _,y in v["eyes"]),"Register the top of the head above the eyes")
    for name in ('nose','noseLeft','noseRight'):
        if name not in g['source']:continue
        require(pair(g["source"].get(name)), "source."+name+": register the nose tip")

    require(type(g.get("volume",False)) is bool,"volume must be true or false")
    require(type(g.get("occlusion",False)) is bool,"occlusion must be true or false")
    depth=g.get("rear_depth",0)
    require(type(depth) in (float,int) and 0<=depth<=1,
            "rear_depth must be a fraction of half the shoulder span from 0 to 1")
    spec=g.get("hairline",False)
    if spec is not False:
        require(isinstance(spec,dict),"hairline needs a layer group or false")
        layers=spec.get("layers")
        require(isinstance(layers,list) and layers and all(isinstance(k,str) and k for k in layers)
                and len(set(layers))==len(layers),"hairline.layers needs distinct head layers")
        require(type(spec.get("sides",False)) is bool,"hairline.sides must be true or false")
        dome=spec.get("dome",0)
        require(type(dome) in (float,int) and 0<=dome<=1,"hairline.dome must be between 0 and 1")
        def coord(x):
            return type(x) in (int,float) and isfinite(x) and x>=0
        if "axis" in spec:require(coord(spec["axis"]),"hairline.axis needs an x on the original")
        for name in ("samples","temples"):
            if name not in spec:continue
            rows=spec[name]
            require(isinstance(rows,list) and rows and (name!="temples" or len(rows)==2),
                    "hairline needs one or more samples or two temples")
            prev=-1
            for entry in rows:
                require(isinstance(entry,list) and len(entry)==2 and coord(entry[0]) and entry[0]>prev,
                        "hairline."+name+": order the source coordinates from top to bottom or left to right")
                prev,xs=entry
                require(isinstance(xs,list) and len(xs) in (3,9) and
                        all(coord(x) and (not cell or x<cell[0]) for x in xs),
                        "hairline."+name+": measure x within each of the 3 level or 9 direction frames")

    for tr in g.get('tracks',[]):
        names=tr.get('layers')
        require(isinstance(names,list) and names and all(isinstance(k,str) for k in names),"Give the target layers in tracks.layers")
        def segment(z):
            return isinstance(z,list) and len(z)==2 and pair(z[0]) and pair(z[1]) and z[0][0]<z[1][0]
        test=segment if 'source' in tr else pair
        require('source' not in tr or segment(tr['source']),"tracks.source must be 2 points, left and right, on the production canvas")
        require(isinstance(tr.get('views'),list) and len(tr['views'])==9 and all(map(test,tr['views'])),
                "Give the matching points of the 9 directions in tracks.views")

def point(v,span,a):
    l,r,y=v["neck"]
    scale=span/(r-l)
    return ((a[0]-(l+r)/2)*scale,(a[1]-y)*scale)

def normalize(v,span):
    def norm(a):return point(v,span,a)
    return {k:[norm(a) for a in v[k]] for k in ("eyes","mouth","irises")} | {
        "jaw":norm(v["jaw"]), "nose":norm(v["nose"]),
        "cheeks":tuple(norm((x,0))[0] for x in v["cheeks"])}

def diff(a,b):
    return a[0]-b[0],a[1]-b[1]

def forehead(g,ey,views):
    """Keep the skull height at each yaw. Pitch redistributes the face inside it."""
    if "crown" not in g:
        return [lambda y:0.]*9
    top=g["crown"]["source"]
    require(0<=top<ey,"Register crown.source above the eyes on the production canvas")
    # Guide crops can hold the crown at the frame edge as the face nods.
    # The contour already follows the eyes. Add only the difference between
    # chin travel and eye travel, measured relative to the same level yaw.
    gaps=[v["jaw"][1]-sum(y for _,y in v["eyes"])/4 for v in views]
    offsets=[]
    for i,gap in enumerate(gaps):
        delta=gap-gaps[3+i%3]
        # Maximum derivative of smoothstep is 1.5. Avoid folding the forehead.
        require(1.5*delta<ey-top,"The forehead deformation folds over itself. Check the measurements of the eyes, chin and top of the head again")
        offsets.append(lambda y,d=delta:d*_ramp(ey,top,y))
    return offsets

def horizontal(src,base,view):
    """Two corners fix translation, foreshortening and slope. Preserve painted thickness."""
    (a,b),(c,d)=src
    (u,v),(s,t)=[diff(x,y) for x,y in zip(view,base)]
    require(c>a and c+s>a+u,"The matching points cross. Check the end positions, how the far eye shows and the neck width")
    def apply(x,y):
        f=(x-a)/(c-a)
        return x+u+(s-u)*f,y+v+(t-v)*f
    return apply

def translate(shift):
    u,v=shift
    return lambda x,y:(x+u,y+v)

def select(p):
    return 4+(int(p[X]>0)-int(p[X]<0))-3*(int(p[Y]>0)-int(p[Y]<0))

def follow(tr,g,span):
    """A single pin translates artwork. A pair also changes apparent width and tilt."""
    if 'source' not in tr:
        pins=[point(v,span,a) for v,a in zip(g["views"],tr["views"])]
        return [translate(diff(a,pins[4])) for a in pins]
    src=tr["source"]
    pairs=[[point(v,span,a) for a in pair_] for v,pair_ in zip(g["views"],tr["views"])]
    (a,b),(c,d)=pairs[4]
    scale=(src[1][0]-src[0][0])/(c-a)
    moves=[]
    for (x,y),(s,t) in pairs:
        dx,dy=(x+s-a-c)/2,(y+t-b-d)/2
        dw,dh=((s-x)-(c-a))*scale/2,((t-y)-(d-b))*scale/2
        moves.append(horizontal(src,[(0,0),(0,0)],[(dx-dw,dy-dh),(dx+dw,dy+dh)]))
    return moves

def hairline_forms(body):
    """Turn the part, both side locks and the hair behind their seams together."""
    g=body["portrait"]
    spec=g.get("hairline")
    if not spec:return []
    corners=g["corners"]
    ey=sum(y for x,y in corners)/4
    axis=spec.get("axis",(corners[1][0]+corners[2][0])/2)
    cx,cy,w,h=body["head"]
    sides=spec.get("sides",False)
    volume=g.get("volume",False)
    top=g.get("crown",{}).get("source",cy-h)
    jaw=body["neck"]["jaw"][1]
    span=g["neck"][1]-g["neck"][0]
    def travel(xs,i):
        # Remove framing changes within each pitch row.
        row=g["views"][3:6] if len(xs)==3 else g["views"]
        if len(xs)==3:i%=3
        def at(j):return point(row[j],span,(xs[j],0))[0]
        return at(i)-at(i//3*3+1)
    inner=[(v["eyes"][1][0]+v["eyes"][2][0])/2 for v in g["views"]]
    centers=[sum(x for x,y in v["eyes"])/4 for v in g["views"]]
    def view(i,weight):
        samples=[(y,travel(xs,i)) for y,xs in spec.get("samples",[])]
        temples=[(x,travel(xs,i)) for x,xs in spec.get("temples",[])]
        # Preserve explicit nine-view locks. Inferred horizontal travel
        # shares the level contour at each yaw.
        if volume:i=3+i%3
        mid=travel(inner,i)
        outer=travel(centers,i)*weight
        if samples and top<samples[0][0]:
            samples.insert(0,(top,0.))
        def profile(y):
            t=_ramp(ey,top,y)
            return sqrt(1-t*t)
        def center(y):
            if not samples:return mid*profile(y)
            if y<=samples[0][0]:return samples[0][1]
            for (p,u),(q,v) in zip(samples,samples[1:]):
                if y<=q:return u+(v-u)*(y-p)/(q-p)
            return samples[-1][1]
        def depth(y):
            return outer*_ramp(cy-h,ey,y)*_ramp(cy+h,ey,y)
        def check(left,dl,d,right,dr):
            require(left<axis<right,"Place hairline.axis between the two temples")
            # Smoothstep has a maximum slope of 1.5.
            require(1.5*(dl-d)<axis-left and 1.5*(d-dr)<right-axis,
                    "The hairline folds. Check the temple and part measurements")
        if not sides:
            # A separate front surface ends at the temples.
            a,b,c,d=[x for x,y in corners]
            (left,dl),(right,dr)=edges=temples or [(a-(b-a)/2,0),(d+(d-c)/2,0)]
            if not samples and not temples:
                require(left<axis<right,"Place hairline.axis between the two temples")
            else:
                for y,d in samples or [(top,0),(ey,mid)]:
                    if not temples:dl=dr=depth(y)
                    check(left,dl,d,right,dr)
            def front(x,y):
                edge,end=edges[int(x>axis)]
                if not temples:end=depth(y)
                return end+(center(y)-end)*_ramp(edge,axis,x)*_ramp(jaw,ey,y)
            return front

        # Follow each orbit down to its cheek. A landmark on the upper
        # temple only describes the forehead, not the entire side lock.
        views=g["views"]
        eyes=[travel([(v["eyes"][j][0]+v["eyes"][j+1][0])/2 for v in views],i) for j in (0,2)]
        cheeks=[travel([v["cheeks"][j] for v in views],i) for j in (0,1)]
        chin=travel([v["jaw"][0] for v in views],i)
        # The midpoint of the outer contours estimates translation of
        # the skull. Carry the whole crown, including projecting strands,
        # with that translation. Explicit hair landmarks take precedence.
        carry=0.
        if "crown" in g and not samples and not temples:
            mean=sum(cheeks)/2
            carry=max(min(mid,0.),min(max(mid,0.),mean))
        if volume:carry*=.18
        root=(top+ey)/2
        def section(k,y):
            edge=corners[3*k][0]
            f=_ramp(ey,jaw,y)
            side=eyes[k]*profile(y)*(1-f)+cheeks[k]*f
            if volume:
                # The far temple recedes around the brow, while the near
                # temple uncovers more of the cheek between eye and ear.
                near=(edge-axis)*mid<0
                side-=mid*(.13 if near else .045)*profile(y)*(1-f)
                side-=cheeks[k]*(.48 if near else .08)*f
            if temples:
                x,dx=temples[k]
                t=_ramp(top,root,y)*_ramp(ey,root,y)
                edge+=(x-edge)*t
                side+=(dx-side)*t
            return edge,side,center(y)*(1-f)+chin*f
        for y in [root,ey,jaw]+[y for y,_ in samples]:
            left,dl,d=section(0,y)
            right,dr,_=section(1,y)
            check(left,dl,d,right,dr)
            require(cx-w<left+1.5*min(dl,0) and right+1.5*max(dr,0)<cx+w,
                    "Keep the side locks inside the head warp")
        def shift(x,y):
            k=int(x>axis)
            edge,side,d=section(k,y)
            bound=cx+w if k else cx-w
            u=(side+(d-side)*_ramp(edge,axis,x))*_ramp(bound,edge,x)
            if volume:
                # The silhouette rotates about the skull center. Depth
                # falls away from the orbit to the side of the head. A
                # small inward displacement foreshortens the lateral arc.
                sign=1 if k else -1
                radius=abs(edge-axis)
                inset=min(.13*radius,.38*mid*mid/radius)
                rim=-sign*inset*profile(y)
                width=max(.98*radius,1.92*abs(side-rim))
                u+=(rim-side)*_ramp(0,width,sign*(x-edge))*_ramp(bound,edge,x)
            if carry and y<ey:
                u+=(_ramp(ey,top,y)**2)*(carry-u)
            dome=spec.get("dome",0)
            if dome and volume and not samples and not temples and y < ey:
                # Project an elliptical cap. Move the part with the upper
                # hemisphere while retaining the silhouette at the temples.
                t=_ramp(ey,top,y)
                projected=mid*sqrt(max(0.,1.-.95*t*t))
                u+=(projected-u)*dome*_ramp(1.65*radius,.27*radius,abs(x-axis))
            # All layers agree at a seam. Long ends regain independent depth below the jaw.
            return u+(depth(y)-u)*_ramp(jaw,cy+h,y)
        return shift
    planes={}
    for key in spec["layers"]:
        weight=body.get("yaw_layers",{}).get(key,0)
        require(type(weight) in (int,float) and -1<=weight<=1,"Give a numeric edge weight for the hairline")
        planes.setdefault(0 if not sides and "temples" in spec else weight,[]).append(key)
    return [(layers,[view(i,weight) for i in range(9)]) for weight,layers in planes.items()]

def hanging_projection(model, part, cfg):
    """Carry the plane behind the shoulders even when the pendulum is at rest."""
    from math import radians, sin, cos
    from .acting import TURN
    from .ribcage import projection
    b=cfg["body"]
    factor=b["portrait"].get("rear_depth",0)
    if not factor or not b.get("arms"):
        return
    require(b.get("ribcage"), "rear_depth requires a projected ribcage")
    cx,sy=b["shoulder"]
    jaw=b["neck"]["jaw"][1]
    radius=sum(abs(a["shoulder"][0]-cx) for a in b["arms"].values())/2
    require(radius>0 and sy>jaw, "Measure the shoulder line below the chin")
    # Share the mapping across adjacent drawings. Children inherit the
    # displaced base through their existing lock rather than rotating twice.
    ends={}
    extent={}
    for lock in cfg.get("hair",[]):
        name=lock["layer"]
        if cfg.get("hair_roles",{}).get(name)!="rear" or "attach_to" in lock:
            continue
        if name in model.depth_parents and lock["root"][1]<jaw and lock["tip"][1]>sy:
            ends[name]=model.depth_parents[name]
            if b.get('yaw_layers',{}).get(name)=='contour':
                # The shared silhouette is cut against adjacent ornaments
                # and clothing. Free only the distal half of the drawing.
                tip=lock["tip"][1]
                free=max(sy,(lock["root"][1]+tip)/2)
                lo,hi=extent.get(name,(free,tip))
                extent[name]=(max(lo,free),max(hi,tip))
    def move(x,y,p,limits):
        head=radians(min(EXTENT[X],max(-EXTENT[X],p[X])))
        dc,s=projection(p[TURN])
        # Near the nape the head leads. Long ends slide around the shoulder
        # line, with only part of their lateral spread projected into depth.
        engage=_ramp(jaw,sy+.38*radius,y)
        if limits:engage*=_ramp(*limits,y)
        follow=.74*_ramp(jaw,sy+.95*radius,y)
        side=(1-follow)*(cos(head)-1)+follow*dc
        back=(1-follow)*sin(head)+follow*s
        return x+engage*(.36*side*(x-cx)-radius*factor*back),y
    planes={}
    for key,parent in ends.items():
        limits=extent.get(key)
        group=parent,limits
        if group not in planes:
            rect=(-.1*model.w,0,1.2*model.w,model.h*1.1)
            # The parent is evaluated at this grid's nodes, including near
            # the temples. Match its sampling to keep attached wisps seated.
            step=min(b["head"][2]/20,b["head"][3]/20,(sy+.38*radius-jaw)/6)
            cols,rows=[min(172,max(32,round(length/step))) for length in rect[2:]]
            planes[group]=model.warp("WarpRearFall"+str(len(planes)),parent,part,
                                       [X,TURN],rect,cols,rows,
                                       lambda x,y,p,bounds=limits: move(x,y,p,bounds))
        model.depth_parents[key]=planes[group]


# A nod carries the cranium as well as moving features over its surface.
# Reserve a quarter of the eye excursion for the shared translation.
PITCH_ARC=.75

def projected_views(body):
    """Project each nod on its level yaw, retaining measured vertical parallax."""
    guide=body["portrait"]
    l,r=row(guide,"neck",2)
    views=[normalize(v,r-l) for v in guide["views"]]
    if not guide.get("volume",False):
        return views
    from math import radians, sin
    eyes=guide["corners"]
    require(eyes[0][0]<eyes[-1][0],"Check the outer eye corners on the original")
    height=body["neck"]["jaw"][1]-sum(y for _,y in eyes)/4
    reach=sin(radians(EXTENT[Y]))*max(height,eyes[-1][0]-eyes[0][0])
    # At the bottom of the arc, the chin sits behind the eye plane.
    # Estimate its depth from the triangle between eye line and chin.
    radius=(eyes[-1][0]-eyes[0][0])/2
    depth=radius/sqrt(radius*radius+height*height)
    def middle(pair):
        return tuple((a+b)/2 for a,b in zip(*pair))
    for i,v in enumerate(views):
        if 3<=i<6:continue
        level=views[3+i%3]
        # The cheek ruler samples the silhouette at the mouth, which
        # cuts a different cross-section during pitch. It is not skull scale.
        v["cheeks"]=level["cheeks"]
        # Fit one change of inclination through both eye centres. Moving
        # each corner independently can roll a foreshortened eye in place.
        left,right=[middle(level["eyes"][k:k+2]) for k in (0,2)]
        delta=[middle(v["eyes"][k:k+2])[1]-pt[1] for k,pt in zip((0,2),(left,right))]
        dy=sum(delta)/2
        gain=min(1.,reach/max(1e-9,abs(dy)))
        slope=(delta[1]-delta[0])/(right[0]-left[0])
        center=(right[0]+left[0])/2
        def project(p):
            x,y=p
            return x,y+gain*(dy+slope*(x-center))
        v["eyes"]=list(map(project,level["eyes"]))
        v["irises"]=list(map(project,level["irises"]))
        lift=gain*(v["jaw"][1]-level["jaw"][1])
        # Preserve smaller measured excursions. Bound a common vertical
        # shift of the whole drawing by the projected depth of the jaw.
        bound=abs(gain*dy)*(1-PITCH_ARC+PITCH_ARC*depth)
        adjust=max(-bound,min(bound,lift))-lift
        eye_y=sum(q[1] for q in level["eyes"])/4
        jaw_y=level["jaw"][1]
        require(jaw_y>eye_y,"Measure the chin below the eye line in each level view")
        def lower(pos,travel):
            x,y=pos
            u=_ramp(eye_y,jaw_y,y)
            return x,y+gain*travel+adjust*u
        for key in ("jaw","nose"):
            v[key]=lower(level[key],v[key][1]-level[key][1])
        x,y=middle(level["mouth"])
        move=middle(v["mouth"])[1]-y
        v["mouth"]=[lower((u,w),move+slope*(u-x)) for u,w in level["mouth"]]
    return views

def crown_projection(body,views,ey):
    """Project the forehead along a regularized elliptical section above the eye line."""
    g=body["portrait"]
    if not g.get("volume",False):
        return forehead(g,ey,views)
    # Without a crown mark estimate the cap from the head frame and jaw.
    # Treat strands above the cap as attachments to its upper tangent.
    _,cy,_,h=body["head"]
    estimate=min(cy,2*cy-body["neck"]["jaw"][1],(ey+cy-h)/2)
    top=g.get("crown",{}).get("source",max(0.,estimate))
    require(0<=top<ey,"Register crown.source above the eyes on the production canvas")
    def profile(travel):
        # The near pole of a projected ellipse has infinite slope. Round
        # off its tangent so the warp stays one-to-one across the silhouette.
        limit=(ey-top)/4
        travel=max(-limit,min(limit,PITCH_ARC*travel))
        def offset(y):
            t=max(0.,min(1.,(ey-y)/(ey-top)))
            return travel*(sqrt(1.25-t*t)-sqrt(1.25))/(sqrt(1.25)-.5)
        return offset
    heights=[sum(y for x,y in v["eyes"])/4 for v in views]
    return [profile(z-heights[3+i%3]) for i,z in enumerate(heights)]

def install(model,part,cfg,roll,branches):
    b=cfg['body']
    guide=b['portrait']
    validate(guide)
    l,r=row(guide,"neck",2)
    views=projected_views(b)
    base=views[4]
    src=guide["source"]
    face=cfg["features"]
    cx,cy,w,h=b["head"]
    rect=(cx-w,cy-h,w*2,h*2)
    jx,jy=b["neck"]["jaw"]
    a,c=src["cheeks"]
    my=sum(y for x,y in face["mouth"]["corners"])/2
    ey=sum(y for x,y in guide["corners"])/4
    require(cx-w<a<jx<c<cx+w and cy-h<ey<my<jy<cy+h,"Check the coordinates of the chin, cheeks, mouth and eyes on the front original")
    for v,shift in zip(views,crown_projection(b,views,ey)):
        v['forehead']=shift
    def warp(label,transforms,grid):
        return model.warp("WarpView"+label,roll,part,[X,Y],rect,grid,grid,
                          lambda x,y,p: transforms[select(p)](x,y))
    # Cubism evaluates the parent at child lattice nodes. A coarse full-head
    # lattice skips the interior of the roll field and leaves eyes upright.
    def panel(label,transform,grid=22):
        return warp(label,[transform(v) for v in views],grid)
    volume=guide.get("volume",False)
    eye_radius=(guide["corners"][-1][0]-guide["corners"][0][0])/2
    occlusion=guide.get("occlusion",False)
    if occlusion:
        model.occlusion=cfg.get("hair_roles",{}),jx,eye_radius
    hair_planes=hairline_forms(b)
    if hair_planes and guide["hairline"].get("sides"):
        # At the roots all hair planes share one turn. Match the exposed
        # temple to it, even if the cheek below moves a different distance.
        corners=guide["corners"]
        for i,v in enumerate(views):
            direction=i%3-1
            if not direction:continue
            front=views[i-direction]["eyes"]
            travel=sum(p[0]-q[0] for p,q in zip(v["eyes"],front))/4
            edge,inner=(0,1) if direction<0 else (3,2)
            width=abs(corners[edge][0]-corners[inner][0])
            if width>0 and direction*travel>0:
                # Leave a rim of skin outside the eye. A positive residual
                # width keeps the mesh ordered even for a very narrow ear.
                limit=direction*corners[edge][0]+width*.07
                v["temple"]=hair_planes[0][1][i],direction,limit,min(.9,abs(travel)/width)
    def height_at(v):
        sy=sum(p[1]-q[1] for p,q in zip(v["eyes"],base["eyes"]))/4
        dy=v["jaw"][1]-base["jaw"][1]
        def height(x,y):
            offset=sy+(dy-sy)*_ramp(ey,jy,y)+v["forehead"](y)
            if volume:
                # The ears and lateral attachments are closer to the
                # pitch axis than the bridge of the nose.
                offset*=1-.66*_ramp(.74*eye_radius,1.73*eye_radius,abs(x-jx))
            return y+offset
        return height
    def skin(v):
        # Translate the side contours independently. Let the tip of the chin
        # turn below the lips without dragging the ears along with it.
        da,dc=diff(v["cheeks"],base["cheeks"])
        dj=v["jaw"][0]-base["jaw"][0]
        require(a+da<jx+dj<c+dc,"The chin tip is outside the cheeks. Check the widths and matching points of the original and the reference")
        height=height_at(v)
        rounded=volume and "temple" in v
        if rounded:
            # Weight the cheek tangent less on the side facing the viewer.
            da*=.92 if v["temple"][1]<0 else .52
            dc*=.52 if v["temple"][1]<0 else .92
        def move(x,y):
            if "temple" in v:
                shift,direction,limit,amount=v["temple"]
                # Taper the far ear along the eye-to-cheek contour.
                limit+=(direction*(a if direction<0 else c)-limit)*_ramp(ey,my,y)
                x-=direction*amount*max(0,direction*x-limit)
            if rounded:
                # Round the jaw toward its measured tip. Limit curvature
                # when the projected far side is especially narrow.
                edge,delta=(a,da) if x<jx else (c,dc)
                t=min(1,(x-jx)/(edge-jx))
                k=max(0,min(1,3*(1+(delta-dj)/(edge-jx))))
                u=dj+(delta-dj)*t*(1-k*(1-t)**2)
            else:
                f=max(0,min(1,(x-a)/(c-a)))
                u=da+(dc-da)*f
                t=max(0,min(1,(x-a)/(jx-a) if x<jx else (c-x)/(c-jx)))
                u+=t*_ramp(my,jy,y)*(dj-(da+(dc-da)*(jx-a)/(c-a)))
            if "temple" in v and y<my:
                u+=(shift(x,y)-u)*_ramp(my,ey+(my-ey)*.16,y)
            return x+u,height(x,y)
        return move
    surface=panel('Contour',skin,48)
    parents={face["skin"]:surface}
    for key in face.get("shade",{}).values():parents[key]=surface
    if "blush" in face:parents[face["blush"]]=surface
    for side,i in (("R",0),("L",1)):
        eye=face["eyes"][side]
        if "lid_skin" in eye:parents[eye["lid_skin"]]=surface
        sl=slice(i*2,i*2+2)
        def opening(v):
            # An open eye has depth. Its visible span recedes faster than
            # its height. The geometric mean keeps a tall eye from turning
            # into a vertical slit while preserving both measured corners.
            (x,y),(s,t)=eye["corners"]
            move=horizontal(eye["corners"],base["eyes"][sl],v["eyes"][sl])
            width=min(1,(move(s,t)[0]-move(x,y)[0])/(s-x))
            if "top" not in eye or "bottom" not in eye:
                return move,width,1.
            height=sqrt(width)
            def project(px,py):
                u,w=move(px,py)
                line=y+(t-y)*(px-x)/(s-x)
                return u,w+(height-1)*(py-line)
            return project,height,height
        def lids(v):
            return opening(v)[0]
        def pupil(v):
            # Follow the measured gaze. Foreshorten a receding iris without enlarging the near one.
            def fraction(z):
                (x,y),(s,t)=z["eyes"][sl]
                u,w=z["irises"][i]
                f=(u-x)/(s-x)
                return f,w-(y+(t-y)*f)
            u,z=diff(fraction(v),fraction(base))
            (x,y),(s,t)=eye["corners"]
            move,sx,sy=opening(v)
            a1,b1=move(x,y)
            a2,b2=move(s,t)
            center=eye.get("iris_center",((x+s)/2,(y+t)/2))
            dx,dy=diff(move(*center),center)
            cx,cy=center
            # Clip the iris at the eyelids. Its aspect ratio should not
            # inherit the entire foreshortening of the opening.
            return lambda px,py:(cx+(px-cx)*sx+dx+u*(a2-a1),cy+(py-cy)*sy+dy+u*(b2-b1)+z)
        lid=panel("Eye"+side,lids)
        iris=panel("Iris"+side,pupil)
        for k in ("lash","lower","white","brow","smile_lash","crease","tears"):
            if k in eye:parents[eye[k]]=lid
        for k in ("iris","pupil","glint","dull_iris","dull_pupil","star"):
            if k in eye:parents[eye[k]]=iris
    lips=panel("Lips",lambda v:horizontal(face["mouth"]["corners"],base["mouth"],v["mouth"]))
    for k in ("open","closed","tongue","rim"):
        if k in face["mouth"]:parents[face["mouth"][k]]=lips
    for key,layer in face.get("nose",{}).items():
        # All three drawings must meet at the same moving tip throughout the crossfade.
        require("nose" in src and (key=="front" or "nose"+key.title() in src), "Register each nose tip in source for the nose variants")
        offset=diff(src["nose" if key=="front" else "nose"+key.title()],src["nose"])
        parents[layer]=panel("Nose"+key.title(),lambda v:translate(diff(diff(v["nose"],base["nose"]),offset)))
    if face.get("eye_shadow"):
        def shadow_motion(view):
            dx,dy=diff(view["nose"],base["nose"])
            pitch=sum(pt[1]-q[1] for pt,q in zip(view["eyes"],base["eyes"]))/4
            return translate((dx,.58*dy+.42*pitch))
        parents[face["eye_shadow"]]=panel("EyeShade",shadow_motion)
    model.depth_parents={}
    planes={}
    def depth(weight):
        def transform(v):
            dx,dy=[sum(p[k]-q[k] for p,q in zip(v["eyes"],base["eyes"]))/4 for k in (0,1)]
            def move(x,y):
                f=_ramp(cy-h,ey,y)*_ramp(cy+h,ey,y)
                return x+weight*dx*f,y+dy*_ramp(cy+h,ey,y)+v['forehead'](y)
            return move
        return transform
    def hair_move(v,shift,rear=False,side=False):
        if not guide["hairline"].get("sides"):
            height=depth(0)(v)
            return lambda x,y:(x+shift(x,y),height(x,y)[1])
        height=height_at(v)
        contour=skin(v) if side else None
        dx=sum(p[0]-q[0] for p,q in zip(v["eyes"],base["eyes"]))/4
        def move(x,y):
            # Keep the nape with the chin through pitch, then release long hair.
            z=height(x,y)
            u=shift(x,y)
            if side and "temple" in v:
                # Keep the exposed side lock seated on the cheek, then
                # release the tip below the jaw.
                _,direction,_,_=v["temple"]
                near=_ramp(0,eye_radius*.65,-direction*(x-jx))
                u+=(contour(x,y)[0]-x-u)*near*.36*_ramp(jy,my,y)
            if rear and "temple" in v:
                # Keep the roots attached. Behind the jaw the rear curtain
                # crosses the neck in the opposite direction to the fringe.
                back=-.22*dx*_ramp(cy+h,jy,y)*_ramp(w,w*.55,abs(x-cx))
                u+=(back-u)*_ramp(ey,jy,y)
            return x+u,z+(y-z)*_ramp(jy,cy+h,y)
        return move
    children={lock["layer"] for lock in cfg.get("hair",[]) if "attach_to" in lock}
    layers={}
    for i,(keys,forms) in enumerate(hair_planes):
        for key in keys:
            rear=volume and cfg.get("hair_roles",{}).get(key)=="rear"
            side=occlusion and cfg.get("hair_roles",{}).get(key)=="side"
            layers.setdefault((i,rear,side),[]).append(key)
    for i,((plane,rear,side),keys) in enumerate(layers.items()):
        forms=hair_planes[plane][1]
        moves=[hair_move(v,s,rear,side) for v,s in zip(views,forms)]
        parent=warp("Hairline"+str(i),moves,40)
        for key in keys:
            require(key in cfg["order"] and key!="@face" and key not in branches and key not in children,
                    "hairline.layers needs independent head layers: "+key)
            model.depth_parents[key]=parent
    for key,weight in b.get("yaw_layers",{}).items():
        require(key not in branches,"The head and body parents overlap: "+key)
        if key in model.depth_parents:continue
        if weight=="contour":
            model.depth_parents[key]=surface
            continue
        require(type(weight) in (int,float) and -1<=weight<=1,"yaw_layers must be −1 to 1 or contour")
        if weight not in planes:
            planes[weight]=panel("Depth"+str(len(planes)),depth(weight),22)
        model.depth_parents[key]=planes[weight]
    for i,tr in enumerate(guide.get("tracks",[])):
        par=warp("Pin"+str(i),follow(tr,guide,r-l),22)
        for k in tr['layers']:
            require(k in cfg["order"] and k!="@face" and k not in branches and k not in model.depth_parents,
                    "tracks takes head parts not registered under another parent: "+k)
            model.depth_parents[k]=par
    if guide.get("ornaments"):
        from . import ornament
        ornament.install(model,part,cfg,roll,views,height_at,EXTENT[X],select)
    hanging_projection(model,part,cfg)
    return surface,parents

def _travel(guide):
    """Estimate the eye midpoint excursion at each cardinal view in eye spacings."""
    corners = guide["corners"]
    def center(pair):
        return tuple((a+b)/2 for a,b in zip(*pair))

    spacing = dist(center(corners[:2]), center(corners[2:]))
    require(spacing > 0, "Measure two distinct eye centers on the original")
    left, right = guide["neck"]
    views = [normalize(v, right-left)["eyes"] for v in guide["views"]]

    def excursion(axis, indices):
        center = sum(p[axis] for p in views[4])/4
        return max(abs(sum(p[axis] for p in views[i])/4 - center) for i in indices) / spacing

    return {X: excursion(0, (3, 5)), Y: excursion(1, (1, 7))}


def fit_motion(poses, guide=None):
    """Preserve a reversal's shape while fitting the whole axis to the measured rig."""
    travel = _travel(guide) if guide else {}
    # At full yaw or pitch, allow a quarter or an eighth of the eye spacing.
    # Do not boost subtle guides or rescale the artist's explicit head cues.
    for axis, budget in ((X, .25), (Y, .125)):
        bound = EXTENT[axis]
        peak = max([bound]+[abs(p[axis]) for p in poses if axis in p])
        gain = bound / peak * budget / max(budget, travel.get(axis, 0))
        if gain < 1:
            for p in poses:
                if axis in p:
                    p[axis] *= gain
