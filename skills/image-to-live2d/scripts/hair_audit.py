"""Measure per-layer motion after Cubism physics with face and body held fixed."""
from pathlib import Path
import argparse,csv,contextlib,hashlib,io,itertools,json,math,os,statistics,subprocess,sys
from inspect_axes import alpha_plane, inspect, require, asset
from rigpack.hair import ids
import render_motion
import toolchain

TYPES={"bangs","side","wisp","rear","accessory","other","unknown"}

def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def anchor(plane,x,y):
    w,h,data=plane
    require(0<=x<w and 0<=y<h,"The tracking point is off screen")
    # Find the closest actual material pixel, not a transparent corner of the mesh.
    for radius in range(0,max(w,h)):
        x0,x1=math.floor(x)-radius,math.floor(x)+radius
        y0,y1=math.floor(y)-radius,math.floor(y)+radius
        border=itertools.chain(((i,j) for i in range(x0,x1+1) for j in (y0,y1)),
                               ((i,j) for j in range(y0+1,y1) for i in (x0,x1)))
        candidates=[(i+.5,j+.5) for i,j in border if 0<=i<w and 0<=j<h and data[j*w+i]>=128]
        if candidates:
            return min(candidates,key=lambda p:math.dist(p,(x,y)))
    raise ValueError("Cannot get an opaque hair tracking point")

def extent(x):
    return max(x)-min(x)

def correlation(x,y):
    u,v=statistics.mean(x),statistics.mean(y)
    a,b=[i-u for i in x],[j-v for j in y]
    s=math.hypot(*a)*math.hypot(*b)
    return round(sum(i*j for i,j in zip(a,b))/s,5) if s>1e-8 else None

def compare(series,layers,width):
    results=[]
    for a,b in itertools.combinations(series,2):
        x,y=series[a],series[b]
        results.append(dict(a=a,b=b,same_art=layers[a]==layers[b],
            relative_x_head_width=round(extent([i-j for i,j in zip(x,y)])/width,6),
            x_correlation=correlation(x,y)))
    return results

def classify(layers,roles,order):
    # A split can leave a static root. It has artwork but no strand motion.
    require(set(roles)<=set(order)-{"@face"} and set(roles.values())<=TYPES,
            "Give existing layers and roles in hair_roles")
    return {k:roles.get(k,'unknown') for k in sorted(layers)}

def compare_film(out, head, tips, canvas, size):
    """Keep all tips and the head in a single fixed crop across three SDK clips."""
    w,h=canvas
    cx,cy,rx,ry=head
    def axis(center,radius,span,coords):
        values=[center-radius,center+radius,*coords]
        lo=(min(values)-span/2)*size/max(w,h)+size/2
        hi=(max(values)-span/2)*size/max(w,h)+size/2
        return max(0,2*math.floor(lo/2)), min(size-size%2,2*math.ceil(hi/2))
    x,r=axis(cx,rx,w,[t['x'] for t in tips.values()])
    y,b=axis(cy,ry,h,[t['y'] for t in tips.values()])
    graph=''.join(f'[{i}:v]crop={r-x}:{b-y}:{x}:{y}[s{i}];' for i in range(3))
    cmd=[toolchain.ffmpeg(),'-nostdin','-v','error']
    for f in ('full.mp4','isolated.mp4','held.mp4'):
        cmd+=['-i',str(out/f)]
    subprocess.run(cmd+['-filter_complex',graph+'[s0][s1][s2]hstack=inputs=3','-an',
                        '-c:v','libx264','-crf','13','-pix_fmt','yuv420p','-movflags','+faststart',
                        str(out/'compare.mp4')],check=True)

