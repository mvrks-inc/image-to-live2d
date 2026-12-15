#!/usr/bin/env python3
"""Exercise the texture-to-vertex path, independently from the SDK probe."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import struct
import unittest
import zlib

import edition
from rigpack import point_axis as pa


def image(path):
    # Distal portion starts at x=40, after a bent knuckle. Test thumb-side
    # artwork and a nonzero atlas offset. The other tile must not contribute.
    def chunk(kind, data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
    rows=[]
    for y in range(128):
        row=bytearray([0])
        for x in range(128):
            distance = x-5
            opaque = 0<=distance<=100 and abs(y-35-max(0,38-distance)//2)<=3
            row.extend([200,160,90,255 if opaque or y>83 else 0])
        rows.append(row)
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',128,128,8,6,0,0,0))+
                     chunk(b'IDAT',zlib.compress(b''.join(rows)))+chunk(b'IEND',b''))


def fixture(build):
    (build/'export').mkdir()
    image(build/'export/atlas1.png')
    digit=[5,39,35,24,65,20,105,20,6]
    art=dict(width=20, wrist=[0,0], bones=[digit]*5)
    arm=dict(width=20, direction=0, mirror=1, wrist=[0,0], variants={'Palm':'PalmR','Point':'PointR'},
             limits=dict(arm=[-80,80],elbow=[-150,150],wrist=[-60,60]),library={'Point':art})
    arm['shoulder']=[0,0]
    cfg={'body':{'shoulder':[40,0],'arms':{'R':arm}},'features':{'eyes':{'L':{'iris':'Left'},'R':{'iris':'Right'}}}}
    mesh='ArtMeshPointRIndex'
    box=[5,15,106,43,5,30,1]
    layout={'PointRIndex':box}
    for f,data in [('layout',layout),('project',cfg)]:
        (build/(f+'.json')).write_text(json.dumps(data))
    uv=[(x/128,(y+15)/128) for y in (13,29,45) for x in (3,38,73,108)]
    params=[NS(name='ParamSignR',keys=[0,1,2])]
    params.extend(NS(name='Param'+k.title()+'R',keys=v) for k,v in arm['limits'].items())
    model=NS(params=params,meshes=[NS(name='ArtMeshLeft'),NS(name='ArtMeshRight'),
                                  NS(name=mesh,tex=1,uv=0,nv=len(uv))],
             uvs=[v for p in uv for v in p])
    # Simulate a 90° rotation after binding. Core UVs point upwards.
    data=dict(mesh=mesh,texture=1,opacity=1,vertices=len(uv),uv=[[s,1-t] for s,t in uv],
              xy=[[120-128*t,128*s] for s,t in uv])
    return cfg,model,layout,{'arms':[data]}


class PointAxisTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.cfg,self.model,self.layout,self.probe=fixture(self.root)

    def declaration(self):
        return pa.declare(self.cfg,self.model,self.layout,self.root)

    def add_side_view(self):
        arm=self.cfg['body']['arms']['R']
        arm['variants']['PointSide']='ProfileR'
        pose=deepcopy(arm['library']['Point'])
        pose['bones'][1][6]=97
        arm['library']['PointSide']=pose
        self.model.params[0].keys.append(3)
        name='ArtMeshProfileRIndex'
        self.model.meshes.append(NS(name=name,tex=1,uv=0,nv=12))
        self.layout['ProfileRIndex']=self.layout['PointRIndex']
        self.probe['arms'].append(dict(self.probe['arms'][0],mesh=name))
        for key,obj in [('layout',self.layout),('project',self.cfg)]:
            (self.root/(key+'.json')).write_text(json.dumps(obj))

    def test_each_pointing_shape_uses_its_own_mesh_and_tip(self):
        self.add_side_view()
        d=self.declaration()
        main,side=d['Arms']
        self.assertEqual([main['Hand'],side['Hand']],[{'ParamSignR':2},{'ParamSignR':3}])
        self.assertEqual(main['Params'],side['Params'])
        self.assertEqual(side['Finger']['Mesh'],'ArtMeshProfileRIndex')
        self.assertNotEqual(main['Finger']['Tip'],side['Finger']['Tip'])
        result=pa.audit_build(self.root,d,self.probe)
        self.assertEqual([round(a['tip_px'][1]) for a in result['arms']],[105,97])
        side['Finger']['Tip']=main['Finger']['Tip']
        with self.assertRaisesRegex(ValueError,'fingertip'):
            pa.audit_build(self.root,d,self.probe)

    def test_primary_arms_precede_additional_shapes(self):
        self.add_side_view()
        body=self.cfg['body']
        left=deepcopy(body['arms']['R'])
        left['variants']={'Point':'PoseL','Open':'OpenL','PointSide':'ProfileL'}
        body['arms']['L']=left
        self.assertEqual([(k,h) for _,_,_,k,h in pa.hands(body)],[
            ('PoseLIndex',{'ParamSignL':1}), ('PointRIndex',{'ParamSignR':2}),
            ('ProfileLIndex',{'ParamSignL':3}), ('ProfileRIndex',{'ParamSignR':3})])
        left['variants'].pop('PointSide')
        self.assertEqual([k for _,_,_,k,_ in pa.hands(body)],['PoseLIndex','PointRIndex','ProfileRIndex'])
        body['arms']['R']['point_enabled']=False
        self.assertEqual([k for _,_,_,k,_ in pa.hands(body)],['PoseLIndex'])

    def test_one_outward_sample_per_arm(self):
        self.add_side_view()
        (self.root/'contract.json').write_text(json.dumps({'sha256':{'build/point.json':'ok'}}))
        for n in (1,2):
            d=self.declaration()
            d['Arms']=d['Arms'][:n]
            report=pa.audit_build(self.root,d,{'arms':self.probe['arms'][:n]})
            (self.root/'point.json').write_text(json.dumps({'measurement':report}))
            for a in d['Arms']:
                a['Params']['ParamWristR']=[-60,60]
            samples=edition.point_samples(self.root,d)
            self.assertEqual([name for name,_ in samples],['point','point_left'])
            self.assertEqual(samples[0][1]['axis']['mesh'],'ArtMeshPointRIndex')
            for a in d['Arms']:
                self.assertEqual(a['Params']['ParamWristR'],[-22,22])
        d['Arms'][1]['Finger']['Mesh']='ArtMeshOther'
        report['arms'][1]['mesh']='ArtMeshOther'
        (self.root/'point.json').write_text(json.dumps({'measurement':report}))
        with self.assertRaisesRegex(ValueError,'measured finger point'):
            edition.point_samples(self.root,d)

    def test_distal_only(self):
        d=self.declaration()
        self.assertEqual(set(d),{'Arms','Eyes'})
        self.assertEqual(d['Eyes'],['ArtMeshLeft','ArtMeshRight'])
        self.assertEqual(len(d['Arms']),1)
        finger=d['Arms'][0]['Finger']
        self.assertEqual(d['Arms'][0]['Hand'],{'ParamSignR':2})
        for key in ['Root','Tip']:
            self.assertAlmostEqual(sum(w for i,w in finger[key]),1)
            self.assertLessEqual(len(finger[key]),3)
        a=pa.audit(self.cfg,self.model,self.layout,self.root,d)['arms'][0]
        self.assertAlmostEqual(a['tip_px'][0],105)
        self.assertLess(abs(a['root_px'][0]-45),4)
        self.assertLess(abs(a['root_px'][1]-20),1.5)
        result=pa.audit_build(self.root,d,self.probe)
        self.assertEqual(json.loads(json.dumps(result)),result)
        self.assertAlmostEqual(result['arms'][0]['tip_px'][1],105)
        self.assertLess(result['arms'][0]['angle_error_deg'],1)

    def test_reject_whole_finger_axis(self):
        d=self.declaration()
        uv=[(x*128,(1-y)*128-15) for x,y in self.probe['arms'][0]['uv']]
        d['Arms'][0]['Finger']['Root']=pa._locate(uv,(5,39))
        with self.assertRaisesRegex(ValueError,'60% toward the tip'):
            pa.audit_build(self.root,d,self.probe)

    def test_extra_metadata_does_not_change_measurements(self):
        d=self.declaration()
        expected=pa.audit_build(self.root,d,self.probe)
        d['Label']='Point'
        self.assertEqual(pa.audit_build(self.root,d,self.probe),expected)

    def test_wrong_frame(self):
        d=self.declaration()
        self.probe['arms'][0]['opacity']=0
        with self.assertRaisesRegex(ValueError,'display'):
            pa.audit_build(self.root,d,self.probe)

    def test_wrong_tip(self):
        d=self.declaration()
        uv=[(x*128,(1-y)*128-15) for x,y in self.probe['arms'][0]['uv']]
        d['Arms'][0]['Finger']['Tip']=pa._locate(uv,(100,20))
        with self.assertRaisesRegex(ValueError,'fingertip'):
            pa.audit_build(self.root,d,self.probe)

    def test_arm_left_out_of_declaration(self):
        arm=self.cfg['body']['arms']['R']
        arm['point_enabled']=False
        self.assertIsNone(self.declaration())
        self.assertIn('Point',arm['variants'])
        arm['point_enabled']='false'
        with self.assertRaisesRegex(ValueError,'point_enabled'):
            self.declaration()

    def test_no_point(self):
        self.cfg['body']['arms']['R']['variants'].pop('Point')
        self.assertIsNone(self.declaration())

    def test_smaller_range_only(self):
        p=self.cfg['body']['arms']['R']['point_limits']={'arm':[-25,30]}
        self.assertEqual(self.declaration()['Arms'][0]['Params']['ParamArmR'],[-25,30])
        p['arm'][1]=90
        with self.assertRaisesRegex(ValueError,'outside its range'):
            self.declaration()

    def test_target_limits_mirror_and_preserve_full_keys(self):
        arm=self.cfg['body']['arms']['R']
        r=pa.target_limits(arm,-1)
        l=pa.target_limits(arm,1)
        self.assertEqual(r,dict(arm=[-21,80],elbow=[-140,110],wrist=[-22,22]))
        self.assertEqual(l,{k:[-b,-a] for k,(a,b) in r.items()})
        self.assertEqual(arm['limits']['arm'],[-80,80])
        self.assertEqual(self.declaration()['Arms'][0]['Params']['ParamArmR'],r['arm'])

    def test_registration_never_widens_declared_bounds(self):
        body=self.cfg['body']
        decl=self.declaration()
        params=decl['Arms'][0]['Params']
        params.update(ParamArmR=[-80,80],ParamElbowR=[-90,50])
        pa.registration_limits(body,decl)
        self.assertEqual(params['ParamArmR'],[-21,80])
        self.assertEqual(params['ParamElbowR'],[-90,50])
        self.assertEqual(params['ParamWristR'],[-22,22])

    def test_mirrored_hand(self):
        pixels=[(40+j,60-i) for i in range(61) for j in (-1,0,1)]
        base,centers=pa._axis(pixels,[40,60],[40,0])
        self.assertEqual(base,(40,36))
        self.assertGreater(centers[0][1],centers[1][1])


if __name__=='__main__':
    unittest.main()
