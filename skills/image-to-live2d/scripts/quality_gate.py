"""Re-audit a packaged run, sheet registration, real clips and SDK face poses."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
import zipfile
import check_sheets
import retention
import guard_pixels
from face_review import preview_poses
from build_avatar import png
from inspect_axes import require
from rigpack import portrait, smile_lids

HERE=Path(__file__).resolve().parent

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def validate_guide(g,sheet,cfg,canvas):
    require(g.get("angles_sha256")==check_sheets.sha(sheet),"The measured angle reference is different")
    portrait.offsets(g)
    width,height=png(sheet)
    if "views" in g:
        from rigpack.turn import validate
        validate(g,(width/3,height/3))
    for i,name in enumerate(() if "views" in g else ("left","front","right")):
        require(all(i*width/3<=x<(i+1)*width/3 for x in g[name]),
                name+": measure the x coordinates from the left edge of the whole angles.png")
    l,r=portrait.row(g,"neck",2)
    require(l<cfg["markers"]["throat"][1]<r<=png(canvas)[0],
            "Measure both sides of the neck, straddling the throat point, on the production canvas")

def run(a):
    root=a.run.resolve()
    build=root/'build'
    out=a.out.resolve()
    out.mkdir()
    retention.inspection_started(root)
    report={"visual":"pending","diagnostic_only":bool(a.guide),
            "checks":{},"failures":[]}
    errors=report["failures"]
    def attempt(name,fn):
        try:
            result=fn()
            if result.get("ok") is False:
                errors.append(name)
            report["checks"][name]=result
        except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,RuntimeError,
                ArithmeticError,subprocess.SubprocessError,zipfile.BadZipFile,csv.Error) as e:
            errors.append(name)
            report["checks"][name]={"ok":False,"reason":str(e)}

    def audit():
        cmd=[sys.executable,'-B',HERE/'produce.py','--audit-run',root]
        for f in a.baseline:
            cmd+=['--baseline',f]
        proc=subprocess.run(cmd,text=True,capture_output=True)
        require(proc.returncode==0,proc.stderr.strip() or 'Check the consistency of the deliverable')
        return {"ok":True,"contract_sha256":check_sheets.sha(root/'contract.json'),
                "zip_sha256":check_sheets.sha(next(build.glob('*-model.zip'),build/'missing'))}

    def pose():
        cfg=read(build/'project.json')
        g=read(a.guide) if a.guide else cfg["body"]["portrait"]
        validate_guide(g,a.sheets/'angles.png',cfg,build/'source.png')
        model,=(root/'review/stage').glob("*.model3.json")
        face=out/'face'
        cmd=[sys.executable,'-B',HERE/'face_audit.py',model,'--out',face,'--project',build/'project.json','--angles',a.sheets/'angles.png',
             '--size',str(a.size)]
        for option in ('sdk','core','objects','guide'):
            val=getattr(a,option)
            if val:
                cmd+=['--'+option,val]
        subprocess.run(cmd,check=True)
        evidence=read(face/'render.json')
        poses=evidence['poses']
        expected=list(preview_poses(read(model)['FileReferences']))
        require([(p['file'],p['expression'],p['set']) for p in poses]==expected and
                all(check_sheets.sha(face/p['file'])==p['sha256'] for p in poses),
                "The face previews are incomplete or do not match the expected poses")
        return read(face/'portrait.json')

    def art():
        cfg=read(build/'project.json')
        f=cfg["features"]
        roles={"nose":list(f.get("nose",{}).values()),"smile_lash":[eye['smile_lash'] for eye
            in f["eyes"].values() if 'smile_lash' in eye],"blush":[f["blush"]] if 'blush' in f else [],
            "shade":list(f.get("shade",{}).values())}
        for k,names in roles.items():
            require(len({check_sheets.sha(build/'parts'/(name+'.png')) for name in names})==len(names),
                    k+': the same material is registered more than once')
        return {"registered":roles,"flat_smile_lashes":smile_lids.flat_drawings(f,build/"parts"),
                "yaw_layers":cfg["body"].get("yaw_layers",{}),
                "hair_layers":sorted(set(x["layer"] for x in cfg.get("hair",[]))),
                "visual":"pending"}
    attempt("package",audit)
    attempt("sheets",lambda:check_sheets.check(a.sheets,a.source,root))
    attempt("art",art)
    def pixels():
        info=guard_pixels.inspect(root)
        temple=info["checks"]["temple_gaps"]
        if not a.guide and (temple.get("source")!="alpha" or temple.get("tracking")!="eye"):
            info["ok"]=False
            info["failures"].append("New production needs the head-shake transparency data and tracking of the inner and outer eye corners")
        return info
    attempt("pixels",pixels)
    attempt("portrait",pose)
    if not a.guide:
        def hair_motion():
            cfg=read(build/'project.json')
            locks=cfg.get("hair",[])
            roles=read(a.hair_roles) if a.hair_roles else cfg.get("hair_roles",{})
            if not locks or all(roles.get(k["layer"])=="accessory" for k in locks):
                return dict(ok=None,review="no_hair_motion",note="Check against the original whether the hair really needs no motion")
            d=out/"hair"
            cmd=[sys.executable,'-B',HERE/'hair_audit.py',root,'--out',d,
                 '--size',str(read(root/'review/index.json')['size'])]
            for option in ('sdk','core','objects'):
                val=getattr(a,option)
                if val:cmd+=['--'+option,val]
            cmd+=['--visibility','--live']
            if a.hair_roles:cmd+=['--roles',a.hair_roles]
            subprocess.run(cmd,check=True)
            h=read(d/'hair.json')
            return dict(ok={'visual_review':True,'single_surface':None}.get(h['review'],False),review=h['review'],
                responding_layers=h['responding_layers'],traced_layers=h['traced_layers'],
                subpixel_live_points=[k for k,v in h['points'].items() if max(v['live_range_px'])<1],
                occluded_points=[k for k,v in h['points'].items() if v['contribution']['peak']==0],
                jaw_drift_px=h['jaw_drift_px'],sha256=check_sheets.sha(d/'hair.json'))
        attempt("hair",hair_motion)
    report["numeric_ok"]=not errors
    report["status"]="needs_review" if not errors and not a.guide else ("diagnostic" if not errors else "blocked")
    (out/'result.json').write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
    if not errors and not a.guide:
        retention.optional(retention.inspection_passed, root, out)
    print(report['status'],*errors)
    return 1 if errors else (2 if a.guide else 0)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path)
    for opt in ("source","sheets","out"):
        p.add_argument("--"+opt,required=True,type=Path)
    for opt in ("sdk","core","objects","guide"):
        p.add_argument("--"+opt,type=Path)
    p.add_argument("--hair-roles",type=Path,help="Role table of hair and ornaments, for models whose layer names this skill did not give")
    p.add_argument("--size",type=int,default=1536)
    p.add_argument("--baseline",type=Path,action="append",default=[])
    sys.exit(run(p.parse_args()))
