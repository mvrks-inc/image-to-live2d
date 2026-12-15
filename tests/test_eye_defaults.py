"""Automatic eye art on fresh whole-body builds and stable layer lists on rebuilds."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image

from build_avatar import bind, dump, prepare_eyes, read, register
from rigpack import features, rebind, whole
from test_eye_effects import fixture, paint_eyes
from test_sleeves import fixture as body_fixture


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

    def test_no_implicit_layers_on_rebuilds_or_partial_models(self):
        prior = deepcopy(self.face)
        before = set(self.parts.iterdir())
        self.prepare(override=self.parts)
        self.prepare(partial=True)
        for marker in ("split.txt", "layout.json", "contract.json"):
            (self.base / marker).touch()
            self.prepare()
            (self.base / marker).unlink()
        body = self.cfg["body"]
        body["presplit"] = True
        self.prepare()
        del body["presplit"], body["arms"]
        self.prepare()
        self.assertEqual(prior, self.face)
        self.assertEqual(before, set(self.parts.iterdir()))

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
        self.assertEqual(self.face, prior)
