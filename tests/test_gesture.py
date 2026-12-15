"""Measure segment bearings without tying the transfer to an illustration's scale."""
import unittest
from rigpack import score, encore, pieces, digits


class GestureTests(unittest.TestCase):
    def setUp(self):
        self.arm=dict(shoulder=[0,0],elbow=[0,10],wrist=[0,20],tip=[0,25],
                      limits={k:[-120,120] for k in ('arm','elbow','wrist')})
        self.samples={i:({'arm':0,'elbow':0,'wrist':0,'depth':-.05},{}) for i in range(9)}
        self.pose=dict(frame=4,shoulder=[3,3],elbow=[3,7],wrist=[9,7],tip=[11,5])

    def transfer(self,*poses):
        score._transfer(list(poses),self.arm,self.samples,lambda i,f:self.arm['tip'])

    def test_bearings_and_ease(self):
        self.transfer(dict(frame=2),self.pose)
        self.assertEqual(self.samples[4][0],dict(arm=0,elbow=-90,wrist=-45,depth=-.05))
        for i in (0,1,2,8):
            self.assertEqual(self.samples[i][0]['elbow'],0)
        self.assertAlmostEqual(self.samples[6][0]['elbow'],-45)

    def test_mirror_and_partial(self):
        self.transfer(dict(self.pose,wrist=[-3,7],tip=[-5,5],mix=.5))
        self.assertAlmostEqual(self.samples[4][0]['elbow'],45)
        self.assertAlmostEqual(self.samples[4][0]['wrist'],22.5)

    def test_selected_finger_changes_wrist(self):
        score._transfer([self.pose],self.arm,self.samples,lambda i,f:[5,25])
        self.assertAlmostEqual(self.samples[4][0]['wrist'],0)

    def test_reject_ambiguous_pins(self):
        for bad in [[self.pose,self.pose],[dict(frame=2)],[dict(self.pose,frame=0)],
                    [dict(self.pose,mix=2)],[dict(self.pose,tip=[9,7])],[dict(self.pose,tip=[1,float('nan')])]]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                self.transfer(*bad)
        self.arm['limits']['elbow']=[-50,50]
        with self.assertRaisesRegex(ValueError,'outside its range'):
            self.transfer(self.pose)

    def test_close_and_release(self):
        rows=[{name:0 for finger in pieces.FINGERS for name in digits._ids(finger,'R')} for _ in range(26)]
        encore._grasp(rows,'R',8,17)
        for i in (0,8,13,17,25):
            self.assertFalse(any(rows[i].values()))
        for i in (7,18):
            self.assertEqual(rows[i]['ParamGripR'],1.)
        self.assertEqual(rows[3]['ParamGripR'],.5)
        self.assertTrue(all(a['ParamGripR']<b['ParamGripR'] for a,b in zip(rows[:7],rows[1:8])))
        self.assertGreater(rows[5]['ParamCurlLittleR'],rows[5]['ParamCurlThumbR'])
        self.assertEqual(rows[5],rows[20])

    def test_shared_grip_keeps_the_wrist_and_aligns_the_leading_finger(self):
        for mirror in (-1,1):
            for scale in (1,3):
                arm=dict(wrist=[0,0],elbow=[0,-90*scale],width=20*scale,grip_length=42*scale)
                for x,y in ((0,70),(36,48),(-36,48)):
                    tip=(x*scale*mirror,y*scale)
                    fingers={name:dict(root=[0,24*scale],tip=tip) for name in pieces.FINGERS}
                    turn=pieces.grip(arm,'L','Pose',fingers)
                    self.assertEqual(turn(*tip,{}),tip)
                    control={'ParamGripL':1.}
                    self.assertEqual(turn(0,0,control),(0,0))
                    a,b=turn(*tip,control)
                    self.assertAlmostEqual(a,0)
                    self.assertAlmostEqual(b,arm['grip_length'])

    def test_positive_projection(self):
        fingers={n:dict(root=[i-2,5],tip=[i-2,10]) for i,n in enumerate(pieces.FINGERS)}
        arm=dict(wrist=[.5,0],library={'Pose':{'fold':.25}})
        fn=pieces.grip(arm,'R','Pose',fingers)
        poses=[fn(.5,10,{'ParamGripR':c})[1] for c in (0,.75,1.)]
        self.assertTrue(5<poses[2]<poses[1]<poses[0]==10)
        self.assertEqual(fn(.5,0,{'ParamGripR':1.}),(.5,0))
        arm['library']['Pose']['fold']=0
        with self.assertRaises(ValueError):
            pieces.grip(arm,'R','Pose',fingers)


    def test_resting_hand_prepares_for_a_shorter_pose(self):
        fingers={n:dict(root=[0,5],tip=[0,10]) for n in pieces.FINGERS}
        pose=dict(fold=.4,width=1,wrist=[0,0],bones=[[0,4,0,5,0,6,0,8,1]]*5)
        arm=dict(wrist=[0,0],width=1,mirror=1,direction=0,library={'Relax':pose})
        fn=pieces.grip(arm,'L',None,fingers)
        self.assertEqual(fn(0,10,{'ParamGripL':0}),(0,10))
        self.assertEqual(fn(0,10,{'ParamGripL':.5}),(0,8))
        self.assertEqual(fn(0,10,{'ParamGripL':1}),(0,8))
        pose['length_scale']=1.5
        self.assertIsNone(pieces.grip(arm,'L',None,fingers))
