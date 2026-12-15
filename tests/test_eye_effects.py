"""Check optional eye artwork and bindings on synthetic split eyes."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image, ImageChops, ImageDraw

from build_avatar import register
from rigpack import eye_effects, features, turn
from test_turn import Probe, sheet


def fixture():
    eyes = {}
    for side, x in (("R", 25), ("L", 75)):
        eyes[side] = dict(white="White"+side, iris="Iris"+side, pupil="Pupil"+side,
            glint="Glint"+side, lash="Lash"+side, lower="Lower"+side,
            corners=[[x-16, 31], [x+16, 31]], iris_center=[x, 31],
            top=[[x-16, 24], [x+16, 24]], bottom=[[x-16, 39], [x+16, 39]])
    face = dict(eyes=eyes, eye_effects=["dull", "star", "tears"],
                mouth=dict(open="Open", closed="Closed", corners=[[44, 67], [56, 67]]))
    return dict(order=["@face"], features=face,
                body=dict(head=[50, 50, 100, 100], shoulder=[50, 100], waist=[50, 200]))


def paint_eyes(face, parts, size=(100, 90)):
    for eye in face["eyes"].values():
        x, y = eye["iris_center"]
        for key, r in (("iris", 10), ("pupil", 4)):
            image = Image.new("RGBA", size)
            draw = ImageDraw.Draw(image)
            draw.ellipse((x-r, y-r, x+r, y+r), fill=(35, 74, 118, 255))
            draw.point((x, y), fill="white")
            image.save(parts / (eye[key]+".png"))


class EyeEffectsTests(TestCase):
    def test_explicit_selection(self):
        cfg = fixture()
        face = cfg["features"]
        del face["eye_effects"]
        plain, _, base, _ = register(cfg, 100, 200)
        self.assertEqual(features.source_hidden(face), {"Closed"})
        for effect, name, label, stems in (
            ("dull", "ParamEyeDull", "ハイライト消し", ["DullIris", "DullPupil"]),
            ("star", "ParamEyeStar", "星目", ["EyeStar"]),
            ("tears", "ParamTears", "涙目", ["Tears"]),
        ):
            cfg = fixture()
            cfg["features"]["eye_effects"] = [effect]
            model, _, layers, _ = register(cfg, 100, 200)
            new = set(layers) - set(base)
            self.assertEqual(new, {stem+s for stem in stems for s in "LR"})
            self.assertEqual(features.source_hidden(cfg["features"]), new | {"Closed"})
            params = {p.name: p for p in model.params}
            self.assertEqual(set(params) - {p.name for p in plain.params}, {name})
            self.assertEqual((params[name].default, params[name].keys, params[name].label),
                             (0, [0, 1], label))
            for key in new:
                self.assertEqual(model.mapping[key], "PartEyes")
                self.assertEqual(layers[key][2]({p.name:p.default for p in model.params}), 0)

    def test_invalid_selection_and_missing_parts(self):
        for selection in ("star", ["star", "star"], ["other"], [{}]):
            face = fixture()["features"]
            face["eye_effects"] = selection
            with self.assertRaises(ValueError):
                eye_effects.configure(face)
        for name in ("glint", "pupil", "lower", "bottom"):
            face = fixture()["features"]
            del face["eyes"]["L"][name]
            with self.assertRaisesRegex(ValueError, name):
                eye_effects.configure(face)
        cfg = fixture()
        cfg["features"]["eyes"]["R"]["star"] = "IrisR"
        with self.assertRaisesRegex(ValueError, "duplicates"):
            register(cfg, 100, 200)

    def test_gaze_masks_and_blinks(self):
        model, _, layers, _ = register(fixture(), 100, 200)
        p = {axis.name:axis.default for axis in model.params}
        p.update(ParamEyeBallX=.62, ParamEyeBallY=-.4, ParamIrisScale=.5, ParamPupilSize=-.17)
        for overlay, original in (("DullIrisR", "IrisR"), ("DullPupilR", "PupilR"), ("EyeStarR", "IrisR")):
            ids, move, _, _, mask, parent = layers[overlay]
            self.assertEqual(mask, "WhiteR")
            self.assertEqual(parent, layers[original][-1])
            self.assertEqual(move(28, 34, {k:p[k] for k in ids}), layers[original][1](28, 34, p))
        for dull, star in ((0, 0), (0, 1), (1, 0)):
            p.update(ParamEyeDull=dull, ParamEyeStar=star, ParamEyeROpen=0, ParamTears=1)
            for stem, value in (("Glint", 1-dull-star), ("Pupil", 1-dull-star),
                                ("DullIris", dull), ("DullPupil", dull), ("EyeStar", star), ("Tears", 1)):
                for side, expected in (("R", 0), ("L", value)):
                    ids, _, opacity, *_ = layers[stem+side]
                    self.assertEqual(opacity({k:p[k] for k in ids}), expected)

    def test_pool_attaches_to_lower_lid(self):
        model, _, layers, _ = register(fixture(), 100, 200)
        p = {axis.name:axis.default for axis in model.params}
        p.update(ParamEyeROpen=.5, ParamEyeRLower=.4, ParamEyeRSmile=.6, ParamTears=.8)
        ids, move, opacity, *_ = layers["TearsR"]
        subset = {k:p[k] for k in ids}
        self.assertAlmostEqual(opacity(subset), .4)
        self.assertEqual(move(21, 39, subset), layers["LowerR"][1](21, 39, p))
        self.assertGreater(move(21, 44, subset)[1], move(21, 44, dict(subset, ParamTears=.1))[1])

    def test_turn_parents(self):
        cfg = sheet()
        cfg["features"]["eye_effects"] = ["dull", "star", "tears"]
        for side, eye in cfg["features"]["eyes"].items():
            eye.update(pupil="Pupil"+side, glint="Glint"+side, lower="Lower"+side,
                       top=[[x, 64] for x, _ in eye["corners"]], bottom=[[x, 76] for x, _ in eye["corners"]])
        eye_effects.configure(cfg["features"])
        _, parents = turn.install(Probe(), 0, cfg, 0, {})
        for eye in cfg["features"]["eyes"].values():
            for name in ("dull_iris", "dull_pupil", "star"):
                self.assertEqual(parents[eye[name]], parents[eye["iris"]])
            self.assertEqual(parents[eye["tears"]], parents[eye["lower"]])

    def test_material_fitting_and_reuse(self):
        face = fixture()["features"]
        face["eyes"]["L"]["star"] = "CustomStar"
        with TemporaryDirectory() as folder:
            parts = Path(folder)
            paint_eyes(face, parts)
            image = Image.new("RGBA", (100, 90), (25, 26, 27, 255))
            image.save(parts / "CustomStar.png")
            eye_effects.prepare(face, parts)
            eye_effects.prepare(face, parts)
            with Image.open(parts / "CustomStar.png") as reused:
                self.assertEqual(reused.tobytes(), image.tobytes())
            with Image.open(parts / "IrisR.png") as iris:
                alpha = iris.getchannel("A")
            with Image.open(parts / "DullIrisR.png") as matte:
                self.assertEqual(matte.getchannel("A").tobytes(), alpha.tobytes())
            with Image.open(parts / "DullPupilR.png") as pupil:
                self.assertEqual(pupil.getpixel((25, 31)), pupil.getpixel((25, 32)))
            with Image.open(parts / "EyeStarR.png") as star:
                self.assertIsNone(ImageChops.subtract(star.getchannel("A"), alpha).getbbox())
                self.assertGreater(star.getpixel((25, 31))[3], 230)
            with Image.open(parts / "TearsR.png") as tears:
                left, top, right, bottom = tears.getbbox()
                self.assertTrue(9 <= left < 25 < right <= 41 and top < 39 < bottom)
            out = parts / "output"
            out.mkdir()
            eye_effects.prepare(face, out, override=parts)
            self.assertEqual(list(out.iterdir()), [])
