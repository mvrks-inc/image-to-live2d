"""Measure collar and cloth in moving shoulder and elbow frames, using SDK tracks."""
import csv
from math import dist
from check_motion import read_json, read_tracks
from rigpack.whole import layers
from rigpack.timeline import timeline_rows

def pins(cfg):
    b=cfg['body']
    marks=cfg.get('markers',{})
    trunk=b.get('trunk','Body')
    neck=b.get('neck')
    if not neck or neck.get('layer','Neck')!='Neck':
        raise ValueError('Register the border between the chin and the collar in body.neck')
    wanted={'lapelA':trunk,'lapelB':trunk,'lapelV':trunk,
            'throat':'Neck','seamA':'Neck','seamB':trunk}
    if 'jaw' not in marks or marks['jaw'][0] in (trunk,'Neck') or list(marks['jaw'][1:])!=list(neck['jaw']):
        raise ValueError('Match the chin tracking point to body.neck.jaw on the head-side picture')
    cloth=[]
    for side,a in b['arms'].items():
        d=a.get('drape',{})
        if 'raised' not in d:continue
        if not d.get('crease') or 'ends' not in d:
            raise ValueError('A raised-hand variant needs the hanging cloth tips ends and the fold range crease')
        if d.get('profile'):
            wanted['panel'+side]=d['raised']
            if not d.get('lining'):raise ValueError('Register the cross sections of the lining for the single patterned cloth')
            wanted['lining'+side]=d['layer']
        cloth.append(side)
        cap,sleeve,_=layers(a,side)
        wanted['pleat'+side]=sleeve
        wanted['sleeveTop'+side]=cap
    for k,v in wanted.items():
        if k not in marks or marks[k][0]!=v:raise ValueError(f'Set the tracking point {k} to {v}')
    if marks['seamA'][1:]!=marks['seamB'][1:]:raise ValueError('Give the joint between the neck and the collar the same coordinates on both')
    if len({tuple(marks[k][1:]) for k in ('lapelA','lapelB','lapelV')})<3:
        raise ValueError('Measure the 3 collar points at different positions')
    return cloth

def local(t,k,a,b):
    result=[]
    for p,x,y in zip(t[k],t[a],t[b]):
        base=complex(*y)-complex(*x)
        if abs(base)<1e-4:raise ValueError('The joint reference points overlap')
        result.append((complex(*p)-complex(*x))/base)
    return result

def span(series):
    return 100*(max(x.real for x in series)-min(x.real for x in series))

def collar(t):
    def track(k):return local(t,k,'shoulderR','shoulderL')
    def shift(k):
        v=track(k)
        return 100*max(abs(p-v[0]) for p in v)
    gap=max(dist(a,b)/dist(l,r) for a,b,l,r in zip(t['seamA'],t['seamB'],t['shoulderL'],t['shoulderR']))
    return dict(jaw_pct=round(span(track('jaw')),4),throat_pct=round(span(track('throat')),4),
                collar_pct=round(max(shift(k) for k in ('lapelA','lapelB','lapelV')),4),
                gap_pct=round(gap*100,4))

def fabric(t,s):
    def movement(k,ref):
        z=local(t,k+s,'elbow'+s,ref+s)
        return round(100*max(abs(u-z[0]) for u in z),4)
    return dict(upper_pct=movement('sleeveTop','shoulder'),lower_pct=movement('pleat','wrist'))

def check(metrics):
    n=metrics['shake_head']
    if n['jaw_pct']<1 or n['collar_pct']>min(1.8,n['jaw_pct']*.40) or n['gap_pct']>.45:
        raise ValueError(f'Check the chin range, how the collar follows, and the neck border {n}')
    for k,v in metrics.items():
        if k!='shake_head' and min(v.values())<.4:
            raise ValueError(f'{k}: not enough fold deformation relative to the upper arm and forearm {v}')

def opacity(rows,names,parts):
    for row in rows:
        key=names[int(row['point'])-1]
        if key not in parts:continue
        if row['mesh']!='ArtMesh'+parts[key] or not .999<=float(row['opacity'])<=1.001:
            raise ValueError(f"F{row['frame']}: the patterned cloth or lining disappeared or is translucent {key}")

def evaluate(cfg,review):
    cloth=pins(cfg)
    names=read_json(review/'markers.json')['points']
    opaque={k+s:cfg['markers'][k+s][0] for s in cloth if cfg['body']['arms'][s]['drape'].get('profile') for k in ('panel','lining')}
    result={}
    with (review/'timeline.tsv').open(encoding='utf-8-sig') as f:
        for row in timeline_rows(f):
            tag=row['Type']
            path=review/'tracks'/(row['clip'].split('/')[-1].split('.')[0]+'.csv')
            if opaque:
                with path.open(encoding='utf-8-sig',newline='') as data:
                    opacity(csv.DictReader(data),names,opaque)
            if tag not in ('shake_head','wave','emphasize','excited'):continue
            t=read_tracks(path,names,int(row['frames']))
            if tag=='shake_head':result[tag]=collar(t)
            else:
                for s in cloth:
                    if s==cfg['body'].get('wave_side','L'):
                        result[tag+'/'+s]=fabric(t,s)
    check(result)
    return result

