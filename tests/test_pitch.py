"""Regression for pitch transferred from measurements on a synthetic artwork."""
from unittest import TestCase
from test_turn import Probe, sheet
from rigpack import turn
from rigpack.acting import X,Y


def setup():
    cfg=sheet()
    cfg['body']['yaw_layers']={'Jewel':.4}
    g=cfg['body']['portrait']
    # Original eye level is 70. The diagram has 50 units of forehead in
    # its center column, 40 in the outer two, the original artwork has 60.
    g['crown']=dict(source=10,views=[35,27,35, 30,20,30, 25,13,25])
    return cfg,g


def rig(cfg):
    p=Probe()
    _,parents=turn.install(p,0,cfg,0,{})
    def move(layer,x,y,u=0,v=12):
        name=(p.depth_parents if layer=='Jewel' else parents)[layer]
        return p.maps[name](x,y,{X:u,Y:v})
    return move


class TestPitch(TestCase):
    def test_pitched_planes_and_jaw(self):
        cfg,g=setup()
        move=rig(cfg)
        for u in (-20,0,20):
            for v in (12,0,-12):
                eye=move('R',68,70,u,v)[1]
                chin=move('Skin',100,120,u,v)[1]
                self.assertAlmostEqual(eye,70-3*v/12)
                self.assertAlmostEqual(chin,120-v/12)
                for key in ('Skin','Jewel'):
                    top=move(key,100,10,u,v)[1]
                    self.assertAlmostEqual(chin-top,110)
                    self.assertAlmostEqual(move(key,100,70,u,v)[1],eye)
                    self.assertAlmostEqual(eye-top,60-2*v/12)
        del g['crown']
        old=rig(cfg)
        self.assertEqual(old('Jewel',100,10)[1],7)
        for u in (-20,0,20):
            self.assertEqual(move('Jewel',100,31,u,0),old('Jewel',100,31,u,0))

    def test_relative_to_each_level_pose(self):
        cfg,g=setup()
        # Different level jaw heights and inconsistent cropping of the top.
        g['views'][3]['jaw'][1]+=4
        g['views'][8]['jaw'][1]+=2
        g['crown']['views']=[3]*9
        move=rig(cfg)
        for u in (-20,0,20):
            def height(v):
                return move('Skin',100,120,u,v)[1]-move('Jewel',100,10,u,v)[1]
            self.assertEqual(height(12),height(0))
            self.assertEqual(height(-12),height(0))
        self.assertEqual(move('Jewel',100,10,-20,0)[1],10)
        self.assertEqual(move('Jewel',100,10,20,-12)[1],13)

    def test_sheet_pan_and_zoom(self):
        cfg,g=setup()
        original=rig(cfg)
        row=g['views'][1]
        for key in ('eyes','irises','mouth'):
            row[key]=[[2*x+10,2*y+12] for x,y in row[key]]
        for key in ('jaw','nose'):
            x,y=row[key]
            row[key]=[2*x+10,2*y+12]
        row['cheeks']=[2*x+10 for x in row['cheeks']]
        row['neck']=[170,250,292]
        g['crown']['views'][1]=2*g['crown']['views'][1]+12
        after=rig(cfg)
        for y in range(80):
            self.assertEqual(after('Jewel',100,y),original('Jewel',100,y))

    def test_reject_folded_forehead(self):
        cfg,g=setup()
        g['views'][1]['jaw'][1]+=50
        with self.assertRaisesRegex(ValueError,'forehead'):
            rig(cfg)

    def test_invalid_ruler(self):
        cfg,g=setup()
        for val in (None,{},dict(source=21,views=[0]*8),
                    dict(source=74,views=[0]*9),dict(source=21,views=[float('nan')]*9),
                    dict(source=21,views=[69]*9)):
            with self.subTest(val=val),self.assertRaises(ValueError):
                g['crown']=val
                rig(cfg)
