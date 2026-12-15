"""Optional desk props for a model built by this skill. The character's rig and animation are unchanged."""
from pathlib import Path
import json
import math
from tempfile import TemporaryDirectory

from . import sleeves
from .binary import draw_order


def available():
    # The names become the part name in the model's cdi3.json.
    return {"laptop": "Desk laptop", "board": "Desk flip board (replaceable image)", "mic": "Stand microphone"}


# Coordinates are in a 1080-unit square. The dedicated texture uses just the bottom 700.
_INK = "#413758"
_EDGE = "#73536a"
_GOLD = ["#b57256", "#ffe3af", "#fff6d6", "#eab784", "#b97561", "#ffe7ae"]
_INDIGO = ["#302843", "#64567b", "#433960", "#2d2848", "#72658d"]


class _Painter:
    """Small vector-like drawing helpers. Lists are multi-stop colour gradients."""

    def __init__(self, width=1080, height=700, top=380):
        from PIL import Image, ImageDraw
        self.top = top
        self.k = 3
        self.im = Image.new("RGBA", (width*self.k, height*self.k))
        self.draw = ImageDraw.Draw(self.im, "RGBA")

    def pt(self, x, y):
        return round(x*self.k), round((y-self.top)*self.k)

    def rect(self, xy):
        return (*self.pt(*xy[:2]), *self.pt(*xy[2:]))

    def _shape(self, xy, color, line, weight, radius, vertical):
        from PIL import Image, ImageDraw, ImageColor
        x0, y0, x1, y1 = self.rect(xy)
        outline = {"outline": line, "width": round(weight*self.k)}
        def shape(ctx, box, fill=None, **params):
            if radius is None:
                ctx.ellipse(box, fill=fill, **params)
            else:
                ctx.rounded_rectangle(box, radius=round(radius*self.k), fill=fill, **params)
        if not isinstance(color, list):
            shape(self.draw, (x0, y0, x1, y1), color, **outline)
            return
        stops = Image.new("RGB", (1, len(color)) if vertical else (len(color), 1))
        stops.putdata([ImageColor.getrgb(c) for c in color])
        size = x1-x0+1, y1-y0+1
        layer = stops.resize(size, Image.Resampling.BILINEAR)
        mask = Image.new("L", size)
        shape(ImageDraw.Draw(mask), (0, 0, x1-x0, y1-y0), 255)
        self.im.paste(layer, (x0, y0), mask)
        if line:
            shape(self.draw, (x0, y0, x1, y1), **outline)

    def box(self, xy, color, r=0, line=None, weight=1, *, vertical=False):
        self._shape(xy, color, line, weight, r, vertical)

    def oval(self, xy, color, line=None, weight=1, *, vertical=False):
        self._shape(xy, color, line, weight, None, vertical)

    def path(self, pts, color, weight=1):
        self.draw.line([self.pt(*p) for p in pts], fill=color, width=round(weight*self.k), joint='curve')

    def poly(self, pts, color, line=None, weight=1):
        self.draw.polygon([self.pt(*p) for p in pts], fill=color)
        if line:
            self.path([*pts, pts[0]], line, weight)

    def star(self, x, y, r, color):
        self.poly([(x+math.cos(i*math.pi/4)*r*(.28 if i%2 else .78),
                    y+math.sin(i*math.pi/4)*r*(.28 if i%2 else 1)) for i in range(8)], color)

    def shadow(self, xy, blur):
        from PIL import Image, ImageFilter, ImageDraw
        a,b,c,d = self.rect(xy)
        pad = round(blur*self.k*3)
        layer = Image.new("RGBA", (c-a+2*pad, d-b+2*pad))
        ImageDraw.Draw(layer).ellipse((pad,pad,c-a+pad,d-b+pad),fill=(69,40,74,103))
        self.im.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur*self.k)), (a-pad,b-pad))


