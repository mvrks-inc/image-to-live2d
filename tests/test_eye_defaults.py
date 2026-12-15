"""Automatic eye art on fresh whole-body builds and stable layer lists on rebuilds."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image

from build_avatar import bind, dump, prepare_eyes, read, register
from face_review import preview_poses, smile_comparison, write as write_face_review
from rigpack import features, rebind, whole
from test_eye_effects import fixture, paint_eyes
from test_sleeves import fixture as body_fixture
from test_turn import sheet


class EyeDefaultsTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.parts = self.base / "parts"
        self.parts.mkdir()
        self.size = (320, 400)
        self.cfg = body_fixture()
        self.face = self.cfg["features"]
        self.face.update(skin="FaceSkin", eyes=fixture()["features"]["eyes"])
        paint_eyes(self.face, self.parts, self.size)

    def prepare(self, override=None, atlas=512, partial=False):
        prepare_eyes(self.cfg, self.base, self.parts, override, self.size, atlas, partial)

    def test_saved_controls_and_rebind(self):
        whole.stage(self.cfg)
        saved = dict(self.cfg, source="source.png")
        self.prepare()
        self.assertEqual(self.face["eye_effects"], ["dull", "star", "tears"])
        self.assertEqual(self.face["eye_shadow"], "EyeShadow")
        hidden = features.source_hidden(self.face) - {"Closed"}
        self.assertEqual(len(hidden), 9)
        self.assertTrue(all((self.parts / (key+".png")).is_file() for key in hidden))
        model, part, layers, _ = register(self.cfg, *self.size)
        p = {axis.name:axis.default for axis in model.params}
        self.assertTrue({"ParamEyeShadow", "ParamEyeDull", "ParamEyeStar", "ParamTears"} <= p.keys())
        self.assertTrue(all(layers[key][2](p) == 0 for key in hidden))
        self.assertEqual(layers["EyeShadow"][4], "FaceSkin")
        layout = {key:(0, 0, 4, 4, 8, 8, 0) for key in layers}
        bind(model, part, layers, layout, 512)
        source = self.base / "project.json"
        dump(source, saved)
        Image.new("RGBA", self.size).save(self.base / "source.png")
        original = self.base / "original.moc3"
        model.save(original)
        rebind.verified(self.base, original, read(source), layout, 512)

    def test_high_resolution_shadow(self):
        cfg = fixture()
        cfg["features"] = dict(skin="Skin", eye_shadow="Shadow", mouth=self.face["mouth"])
        model, part, layers, _ = register(cfg, 2048, 4096)
        layout = {key:(0, 0, 4, 4, 8, 8, 0) for key in layers}
        layout["Shadow"] = (0, 0, 1800, 1120, 16, 16, 0)
        bind(model, part, layers, layout, 2048)
        mesh = next(m for m in model.meshes if m.name == "ArtMeshShadow")
        self.assertLess(mesh.nv, 32768)
        self.assertEqual(mesh.nm, 1)

    def test_smile_keeps_the_upper_arc_and_closes_on_the_drawn_lashes(self):
        whole.stage(self.cfg)
        for side, eye in self.face["eyes"].items():
            eye.update(crease="Crease"+side, smile_lash="Joy"+side)
        self.prepare()
        model, _, layers, poses = register(self.cfg, *self.size)
        neutral = {axis.name:axis.default for axis in model.params}
        smile = dict(neutral, **poses["happy"])
        self.assertEqual(neutral["ParamSmileLift"], 0)
        self.assertEqual(smile["ParamSmileLift"], 1)
        for tag, pose in poses.items():
            if tag != "happy":
                self.assertNotIn("ParamSmileLift", pose)
        for side, x in (("L",75), ("R",25)):
            opened = "ParamEye"+side+"Open"
            self.assertNotIn(opened, poses["happy"])
            def point(layer, y, pose):
                ids, move = layers[layer+side][:2]
                return move(x, y, {k:pose[k] for k in ids})[1]
            for layer, y in (("Lash",24), ("White",24), ("Crease",21)):
                self.assertAlmostEqual(point(layer, y, smile), y)
            rim = point("Lower", 39, smile)
            self.assertLess(rim, 39)
            self.assertGreater(rim-24, .75*(39-24))
            self.assertAlmostEqual(rim, point("White", 39, smile))
            self.assertAlmostEqual(rim, point("Tears", 39, smile))
            closed = dict(smile, **{opened:0})
            self.assertEqual(layers["Joy"+side][2](closed), 1)
            self.assertEqual(layers["Lash"+side][2](closed), 0)
            self.assertEqual(layers["White"+side][2](closed), 0)
            self.assertAlmostEqual(point("Lash", 24, closed), point("Lower", 39, closed))
            half = dict(smile, **{opened:.5})
            self.assertAlmostEqual(point("Lower", 39, half)-point("Lash", 24, half), (rim-24)/2)

    def test_smile_respects_lid_measurements_and_opt_out(self):
        whole.stage(self.cfg)
        self.face["smile_lift"] = False
        self.prepare()
        model, _, _, poses = register(self.cfg, *self.size)
        self.assertNotIn("ParamSmileLift", {axis.name for axis in model.params})
        self.assertNotIn("ParamSmileLift", poses["happy"])
        self.face["smile_lift"] = True
        self.face["expression_guide"] = dict(neutral=dict(eye_width=32, lid=[15,0]),
                                               poses=dict(happy=dict(lid=[13,0])))
        model, _, layers, poses = register(self.cfg, *self.size)
        self.assertNotIn("ParamSmileLift", poses["happy"])
        p = {axis.name:axis.default for axis in model.params}
        p.update(poses["happy"])
        self.assertAlmostEqual(layers["LowerR"][1](25,39,p)[1]-layers["LashR"][1](25,24,p)[1], 13)

    def test_preserve_explicit_selection(self):
        self.face["eye_effects"] = []
        self.prepare()
        self.assertEqual(features.source_hidden(self.face), {"Closed"})
        self.face["eye_effects"] = ["star"]
        self.prepare()
        self.assertEqual(features.source_hidden(self.face), {"Closed", "EyeStarL", "EyeStarR"})
        del self.face["eye_effects"]
        self.face["eye_shadow"] = "Shade"
        self.prepare()
        self.assertEqual(features.source_hidden(self.face), {"Closed", "Shade"})

    def test_preview_requires_the_unmodified_smile_and_a_separate_blink(self):
        neutral = dict(expression=None, file="front.png", set={})
        self.assertEqual(smile_comparison([neutral]), [])
        for name in ("happy", "NOLANG_E_happy_01"):
            held = dict(expression=name, file="held.png", set={})
            blink = dict(expression=name, file="blink.png",
                         set=dict(ParamEyeLOpen=0, ParamEyeROpen=0, ParamMouthOpenY=1))
            panels = smile_comparison([blink, neutral, held])
            self.assertEqual([file for file, _ in panels], ["front.png", "held.png", "blink.png"])
            alias = "happy" if name != "happy" else "NOLANG_E_happy_01"
            other = dict(blink, expression=alias, file="other.png")
            self.assertEqual(smile_comparison([neutral, held, other, blink]), panels)
            for poses in ([neutral, blink], [neutral, held], [neutral, held, other],
                          [neutral, blink, dict(held, set={"ParamMouthOpenY":.7})]):
                with self.assertRaisesRegex(ValueError, "happy without overrides"):
                    smile_comparison(poses)

    def test_smiling_winks_keep_the_neutral_blinks_and_match_the_selected_smile(self):
        refs = dict(Expressions=[dict(Name="sad"), dict(Name="NOLANG_P_tint")])
        self.assertEqual(len(list(preview_poses(refs))), 20)
        for name in ("NOLANG_E_happy_01", "happy"):
            refs["Expressions"].insert(0, dict(Name=name))
            poses = [dict(file=f, expression=e, set=p) for f,e,p in preview_poses(refs)]
            self.assertEqual(len(list(preview_poses(refs, level_only=True))), 3)
            self.assertEqual(poses[-2]["expression"], name)
            self.assertEqual(poses[-1]["expression"], name)
            self.assertEqual(poses[-2]["set"], dict(ParamEyeLOpen=0, ParamEyeROpen=1))
            self.assertEqual(poses[-1]["set"], dict(ParamEyeLOpen=1, ParamEyeROpen=0))
            self.assertEqual([p["expression"] for p in poses[-11:-9]], [None, None])
            self.assertEqual([f for f,_ in smile_comparison(poses)][-3:],
                             ["detail/4.png", "detail/10.png", "detail/11.png"])
            with self.assertRaisesRegex(ValueError, "both sides"):
                smile_comparison(poses[:-1])

        cfg = dict(sheet(), source="source.png")
        dump(self.base/"project.json", cfg)
        dump(self.base/"render.json", dict(poses=poses))
        image = Image.new("RGB", (200,200))
        image.save(self.base/"source.png")
        for pose in poses:
            path = self.base/pose["file"]
            path.parent.mkdir(exist_ok=True)
            image.save(path)
        write_face_review(self.base, self.base/"project.json")
        html = (self.base/"compare.html").read_text()
        for i in (10, 11):
            self.assertEqual(html.count(f'<image href="detail/{i}.png"'), 2)

    def test_no_implicit_layers_on_rebuilds_or_partial_models(self):
        prior = deepcopy(self.face)
        before = set(self.parts.iterdir())
        self.prepare(partial=True)
        self.prepare(partial=True, override=self.parts)
        for marker in ("split.txt", "layout.json", "contract.json"):
            (self.base / marker).touch()
            self.prepare()
            self.prepare(override=self.parts)
            (self.base / marker).unlink()
        del self.cfg["body"]["arms"]
        self.prepare()
        self.assertEqual(prior, self.face)
        self.assertEqual(before, set(self.parts.iterdir()))

    def test_smile_uses_precut_lids_without_adding_artwork(self):
        prior = deepcopy(self.face)
        before = set(self.parts.iterdir())
        for presplit, override in ((False,self.parts), (True,None), (True,self.parts)):
            self.cfg["body"]["presplit"] = presplit
            self.prepare(override=override)
            self.assertIs(self.face.pop("smile_lift"), True)
            self.assertEqual(prior, self.face)
            self.assertEqual(before, set(self.parts.iterdir()))

    def test_face_only_smile_with_and_without_precut_artwork(self):
        for override in (None, self.parts):
            cfg = sheet()
            face = cfg["features"]
            for side, eye in face["eyes"].items():
                eye.update(top=[[x,64] for x,_ in eye["corners"]], lower="Lower"+side,
                           bottom=[[x,76] for x,_ in eye["corners"]])
            prior = deepcopy(face)
            prepare_eyes(cfg, self.base, self.parts, override, (200,200), 512, face_only=True)
            self.assertEqual(face, dict(prior, smile_lift=True))
            _, _, layers, poses = register(cfg, 200, 200, face_only=True)
            self.assertEqual(poses["happy"]["ParamSmileLift"], 1)
            self.assertIn("ParamSmileLift", layers["TopR"][0])
            self.assertNotIn("ParamSmileLift", layers["IR"][0])

    def test_bilateral_requirements(self):
        eyes = self.face["eyes"]
        left = eyes.pop("L")
        self.prepare()
        self.assertNotIn("eye_effects", self.face)
        eyes["L"] = {"open":"OpenL", "closed":"ClosedL"}
        self.prepare()
        self.assertNotIn("eye_effects", self.face)
        eyes["L"] = left
        del left["glint"], left["bottom"], left["lower"]
        self.prepare()
        self.assertEqual(self.face["eye_effects"], ["star"])
        self.assertNotIn("eye_shadow", self.face)

    def test_no_partial_or_conflicting_artwork(self):
        prior = deepcopy(self.face)
        before = set(self.parts.iterdir())
        with self.assertWarnsRegex(UserWarning, "atlas"):
            self.prepare(atlas=64)
        self.assertEqual(set(self.parts.iterdir()), before)
        existing = self.parts / "eyeshadow.png"
        existing.write_bytes(b"original")
        with self.assertWarnsRegex(UserWarning, "name"):
            self.prepare()
        self.assertEqual(existing.read_bytes(), b"original")
        self.assertEqual(set(self.parts.iterdir()), before | {existing})
        self.assertEqual(self.face, dict(prior, smile_lift=True))
