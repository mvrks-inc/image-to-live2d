"""Audit drawn fingertips and hand swaps in the projected, opacity-aware SDK tracks."""
import csv,json
from . import pieces
from .timeline import timeline_rows


def live_sets(cfg,side):
    a=cfg['body']['arms'][side]
    if 'library' not in a:return []
    result=[(pieces.hand(a,side),a['fingers'])]
    styles={name for cues in cfg.get('actions',{}).values()
            for name in pieces.references(cues.get(side,{}))}
    for k in sorted(styles):
        result.append((a['variants'][k],pieces.geometry(a,k)[0]))
    return result


def markers(cfg,marks,build):
    pixels={row[0]:(float(row[1]),float(row[2]),float(row[3]))
            for row in (line.split() for line in (build/'ink.txt').read_text().splitlines())}
    for side in 'LR':
        for base,fingers in live_sets(cfg,side):
            for f in pieces.FINGERS:
                layer=base+f
                x,y,err=pixels[layer]
                if err>max(4,fingers[f]['radius']*.75):
                    raise ValueError(f'{layer}: {err:.1f}px from the fingertip to the drawing. Check the split and the underdrawing')
                marks['points'].append('ink'+side+layer)
                marks['values'].append([layer,x,y])
    return marks


def ink_targets(cfg,build):
    rows=[]
    if 'arms' in cfg.get('body',{}):
        for side in 'LR':
            for base,fingers in live_sets(cfg,side):
                for key,d in fingers.items():
                    rows.append(' '.join(map(str,[base+key,*d['tip']])))
    (build/'tip_xy.txt').write_text('\n'.join(rows)+'\n')


def check(cfg,review):
    marks=json.loads((review/'markers.json').read_text())
    index={k:i+1 for i,k in enumerate(marks['points'])}
    edge=marks['size']
    margin=edge
    counts={}
    live={s:[base for base,_ in live_sets(cfg,s)] for s in 'LR'}
    with (review/'timeline.tsv').open(encoding='utf-8-sig') as f:
        clips=list(timeline_rows(f))
    for k,clip in enumerate(clips,1):
        used=set()
        tag=clip['Type']
        poses=[{} for i in range(int(clip['frames']))]
        with (review/'tracks'/f'{k:03d}.csv').open(encoding='utf-8-sig') as stream:
            for row in csv.DictReader(stream):
                poses[int(row['frame'])][int(row['point'])]=row
        for i,pose in enumerate(poses):
            for s,bases in live.items():
                shown=[]
                for base in bases:
                    op=[]
                    for digit in pieces.FINGERS:
                        layer=base+digit
                        row=pose[index['ink'+s+layer]]
                        if row['mesh']!='ArtMesh'+layer:raise ValueError('Tracking target does not match: '+layer)
                        opacity=float(row['opacity'])
                        op.append(opacity)
                        if opacity>.01:
                            x,y=float(row['x']),float(row['y'])
                            room=min(x,y,edge-x,edge-y)
                            if room<edge*.004:raise ValueError(f'{tag} F{i} {layer}: the finger touches the screen edge')
                            margin=min(margin,room)
                    if min(op)>.98:shown.append(base)
                    elif not all(0<=v<.02 for v in op):
                        raise ValueError(f'{tag} F{i} {base}: fingers missing or shown more than once')
                if len(shown)!=1:raise ValueError(f'{tag} F{i} {s}: hand shapes shown {shown}')
                used.add(shown[0])
                counts[shown[0]]=counts.get(shown[0],0)+1
        for side,cue in cfg.get('actions',{}).get(tag,{}).items():
            for item in cue.get('shapes',[]):
                if 'variant' not in item:continue
                layer=cfg['body']['arms'][side]['variants'][item['variant']]
                if layer not in used:raise ValueError(f'{tag} {layer} was not actually played')
    return dict(frames=counts,margin_px=round(margin,4))
