#!/usr/bin/env python3
"""Check the rig, fingertip IK, hair sway and preview judgments with synthetic coordinates. No external SDK, original or network is needed."""

import argparse
import csv
import json
from math import dist, isfinite
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import check_motion
from rigpack import binary, digits, hair, target, whole

FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")
SIDES = "LR"
LOCKS = [dict(name=k, layer="Hair", root=(x, 80), tip=(x, y), radius=39)
         for k, x, y in (("Short", 246, 190), ("Long", 351, 290))]


def config():
    arms = {}
    for side in SIDES:
        def xy(x, y):
            return (x if side == "L" else 600-x, y)

        fingers = {}
        for i, name in enumerate(FINGERS):
            x = 482 + i*20
            fingers[name] = dict(root=xy(x, 200), tip=xy(x, (167, 148, 141, 151, 161)[i]), radius=14)
        arms[side] = dict(shoulder=xy(404, 270), elbow=xy(470, 385),
                          wrist=xy(522, 243), tip=fingers["Index"]["tip"], fingers=fingers)
    return dict(body=dict(head=[300, 145, 160, 190], shoulder=[300, 270],
                          waist=[300, 500], arms=arms), order=["Body"])


def sample_tracks():
    """Three frames, with peak displacement in the middle and fixed limb lengths."""
    tracks = {}
    for side, x, dx in (("L", 600, 30), ("R", 400, 40)):
        for part, y in (("shoulder", 240), ("elbow", 340), ("wrist", 440), ("tip", 480)):
            tracks[part+side] = [(x, y), (x+dx, y), (x, y)]
    for part, y, dx in (("waist", 500, 18), ("hem", 700, 8), ("thigh", 760, 4)):
        tracks[part] = [(500, y), (500+dx, y), (500, y)]
    return tracks


def sample_wave():
    """A single raised arm for nine frames, with a plateau at the turning point."""
    offsets = [-16, -6, 4, 14, 16, 16, 7, -5, -16]
    tracks = {key: [p[0]]*(len(offsets)+2) for key, p in sample_tracks().items()}
    tracks["elbowL"][1:-1] = [(680, 300)]*len(offsets)
    tracks["wristL"][1:-1] = [(680, 200)]*len(offsets)
    tracks["tipL"][1:-1] = [(680+dx, 200-(40**2-dx**2)**.5) for dx in offsets]
    return tracks


