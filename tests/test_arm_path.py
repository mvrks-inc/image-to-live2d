"""Project wrist trajectories on articulated arms with different resting bends."""
from math import dist
import unittest

from rigpack import encore, score, target, whole


def arm(side=1, straight=False):
    def point(x,y):
        return [200 if straight else 200+side*x, 150+y]
    drawing=dict(width=8, wrist=[0,0], bones=[[0,12,0,20,0,25,0,36,3]]*5)
    a=dict(shoulder=point(0,0), elbow=point(12,60), wrist=point(40,128),
           tip=point(40,164), width=8, mirror=side, direction=0,
           library=dict(Chin=drawing, Point=drawing, Offer=drawing))
    whole.arm_defaults(a)
    return a


def path(a, rows):
    return [target.forward(a,r,finger=a["wrist"],depth=r["depth"]) for r in rows]


class ArmPathTests(unittest.TestCase):
    def test_rest_and_wrist_only_keep_the_arm_still(self):
        for straight in (True,False):
            a=arm(straight=straight)
            upper,fore,_=score._orientation(a,1)
            for twist in (0,24):
                poses=[(i,upper,fore,twist,0) for i in (20,42)]
                rows=list(encore._angles(a,1,poses,68))
                self.assertEqual(rows[30]["wrist"],twist)
                self.assertTrue(all(r[k]==0 for r in rows for k in ("arm","elbow","depth")))

    def test_shoulder_rotation_keeps_the_elbow_angle(self):
        for side in (1,-1):
            a=arm(side)
            upper,fore,_=score._orientation(a,side)
            beats=[(i,upper-65,fore-65,0,0) for i in (22,42)]
            rows=list(encore._angles(a,side,beats,64))
            for row in rows:
                self.assertAlmostEqual(row["elbow"],0)
            self.assertEqual(rows[30]["arm"],-65*side)

    def test_point_moves_continuously_in_both_directions(self):
        last=encore._choreography("point")[1]

        def reach(straight,up,side):
            a=arm(side,straight)
            axis=dict(root_px=a["wrist"],tip_px=a["tip"])
            beats=encore._reach(a,side,(400,400),axis,up)
            xy=path(a,encore._angles(a,side,beats,last))
            self.assertEqual(xy[0],xy[-1])
            self.assertEqual(xy[0],a["wrist"])
            steps=[dist(p,q) for p,q in zip(xy,xy[1:])]
            # A steady hold separates two uninterrupted strokes.
            self.assertEqual(max(steps[2*last//5:3*last//5]),0)
            for stroke in (steps,steps[::-1]):
                middle=stroke[last//8:last//4]
                self.assertGreater(min(middle),.6*max(stroke[:last//3]))
            return xy

        for straight in (True,False):
            for up in (True,False):
                with self.subTest(straight=straight,up=up):
                    right=reach(straight,up,1)
                    left=reach(straight,up,-1)
                    for (x,y),(u,v) in zip(right,left):
                        self.assertAlmostEqual(x+u,400)
                        self.assertAlmostEqual(y,v)

    def test_present_returns_as_gradually_as_it_rises(self):
        a=arm()
        _,last,beats,_=encore._choreography("present")
        xy=path(a,encore._angles(a,1,encore._present(a,1,beats),last))
        steps=[dist(p,q) for p,q in zip(xy,xy[1:])]
        up,down=steps[:last//2],steps[last//2:]
        self.assertGreater(sum(up),dist(a["elbow"],a["wrist"]))
        self.assertLess(max(down),1.25*max(up))

    def test_side_point_keeps_the_elbow_high_and_index_above_the_fist(self):
        from equip_hands import DEFAULT
        from make_motion import read
        from rigpack import pieces
        from math import atan2, degrees
        library=read(DEFAULT/'poses.json')['library']
        for side in (1,-1):
            a=arm(side)
            a.update(direction=side*158,mirror=-side,library=library)
            fingers=pieces.geometry(a,'PointSide')[0]
            index=fingers['Index']
            axis=dict(root_px=index['root'],tip_px=index['tip'])
            def reach():
                return encore._reach(a,side,(400,400),axis,False,style='PointSide')
            beats=reach()
            self.assertEqual([p[0] for p in beats],[32,55])
            rows=list(encore._angles(a,side,beats,86))
            self.assertEqual(path(a,rows)[0],path(a,rows)[-1])
            hold=rows[40]
            def xy(point):
                return target.forward(a,hold,depth=hold['depth'],finger=point)
            shoulder=a['shoulder']
            elbow=target.forward(a,(hold['arm'],0,0),depth=hold['depth'],finger=a['elbow'])
            wrist=xy(a['wrist'])
            t=(elbow[0]-shoulder[0])/(wrist[0]-shoulder[0])
            self.assertLess(elbow[1],shoulder[1]+t*(wrist[1]-shoulder[1]))
            root,tip=xy(index['root']),xy(index['tip'])
            self.assertAlmostEqual(degrees(atan2(tip[1]-root[1],side*(tip[0]-root[0]))),-2,places=4)
            for digit in ('Middle','Ring','Little'):
                self.assertGreater(xy(fingers[digit]['tip'])[1],tip[1])
            self.assertLess(abs(hold['wrist']),15)
            a['point_limits']={'arm':[-35,35]}
            self.assertEqual(reach(),[])
            self.assertTrue(encore._reach(a,side,(400,400),axis,False))

    def test_chin_target_does_not_reverse_the_elbow(self):
        for side in (1,-1):
            for offset in (32,60):
                a=arm(side)
                jaw=[200-side*offset,120]
                body=dict(neck=dict(jaw=jaw),head=[130,40,74,80])
                beats=encore._think(body,a,side)
                last=encore._choreography("think")[1]
                rows=list(encore._angles(a,side,beats,last))
                peak=rows[last//2]
                self.assertTrue(all(r["elbow"]*peak["elbow"]>=0 for r in rows))
                tip=target.forward(a,peak,depth=peak["depth"])
                self.assertLess(dist(tip,jaw),3)
                # A nearby target should not send the wrist out to full extension.
                outside=max(side*(x-a["wrist"][0]) for x,y in path(a,rows))
                self.assertLess(outside,dist(a["elbow"],a["wrist"])/3)

    def test_lift_keeps_the_upper_arm_on_its_arc(self):
        for side in (-1, 1):
            for straight in (True, False):
                a=arm(side, straight)
                a.update(foreshorten=True, projection_unit=100)
                for gesture in ("love", "present", "fist_pump"):
                    with self.subTest(side=side,straight=straight,gesture=gesture):
                        _,last,beats,_=encore._choreography(gesture)
                        rows=list(encore._angles(a,side,beats,last))
                        for stroke in (rows[:beats[0][0]+1], rows[beats[-1][0]:][::-1]):
                            lo,hi=sorted((0,stroke[-1]["arm"]))
                            self.assertTrue(all(lo<=r["arm"]<=hi for r in stroke))
                            self.assertEqual(stroke[0]["shorten"],0)
                            self.assertEqual(stroke[-1]["shorten"],0)
                            self.assertGreater(max(r["shorten"] for r in stroke),0)
                            for r in stroke:
                                wrist=target.forward(a,r,finger=a["wrist"])
                                tip=target.forward(a,r)
                                self.assertAlmostEqual(dist(wrist,tip),dist(a["wrist"],a["tip"]))
                            xy=path(a,stroke)
                            steps=[dist(x,y) for x,y in zip(xy,xy[1:])]
                            self.assertLess(max(steps[0],steps[-1]),.1*max(steps))

    def test_projection_units_preserve_geometry(self):
        from rigpack.binary import Project
        m=Project(200,300)
        m.param('Depth',[-.12,0,.12],0,unit=100)
        m.param('Turn',[-20,0,20],0)
        self.assertEqual(m.params[0].keys,[-12,0,12])
        self.assertEqual(m.params[1].keys,[-20,0,20])
        _, keys=m.keyset(['Depth','Turn'])
        self.assertEqual([k['Depth'] for k in keys],[-.12,0,.12]*3)
