"""Local flexion follows the silhouette, whichever way the character faces."""
from unittest import TestCase
from rigpack import elbow


class Strip:
    """Synthetic alpha channel with a flat end and a sloping cut."""
    width = height = 240

    def load(self):
        return self

    def __getitem__(self, point):
        x,y = point
        return 255 if 90 <= x <= 110 and y >= 96 + (x-100)/4 else 0


def arm(scale=1):
    return dict(shoulder=(0, -80*scale), elbow=(0,0), wrist=(0,80*scale),
                elbow_profile=[(10*scale,[v*scale for v in depths])
                               for depths in ([5,5,5],[-7,-10,-7])])


class ElbowTests(TestCase):
    def test_measured_cut_and_unreliable_pivot(self):
        radius, depths = elbow._profile(Strip(), (100,100), (100,180))
        self.assertAlmostEqual(10.5, radius)
        self.assertGreater(depths[0],depths[1])
        self.assertGreater(depths[1],depths[2])
        self.assertIsNone(elbow._profile(Strip(), (50,100), (50,180)))

    def test_locality_and_neutral_pose(self):
        a = arm()
        for fore in [True,False]:
            move = elbow.bend(a, 'R', fore, front=fore)
            for target in [(9,0),(-4,7),(7,-3)]:
                self.assertEqual(move(*target, {'ParamElbowR':0}),target)
            for target in (a['shoulder'], a['wrist'], (0,35), (0,-35)):
                self.assertEqual(move(*target, {'ParamElbowR':-140}),target)

    def test_exclusions_refresh_old_measurements(self):
        for values in (dict(drape={'layer':'Silk'}), dict(elbow_flex=False)):
            a = dict(arm(),**values)
            elbow.measure({'body':{'arms':{'R':a}}}, None)
            self.assertNotIn('elbow_profile',a)

    def test_coarse_mesh_uses_one_gain_for_entire_bend(self):
        vertices=[(0,0), (1,0), (0,1)]
        def fold(x,y,p):
            return x,y*(1-2*p['angle'])
        move = elbow.fit_mesh(fold,'angle',[0,.5,1],vertices,[0,1,2])
        self.assertGreater(move(0,1,{'angle':1})[1],0)
        self.assertAlmostEqual(move(0,1,{'angle':.5})[1],(move(0,1,{'angle':1})[1]+1)/2)
        self.assertEqual(move(1,0,{'angle':0}),(1,0))

    def test_both_sides_of_a_long_overlap_follow_the_same_arc(self):
        from math import radians
        from rigpack.acting import _turn
        for direction in (1,-1):
            a=arm()
            a['variants']={'PointSide':'Profile'}
            self.assertIsNone(elbow.shared_bend(a,direction,False))
            a['elbow_profile']=[(10,[-7,-10,-7])]*2
            upper,fore=[elbow.shared_bend(a,direction,f) for f in (False,True)]
            angle=20*direction
            for x,y in ((-8,-7),(7,8),(0,0),(9,-2)):
                p=upper(x,y,angle,(x,y))
                q=_turn(*fore(x,y,angle,(x,y)),radians(angle))
                for i,j in zip(p,q):
                    self.assertAlmostEqual(i,j)
                for other in (0,5*direction,-angle,50*direction):
                    self.assertEqual(upper(x,y,other,(1,2)),(1,2))
            for pt,move in ((a['shoulder'],upper),(a['wrist'],fore)):
                self.assertEqual(move(*pt,angle,pt),pt)
            del a['variants']
            self.assertIsNone(elbow.shared_bend(a,direction,False))

    def test_arc_that_collapses_between_keys_keeps_the_cap(self):
        vertices=[(0,0),(1,0),(0,1)]
        def spin(x,y,angle,base):
            return (-x,-y) if angle else base
        move=elbow.fit_mesh(lambda x,y,p:(x,y),'angle',[0,1],vertices,[0,1,2],spin)
        self.assertEqual(move(1,0,{'angle':1}),(1,0))
