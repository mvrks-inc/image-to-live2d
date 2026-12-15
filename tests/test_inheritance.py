"""Regression checks with synthetic landmarks and no character data."""
from copy import deepcopy
from math import cos, sin, radians, hypot, floor
from unittest import TestCase

from rigpack import acting, hair, score, turn
from rigpack.acting import X, Y, Z, GX, GY
from test_turn import sheet


class InheritanceTests(TestCase):
    def test_child_lattices_sample_parent_rotation(self):
        # Sample a local parent rotation at the actual child nodes. An affine
        # child can still lose the rotation if only its perimeter is sampled.
        def rotate(x,y):
            dx,dy=x-100,y-80
            a=radians(16)*acting._ramp(97,55,hypot(dx,dy))
            return 100+cos(a)*dx-sin(a)*dy,80+sin(a)*dx+cos(a)*dy
        maps={}
        class Lattice:
            def warp(self,name,parent,part,axes,box,n,m,move):
                x0,y0,w,h=box
                def sample(x,y):
                    a,b=(x-x0)*n/w,(y-y0)*m/h
                    pts=[]
                    for i in (floor(a),floor(a)+1):
                        for j in (floor(b),floor(b)+1):
                            point=move(x0+w*i/n,y0+h*j/m,{X:0,Y:0})
                            pts.append(((1-abs(a-i))*(1-abs(b-j)),rotate(*point)))
                    return tuple(sum(f*p[k] for f,p in pts) for k in (0,1))
                maps[name]=sample
                return name
        cfg=sheet()
        g=cfg['body']['portrait']
        g['tracks']=[dict(layers=['Jewel'],views=[v['nose'] for v in g['views']])]
        model=Lattice()
        _,parents=turn.install(model,0,cfg,1,{})
        parents.update(model.depth_parents)
        for layer,x,y in [('TopR',68,70),('IL',122,70),('a',100,90),
                          ('Rest',110,100),('Jewel',120,43),('Skin',75,105)]:
            with self.subTest(layer=layer):
                for got,want in zip(maps[parents[layer]](x,y),rotate(x,y)):
                    self.assertAlmostEqual(got,want)

    def test_root_drives_baked_and_live_motion(self):
        cfg=sheet()
        cfg['body']['yaw_layers']={'Near':1,'Far':-.5}
        cfg['hair']=[dict(layer=k,name=k,root=[100,70],tip=[105,150],phase=0)
                     for k in ('Near','Far','Unmeasured')]
        original=deepcopy(cfg['hair'])
        self.assertEqual(hair.attached(cfg),original)
        cfg['hair_inertia']='root'
        locks=hair.attached(cfg)
        self.assertEqual(cfg['hair'],original)
        self.assertEqual([p.get('_yaw',1) for p in locks],[1,-.5,1])
        live=hair.physics(locks,300,20)['PhysicsSettings']
        self.assertEqual([v['Input'][0]['Reflect'] for v in live],[False,True,False])
        motion=hair.bake([{'t':0,X:0},{'t':.5,X:18},{'t':1,X:0}],locks,300)
        self.assertTrue(any(p.get('ParamHairNear')!=p.get('ParamHairFar') for p in motion))
        self.assertTrue(all(p.get('ParamHairNear')==p.get('ParamHairUnmeasured') for p in motion))

    def test_attachment_rate_independent_of_export_scale(self):
        cfg=sheet()
        cfg.update(hair_inertia='root',hair=[dict(layer='Pin',root=[30,20])])
        g=cfg['body']['portrait']
        g['tracks']=[dict(layers=['Pin'],views=[(100-5*(i%3-1),20) for i in range(9)])]
        for span in (1,80):
            g['neck']=[10,10+span]
            self.assertAlmostEqual(hair.attached(cfg)[0]['_yaw'],-.5)

    def test_focus_is_sparse_and_restores_endpoints(self):
        src=acting._keys(60,[20],{X:[(15,6)],GX:[(8,.4)]})
        original=deepcopy(src)
        res=acting.direct(src,dict(look=[[11,-.3,.4]],blink=[9]))
        self.assertEqual(src,original)
        bytime={round(r['t']*30):r for r in res}
        self.assertEqual(bytime[15][X],6)
        self.assertEqual(bytime[11][GX],-.3)
        self.assertEqual(bytime[11]['ParamEyeROpen'],0)
        self.assertFalse({8,20,22}&bytime.keys())
        for t in (0,60):
            self.assertEqual([bytime[t][k] for k in (GX,GY,'ParamEyeROpen')],[0,0,1])
        for invalid in (dict(blink=[7,9]),dict(look=[[9,2,0]]),dict(head=[[60,1,2,3]])):
            with self.assertRaises(ValueError):acting.direct(src,invalid)

    def test_explicit_direction_is_in_screen_coordinates(self):
        cfg=dict(body=dict(shoulder=[50,70],wave_side='R',arms={'R':dict(
            shoulder=[35,70],elbow=[30,90],wrist=[25,110],tip=[24,116],fingers={})}))
        cue=dict(look=[[15,.25,0]],head=[[15,5,1,-4]])
        seq=acting.direct(acting._keys(59,[],{}),cue)
        selected=score.compose(cfg,'emphasize',seq,{},focus=cue)[15]
        self.assertEqual([selected[k] for k in (GX,X,Y,Z)],[.25,5,1,-4])
        automatic=score.compose(cfg,'emphasize',seq,{})[15]
        self.assertEqual([automatic[k] for k in (GX,X,Y,Z)],[-.25,-5,1,4])