def _desk(p):
    # A pale ash desktop with a fine metal inlay and a bevel on the front edge.
    p.box((0,934,1080,1080), ["#e9b9a4","#f2c8a8","#fde5ca","#fff1d7","#f8d8ba"],
          vertical=True)
    p.path([(0,934.8),(1080,934.8)], _EDGE, 2)
    p.path([(0,937),(1080,937)], "#fff5e9", 2)
    for i,y in enumerate([947,956,965,978,986,1002,1006]):
        x=(i*157)%273
        p.path([(x,y),(x+206,y-.6),(x+380,y)], "#f7d6b9", 1)
        p.path([(x+440,y),(x+670,y-.4),(x+907,y)], "#fff3db", 1)
    p.box((0,1009,1080,1080),["#b87672","#e6ab92","#d39381","#c58a7b"],vertical=True)
    p.box((0,1006,1080,1023),["#ffe8cd","#fff1d9","#f6cdac","#dfa68c"],vertical=True)
    p.path([(0,1023),(1080,1023)],"#98666a",1.5)
    p.box((0,1030,1080,1034),_GOLD,vertical=True)
    p.path([(0,1035),(1080,1035)],"#ba7e6d",1)


def _laptop(p):
    from PIL import Image, ImageDraw
    p.shadow((264,941,816,984),9)
    p.shadow((313,948,769,974),4)
    p.box((298,938,782,962), _INDIGO,11,_INK,2)
    p.box((297,942,783,956), ["#958dad","#ebe3f6","#c2bfd7","#817996","#eaeafb"],6,_INK,1.8,vertical=True)
    p.box((325,937,755,954), "#5e577d",5,_INK)
    for x in (340,676):
        p.box((x,935,x+64,953),["#ada7bf","#edebfe","#9189ae"],3,_INK,1,vertical=True)
    lid = _Painter(500,306,0)
    lid.box((11,6,489,298),["#faf9ff","#c5b8d6","#efe8fb","#9189a4"],19,_INK,2.6,vertical=True)
    lid.box((15,10,485,292),["#eae7fa","#c9c3e3","#b5b1d4","#dfd9ea"],16,"#faf4ff",1.5,vertical=True)
    # Broad diagonal reflected skylight, clipped within the chamfered border.
    sheen = Image.new("RGBA", lid.im.size)
    d = ImageDraw.Draw(sheen)
    for x,w,alpha in [(37,124,48),(176,14,46),(420,80,31)]:
        d.polygon([lid.pt(x,9),lid.pt(x+w,9),lid.pt(x+w-172,292),lid.pt(x-172,292)],fill=(255,254,255,alpha))
    mask = Image.new("L", lid.im.size)
    ImageDraw.Draw(mask).rounded_rectangle(lid.rect((16,11,484,291)),radius=45,fill=255)
    lid.im.paste(Image.alpha_composite(lid.im,sheen),mask=mask)
    lid.path([(29,11),(470,11)],"#ffffff",1.5)
    lid.path([(31,292),(470,292)],"#9189b0",1)
    # Original constellation emblem with inset shadow.
    for off,base in [(1.8,"#8e85ad"),(0,"#fefbff")]:
        lid.star(249,148+off,29,base)
        lid.star(270,127+off,9,base)
        lid.star(223,155+off,5,base)
        lid.draw.arc(lid.rect((216,116+off,281,180+off)),341,209,base,width=6)
    p.im.alpha_composite(lid.im.resize((p.k*474,p.k*288), Image.Resampling.LANCZOS),p.pt(303,667))


