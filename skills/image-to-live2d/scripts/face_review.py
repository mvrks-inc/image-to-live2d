"""Present existing PNGs at comparable magnification. No scoring or resampling."""
from html import escape
import json
from pathlib import Path
import os
from urllib.parse import quote
from action_metadata import expression_id
from build_avatar import png

STYLE="""
*{box-sizing:border-box}body{margin:0 auto;padding:28px 14px 70px;color:#1b3438;background:#f6f6f1;font:15px/1.65 system-ui,sans-serif;max-width:1120px}
h1{font-size:24px}h2{font-size:18px;margin:24px 0 8px}p{margin:4px 0 12px}a{color:#11665d}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
figure{margin:0;text-align:center}a{display:block}svg{display:block;background:#fff;width:100%;border:1px solid #dadee0;border-radius:8px}
figcaption{font-size:14px;margin:4px}label{cursor:pointer}input{accent-color:#11665d}
#points:not(:checked)~* .guide{display:none}
@media(max-width:600px){body{font-size:13px;padding:12px 8px 48px}h1{font-size:20px}.grid{gap:4px}figcaption{font-size:12px;margin:3px}}
"""

def landmarks(v,dx,dy,span):
    mouth_y=sum(y for x,y in v["mouth"])/2
    l,r,y=v["neck"]
    pts=[(l,y),(r,y),*v["eyes"],*v["irises"],*v["mouth"],v["jaw"],v["nose"],
         *((x,mouth_y) for x in v["cheeks"])]
    return '<g class="guide" fill="#00e3cd" stroke="#053b43" stroke-width="'+str(span/400)+'">' + ''.join(
        f'<circle cx="{x+dx}" cy="{y+dy}" r="{span/135}"/>' for x,y in pts)+'</g>'


def smile_comparison(poses):
    """Pair the expression as selected in the viewer with its closed-eye variant."""
    smiles = [p for p in poses if expression_id(p["expression"] or "") == "happy"]
    if not smiles:
        return []
    neutral = next((p for p in poses if not p["expression"] and not p["set"]), None)
    held = next((p for p in smiles if not p["set"]), None)
    closed = next((p for p in smiles if held and p["expression"] == held["expression"] and
                   p["set"].get("ParamMouthOpenY", 0) > 0 and
                   all(p["set"].get("ParamEye"+side+"Open") == 0 for side in "LR")), None)
    if not neutral or not held or not closed:
        raise ValueError("Preview neutral, happy without overrides, and happy with eyes closed and mouth open")
    return [(neutral["file"], "Neutral"), (held["file"], "Smile alone"),
            (closed["file"], "Smile with eyes closed and mouth open")]


def write(out,project,sheet=None):
    cfg=json.loads(project.read_text())
    views=cfg["body"]["portrait"].get("views")
    source=project.parent/cfg["source"]
    w,h=png(source)
    cx,cy,hw,hh=cfg["body"]["head"]
    size=png(out/"angles/1.png")[0]
    zoom=size/max(w,h)
    span=max(hw,hh)*1.4
    def sdk(x,y,side):
        return size/2+(x-w/2)*zoom,size/2+(y-h/2)*zoom,side*zoom
    def panel(file,label,box,overlay=''):
        x,y,d=box
        a,b=png(file)
        url=quote(os.path.relpath(file.resolve(),out))
        return (f'<figure><a href="{url}"><svg role="img" aria-label="{escape(label)}" viewBox="{x-d/2} {y-d/2} {d} {d}">'
                f'<image href="{url}" width="{a}" height="{b}"/>{overlay}</svg></a><figcaption>{escape(label)}</figcaption></figure>')
    def grid(items):
        return '<div class="grid">'+''.join(items)+'</div>'
    html=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
          '<title>The original and the face previews</title><style>'+STYLE+'</style><body><h1>The original and the face previews</h1>',
          '<p>Open an image to see it at full size. Look at the front picture and how it looks in motion separately.</p>']
    corners=[p for side in 'RL' for p in cfg["features"]["eyes"][side]["corners"]]
    ex,ey=[sum(p[k] for p in corners)/4 for k in (0,1)]
    for title,box in (("Front",(cx,cy,span)),("Eyes",(ex,ey,(corners[-1][0]-corners[0][0])*1.24))):
        items=[panel(source,"Original",box)]
        comp=project.parent/"composite.png"
        if comp.is_file():items.append(panel(comp,"Recomposition",box))
        items.append(panel(out/"angles/5.png","Real model",sdk(*box)))
        html.extend([f"<h2>{title}</h2>",grid(items)])
    compare=sheet is not None and views
    if compare:
        sheet_w,sheet_h=png(sheet)
        cell_w,cell_h=sheet_w/3,sheet_h/3
        front=views[4]
        ratio=(front["eyes"][-1][0]-front["eyes"][0][0])/(corners[-1][0]-corners[0][0])
        lx,rx,y0=front["neck"]
        tx,ty=[sum(p[k] for p in front["eyes"])/4 for k in (0,1)]
        html.append('<input id="points" type="checkbox"><label for="points">Show the measuring points of the angle reference</label>')
    html.append('<p>Compare the width of the left and right cheeks at mouth height, and check the far eye, the nose position, and the overlaps of the ears and bangs.</p>')
    for row,title in enumerate(("Looking up","Level","Looking down")):
        ids=range(3*row,3*row+3)
        labels=("Screen left","Center","Screen right")
        html.append(f"<h2>{title}</h2>")
        if compare:
            items=[]
            for i,label in zip(ids,labels):
                v=views[i]
                l,r,y=v["neck"]
                dx,dy=(i%3)*cell_w,row*cell_h
                z=(r-l)/(rx-lx)
                x=(l+r)/2+z*(tx-(lx+rx)/2+(cx-ex)*ratio)
                y=y+z*(ty-y0+(cy-ey)*ratio)
                d=span*ratio*z
                items.append(panel(sheet,"Reference: "+label,(dx+x,dy+y,d),landmarks(v,dx,dy,d)))
            html.append(grid(items))
        html.append(grid(panel(out/f"angles/{i+1}.png","Real model: "+label,sdk(cx,cy,span)) for i,label in zip(ids,labels)))
    poses=json.loads((out/"render.json").read_text())["poses"]
    smile=smile_comparison(poses)
    if smile:
        box=sdk(cx,cy,span)
        html.extend(["<h2>Smile</h2>",grid(panel(out/file,label,box) for file,label in smile)])
    html.append('<h2>Eyelids and speech</h2>')
    html.append(grid(panel(out/f"detail/{i+1}.png",label,sdk(ex,ey+(cy-ey)/2,span*.7))
                     for i,label in enumerate(("Left eye closed","Right eye closed","Speaking with half-closed eyes","Mouth open with eyes closed","Gaze left","Gaze right","Gaze up","Gaze down","Mouth open with eyes open"))))
    (out/"compare.html").write_text('\n'.join(html)+"</body></html>\n",encoding="utf-8")
