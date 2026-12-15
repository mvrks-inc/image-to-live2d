"""Geometry and transfer timing of relaxed arm chains."""
import math
from unittest import TestCase
from rigpack import acting, follow, hair, whole
from test_sway import rig, poses
from test_turn import sheet


def figure():
    b=dict(rig(), torso_projection=True, ribcage=True, weight_shift=True, articulated_arms=True)
    for side,arm in b['arms'].items():
        arm['drape']={'layer':'Cloth'+side,'length':420.}
    return b


class RelaxedArmTests(TestCase):
    def test_mirror_and_scale(self):
        b=figure()
        arc=[{acting.X:18*math.sin(i*.13)} for i in range(70)]
        a=follow.tracking(b,arc)
        for arm in b['arms'].values():
            for k in ('shoulder','elbow','wrist','tip'):
                arm[k]=[v*1.6 for v in arm[k]]
            arm['drape']['length']*=1.6
        for k in ('shoulder','waist','head'):
            b[k]=[v*1.6 for v in b[k]]
        rev=follow.tracking(b,[{acting.X:-p[acting.X]} for p in arc])
        for original,mirror in zip(a,rev):
            for k in ('Arm','Elbow','Wrist','Drape'):
                self.assertAlmostEqual(original['Param'+k+'R'], -mirror['Param'+k+'L'])
            self.assertAlmostEqual(original['ParamDepthL'],mirror['ParamDepthR'])

    def test_hold_and_release(self):
        b=figure()
        for fps in (24,30,60,120):
            track=follow.tracking(b,[{}]*fps+[{acting.X:18}]*int(2*fps)+[{}]*(fps*3),fps)
            settled=track[3*fps-1]
            self.assertLess(settled['ParamDepthL'],0)
            self.assertGreater(settled['ParamDepthR'],0)
            self.assertAlmostEqual(settled['ParamDrapeL']+settled['ParamArmL'],0.,delta=.015)
            self.assertGreater(max(abs(p['ParamDrapeR']+p['ParamArmR']) for p in track),.1)
            self.assertLess(max(map(abs,track[-1].values())),.001)

    def test_cued_arm_and_explicit_fabric(self):
        b=figure()
        track=follow.tracking(b,[{acting.X:i, 'ParamDrapeL':0., 'ParamElbowR':0.} for i in range(20)])
        self.assertTrue(all(p['ParamDrapeL']==0. for p in track))
        self.assertFalse(any('ParamDrapeR' in p or 'ParamWristR' in p for p in track))
        self.assertNotEqual(track[-1]['ParamWristL'],0.)

    def test_generated_motion(self):
        for tag in ('nod','shake_head','wave','S','L'):
            frames=poses(figure(),tag)
            for axis in ('ParamDrapeR','ParamArmR','ParamElbowR','ParamWristR'):
                self.assertAlmostEqual(frames[0][axis],frames[-1][axis],places=5)

    def test_invalid_settings(self):
        for b in (dict(figure(),ribcage=False),dict(figure(),articulated_arms='yes')):
            with self.assertRaises(ValueError):
                follow.tracking(b,[{}])
        b=figure()
        b['arms']['L']['drape']['length']=0.
        with self.assertRaises(ValueError):
            follow.tracking(b,[{}])


class SupportTests(TestCase):
    def test_shoulder_only_drives_hanging_strands(self):
        c=sheet()
        b=c['body']
        b.update(arms=rig()['arms'],shoulder=[250.,320.])
        c.update(hair_inertia='support',hair=[
            dict(layer='Top',name='Short',root=[215,65],tip=[215,89]),
            dict(layer='Side',name='Long',root=[235,155],tip=[172,480])])
        locks=hair.attached(c)
        self.assertNotIn('_support',locks[0])
        self.assertNotIn('_support',c['hair'][1])
        spec=hair.physics(locks,640,65)
        def keys(i):
            return {row['Source']['Id'] for row in spec['PhysicsSettings'][i]['Input']}
        self.assertNotIn(whole.LEAN,keys(0))
        self.assertTrue({whole.LEAN,whole.TWIST}<=keys(1))
        times=[dict(t=i/30,ParamLean=math.sin(i/10)) for i in range(31)]
        a=hair.bake(times,locks,640)
        b=hair.bake(times,hair.attached(dict(c,hair_inertia='root')),640)
        self.assertNotEqual(a,b)


class DrapeSeamTests(TestCase):
    def test_free_lining(self):
        b=figure()
        base=poses(b,'shake_head')
        for arm in b['arms'].values():
            arm['drape']['seam']=False
        actual=poses(b,'shake_head')
        def values(arr):
            return [p['ParamDrapeR'] for p in arr]
        self.assertEqual(values(base),values(actual))
        b['arms']['R']['drape']['length']*=1.8
        self.assertNotEqual(values(actual),values(poses(b,'shake_head')))