def _board(p, image):
    from PIL import Image, ImageOps
    for x in (328,752):
        p.shadow((x-80,948,x+80,973),5)
        p.box((x-14,812,x+14,960), _INDIGO,5,_INK,2)
        p.box((x-50,946,x+50,961), _INDIGO,6,_INK,2)
        p.box((x-50,946,x+50,953), _GOLD,3,_INK,1.2)
    p.box((257,551,823,898), _INDIGO,21,_INK,2.6)
    p.box((257,548,823,890), ["#9886a8","#e9c3ac","#654e7e","#67587c"],21,_INK,2,vertical=True)
    p.box((261,551,819,886), ["#fff8e2","#f4ceae","#d29580"],18,"#fff7d6",1.4,vertical=True)
    p.box((267,558,813,880), "#fff9f0",13,_EDGE,1.8)
    p.box((278,573,802,866), "#fffefa",7)
    for x in (348,732):
        p.box((x-21,532,x+21,576),_INDIGO,9,_INK,1.6)
        p.box((x-16,536,x+16,566),_GOLD,6,_EDGE,1.5)
        p.oval((x-5,549,x+5,559),_INDIGO,_EDGE)
    if image is not None:
        with Image.open(image) as source:
            if source.format not in ('PNG','JPEG','WEBP') or source.width*source.height > 17_000_000:
                raise ValueError('The flip board takes a PNG, JPEG or WebP of up to 17 million pixels')
            insert=ImageOps.contain(ImageOps.exif_transpose(source).convert("RGBA"),
                                    (512*p.k,288*p.k),Image.Resampling.LANCZOS)
        p.im.alpha_composite(insert,(p.pt(540,721)[0]-insert.width//2,p.pt(540,721)[1]-insert.height//2))
        return
    # Sample: a three-bar chart, readable even at thumbnail size.
    for y in range(630,831,50):
        p.path([(324,y),(755,y)],"#ece4ef",1.6)
    for x,y,tone in [(365,760,"#8ebdd0"),(502,709,"#9487c3"),(639,645,"#d26c96")]:
        p.box((x,y,x+76,830), [tone,"#f4e3ec"], 9, tone,2,vertical=True)
        p.path([(x+12,y+5),(x+62,y+5)], "#ffffff", 1.4)
    p.path([(322,831),(758,831)],_INK,3)
    points=[(354,719),(457,668),(523,676),(691,598)]
    p.path(points, _INK,6)
    p.poly([(705,591),(689,619),(674,586)],_INK)
    for x,y in points[1:3]:p.oval((x-8,y-8,x+8,y+8),"#fffefa",_INK,4)
    p.star(746,623,12,"#eeaf68")
    p.star(727,638,7,"#ed90b1")


def _mic(p):
    from PIL import Image
    p.shadow((186,937,488,991),10)
    p.oval((215,922,449,983),_INDIGO,_INK,2.5)
    p.oval((215,916,449,971),_GOLD,_INK,1.8)
    p.oval((215,913,449,963),["#83749a","#34304f","#29253f"],_INK,1.8,vertical=True)
    p.oval((227,919,436,956),["#53486e","#302c4b"],"#9181a3",1.5,vertical=True)
    p.box((301,901,363,944),_INDIGO,9,_INK,2)
    p.box((299,898,365,916),_GOLD,5,_INK,2)
    p.box((320,706,344,904),_INDIGO,3,_INK,2)
    p.box((324,713,340,825),_GOLD,2,_INK,1.8)
    for y in (814,889):
        p.box((311,y,353,y+13),_GOLD,4,_INK,1.8)
    p.box((313,707,351,753),_INDIGO,4,_INK,2)
    p.box((311,738,353,748),_GOLD,3,_INK,1.5)
    # A broadcast capsule with a perforated grille and side pivot.
    m = _Painter(240,375,0)
    m.box((52,9,188,190),["#645678","#28283e","#46415e","#2e2b44"],65,_INK,2.5)
    for row in range(19):
        y=19+row*6
        width=60 if y>76 else math.sqrt(max(0,3600-(y-76)**2))
        for x in range(57+(row%2)*3,185,6):
            if abs(x-120)<width:
                m.oval((x-1.8,y-1.5,x+1.8,y+2.75),"#796e83")
                m.oval((x-2,y-2,x+2,y+1.8),"#1b1c35")
    m.box((113,10,127,132),_GOLD,4,_INK,1.6)
    m.box((50,126,190,302),_INDIGO,26,_INK,2.8)
    m.box((48,121,192,141),_GOLD,6,_INK,2)
    m.box((56,147,184,154),_GOLD,2,_INK,1.4)
    m.box((60,277,180,289),_GOLD,5,_INK,1.6)
    m.box((100,169,140,263),["#32293e","#5a5378"],20,"#9585a5",1.6,vertical=True)
    m.oval((106,178,134,206),_GOLD,_INK,2)
    m.path([(120,181),(120,190)],_INK,2)
    m.oval((115,242,125,252),"#6efbe0",_INK,1.5)
    for y in (216,222,228):m.path([(111,y),(129,y)],"#e9d6cd",2)
    for border,width in [(_INK,23),("#66547e",18),("#bfb3ce",6)]:
        m.draw.arc(m.rect((20,230,220,345)),0,180,border,width=width*m.k)
    for x in (30,210):
        m.box((x-11,198,x+11,282),_INDIGO,5,_INK,2)
        m.box((x-15,199,x+15,237),_GOLD,8,_INK,1.7)
        m.oval((x-11,207,x+11,229),_INDIGO,_INK,1)
        m.path([(x-6,212),(x+6,224)],"#bba9bd",2)
    m.box((96,328,144,355),_GOLD,7,_INK,2.2)
    m.box((99,331,141,341),_INDIGO,4,_INK,1)
    pivot=m.pt(120,341)
    padded=Image.new("RGBA",(396*m.k,390*m.k))
    padded.paste(m.im,(0,0))
    tilted=padded.rotate(-17,Image.Resampling.BICUBIC,center=pivot,expand=False)
    p.im.alpha_composite(tilted,p.pt(212,389))
    p.oval((311,707,353,749),_GOLD,_INK,1.7)
    p.oval((319,715,345,741),_INDIGO,_INK,1.5)
    p.path([(325,735),(338,721)],"#bcaabe",2)


def _render(kind, image=None):
    from PIL import Image
    p=_Painter()
    _desk(p)
    if kind=="laptop":
        _laptop(p)
    elif kind=="mic":
        _mic(p)
    else:
        _board(p,image)
    # Bilinear sampling must never see a neighbouring atlas or a wrapped edge.
    page=Image.new("RGBA",(2048,2048))
    page.paste(p.im.resize((2025,1313), Image.Resampling.LANCZOS), (10,10))
    return page


_POINT_SHAPES = ('Point', 'PointSide')


def foreground_hand(cfg, motions, declaration=None):
    """Move only the visible gesture drawing above potential occluders."""
    from .pieces import drawings, groups_for_arm
    think=any(m['File']=='motions/think.motion3.json' for m in motions)
    point=set()
    if declaration and any(m.get('Type')=='point' for m in motions):
        point={row['Finger']['Mesh'] for row in declaration.get('Arms',[])}
    if not (think or point):
        return []
    body=cfg['body']
    order=cfg['order']
    front=[]
    for side,arm in body['arms'].items():
        variants=arm.get('variants',{})
        gestures=[]
        if think and side==body.get('wave_side','L'):
            gestures.append(variants['Chin'])
        if 'Point' in variants and 'ArtMesh'+variants['Point']+'Index' in point:
            gestures.extend(variants[key] for key in _POINT_SHAPES if key in variants)
        if not gestures:
            continue
        hand={k for group in groups_for_arm(arm,side) for k in drawings(group)}
        for base in gestures:
            if any(k not in hand for k in order[order.index(base)+1:]):
                front.extend(drawings(base))
    return front


def _point_cuffs(model, cfg, front):
    """Bring a crossing sleeve up with its Point hand, never with the idle hand.

    A mesh's last binding is the outer dimension of its keyform table. Share
    the same vertex offsets and opacity at every hand key. Only order varies.
    """
    from .whole import layers
    meshes={m.name:m for m in model.meshes}
    params={p.name:i for i,p in enumerate(model.params)}
    moves={}
    for side,arm in cfg['body']['arms'].items():
        variants=arm.get('variants',{})
        slots={slot:base for slot,(key,base) in enumerate(variants.items(),1)
               if key in _POINT_SHAPES and base in front}
        if not slots:
            continue
        pid=params['ParamSign'+side]
        cuff=layers(arm,side)[1]
        drape=arm.get('drape',{})
        names=[k for k in cfg['order'] if k in {cuff,drape.get('layer'),drape.get('raised')}]
        if cuff not in names or any(slot not in model.params[pid].keys for slot in slots):
            raise ValueError('Check the pointing sleeve and the hand shape number')
        hand_orders={slot:model.mforms[meshes['ArtMesh'+base].k0][1] for slot,base in slots.items()}
        for i,k in enumerate(names):
            moves['ArtMesh'+k]=(pid,{slot:z-len(names)+i for slot,z in hand_orders.items()})
    if not moves:
        return
    forms=[]
    for mesh in model.meshes:
        original=model.mforms[mesh.k0:mesh.k0+mesh.nk]
        mesh.k0=len(forms)
        if mesh.name not in moves:
            forms.extend(original)
            continue
        pid,orders=moves[mesh.name]
        binding=model.binds[mesh.band]
        if pid in binding:
            raise ValueError('The sleeve and the hand shape share a control parameter')
        clear=sleeves.clearance(model,mesh)
        binding.append(pid)
        for sign in model.params[pid].keys:
            # With an open cuff, the forearm must stay under the lip until it clears it.
            forms.extend((alpha,orders.get(sign,z) if clear[i] else z,start)
                         for i,(alpha,z,start) in enumerate(original))
        mesh.nk=len(forms)-mesh.k0
    model.mforms=forms


def place_hand(model, front, cfg=None):
    """Preserve geometry and masks. Bind the sleeve order to its existing hand selector."""
    names={'ArtMesh'+name for name in front}
    if not names<={mesh.name for mesh in model.meshes}:
        raise ValueError("The hand layer to bring to the front is missing")
    ordered=sorted(model.meshes,key=lambda mesh:mesh.name in names)
    for i,mesh in enumerate(ordered):
        for j in range(mesh.k0, mesh.k0+mesh.nk):
            opacity,_,start=model.mforms[j]
            model.mforms[j]=(opacity,draw_order(i),start)
    sleeves.order(model)
    if cfg is not None:
        _point_cuffs(model,cfg,front)


def apply(build: Path, export: Path, option: dict, front=()) -> None:
    """Prepare the foreground on a verified copy. Never mutate the source build."""
    from build_avatar import dump, png
    from .rebind import verified
    kind=option.get("kind")
    if option and kind not in available():
        raise ValueError(f"Unsupported prop {kind}")
    if set(option)-({"kind","image"} if kind=="board" else {"kind"}):
        raise ValueError(f"Check the options of {kind}")
    build=Path(build).resolve()
    export=Path(export).resolve()
    if export==(build/"export").resolve():
        raise ValueError("Prepare a copy of the export")
    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))
    cfg=read(build/"project.json")
    w,h=png(build/"source.png")
    layout=read(build/"layout.json")
    manifest,=export.glob("*.model3.json")
    spec=read(manifest)
    refs=spec["FileReferences"]
    pages=refs["Textures"]
    def safe(name):
        path=(export/name).resolve()
        if path.parent!=export:
            raise ValueError("The files directly in this skill's build/ are required")
        return path
    atlas,=set(png(safe(tex)) for tex in pages)
    if atlas[0]!=atlas[1] or len(pages)!=1+max(entry[-1] for entry in layout.values()):
        raise ValueError("Does not match the original texture layout")
    if option and len(pages)*atlas[0]**2+2048**2>8192**2:
        raise ValueError("Adding the prop exceeds the preview's texture limit")
    info=safe(refs["DisplayInfo"])
    cdi=read(info)
    meshfile=safe(refs["Moc"])
    page=safe(f"atlas{len(pages)}.png")
    if page.exists():
        raise FileExistsError(page)
    model=verified(build,meshfile,cfg,layout,atlas[0])
    if front:
        place_hand(model,front,cfg)
    if not option:
        model.save(meshfile)
        return
    art=_render(kind,option.get("image"))
    with TemporaryDirectory(dir=export) as tmp:
        saved=Path(tmp)/"model.moc3"
        # Lock to the stage, never to the head or hand. Keep the top below the shoulders.
        scale=min(w/1080,(h-cfg["body"]["shoulder"][1])/700)
        if scale<=0:
            raise ValueError("Invalid shoulder and canvas positions")
        x0,x1=w/2-540*scale,w/2+540*scale
        y0=h-700*scale
        pid="PartDeskProp"
        pi=model.part(pid)
        cdi["Parts"].append({"Id":pid,"Name":available()[kind]})
        def rect(label,left,right,u0,u1):
            corners=[(left,y0),(right,y0),(left,h),(right,h)]
            uv=[(u/2048,v/2048) for v in (11,1322) for u in (u0,u1)]
            model.mesh("ArtMeshDesk"+label,-1,pi,(),corners,uv,[0,2,1,1,2,3],
                       lambda x,y,p:(x,y),tex=len(pages))
        rect(kind.title(),x0,x1,11,2034)
        if x0>0.5:
            rect("Left",0,x0,15,17)
            rect("Right",x1,w,2028,2030)
        pages.append(page.name)
        model.save(saved)
        art.save(Path(tmp)/page.name)
        dump(Path(tmp)/info.name,cdi)
        dump(Path(tmp)/manifest.name,spec)
        for f in (page,meshfile,info,manifest):
            (saved if f==meshfile else Path(tmp)/f.name).replace(f)
