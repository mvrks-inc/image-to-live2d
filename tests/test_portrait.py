"""Run with python3 -B -m unittest test_portrait. Geometry only, no character data."""
import unittest
from rigpack import portrait,hair,binary,whole,features
from self_test import config
from test_variants import fixture

def guide():
    return dict(neck=[50,150],front=[50,150,100,10,65,135,190],
                left=[50,150,80,5,50,120,185],right=[50,150,120,15,80,150,195])

def trace(p):
    return {k:[v[2],(v[0]+v[1])*.5,*v[3:]] for k,v in p.items() if k!="neck"}

class Tests(unittest.TestCase):
    def test_small_chin_signal(self):
        for step in [0,2]:
            p=guide()
            p["left"][2]=100-step
            p["right"][2]=100+step
            out=portrait.compare(p,trace(p))
            self.assertTrue(out["ok"])
            self.assertEqual(out["measurements"]["left"]["jaw"]["review"],"within_measurement_noise")
            bad=trace(p)
            bad["left"][0]+=40
            self.assertFalse(portrait.compare(p,bad)["ok"])
    def test_zoom_per_view(self):
        p=guide()
        points=trace(p)
        for i,name in enumerate(("left","front","right"),2):
            p[name]=[v*i+100*i for v in p[name]]
        self.assertTrue(portrait.compare(p,points)["ok"])

    def test_cancellation(self):
        p=guide()
        data=trace(p)
        for i in (2,3):data["right"][i]-=15
        for i in (4,5):data["right"][i]+=15
        self.assertFalse(portrait.compare(p,data)["ok"])

    def test_translation_only(self):
        p=guide()
        data=trace(p)
        data["right"]=[v+20 for v in data["front"]]
        self.assertFalse(portrait.compare(p,data)["ok"])

    def test_warp_and_order(self):
        b=dict(head=[100,120,200,210],neck=dict(jaw=[100,210]),portrait=guide())
        b["portrait"]["corners"]=[[x,120] for x in b["portrait"]["front"][3:]]
        fit=portrait.Fit(b)
        for y in range(0,315,7):
            for angle in range(-30,31,5):
                values=[x+fit.shift(x,y,angle) for x in range(-120,320,5)]
                self.assertTrue(all(b>a for a,b in zip(values,values[1:])))
                if angle==0:self.assertEqual(values,list(range(-120,320,5)))
        b["portrait"]["left"][3:]=[5,6,140,180]
        b["portrait"]["neck"]=[0,200]
        with self.assertRaises(ValueError):portrait.Fit(b)

    def test_wrong_direction_and_invalid(self):
        for change in ({"left":guide()["right"]},{"front":[0,0,1,2,3,4,5]},
                       {"right":[1,2,3,7,6,5,4]},{"left":[0,2,3,4,5,6,float("nan")]}):
            with self.assertRaises(ValueError):portrait.offsets({**guide(),**change})

    def test_shade(self):
        f=fixture()["features"]
        f["shade"]={"left":"A1","up":"A2"}
        layers={}
        def add(k,*args,**kw):layers[k]=kw
        features.build(f,binary.Project(100,200),add,0)
        self.assertEqual(layers["A1"]["mask"],f["skin"])
        self.assertTrue({"A1","A2"}<=features.source_hidden(f))
        self.assertEqual(layers["A1"]["opacity"]({"ParamAngleX":-20}),1)
        self.assertEqual(layers["A2"]["opacity"]({"ParamAngleY":-12}),0)

    def test_sleeve_does_not_change_face(self):
        # Record just the requested point, avoiding heavy grid evaluation.
        class Probe(binary.Project):
            def warp(self,name,par,part,ids,rect,cols,rows,move):
                if name=="WarpLook":
                    self.xy=move(300,170,{"ParamAngleX":-20,"ParamAngleY":12})
                return 0
        samples=[]
        for variant in range(3):
            cfg=config()
            whole.stage(cfg)
            b=cfg["body"]
            b["look_depth"]=1
            arm=b["arms"]["L"]
            if variant:
                arm["drape"]=dict(layer="Cloth",raised="Fold",ends=[[470,485],[470,485]],rest_angle=0)
                if variant==2:arm["drape"]["profile"]=[[399,455,485,460,480]]
            m=Probe(600,800)
            whole.setup(m,0,b,{})
            samples.append(m.xy)
        self.assertEqual(samples[1:],samples[:1]*2)

    def test_head_weight(self):
        lock=dict(name="T",root=[5,3],tip=[55,30],head_weight=81)
        inputs=hair.physics([lock],300,10)["PhysicsSettings"][0]["Input"]
        self.assertEqual([v["Weight"] for v in inputs[:2]],[81,19])
        with self.assertRaises(ValueError):hair.physics([{**lock,"head_weight":130}],300,10)

if __name__=="__main__":
    unittest.main()
