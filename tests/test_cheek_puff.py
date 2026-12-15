"""Check independent cheek volume, contour attachments and neutral compatibility."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from build_avatar import bind, dump, main, prepare_eyes, read, register
from rigpack import cheek_puff
from test_sleeves import fixture as body_fixture
from test_turn import sheet


def fixture():
    cfg = sheet()
    face = cfg["features"]
    face.update(cheek_puff=True, blush="Rosy", shade={"left":"Shade"})
    for eye in face["eyes"].values():
        eye["top"] = [[x, y-5] for x, y in eye["corners"]]
    return cfg


class CheekPuffTests(TestCase):
    def test_face_only_has_no_implicit_controls(self):
        def encode(cfg):
            model, part, layers, _ = register(cfg, 200, 200, face_only=True)
            layout = {k:(0, 0, 8, 8, 10, 10, 0) for k in layers}
            bind(model, part, layers, layout, 512)
            self.assertFalse(set(cheek_puff.AXES) & {p.name for p in model.params})
            return model.encode()

        cfg = fixture()
        del cfg["features"]["cheek_puff"]
        original = encode(cfg)
        cfg["features"]["cheek_puff"] = False
        self.assertEqual(original, encode(cfg))

    def test_registration_and_attached_layers(self):
        model, _, layers, _ = register(fixture(), 200, 200, face_only=True)
        axes = {"ParamCheekPuffR", "ParamCheekPuffL"}
        params = [p for p in model.params if p.name in axes]
        self.assertEqual({p.name for p in params}, axes)
        self.assertTrue(all(p.keys == [0, 1] and p.default == 0 for p in params))
        self.assertEqual({k for k,v in layers.items() if axes.intersection(v[0])}, {"Skin", "Rosy", "Shade"})
        self.assertEqual(layers["Shade"][4], "Skin")
        self.assertEqual(layers["Rosy"][2]({"ParamCheek":.63}), .63)
        self.assertEqual(model.warps[layers["Skin"][-1]].name, "WarpViewContour")
        pose = dict(ParamCheekPuffR=1, ParamCheekPuffL=.35)
        for key in ("Rosy", "Shade"):
            self.assertEqual(layers[key][-1], layers["Skin"][-1])
            self.assertEqual(layers[key][1](62, 101, pose), layers["Skin"][1](62, 101, pose))

    def test_independent_sides_and_pinned_landmarks(self):
        move = cheek_puff.profile(fixture(), True)
        for x, direction, active, other in ((62, -1, "R", "L"), (138, 1, "L", "R")):
            pose = {"ParamCheekPuff"+active:1, "ParamCheekPuff"+other:0}
            u, v = move(x, 100, pose)
            self.assertGreater(direction*(u-x), 4)
            self.assertGreater(v, 100)
            self.assertEqual(move(200-x, 100, pose), (200-x, 100))
            for point in ((x, 70), (100, 100), (x, 120), (100, 120)):
                self.assertEqual(move(*point, pose), point)
            pose["ParamCheekPuff"+active] = .5
            self.assertAlmostEqual(move(x, 100, pose)[0], (x+u)/2)

    def test_no_inverted_triangles(self):
        move = cheek_puff.profile(fixture(), True)
        pose = dict.fromkeys(cheek_puff.AXES, 1)
        for y in range(85, 120):
            for x in range(50, 150):
                a, b, c, d = (move(x+i, y+j, pose) for i, j in ((0,0), (1,0), (0,1), (1,1)))
                for p, q, r in ((a,b,c), (d,c,b)):
                    area = (q[0]-p[0])*(r[1]-p[1]) - (q[1]-p[1])*(r[0]-p[0])
                    self.assertGreater(area, .25)

    def test_unsupported_inputs(self):
        for value in (1, [], "yes", None):
            cfg = fixture()
            cfg["features"]["cheek_puff"] = value
            with self.assertRaisesRegex(ValueError, "features.cheek_puff"):
                register(cfg, 200, 200, face_only=True)
        with self.assertRaisesRegex(ValueError, "features.cheek_puff"):
            register(fixture(), 200, 200)
        for path in ("features.skin", "features.eyes.R", "features.mouth.corners", "body.neck.jaw",
                     "body.portrait.views", "body.portrait.source.cheeks"):
            cfg = fixture()
            item = cfg
            keys = path.split(".")
            for key in keys[:-1]:
                item = item[key]
            del item[keys[-1]]
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "features.cheek_puff"):
                register(cfg, 200, 200, face_only=True)


class CheekDefaultsTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.parts = self.base / "parts"
        self.parts.mkdir()
        cfg = fixture()
        body = body_fixture()
        cfg["body"] = {**body["body"], **cfg["body"]}
        cfg["body"]["neck"].update(left=[80,130], base=[100,164], right=[120,130])
        cfg["body"]["sections"] = {"Neck": {"path":"M80 100H120V164H80Z"}}
        cfg["order"] = body["order"]
        self.cfg, self.face = cfg, cfg["features"]
        self.face.update(skin="FaceSkin", eye_effects=[])
        del self.face["cheek_puff"]

    def prepare(self, override=None, partial=False):
        prepare_eyes(self.cfg, self.base, self.parts, override, (320, 400), 512, partial)

    def test_split_only_saves_controls_without_touching_input(self):
        out = self.base / "split"
        path = self.base / "project.json"
        Image.new("RGBA", (320,400)).save(self.base / "source.png")
        self.cfg.update(source="source.png", files={"FaceSkin":"source.png"})
        dump(path, self.cfg)
        with patch("sys.argv", ["build_avatar.py", str(path), "--split-only", "--out", str(out)]), \
             patch("build_avatar.native"), patch("build_avatar.subprocess.run"):
            main()
        self.assertEqual(read(path), self.cfg)
        saved = read(out / "project.json")
        self.assertIs(saved["features"]["cheek_puff"], True)
        self.assertEqual(saved["features"]["eye_effects"], [])
        prepare_eyes(saved, out, self.parts, out / "parts", (320,400), 512)
        model, _, _, _ = register(saved, 320, 400)
        self.assertTrue(set(cheek_puff.AXES) <= {p.name for p in model.params})

    def test_skips_rebuilds_and_partial_rigs(self):
        self.prepare(override=self.parts)
        self.prepare(partial=True)
        for name in ("layout.json", "split.txt", "contract.json"):
            (self.base / name).touch()
            self.prepare()
            (self.base / name).unlink()
        self.cfg["body"]["presplit"] = True
        self.prepare()
        del self.cfg["body"]["presplit"], self.cfg["body"]["arms"]
        self.prepare()
        self.assertNotIn("cheek_puff", self.face)

    def test_explicit_choice_and_missing_measurements(self):
        self.face["cheek_puff"] = False
        self.prepare()
        self.assertIs(self.face["cheek_puff"], False)
        del self.face["cheek_puff"], self.cfg["body"]["portrait"]["source"]["cheeks"]
        self.prepare()
        self.assertNotIn("cheek_puff", self.face)
        self.face["cheek_puff"] = True
        self.prepare()
        with self.assertRaisesRegex(ValueError, "features.cheek_puff"):
            register(self.cfg, 320, 400)
