"""Preview with the SDK the 9 directions, normal and every registered held expression, and speech and the eyes and mouth alone."""
from pathlib import Path
import argparse, hashlib, json, os, sys, subprocess as sp, tempfile
import render_motion as r
import toolchain
import face_review
from rigpack import portrait
from build_avatar import png
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('model',type=Path)
p.add_argument('--out',required=True,type=Path)
p.add_argument('--size',type=int,default=1536)
p.add_argument('--sdk',type=Path,default=toolchain.sdk(),help="Root of the Cubism Native SDK (default: the one setup found)")
p.add_argument('--core',type=Path,default=toolchain.core(),help="The matching Core library (default: the one setup picked)")
p.add_argument('--objects',type=Path,default=os.environ.get('CUBISM_OBJECTS'))
p.add_argument('--project',type=Path,help="The produced build/project.json. Tracks the actual chin, throat and eyes")
p.add_argument('--guide',type=Path,help="For diagnosing models without 9-direction measurements. Give a measurement table in a separate file")
p.add_argument('--level-only',action='store_true',help="A quick preview of the 3 level poses only")
p.add_argument('--angles',type=Path,help="The angle reference for comparison")
a=p.parse_args()
if a.angles and not a.project:p.error("Use --angles together with --project")
if a.guide and not a.project:
    p.error("Use --guide together with --project")
if not a.sdk or not a.core or not 64<=a.size<=2048:
    p.error('Give an output size from 64 to 2048, and set up the SDK (scripts/setup.sh) or give --sdk and --core')
model=a.model.resolve(strict=True)
doc=json.loads(model.read_text(encoding="utf-8-sig"))
data=doc['FileReferences']
expr=[item['Name'] for item in data.get('Expressions', [])]
if len(expr)!=len(set(expr)):
    p.error('Duplicate expression names')
for item in data.get('Expressions', []):
    r.asset(model.parent,item['File'])
r.asset(model.parent,data['Moc'])
out=a.out.resolve()
out.mkdir()
sample={}
measure=False
if a.project:
    cfg=json.loads(a.project.read_text())
    guide=json.loads(a.guide.read_text()) if a.guide else cfg["body"]["portrait"]
    w,h=png(a.project.parent/cfg["source"])
    ratio=a.size/max(w,h)
    def screen(x,length):
        return a.size/2+(x-length/2)*ratio
    measure="arms" in cfg["body"] or bool(a.guide)
    if measure:
        tracked=[cfg["markers"][k] for k in ("jaw","throat")]+portrait.corners(cfg)
rows=[]
with tempfile.TemporaryDirectory(dir=out) as d:
    tmp=Path(d)
    r.textures(model.parent,data,tmp)
    binary=toolchain.program(tmp/'render')
    core=r.build(a,binary,Path(r.__file__).with_name('render.cpp'))
    env=toolchain.library_env(core)
    if measure:
        (tmp/'points').write_text(''.join(f'ArtMesh{k} {screen(x,w)} {screen(y,h)}\n' for k,x,y in tracked))
    for file,e,params in face_review.preview_poses(data, level_only=a.level_only):
        level=params.get("ParamAngleY")==0
        idx=expr.index(e) if e else -1
        f=out/file
        f.parent.mkdir(exist_ok=True)
        size=2*a.size
        cmd=[binary,model,'','-1',str(size),'30','1','0',str(idx),'-1','','-1']+[k+'='+str(v) for k,v in params.items()]
        encode=[toolchain.ffmpeg(),'-v','error','-f','rawvideo','-video_size',f'{size}x{size}','-pix_fmt','rgb24','-i','pipe:0','-vf',f'scale={a.size}:{a.size}:flags=lanczos','-frames:v','1','-update','1',f]
        with sp.Popen(cmd,cwd=tmp,env=env,stdout=sp.PIPE) as proc:
            try:sp.run(encode,stdin=proc.stdout,check=True)
            finally:proc.stdout.close()
            if proc.wait():sys.exit('The SDK failed to output a still')
        if measure and level:
            view={-20:"left",0:"front",20:"right"}[params["ParamAngleX"]]
            values=[list(map(float,line.split())) for line in (tmp/'trace').read_text().splitlines()]
            if len(values)!=len(tracked) or any(not .99<=t[2]<=1.01 for t in values):
                sys.exit("The face tracking layer is not opaque")
            sample[view]=[(t[0]-a.size/2)/ratio+w/2 for t in values]
        rows.append(dict(file=file,expression=e,set=params,sha256=hashlib.sha256(f.read_bytes()).hexdigest()))
(out/'render.json').write_text(json.dumps(dict(size=a.size,moc_sha256=hashlib.sha256((model.parent/data['Moc']).read_bytes()).hexdigest(),poses=rows),indent=2)+'\n')

if measure:
    result=portrait.compare(guide,sample)
    result.update(x=sample,guide=guide,project_sha256=hashlib.sha256(a.project.read_bytes()).hexdigest(),
                  external_guide=bool(a.guide),render_sha256=hashlib.sha256((out/'render.json').read_bytes()).hexdigest())
    (out/'portrait.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print('Transfer of the chin and eye ends in the 3 level poses:', 'within measurement' if result['ok'] else 'differences found. See portrait.json')
if a.project and not a.level_only and not a.guide:
    face_review.write(out,a.project,a.angles)
