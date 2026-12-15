"""Offline static tests of the NoLang declarations, export and compatibility checks.

The in-memory fixtures only simulate the PNG and MOC headers. They are never
rendered or uploaded. Use audition.py to check an actual character's ZIP.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

import model_package
import nolang


def spec():
    return {"Label": {"ja": "ピース", "en": "Peace sign"}, "Description": "顔の横でピースを見せる。"}


def clip(tag):
    return {"Type": tag, "File": "body.motion3.json"}


def face(tag):
    return {"Name": "NOLANG_E_" + tag, "File": "face.exp3.json"}


def fixture():
    return {
        "Version": 3,
        "NolangSchemaVersion": 1,
        "NolangCustomMotions": {"custom_peace": {**spec(), "Role": "speaker"}},
        "NolangCustomExpressions": {
            "custom_shy": {"Label": {"ja": "照れ"}, "Description": "目を細める。"},
            "custom_shy_smile": {"Label": {"ja": "照れ笑い"}, "Description": "目を細めて笑う。"},
            "custom_wink": {"Label": {"ja": "ウィンク"}, "Description": "片目を閉じて開く。"},
        },
        "FileReferences": {
            "Moc": "test.moc3", "Textures": ["atlas.png"], "DisplayInfo": "test.cdi3.json",
            "Expressions": [face("happy_01"), face("custom_shy"), face("custom_shy_smile_02")],
            "Motions": {
                "Motion": [clip("wave"), clip("custom_peace")],
                "Expression": [{"Type": "custom_wink", "File": "wink.motion3.json"}],
            },
        },
    }


def curve(parameter):
    return {
        "Version": 3,
        "Meta": {"Duration": 1, "Fps": 30, "CurveCount": 1, "TotalSegmentCount": 1, "TotalPointCount": 2},
        "Curves": [{"Target": "Parameter", "Id": parameter, "Segments": [0, 0, 0, 1, 1]}],
    }


class CustomActions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest = self.root / "test.model3.json"
        self.model = fixture()
        self.refs = self.model["FileReferences"]
        self.actions = self.refs["Motions"]
        (self.root / "test.moc3").write_bytes(b"MOC3" + bytes(60))
        (self.root / "atlas.png").write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(4) + b"IHDR" + bytes(20) + b"IEND")
        for filename, value in (
            ("face.exp3.json", {"Parameters": [{"Id": "Brow", "Value": 1}]}),
            ("test.cdi3.json", {"Parameters": [{"Id": k} for k in ("Brow", "Arm", "Eye", "ParamMouthOpenY")]}),
            ("body.motion3.json", curve("Arm")),
            ("wink.motion3.json", curve("Eye")),
        ):
            (self.root / filename).write_bytes(nolang.formatted(value))

    def check(self, *options, source=None, status=0, tool=nolang):
        if source is None:
            self.manifest.write_bytes(model_package.formatted(self.model))
            source = self.manifest
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), patch.object(sys, "argv", [tool.__name__, str(source), *map(str, options)]):
            self.assertEqual(tool.main(), status)
        return stdout.getvalue()

    def standard_model(self):
        del self.model["NolangSchemaVersion"]
        for key in ("CustomExpressions", "CustomMotions"):
            self.model[key] = self.model.pop("Nolang" + key)
        for item, name in zip(self.refs["Expressions"], ("happy", "custom_shy", "custom_shy_smile_02")):
            item["Name"] = name

    def test_repacking_excludes_private_notes_and_keeps_standard_notices(self):
        self.standard_model()
        public = {"LICENSE", "Notice.txt", "credits.md"}
        private = {"license-key.txt", "credits-draft.md"}
        for name in public | private:
            (self.root / name).write_text("example")
        regular = self.root / "model.zip"
        video = self.root / "video.zip"
        log = self.check("--pack", regular, tool=model_package)
        self.check("--convert", video, source=regular)
        for path in (regular, video):
            with ZipFile(path) as z:
                self.assertFalse(private.intersection(z.namelist()))
                self.assertTrue(public.issubset(z.namelist()))
        for name in private:
            self.assertIn(name, log)

    def test_conversion_is_explicit_and_preserves_the_original(self):
        self.standard_model()
        regular = self.root / "character-model.zip"
        video = self.root / "character-nolang.zip"
        log = self.check("--pack", regular, "--motion", "wave", "--expression", "happy", tool=model_package)
        self.assertNotIn("nolang", log.lower())
        self.assertFalse(video.exists())
        original = regular.read_bytes()
        with self.assertRaisesRegex(ValueError, "NolangSchemaVersion"):
            self.check(source=regular)
        self.check("--convert", video, source=regular)
        self.check("--expression", "happy", "custom_shy_smile", "--motion", "custom_peace", source=video)
        with ZipFile(regular) as src, ZipFile(video) as dst:
            self.assertEqual(json.loads(src.read(self.manifest.name)), self.model)
            self.assertEqual(json.loads(dst.read(self.manifest.name)), fixture())
            self.assertEqual(set(src.namelist()), set(dst.namelist()))
            for name in src.namelist():
                if name != self.manifest.name:
                    self.assertEqual(src.read(name), dst.read(name))
        with self.assertRaisesRegex(ValueError, "existing output"):
            self.check("--convert", regular, source=regular)
        self.assertEqual(regular.read_bytes(), original)
        self.assertEqual(nolang.convert_model(fixture()), fixture())

    def test_conversion_rejects_collisions_and_limits_before_writing(self):
        self.standard_model()
        dest = self.root / "copy.zip"
        self.refs["Expressions"].append(face("happy_01"))
        with self.assertRaisesRegex(ValueError, "Duplicate expression name"):
            self.check("--convert", dest)
        self.refs["Expressions"].pop()
        self.model["CustomMotions"]["custom_peace"]["Description"] = "x" * 201
        self.check("--pack", self.root / "ordinary.zip", tool=model_package)
        with self.assertRaisesRegex(ValueError, "200"):
            self.check("--convert", dest)
        self.assertFalse(dest.exists())

    def test_plain_ids_and_optional_descriptions_are_converted_only_on_export(self):
        self.standard_model()
        self.model["CustomExpressions"] = {
            "shy": {"Label": {"ja": "照れ"}},
            "shy_smile": {"Label": {"ja": "照れ笑い"}, "Description": "目を細めて笑う。"},
            "wink": {"Label": {"fr": "Clin d’œil"}},
        }
        self.model["CustomMotions"] = {
            "peace": {"Label": {"ja": "ピース", "en": "Peace sign"}, "Role": "speaker"},
            "custom_reply": {"Label": {"ja": "相づち"}},
        }
        self.refs["Expressions"][1]["Name"] = "shy"
        self.refs["Expressions"][2]["Name"] = "shy_smile_02"
        self.actions["Expression"][0]["Type"] = "wink"
        self.actions["Motion"] = [clip("wave"), clip("peace"), clip("custom_reply"),
                                  {"Tag": "peace", "File": "body.motion3.json"}]
        original = json.dumps(self.model)
        expected = nolang.convert_model(self.model)
        self.assertEqual(json.dumps(self.model), original)
        regular, video = self.root / "model.zip", self.root / "video.zip"
        self.check("--pack", regular, "--expression", "shy", "--motion", "peace", tool=model_package)
        self.check("--convert", video, source=regular)
        self.check("--expression", "custom_shy", "custom_shy_smile", "custom_wink",
                   "--motion", "custom_peace", "custom_reply", source=video)
        with ZipFile(regular) as src, ZipFile(video) as dst:
            self.assertEqual(json.loads(src.read(self.manifest.name)), self.model)
            self.assertEqual(json.loads(dst.read(self.manifest.name)), expected)
        faces = expected["NolangCustomExpressions"]
        actions = expected["NolangCustomMotions"]
        self.assertEqual(faces["custom_shy"]["Description"], "照れ")
        self.assertEqual(faces["custom_shy_smile"]["Description"], "目を細めて笑う。")
        self.assertEqual(faces["custom_wink"]["Description"], "Clin d’œil")
        self.assertEqual(actions["custom_peace"]["Description"], "Peace sign")
        self.assertEqual(actions["custom_peace"]["Role"], "speaker")
        self.assertEqual(actions["custom_reply"]["Description"], "相づち")
        self.assertEqual(expected["FileReferences"]["Expressions"], fixture()["FileReferences"]["Expressions"])
        self.assertEqual(expected["FileReferences"]["Motions"]["Motion"][-1]["Tag"], "custom_peace")

    def test_export_rejects_id_collisions_before_writing(self):
        self.standard_model()
        dest = self.root / "copy.zip"
        for key, tag in (("CustomExpressions", "shy"), ("CustomMotions", "peace")):
            with self.subTest(key=key):
                self.model[key][tag] = spec()
                with self.assertRaisesRegex(ValueError, f"{tag} and custom_{tag}"):
                    self.check("--convert", dest)
                self.assertFalse(dest.exists())
                del self.model[key][tag]

    def test_compatibility_check_requires_prefixed_ids_and_descriptions(self):
        self.model["NolangCustomMotions"] = {"peace": spec()}
        with self.assertRaisesRegex(ValueError, "custom_"):
            self.check()
        self.model["NolangCustomMotions"] = {"custom_peace": {"Label": {"ja": "ピース"}}}
        with self.assertRaisesRegex(ValueError, "Description"):
            self.check()

    def test_general_package_checks_assets_independently_of_service_tags(self):
        self.standard_model()
        del self.refs["DisplayInfo"]
        self.actions["Motion"][0].pop("Type")
        self.actions["TapBody"] = [self.actions["Motion"].pop()]
        self.refs["Expressions"][0]["Name"] = "笑顔"
        dest = self.root / "packed.zip"
        stage = self.root / "stage"
        self.check("--pack", dest, "--motion", "Motion/body", "--expression", "笑顔", tool=model_package)
        self.check("--stage", stage, source=dest, tool=model_package)
        self.assertEqual(json.loads((stage / self.manifest.name).read_bytes()), self.model)
        self.refs["Expressions"][0]["File"] = "../outside.json"
        with self.assertRaisesRegex(ValueError, "outside"):
            self.check(tool=model_package)
        self.refs["Expressions"][0]["File"] = "face.exp3.json"
        (self.root / "body.motion3.json").write_bytes(model_package.formatted(
            {**curve("Arm"), "Curves": []}))
        with self.assertRaisesRegex(ValueError, "CurveCount"):
            self.check(tool=model_package)

    def test_outer_zip_points_to_the_model(self):
        outer = self.root / "delivery.zip"
        with ZipFile(outer, "w") as archive:
            for name in ("demo-source.zip", "demo-previews.zip", "demo-model.zip"):
                archive.writestr(name, b"")
        with self.assertRaises(ValueError) as error:
            self.check(source=outer)
        self.assertIn("demo-model.zip", str(error.exception))
        self.assertNotIn("demo-source.zip", str(error.exception))
        self.assertNotIn("demo-previews.zip", str(error.exception))

    def test_round_trip_and_animated_face_channel(self):
        dest = self.root / "packed.zip"
        self.actions["Motion"].append(clip("custom_peace"))
        self.check("--pack", dest)
        with ZipFile(dest) as archive:
            self.assertIn("wink.motion3.json", archive.namelist())
            self.assertEqual(json.loads(archive.read(self.manifest.name)), self.model)
        output = self.check("--motion", "wave", "custom_peace", "--expression", "happy", "custom_shy",
                            "custom_shy_smile", "custom_wink", source=dest)
        self.assertIn("share a tag", output)
        self.assertNotIn("IDs shared by expressions and motions", output)
        with self.assertRaisesRegex(ValueError, "Required motion tags are missing"):
            self.check("--motion", "custom_wink", source=dest)
        self.actions["Expression"][0]["File"] = "body.motion3.json"
        self.assertIn("IDs shared by expressions and motions", self.check())

    def test_expression_id_boundary(self):
        ids = ["custom_eye", "custom_eye_l"]
        for name, expected in (("custom_eye_l_2", "custom_eye_l"), ("custom_eye_left", "custom_eye"),
                               ("custom_eyes", "custom_eyes"), ("happy_02", "happy")):
            self.assertEqual(nolang.expression_tag("NOLANG_E_" + name, ids), expected)
        self.assertEqual(nolang.expression_tag("NOLANG_P_face", ids), "")

    def test_mismatch_and_unregistered(self):
        for key in ("NolangCustomExpressions", "NolangCustomMotions"):
            saved = self.model.pop(key)
            with self.assertRaisesRegex(ValueError, "undeclared"):
                self.check()
            self.model[key] = saved
            saved["custom_unused"] = spec()
            with self.assertRaisesRegex(ValueError, "unused"):
                self.check()
            del saved["custom_unused"]
        self.actions["Motion"].append(clip("peace"))
        with self.assertRaisesRegex(ValueError, "unknown"):
            self.check()

    def test_id_and_count_limits(self):
        for val in ("custom_", "custom_a_", "custom__a", "custom_a__b", "custom_A", "custom_短",
                    "custom_a-b", "custom_a\n", "custom_" + "x"*58, "wave", None):
            self.assertFalse(nolang.is_custom_id(val))
        self.assertTrue(nolang.is_custom_id("custom_" + "x"*57))
        for key in ("NolangCustomExpressions", "NolangCustomMotions"):
            self.model[key] = {"custom_k_" + str(i): spec() for i in range(32)}
            self.assertEqual(len(nolang.custom_declarations(self.model, motion=key.endswith("Motions"))), 32)
            self.model[key]["custom_one_more"] = spec()
            with self.assertRaisesRegex(ValueError, "32"):
                self.check()
            self.model[key] = fixture()[key]

    def test_declaration_types(self):
        for field, bad in (("Label", [None, "", {}, {"ja": "  "}, {"ja": 1}, {"en": "x"*41}, {"ja": "a\tb"}]),
                           ("Description", [None, "   ", [], "x"*201, "a\nb", "a\x85b"]),
                           ("Role", ["", None, "SPEAKER", "both", [], 0]),
                           ("Unknown", ["test"])):
            for value in bad:
                with self.subTest(field=field, bad=value):
                    self.model["NolangCustomMotions"]["custom_peace"] = {**spec(), field: value}
                    with self.assertRaises(ValueError):
                        self.check()
        for role in ("speaker", "listener", "any", None):
            entry = {"Label": {"ja": "あ"*40}, "Description": "い"*200}
            if role is not None:
                entry["Role"] = role
            self.model["NolangCustomMotions"]["custom_peace"] = entry
            self.check()
        self.model["NolangCustomExpressions"]["custom_shy"]["Role"] = "any"
        with self.assertRaisesRegex(ValueError, "Role"):
            self.check()

    def test_animated_type_is_required(self):
        self.actions["Expression"][0]["Tag"] = self.actions["Expression"][0].pop("Type")
        with self.assertRaisesRegex(ValueError, "moving expression"):
            self.check()

    def test_type_fallback(self):
        item = self.actions["Motion"][1]
        item["Tag"] = item.pop("Type")
        self.check("--motion", "custom_peace")
        item["Type"] = None
        self.check("--motion", "custom_peace")
        item["Type"] = ""
        with self.assertRaisesRegex(ValueError, "Missing"):
            self.check()

    def test_legacy_conversion(self):
        del self.model["NolangSchemaVersion"]
        self.actions.pop("Motion")
        self.actions.pop("Expression")
        self.actions.update(Emotion=[clip("excited")], Gesture=[clip("wave")])
        self.refs["Expressions"] = [face("happy_01")]
        for key in ("NolangCustomExpressions", "NolangCustomMotions"):
            with self.assertRaisesRegex(ValueError, "NolangSchemaVersion"):
                self.check()
            del self.model[key]
        self.actions["Gesture"].append(clip("custom_peace"))
        with self.assertRaisesRegex(ValueError, "undeclared"):
            self.check("--pack", self.root / "invalid.zip", "--v1")
        self.actions["Gesture"].pop()
        self.check("--motion", "excited", "wave", "--expression", "happy")
        dest = self.root / "v1.zip"
        self.check("--pack", dest, "--v1")
        with ZipFile(dest) as archive:
            new = json.loads(archive.read(self.manifest.name))
            self.assertEqual(new["NolangSchemaVersion"], 1)
            self.assertEqual(new["FileReferences"]["Motions"], {"Motion": [clip("excited"), clip("wave")]})
        self.assertIn("v1", self.check(source=dest))

    def test_unicode_escapes(self):
        self.manifest.write_text(json.dumps(self.model, indent=2), encoding="utf-8")
        self.assertIn("needs formatting", self.check(source=self.manifest, status=2))
        dest = self.root / "unicode.zip"
        self.check("--pack", dest, source=self.manifest)
        self.check(source=dest)
        with ZipFile(dest) as archive:
            data = archive.read(self.manifest.name)
            self.assertIn("ピース".encode(), data)
            self.assertEqual(json.loads(data), self.model)
        self.assertFalse(nolang.needs_format(json.dumps({"s": r"\u1234"})))


if __name__ == "__main__":
    unittest.main()
