"""Smiling closure of painted lashes, ink guides and supplied drawings."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image, ImageDraw

from build_avatar import prepare_eyes, register
from rigpack import features, smile_lids
from test_eye_effects import fixture


class SmileLidTests(TestCase):
    size = (100, 90)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.parts = self.base/"parts"
        self.parts.mkdir()
        self.cfg = fixture()
        self.face = self.cfg["features"]
        del self.face["eye_effects"]
        self.face["skin"] = "Base"
        self.cfg.update(cuts=[dict(name="Base")], files={})
        Image.new("RGBA", self.size, "#cb9a83").save(self.parts/"Base.png")
        for side, eye in self.face["eyes"].items():
            x, _ = eye["iris_center"]
            eye.update(smile_lash="Joy"+side, crease="Crease"+side)
            self.cfg["cuts"].append(dict(name="Joy"+side, ink="302020"))
            lash = Image.new("RGBA", self.size)
            for i in range(32):
                ImageDraw.Draw(lash).line((x+i-16, 22, x+i-16, 24), (5*i, 23, 50, 255))
            lash.save(self.parts/("Lash"+side+".png"))
            guide = Image.new("RGBA", self.size)
            ImageDraw.Draw(guide).line([(x-16, 32), (x, 28), (x+16, 32)], "#302020", 3)
            guide.save(self.parts/("Joy"+side+".png"))

    def prepare(self, **kwargs):
        prepare_eyes(self.cfg, self.base, self.parts, kwargs.pop("override", None),
                     self.size, 512, face_only=True, **kwargs)

    def test_wink_uses_the_same_lash_and_both_rims_meet(self):
        self.prepare()
        model, _, layers, poses = register(self.cfg, *self.size)
        neutral = {axis.name:axis.default for axis in model.params}
        smile = dict(neutral, **poses["happy"])
        self.assertEqual(self.cfg["cuts"], [dict(name="Base")])
        for side, eye in self.face["eyes"].items():
            x, _ = eye["iris_center"]
            self.assertNotIn("smile_lash", eye)
            self.assertFalse((self.parts/("Joy"+side+".png")).exists())
            skin = eye["lid_skin"]
            self.assertTrue((self.base/self.cfg["files"][skin]).is_file())
            self.assertIn(skin, features.source_hidden(self.face))
            self.assertEqual(layers[skin][4], "Base")
            self.assertLess(list(layers).index(skin), list(layers).index(eye["white"]))
            self.assertEqual(layers[skin][2](smile), 0)
            self.assertAlmostEqual(layers[eye["lash"]][1](x, 24, smile)[1], 24)
            for opened in (1, .75, .5, .16, 0):
                pose = dict(smile, **{"ParamEye"+side+"Open":opened})
                self.assertEqual(layers[eye["lash"]][2](pose), 1)
                other = "L" if side == "R" else "R"
                self.assertEqual(layers["LidSkin"+other][2](pose), 0)
            self.assertEqual(layers[skin][2](pose), 1)
            self.assertEqual(layers[eye["white"]][2](pose), 0)
            self.assertGreater(layers[eye["crease"]][2](pose), 0)
            target = features._sample(eye["smile_seal"], x)
            for key, y in (("lash", 24), ("lower", 39)):
                self.assertAlmostEqual(layers[eye[key]][1](x, y, pose)[1], target)

    def test_respects_painted_drawings_and_rebuilds(self):
        self.cfg["files"]["JoyL"] = "painted.png"
        self.cfg["inlays"] = [dict(layer="JoyR")]
        self.prepare()
        del self.cfg["inlays"]
        self.cfg["files"].clear()
        self.prepare(override=self.parts)
        self.prepare(partial=True)
        self.cfg["body"]["presplit"] = True
        self.prepare()
        self.cfg["body"].pop("presplit")
        (self.base/"split.txt").touch()
        self.prepare()
        self.assertEqual([e["smile_lash"] for e in self.face["eyes"].values()], ["JoyR","JoyL"])
        self.assertEqual(len(list(self.parts.glob("Joy*.png"))), 2)

    def test_rejects_a_short_guide_or_a_curve_between_two_lines(self):
        for lines in [[(21,30,29,30)], [(9,27,41,27),(9,35,41,35)]]:
            guide = Image.new("RGBA", self.size)
            for line in lines:
                ImageDraw.Draw(guide).line(line, "black")
            guide.save(self.parts/"JoyR.png")
            with self.assertRaisesRegex(ValueError, "single line"):
                self.prepare()

    def test_catches_a_lower_outline_attached_to_the_upper_lash(self):
        lash = Image.new("RGBA", self.size)
        ImageDraw.Draw(lash).line((11,24,11,52), "black", 3)
        lash.save(self.parts/"LashR.png")
        with self.assertRaisesRegex(ValueError, "separate the lower outline"):
            self.prepare()

    def test_flat_closed_ink_is_reported_only_next_to_shaded_lashes(self):
        before = deepcopy(self.cfg)
        self.assertCountEqual(smile_lids.flat_drawings(self.face,self.parts), ["L","R"])
        self.assertEqual(before, self.cfg)
        (self.parts/"JoyR.png").write_bytes((self.parts/"LashR.png").read_bytes())
        (self.parts/"LashL.png").write_bytes((self.parts/"JoyL.png").read_bytes())
        self.assertEqual(smile_lids.flat_drawings(self.face,self.parts), [])
