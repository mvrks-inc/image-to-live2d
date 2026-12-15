"""Geometry, colour and error handling tests on synthetic images."""
import json
import gzip
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import guard_pixels as guard


class PixelTests(unittest.TestCase):
    def test_missing_inputs_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = guard.inspect(Path(tmp))
        self.assertFalse(report["ok"])
        self.assertEqual(len(report["failures"]), 3)
        self.assertEqual({c["status"] for c in report["checks"].values()}, {"unverified"})
        json.dumps(report, allow_nan=False)

    def test_frame_edges_all_directions_and_noise(self):
        size = 240
        strip = size * round(size/30)
        pixels = bytearray([guard.MATTE]) * (strip*4)
        pixels[1] = 30  # one isolated pixel is not a stable edge
        frames = [bytes(pixels)]
        for i in range(4):
            frame = pixels.copy()
            x = strip*i + size//2
            frame[x:x+3] = bytes([100])*3
            frames.append(bytes(frame))
        clip = {"clip":"clips/009.mp4", "Type":"example", "frames":len(frames)}
        with patch.object(guard, "video", return_value=(Path("."), size, [clip])), \
             patch.object(guard, "load", return_value={"body":{}}), \
             patch.object(guard, "decode", return_value=iter(frames)):
            details, errors = guard.frame_edges(Path("."))
        self.assertEqual(len(errors), 4)
        self.assertEqual([(e["frame"], e["edge"]) for e in details["hits"]],
                         list(enumerate(guard.EDGES, 1)))

    def test_finger_shape_follows_mirrors_rotation_and_scale(self):
        for size in (1, 2):
            for a,b,c,d in ((1,0,0,1), (-1,0,0,1), (0,1,-1,0)):
                def point(x,y):
                    return (size*(a*x+b*y+100), size*(c*x+d*y+100))
                def bone(x):
                    return dict(root=point(x,0), joints=[point(x,10)], tip=point(x,24),
                                radius=3*size)
                fingers = {"Index":bone(0), "Middle":bone(12)}
                normal = [point(x,y) for x in range(-2,3) for y in range(24)]
                # Root bleed, harmless specks and a true strip on an adjacent digit.
                overlap = [point(x,y) for x in range(11,14) for y in range(5)]
                normal += overlap + [point(12,15)]
                self.assertFalse(list(guard.fragments(normal, "Index", fingers)))
                u,v = point(12,15)
                bad = [(x,y) for x in range(u-2*size,u+2*size)
                       for y in range(v-3*size,v+3*size)]
                events = list(guard.fragments(set(normal + bad), "Index", fingers))
                self.assertEqual([e["neighbor"] for e in events], ["Middle"])

    def test_finger_distance_uses_intermediate_joint(self):
        finger = dict(root=(0,0), joints=[(12,10)], tip=(0,20), radius=2)
        self.assertAlmostEqual(guard.distance((6,5), finger), 0)
        self.assertGreater(guard.distance((0,10), finger), 2)

    def test_gap_tracking_filters_sclera_single_frame_and_fixed_spot(self):
        # Unrelated clip index and a non-square canvas. Eye centres follow the jaw.
        clip = {"clip":"clips/022.mp4", "Type":"shake_head"}
        markers = dict(points=["jaw"], values=[["Skin",80,120]], canvas=[160,200])
        eyes = {"L":{"corners":[[95,80],[115,80]]}, "R":{"corners":[[45,80],[65,80]]}}
        track = [(100,120,0), (94,120,-3), (94,120,-3), (106,120,3), (106,120,3)]

        def artificial_frames(path, filters, fmt, length, count):
            width, height, x0, y0 = map(int,filters.split("crop=")[1].split(":"))
            for t, (x,y,_) in enumerate(track):
                # No skin or hair hue assumptions.
                frame = bytearray((135, 90, 180)) * (width*height)
                for dx,dy in [(35,-5), (29,0), (-29,0)] + \
                             ([(35,2)] if t == 1 else []) + ([(-35,1)] if t >= 3 else []):
                    for i in (-1,0,1):
                        for j in (-1,0,1):
                            p = ((y-40+dy+j-y0)*width + x+dx+i-x0)*3
                            frame[p:p+3] = bytes([guard.MATTE])*3
                yield frame

        with patch.object(guard, "video", return_value=(Path("."),200,[clip])), \
             patch.object(guard, "load", side_effect=[markers, {"features":{"eyes":eyes}}]), \
             patch.object(guard, "movement", return_value=track), \
             patch.object(guard, "decode", side_effect=artificial_frames):
            data, errors = guard.temple_gaps(Path("."))
        self.assertEqual(len(errors),1)
        self.assertEqual([(e["side"],e["frame"]) for e in data["hits"]], [("R",3),("R",4)])

    def test_matte_coloured_region_is_inconclusive(self):
        with self.assertRaises(ValueError):
            list(guard.patches(bytes([guard.MATTE])*(21*21*3), (0,0,21,21),10,10,20,1))

    def test_coverage_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"001.gray.gz"
            frame = bytes([0,1,127,255])
            path.write_bytes(gzip.compress(frame*2))
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(list(guard.coverage_frames(path,2,2,sha)), [frame,frame])
            for count, digest in [(2, "bad"), (1,sha), (3,sha)]:
                with self.assertRaises(ValueError):
                    list(guard.coverage_frames(path,2,count,digest))

    def test_alpha_uses_tracked_eyes_without_guessing_white_colours(self):
        markers = dict(points=["jaw","eyeL0","eyeL1","eyeR0","eyeR1"],
                       values=[["Skin",70,120]], canvas=[160,160])
        eyes = {"L":{"corners":[[95,80],[115,80]]}, "R":{"corners":[[45,80],[65,80]]}}
        fixed = [(70,120,0)]*3
        moving = {k:{i:(x+i*8,80) for i in range(3)}
                  for k,x in zip(markers["points"][1:], [95,115,45,65])}
        with tempfile.TemporaryDirectory() as tmp:
            review = Path(tmp)
            (review/"coverage").mkdir()
            path = review/"coverage/021.gray.gz"
            clip = {"clip":"clips/021.mp4", "Type":"shake_head"}
            for level in (255,0):
                raw = bytearray([255])*(160*160*3)
                for t in (1,2):
                    for y in range(79,82):
                        offset = (t*160+y)*160+115+t*8
                        raw[offset:offset+3] = bytes([level])*3
                path.write_bytes(gzip.compress(raw))
                with patch.object(guard, "video", return_value=(review,160,[clip])), \
                     patch.object(guard, "load", side_effect=[markers, {"features":{"eyes":eyes}}]), \
                     patch.object(guard, "movement", return_value=fixed), \
                     patch.object(guard, "point_tracks", return_value=moving), \
                     patch.object(guard, "decode", side_effect=AssertionError("unexpected RGB fallback")):
                    details, errors = guard.temple_gaps(review)
                self.assertEqual((details["source"], details["tracking"]), ("alpha","eye"))
                self.assertEqual(bool(errors),level==0)
                self.assertEqual(len(details["hits"]), 2 if level==0 else 0)

    def test_one_turn_frame_cannot_establish_persistence(self):
        markers = dict(points=["jaw"], values=[["Skin",80,120]], canvas=[160,200])
        eyes = {"L":{"corners":[[95,80],[115,80]]}, "R":{"corners":[[45,80],[65,80]]}}
        track = [(100,120,0), (94,120,-3), (106,120,3), (106,120,3)]
        with patch.object(guard, "video", return_value=(Path("."),200,[{"Type":"shake_head"}])), \
             patch.object(guard, "load", side_effect=[markers, {"features":{"eyes":eyes}}]), \
             patch.object(guard, "movement", return_value=track), \
             self.assertRaisesRegex(ValueError,"2 consecutive frames"):
            guard.temple_gaps(Path("."))


if __name__ == "__main__":
    unittest.main()