def check_sample(tracks, sides="L", tag="wave", fps=30):
    """Use the same review input format as audition.py, including frame and side selection."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        names = sorted(tracks)
        count = len(tracks["waist"])
        (root/"markers.json").write_text(json.dumps(dict(size=1000, canvas=[1000, 1000], points=names)))
        (root/"index.json").write_text(json.dumps(dict(fps=fps)))
        goals = [dict(side=s, frame=5, goal=tracks["tip"+s][5]) for s in sides]
        (root/"goals.json").write_text(json.dumps({tag: goals}))
        (root/"timeline.tsv").write_text(f"Type\tclip\tframes\n{tag}\tclips/001.mp4\t{count}\n", encoding="utf-8")
        (root/"tracks").mkdir()
        with (root/"tracks/001.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(("frame", "point", "x", "y"))
            for frame in range(count):
                for point, key in enumerate(names, 1):
                    writer.writerow((frame, point, *tracks[key][frame]))
        return check_motion.check(root)


import performance, tempfile, json, csv, math
def acting_tracks(root,kind='right'):
    points=['waist','wristR','elbowL','shoulderR','wristL','elbowR','shoulderL']
    (root/'markers.json').write_text(json.dumps({'points':points}))
    (root/'tracks').mkdir()
    rows=[]
    for tag in reversed(performance.TAGS):
        n=32
        rows.append(dict(Type=tag,clip=f'clips/{tag}.mp4',frames=n))
        with (root/'tracks'/(tag+'.csv')).open('w',newline='')as f:
            w=csv.DictWriter(f,fieldnames=['frame','point','x','y'])
            w.writeheader()
            for i in reversed(range(n)):
                action=math.sin(math.pi*i/(n-1))
                x,y=160+5*action,137+2*action
                track={'waist':(x,y+95) if kind!='fixed' else (160,232)}
                tilt=math.radians(-2+3*action if kind!='level' else -2)
                for side,sign in [('R',1),('L',-1)]:
                    s=(x+sign*35*math.cos(tilt),y+sign*35*math.sin(tilt))
                    e=(s[0],s[1]+44)
                    theta=action*(80 if tag=='excited' else 47) if side=='R' else 1.2*action
                    if kind=='spike' and abs(i-16)>1:theta=0
                    if kind=='other':
                        if side=='R':
                            e=(s[0]+20*action,s[1]+44)
                            wrist=(s[0],s[1]+110)
                        else:
                            e=(s[0]+15*action,s[1]+44)
                            wrist=(s[0]+37.5*action,s[1]+110)
                    else:
                        wrist=(e[0]+66*math.sin(math.radians(theta)), e[1]+66*math.cos(math.radians(theta)))
                    track['shoulder'+side]=s
                    track['elbow'+side]=e
                    track['wrist'+side]=wrist
                for j,key in enumerate(points,1):
                    if kind=='missing' and tag=='excited' and i==11 and j==6:continue
                    x,y=track[key]
                    w.writerow(dict(frame=i,point=j,x=x,y=y))
    with (root/'timeline.tsv').open('w',newline='')as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter='\t')
        w.writeheader()
        w.writerows(rows)


class Checks(unittest.TestCase):
    def test_right_arm_lead(self):
        """Measurements of a build whose main arm is the right arm pass"""
        with tempfile.TemporaryDirectory()as tmp:
            root=Path(tmp)
            acting_tracks(root)
            v=performance.evaluate(root)
            self.assertEqual(v['excited']['arms']['L']['held_deg'],0)
            self.assertGreater(v['excited']['arms']['R']['held_deg'],70)
            performance.require(v,v)

    def test_faults(self):
        """Rejects fixed hips or shoulders, momentary elbow bends, a wrist on the other side, and missing data"""
        for kind,msg in [('fixed','same-direction movement'),('level','tilt'),('spike','angle change'),
                         ('other','angle change'),('missing','missing data')]:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory()as tmp:
                root=Path(tmp)
                acting_tracks(root,kind)
                with self.assertRaisesRegex(ValueError,msg):performance.require(performance.evaluate(root))


    @classmethod
    def setUpClass(cls):
        cfg = config()
        whole.stage(cfg)
        cls.body = cfg["body"]
        cls.arms = cls.body["arms"]
        cls.model = m = binary.Project(600, 800)
        part = m.part("Part")
        cls.layers = {}
        root = whole.setup(m, part, cls.body, cls.layers)
        cls.layers["Head"] = root
        cls.layers.update(hair.setup(m, part, LOCKS, root))
        cls.ids = {p.name for p in m.params}

    def ancestors(self, layer):
        """Collect bound parameters and check the actual exported grids at extreme keys."""
        m = self.model
        controls = {}
        index = self.layers[layer]
        while index >= 0:
            warp = m.warps[index]
            keys = [m.params[p] for p in m.binds[warp.band]]
            neutral = 0
            stride = 1
            for key in keys:
                neutral += stride*key.keys.index(key.default)
                stride *= len(key.keys)
            self.assertEqual(stride, warp.nk)
            size = 2*(warp.cols+1)*(warp.rows+1)
            start = m.wforms[warp.k0+neutral]
            base = m.positions[start:start+size]
            stride = 1
            for key in keys:
                offset = (len(key.keys)-1-key.keys.index(key.default))*stride
                start = m.wforms[warp.k0+neutral+offset]
                moved = m.positions[start:start+size]
                self.assertNotEqual(base, moved, f"{key.name} has no effect on {warp.name}")
                controls[key.name] = index
                stride *= len(key.keys)
            self.assertLess(warp.par, index, "Deformer cycle")
            index = warp.par
        return controls

    def test_hierarchy(self):
        """Parent-child relations of the hips, shoulders, sleeves, wrists and fingers, and left-right independence"""
        self.assertEqual(len(self.ids), len(self.model.params))
        hip = {"ParamHip", "ParamHipY", "ParamSkirtLag"}
        self.assertTrue(hip <= self.ancestors("Body").keys())
        for side in SIDES:
            shoulder, sleeve, hand = [self.ancestors(k+side) for k in ("Shoulder", "Sleeve", "Hand")]
            self.assertTrue({"ParamShrug", "ParamLean", "ParamTurn", "ParamArm"+side,
                             "ParamDepth"+side} <= shoulder.keys())
            self.assertTrue(hip.isdisjoint(hand))
            # The cuff and palm share a wrist parameter but have separate warps.
            wrist = "ParamWrist"+side
            self.assertEqual(sleeve.keys()-shoulder.keys(), {"ParamElbow"+side, wrist})
            self.assertTrue(shoulder.items() <= sleeve.items())
            self.assertEqual(sleeve.items()-hand.items(), {(wrist, sleeve[wrist])})
            finger_ids = {f"Param{k}{f}{side}" for f in FINGERS for k in ("Curl", "Fan")}
            self.assertEqual(hand.keys()-sleeve.keys(), finger_ids)
            self.assertIn(wrist, hand)
            self.assertEqual(len({hand[k] for k in finger_ids}), 5)
            self.assertFalse(finger_ids & shoulder.keys())
            other = self.ancestors("Hand"+("L" if side == "R" else "R"))
            self.assertFalse(other.keys() & (finger_ids | {whole.axis(k, side) for k in whole.AXES}))

    def test_neck(self):
        """Only the head rotates and the collar stays with the shoulders. Head-shake and sleeve breakage are detected separately"""
        import joints
        controls={"ParamAngleX","ParamAngleY","ParamAngleZ"}
        self.assertTrue(controls<=self.ancestors("Head").keys())
        self.assertFalse(controls&self.ancestors("Body").keys())
        ok=dict(jaw_pct=7,collar_pct=.2,gap_pct=.01)
        cloth={"upper_pct":3,"lower_pct":4}
        joints.check({"shake_head":ok,"excited/R":cloth})
        for name,v in (("jaw_pct",0),("collar_pct",3),("gap_pct",2)):
            with self.assertRaisesRegex(ValueError,"collar"):
                joints.check({"shake_head":{**ok,name:v}})
        for k in cloth:
            with self.assertRaisesRegex(ValueError,"fold"):
                joints.check({"shake_head":ok,"excited/R":{**cloth,k:0}})
    def test_fabric(self):
        """Detects transparency that leads to flipped cloth and double display"""
        import joints
        m=[[2,3,8,5,10],[4,6,10,2,9]]
        whole.validate_sections(m)
        for y,a,b,c,d in m:
            self.assertEqual(a+whole.section_shift(m,a,y),c)
            self.assertEqual(b+whole.section_shift(m,b,y),d)
        for bad in (m[::-1], [[0,2,2,7,8]],[[3,4,11,8,7]]):
            with self.assertRaises(ValueError):whole.validate_sections(bad)
        row=dict(point=1,frame=0,mesh="ArtMeshSilk",opacity="1")
        joints.opacity([row],["panelR"],{"panelR":"Silk"})
        with self.assertRaisesRegex(ValueError,"translucent"):
            joints.opacity([dict(row,opacity=".5")],["panelR"],{"panelR":"Silk"})

    def test_digits(self):
        """Fingertips of five hand shapes on 20 axes left and right, and neighboring fingers staying still"""
        tips = {}
        for side, a in self.arms.items():
            poses = [digits.pose(a, side, k) for k in ("rest", "relax", "open", "point", "pinch")]
            self.assertEqual(len({tuple(sorted(p.items())) for p in poses}), 5)
            self.assertFalse(any(poses[0].values()))
            self.assertEqual(len(poses[0]), 10)
            for p in poses:
                self.assertEqual(p.keys(), poses[0].keys())
                self.assertTrue(p.keys() <= self.ids)
                for key, v in p.items():
                    self.assertTrue((-1 if "Fan" in key else 0) <= v <= 1, key)
            tips[side] = [tuple(digits.tip(a, side, p)) for p in poses]
            self.assertEqual(len(set(tips[side])), 5)
            self.assertEqual(tips[side][0], a["tip"])
            self.assertLess(poses[3]["ParamCurlIndex"+side], poses[3]["ParamCurlMiddle"+side])
            self.assertLess(poses[4]["ParamFanThumb"+side], 0)
            for name, f in a["fingers"].items():
                marker = dict(a, tip=f["tip"])
                for key in poses[0]:
                    delta = dist(f["tip"], digits.tip(marker, side, {key: 1}))
                    if name in key:
                        self.assertGreater(delta, 1, key)
                    else:
                        self.assertLess(delta, 1e-6, key)
            partial = dict(a, fingers={"Index": a["fingers"]["Index"]})
            self.assertEqual(len(digits.pose(partial, side, "open")), 2)
        for (x, y), (u, v) in zip(tips["L"], tips["R"]):
            self.assertAlmostEqual(x+u, 600)
            self.assertAlmostEqual(y, v)

    def test_ik(self):
        """Reach judgment, residuals and joint limits of the left and right fingertips"""
        for side, a in self.arms.items():
            finger = digits.tip(a, side, digits.pose(a, side, "pinch"))
            opts = dict(finger=finger, depth=.08, anchor=(a["shoulder"][0]+8, 261))
            goal = target.forward(a, (12, -20, 15), **opts)
            far = (2400, -3000)
            hit, miss = target.trajectory(a, [goal, far], **opts)
            self.assertTrue(hit["reached"])
            self.assertLess(dist(hit["tip"], goal), .0001)
            self.assertFalse(miss["reached"])
            self.assertGreater(miss["error"], 1000)
            for row, pt in ((hit, goal), (miss, far)):
                actual = target.forward(a, row, **opts)
                self.assertAlmostEqual(dist(actual, pt), row["error"])
                for k, limit in (("arm", 20), ("elbow", 35), ("wrist", 30)):
                    lo,hi=a.get('limits',{}).get(k,(-limit,limit))
                    self.assertLessEqual(lo-1e-8,row[k])
                    self.assertLessEqual(row[k],hi+1e-8)

    def test_depth(self):
        """The model and the fingertip computation agree with depth and rotation combined"""
        for side, a in self.arms.items():
            finger = digits.tip(a, side, digits.pose(a, side, "relax"))
            angles = dict(arm=10, elbow=-15, wrist=20)
            params = dict(ParamBodyAngleX=5, ParamBodyLift=.7, ParamBreath=.2,
                          ParamLean=.4, ParamTurn=.6, ParamShrug=.3)
            anchor = whole.anchor(self.body, a, params)
            self.assertGreater(dist(anchor, a["shoulder"]), 1)
            for depth in (0., -.12, .12):
                p = finger
                for k in ("wrist", "elbow", "arm", "depth"):
                    p = whole.joint(self.body, a, k, *p, angles.get(k, depth))
                p = tuple(v+b-c for v, b, c in zip(p, anchor, a["shoulder"]))
                expected = target.forward(a, angles, depth=depth, finger=finger, anchor=anchor)
                self.assertLess(dist(p, expected), 1e-6, f"{side} depth={depth}: the fingertip differs between implementations")

    def test_hair(self):
        """Hair physics settings, the two-stage lag, and the start and end of loops"""
        keys = {k for lock in LOCKS for k in hair.ids(lock)}
        self.assertEqual(len(keys), 4)
        self.assertTrue(keys <= self.ancestors("Hair").keys())
        physics = hair.physics(LOCKS, self.model.h, 25)
        self.assertEqual(physics["Meta"]["TotalOutputCount"], len(keys))
        outputs = set()
        for g in physics["PhysicsSettings"]:
            self.assertTrue(g["Input"])
            for inp in g["Input"]:
                self.assertIn(inp["Source"]["Id"], self.ids)
            for out in g["Output"]:
                self.assertTrue(0 < out["VertexIndex"] < len(g["Vertices"]))
                self.assertGreater(out["Weight"], 0)
                outputs.add(out["Destination"]["Id"])
        self.assertEqual(outputs, keys)
        source = [dict(t=i, ParamAngleX=x) for i, x in enumerate((0, 20, -15, 0))]
        rows = hair.bake(source, LOCKS, self.model.h, loop=True)
        self.assertEqual([rows[0]["t"], rows[-1]["t"]], [0, 3])
        self.assertTrue(all(a["t"] < b["t"] for a, b in zip(rows, rows[1:])))
        tracks = set()
        for k in keys:
            track = tuple(row[k] for row in rows if k in row)
            self.assertTrue(all(isfinite(v) and -1 <= v <= 1 for v in track))
            self.assertEqual((rows[0][k], rows[-1][k]), (0, 0))
            self.assertGreater(max(track)-min(track), .05)
            tracks.add(track)
        self.assertEqual(len(tracks), len(keys))

    def test_motion_ok(self):
        """Normal arms and lower body, left and right fingertip targets on a tall original, and allowing still poses"""
        tracks = sample_tracks()
        goals = [dict(side="L", frame=1, goal=[1060, 960]),
                 dict(side="R", frame=1, goal=[680, 960])]
        report = check_motion.analyze(tracks, goals, 1000, (1600, 2000))
        self.assertEqual(report["issues"], [])
        self.assertEqual([t["error_px"] for t in report["targets"]], [0, 0])
        still = {key: [points[0]]*3 for key, points in tracks.items()}
        self.assertEqual(check_motion.analyze(still, [], 1000, (1600, 2000))["issues"], [])

    def test_motion_stopped(self):
        """Detects, one by one, the wrist, waist, hem or thigh stopping while the shoulder moves"""
        for point in ("wristL", "wristR", "waist", "hem", "thigh"):
            with self.subTest(point=point):
                tracks = sample_tracks()
                tracks[point][1] = tracks[point][0]
                issues = check_motion.analyze(tracks, [], 1000, (1600, 2000))["issues"]
                driver = "shoulderL" if point == "wristL" else "shoulderR"
                self.assertEqual([(i["check"], i["point"], i["driver"], i["frame"]) for i in issues],
                                 [("stopped", point, driver, 1)])

    def test_motion_length(self):
        """Detects stretching and shrinking of the left and right upper arms and forearms one by one"""
        for side in SIDES:
            for segment, joint in (("upper", "shoulder"), ("fore", "wrist")):
                for change in (-20, 20):
                    with self.subTest(side=side, segment=segment, change=change):
                        tracks = sample_tracks()
                        points = tracks[joint+side]
                        x, y = points[1]
                        points[1] = (x, y-change if joint == "shoulder" else y+change)
                        issues = check_motion.analyze(tracks, [], 1000, (1600, 2000))["issues"]
                        self.assertEqual(issues, [dict(check="length", segment=segment+side,
                                                       frame=1, change_pct=change)])

    def test_motion_target(self):
        """Detects fingertip targets not reached, with the distance in both the preview and the original"""
        goal = dict(side="R", frame=1, goal=[720, 960])
        report = check_motion.analyze(sample_tracks(), [goal], 1000, (1600, 2000))
        self.assertEqual(len(report["issues"]), 1)
        issue = report["issues"][0]
        self.assertEqual((issue["check"], issue["side"], issue["frame"]), ("target", "R", 1))
        self.assertEqual((issue["error_px"], issue["error_canvas_px"]), (20, 40))

    def test_wave(self):
        """9 raised frames, the fingertip turnaround, the side setting and motions out of scope"""
        tracks = sample_wave()
        for sides in ("L", "RL", ""):
            with self.subTest(sides=sides):
                result = check_sample(tracks, sides)
                self.assertTrue(result["ok"], result["clips"][0]["issues"])
                wave = result["clips"][0]["wave"]
                self.assertEqual((wave["side"], wave["raised_frames"], wave["raised_seconds"]), ("L", 9, .3))
                self.assertEqual([(t["kind"], t["frame"]) for t in wave["turns"]], [("max", 5)])
        wrong_arm = check_sample(tracks, "R")
        self.assertFalse(wrong_arm["ok"])
        self.assertEqual(wrong_arm["clips"][0]["issues"][0]["check"], "wave_pose")
        other = check_sample(tracks, "R", tag="nod")
        self.assertTrue(other["ok"])
        self.assertNotIn("wave", other["clips"][0])

    def test_wave_faults(self):
        """Detects a short raise, a straight elbow, jitter, going out of frame and an incomplete return one by one"""
        for fault, expected in (("short", "wave_pose"), ("straight", "wave_pose"),
                                ("jitter", "wave_turn"), ("outside", "wave_bounds"),
                                ("end", "wave_return")):
            with self.subTest(fault=fault):
                tracks = sample_wave()
                if fault == "short":
                    for points in tracks.values():
                        points[-2] = points[-1]
                elif fault == "straight":
                    tracks["elbowL"][1:-1] = [(600, 140)]*9
                    tracks["wristL"][1:-1] = [(600, 40)]*9
                    tracks["tipL"][1:-1] = [(x-80, 10) for x, y in tracks["tipL"][1:-1]]
                elif fault == "jitter":
                    tracks["tipL"][1:-1] = [(680+(-1)**i, 160) for i in range(9)]
                elif fault == "outside":
                    tracks["tipL"][2] = (674, -21)
                else:
                    tracks["tipL"][-1] = (635, 480)
                result = check_sample(tracks)
                self.assertFalse(result["ok"])
                self.assertEqual([i["check"] for i in result["clips"][0]["issues"]], [expected])
        self.assertFalse(check_sample(sample_wave(), fps=60)["ok"])
        # Two opposite strokes separated by a lowered hand cannot form one reversal.
        tips = [(x, 0) for x in (0, 25, 10, 25, 0)]
        self.assertEqual(check_motion.wave_turns(tips, [0, 1, 3, 4], 20), [])

    def test_invalid(self):
        """Rejects missing arms, duplicate parts and invalid fingers"""
        for missing in ("LR", "L", "R"):
            cfg = config()
            for side in missing:
                del cfg["body"]["arms"][side]
            with self.assertRaises(ValueError):
                whole.stage(cfg)
        cfg = config()
        cfg["body"]["arms"]["R"]["layers"] = {"hand": "HandL"}
        with self.assertRaises(ValueError):
            whole.stage(cfg)
        a = config()["body"]["arms"]["L"]
        a["fingers"]["Thumb"]["radius"] = 0
        with self.assertRaises(ValueError):
            digits.pose(a, "L", "rest")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    tests = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    names = [test.shortDescription() for test in tests]
    result = unittest.TestResult()
    tests.run(result)
    for test, message in result.failures + result.errors:
        print("FAIL", test.shortDescription() or test, file=sys.stderr)
        print(message, file=sys.stderr)
    print(f"Numeric tests: {result.testsRun} run, {len(result.failures)} failures, {len(result.errors)} errors")
    if not result.wasSuccessful() or not result.testsRun:
        return 1
    for name in names:
        print("PASS", name)
    print("All items passed. Check the look against the original and playback in Cubism separately.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