def run(a):
    a.run=a.run.resolve()
    build=a.run/'build'
    stage=a.run/'review'/'stage'
    model,=stage.glob("*.model3.json")
    cfg=read(build/'project.json')
    refs=read(model)['FileReferences']
    locks=cfg.get('hair',[])
    roles=read(a.roles) if a.roles else cfg.get('hair_roles',{})
    require(locks and isinstance(roles,dict),"Check the hair strands and layer roles")
    layers={k['layer'] for k in locks}
    stationary=sorted(set(roles)-layers)
    roles=classify(layers,roles,cfg['order'])
    hair=[item for item in locks if roles[item["layer"]]!="accessory"]
    axes={i for item in hair for i in ids(item)}
    require(axes,"Hair other than hair ornaments must be registered")
    box=io.StringIO()
    with contextlib.redirect_stdout(box),contextlib.redirect_stderr(box):
        measured=inspect(argparse.Namespace(model=model,core=a.core,id=sorted(axes),all_vertices=False))
    all_ids={p["id"] for p in read(build/"ranges.json")["parameters"]}
    require(axes<=all_ids,"The axes of the editable source and the MOC do not match")
    response={}
    for k in sorted(layers):
        mesh="ArtMesh"+k
        found={}
        for axis,values in measured['axes'].items():
            amt=[values[edge]["changes"][mesh]["maxShiftPx"] for edge in ("min","max")]
            if max([v or 0 for v in amt])>0:
                found[axis]=max(amt)
        response[k]=dict(role=roles[k],peak_vertex_px=found,vertices_sampled=measured['drawables'][mesh]["sampled"])
    hw=cfg["body"]["head"][2]
    cw,ch=read(build/'markers.json')["canvas"]
    scale=a.size/max(cw,ch)
    def point(layer,x,y):
        return ("ArtMesh"+layer,a.size/2+(x-cw/2)*scale,a.size/2+(y-ch/2)*scale)
    points=[point(*cfg["markers"]["jaw"])]
    anchors={}
    for k in sorted(set(item['layer'] for item in hair)):
        plane=alpha_plane(asset(build/'parts',k+'.png'))
        for item in hair:
            if item['layer']!=k:continue
            x,y=anchor(plane,*item['tip'])
            anchors[item['name']]=dict(layer=k,x=x,y=y,distance_px=math.dist((x,y),item["tip"]))
            points.append(point(k,x,y))
    group,idx,duration=render_motion.motion(stage,refs,a.motion)
    path=asset(stage,refs['Motions'][group][idx]['File'])
    phys=read(asset(stage,refs['Physics']))
    groups=[s['Id'] for s in phys['PhysicsSettings'] if any(v["Destination"]["Id"] in axes for v in s["Output"])]
    out=a.out.resolve()
    out.mkdir()
    weights=[] if getattr(a,"visibility",False) else None
    def draw(name,reset,trace=None,live=False):
        opt=argparse.Namespace(model=model,out=out/(name+'.mp4'),sdk=a.sdk,core=a.core,objects=a.objects,
            set=[],pre_default=sorted(axes) if live else [],post_default=sorted(reset),only=None,motion=a.motion,expression=None,physics=True,
            at=None,then=None,layers=False,size=a.size,fps=30,point=trace)
        render_motion.render(opt,point_weights=weights if trace and not live else None)
    with (out/'points.csv').open("x") as f,contextlib.redirect_stdout(f):
        draw("isolated",all_ids-axes,points)
    draw("held",axes)
    draw("full",[])
    compare_film(out,cfg['body']['head'],anchors,(cw,ch),a.size)
    frames=math.ceil(duration*30-1e-8)
    def positions(name):
        tracks=[[] for _ in points]
        with (out/name).open() as f:
            for row in csv.DictReader(f):
                index=int(row['point'])-1
                require(row['mesh']==points[index][0] and float(row["opacity"])>.5 and
                        int(row['frame'])==len(tracks[index]),"Check the order and opacity of the tracking points")
                tracks[index].append((float(row['x']),float(row['y'])))
        require(all(len(t)==frames for t in tracks),"Not enough tracked frames")
        return tracks
    tracks=positions("points.csv")
    if getattr(a,"live",False):
        with (out/'live.csv').open("x") as f,contextlib.redirect_stdout(f):
            draw("live",all_ids-axes,points,live=True)
        for t,track in zip(anchors.values(),positions("live.csv")[1:]):
            dx,dy=map(extent,zip(*track))
            t["live_range_px"]=[round(dx,4),round(dy,4)]
            t["live_range_x_head_width"]=dx/(hw*scale)
        print("Physics alone, below one pixel of travel in both axes:",
              [k for k,t in anchors.items() if max(t["live_range_px"])<1])
    drift=max(math.dist(p,tracks[0][0]) for p in tracks[0])
    require(drift<=.01,"The chin moves. Check the split of hair and face again")
    series={}
    for (name,t),track in zip(anchors.items(),tracks[1:]):
        x=[p[0]-track[0][0] for p in track]
        y=[p[1]-track[0][1] for p in track]
        series[name]=x
        t.update(peak_left=x.index(min(x)),peak_right=x.index(max(x)),
            range_px=[round(extent(x),4),round(extent(y),4)],range_x_head_width=extent(x)/(hw*scale))
    pairs=compare(series,{k:v["layer"] for k,v in anchors.items()},hw*scale)
    if weights:
        for i,t in enumerate(anchors.values(),1): # first column is the jaw
            shares=[frame[i] for frame in weights]
            t["contribution"]=dict(mean=statistics.mean(shares),peak=max(shares),zero_frames=shares.count(0))
        print("tracking points that contribute nothing to the pixels in every frame:",[k for k,t in anchors.items() if not t["contribution"]["peak"]])
    active=sorted(k for k in response if roles[k]!="accessory" and response[k]["peak_vertex_px"])
    live=sorted({t['layer'] for t in anchors.values() if max(t['range_px'])>.01})
    def status():
        if "unknown" in roles.values():return "roles_unknown"
        if len(live)<2:return "single_surface"
        return "visual_review"
    result=dict(moc_sha256=sha(asset(stage,refs["Moc"])),motion_sha256=sha(path),
        files={p.name:sha(p) for p in out.iterdir()},motion=a.motion,size=a.size,fps=30,frames=frames,
        jaw_drift_px=drift,physics_groups=groups,axis_responses=response,responding_layers=active,
        traced_layers=live,stationary_layers=stationary,points=anchors,pairs=pairs,review=status())
    (out/"hair.json").write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    print(result["review"],"layers responding to axes:",len(active),"layers with hair tip movement measured in the preview:",len(live))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--roles",type=Path,help="JSON mapping layer names to roles. For models whose layer names this skill did not give")
    p.add_argument("--motion",default="shake_head")
    p.add_argument("--size",type=int,default=960)
    p.add_argument("--live",action="store_true",help="Also measure the response with baked hair curves removed before physics")
    p.add_argument("--visibility",action="store_true",help="In a hair-only preview, measure how much the tracking points contribute to the pixels, overlaps included")
    p.add_argument("--sdk",type=Path,default=toolchain.sdk())
    p.add_argument("--core",type=Path,default=toolchain.core())
    p.add_argument("--objects",type=Path,default=os.environ.get("CUBISM_OBJECTS"))
    a=p.parse_args()
    if not a.sdk or not a.core:p.error("Set up the SDK (scripts/setup.sh) or give --sdk and --core")
    try:run(a)
    except (OSError,ValueError,KeyError,TypeError,IndexError,subprocess.SubprocessError) as e:
        p.exit(1,"Hair check not complete: "+str(e)+"\n")
