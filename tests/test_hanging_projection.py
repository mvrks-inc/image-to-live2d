"""Held shoulder turns should keep depth after the pendulum settles."""
from unittest import TestCase
from rigpack import turn
from rigpack.acting import X, TURN
from test_turn import sheet, Probe


def fall(scale=1,depth=.64,tip=290,shared=False):
    cfg=sheet()
    b=cfg['body']
    b.update(shoulder=[100*scale,160*scale], ribcage=True,
             arms={k:dict(shoulder=[x*scale,160*scale]) for k,x in zip('LR',(45,155))})
    b['neck']['jaw'][1]*=scale
    if shared:b['yaw_layers']={'Long':'contour'}
    b['portrait']['rear_depth']=depth
    cfg['hair_roles']={'Long':'rear','Short':'rear','Near':'side','Child':'rear'}
    cfg['hair']=[dict(layer=k,root=[60*scale,92*scale],tip=[60*scale,t*scale])
                 for k,t in zip(cfg['hair_roles'],(tip,128,300,300))]
    cfg['hair'][-1]['attach_to']='Long'
    m=Probe()
    m.w,m.h=240*scale,380*scale
    m.depth_parents=dict.fromkeys(cfg['hair_roles'],'parent')
    turn.hanging_projection(m,0,cfg)
    return m


class HangingProjection(TestCase):
    def test_eligible_hair(self):
        self.assertFalse(fall(depth=0).maps)
        self.assertFalse(fall(tip=158).maps)
        m=fall()
        self.assertEqual([k for k,v in m.depth_parents.items() if v!='parent'],['Long'])

    def test_reflection_and_scale(self):
        def move(f):
            m=fall(f)
            return m.maps[m.depth_parents['Long']]
        a,b=move(1),move(2)
        for yaw in (-20,0,20):
            for turn_angle in (-10,0,10):
                p={X:yaw,TURN:turn_angle}
                q={X:-yaw,TURN:-turn_angle}
                self.assertEqual(a(60,94,p),(60,94))
                for y in (120,152,180,240,300):
                    x,v=a(60,y,p)
                    self.assertAlmostEqual(200-x,b(280,2*y,q)[0]/2)
                    self.assertEqual(v,y)
                    self.assertLess(x,a(61,y,p)[0])
        self.assertEqual(a(60,290,{X:0,TURN:0}),(60,290))
        self.assertLess(a(60,290,{X:20,TURN:0})[0],60)
        self.assertLess(a(60,290,{X:0,TURN:9})[0],60)

    def test_fraction(self):
        g=sheet()['body']['portrait']
        for v in (-1,1.01,True,'1',float('nan')):
            with self.assertRaises(ValueError):
                turn.validate(dict(g,rear_depth=v))

    def test_shared_silhouette(self):
        m=fall(shared=True)
        move=m.maps[m.depth_parents["Long"]]
        p={X:20,TURN:10}
        for y in (110,160,185):
            self.assertEqual(move(130,y,p),(130,y))
        self.assertLess(move(130,255,p)[0],130)
        self.assertAlmostEqual(move(130,290,p)[0],fall().maps["WarpRearFall0"](130,290,p)[0])
