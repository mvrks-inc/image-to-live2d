"""Check motion discrimination on arbitrary synthetic geometry."""
import unittest
from hair_audit import anchor,compare
from rigpack import hair
from self_test import LOCKS

class HairTests(unittest.TestCase):
    def test_static_root_is_excluded(self):
        from hair_audit import classify
        order=['Base','Tip','Jewelry','@face']
        labels=dict(Base='rear',Tip='wisp',Jewelry='accessory')
        self.assertEqual(classify({'Tip'},labels,order),{'Tip':'wisp'})
        self.assertEqual(classify({'Tip'},dict(Base='rear'),order),{'Tip':'unknown'})
        for bad in [dict(Typo='side'),dict(Tip='typo'),{'@face':'bangs'}]:
            with self.assertRaises(ValueError):classify({'Tip'},bad,order)
    def test_art_count_and_relative_travel(self):
        x=[-1,0,1,0]
        out=compare(dict(a=x,b=x,c=[-v for v in x]),
                    dict(a="front",b="front",c="side"),10)
        self.assertTrue(out[0]["same_art"])
        self.assertEqual(out[0]["relative_x_head_width"],0)
        self.assertFalse(out[1]["same_art"])
        self.assertEqual(out[1]["relative_x_head_width"],.4)
        self.assertAlmostEqual(out[1]["x_correlation"],-1)

    def test_no_motion_is_not_decorrelated(self):
        self.assertIsNone(compare(dict(a=[1,1],b=[3,4]),dict(a="one",b="two"),25)[0]["x_correlation"])

    def test_material_anchor(self):
        self.assertEqual(anchor((3,2,bytes([0,0,0,255,0,0])),1,1),(.5,1.5))
        with self.assertRaises(ValueError):
            anchor((3,2,bytes(6)),1,1)

    def test_damping(self):
        poses=[{"t":0,"ParamAngleX":0},{"t":.5,"ParamAngleX":20},{"t":1,"ParamAngleX":0}]
        def solve(**opts):
            instance=dict(LOCKS[0],**opts)
            return [d[hair.ids(instance)[0]] for d in hair.bake(poses,[instance],800) if hair.ids(instance)[0] in d]
        self.assertEqual(solve(),solve(damping=1,head_weight=55))
        self.assertNotEqual(solve(),solve(damping=.6))
        self.assertNotEqual(solve(),solve(head_weight=0))
        for d in [0,3]:
            with self.assertRaises(ValueError):solve(damping=d)

    def test_sway_axis(self):
        class Probe:
            w=h=800
            def param(self,*args):pass
            def warp(self,*args):
                fn=args[-1]
                self.point=fn(*lock["tip"],dict(zip(hair.ids(lock),[1,1])))
                return 1
        lock=dict(LOCKS[0])
        m=Probe()
        for direction in [-1,1]:
            lock["sway_axis"]=[direction,0]
            hair.setup(m,0,[lock],0)
            self.assertGreater(direction*(m.point[0]-lock["tip"][0]),0)
        lock.update(root=(80,20),tip=(80,200),radius=22,sway_axis=[1,1])
        hair.setup(m,0,[lock],0)
        self.assertGreater(m.point[0],80)
        self.assertGreater(m.point[1],200)
        lock["sway_axis"]=[0,0]
        with self.assertRaises(ValueError):hair.setup(m,0,[lock],0)

class HistoryTests(unittest.TestCase):
    def test_replacement_keeps_side_and_slots(self):
        from produce import preserve
        import contextlib,io
        before=dict(slots=["L/1/A","L/2/B"],gestures=["wave/L/A","wave/L/B"],options=["L/backing"])
        old=[dict(schema=2,numeric=True,features=before)]
        revised=dict(before,gestures=["wave/L/B"],options=[])
        with contextlib.redirect_stderr(io.StringIO()):
            preserve(revised,old)
            for change in [dict(slots=["L/2/B"]),dict(gestures=["wave/R/B"]),dict(gestures=[])]:
                with self.assertRaises(ValueError):preserve(dict(revised,**change),old)
    def test_split_can_rebind_existing_motion(self):
        from produce import preserve_hair
        import contextlib,io
        old=['a/plane','b/plane','c/other']
        with contextlib.redirect_stderr(io.StringIO()):
            preserve_hair(old,['a/fine','b/plane','c/other'])
            for broken in (['a/fine','b/plane'],['a/fine','b/plane','c/fine'],
                           ['a/other','b/plane','c/front'],['a/plane','a/fine','b/plane','c/other']):
                with self.assertRaises(ValueError):preserve_hair(old,broken)

if __name__=='__main__':unittest.main()
