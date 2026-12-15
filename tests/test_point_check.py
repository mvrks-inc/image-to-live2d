"""Offline NolangBody schema, MOC binding, archive and Core probe regression tests."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
from unittest import TestCase, main
from unittest.mock import patch
from zipfile import ZipFile

import nolang
import point_check
from rigpack.binary import Project


def declaration():
    return dict(Eyes=["IrisL", "IrisR"], Arms=[
        dict(Params={"Reach": [-60, 60]}, Hand={"Selector": 1},
             Finger=dict(Mesh="Pointer", Root=[[0, 0.5], [1, 0.5]], Tip=[[2, 1]]))
    ])


def fixture(root):
    rig = Project(64, 64)
    part = rig.part("PartModel")
    rig.param("Reach", [-60, 0, 60], 0)
    rig.param("Selector", [0, 1], 0)
    for name in ("Pointer", "IrisL", "IrisR"):
        rig.mesh(name, -1, part, ["Selector"], [(0, 0), (4, 0), (2, 6)],
                 [(0, 0), (1, 0), (0.5, 1)], [0, 1, 2], lambda x, y, p: (x, y),
                 opacity=lambda p: p["Selector"])
    rig.save(root/"demo.moc3")
    (root/"demo.cdi3.json").write_bytes(nolang.formatted({"Parameters": []}))
    (root/"atlas.png").write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(4) + b"IHDR" + bytes(20) + b"IEND")
    return dict(Version=3, NolangSchemaVersion=1, NolangBody=declaration(),
                FileReferences=dict(Moc="demo.moc3", Textures=["atlas.png"],
                                    DisplayInfo="demo.cdi3.json", Motions={"Motion": []}))


class PointTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.model = fixture(self.root)
        self.moc = (self.root/"demo.moc3").read_bytes()

    def test_model_without_declaration(self):
        self.assertIsNone(point_check.validate({}, self.moc))
        self.assertFalse(point_check.validate(self.model, b"MOC3"+bytes(60)))
        self.assertTrue(point_check.validate(self.model, self.moc))

    def test_pointing_in_both_formats(self):
        body = declaration()
        self.assertIsNone(point_check.pointing({}))
        for model in (self.model, {"Pointing": body}, dict(self.model, Pointing=body)):
            self.assertEqual(point_check.pointing(model), body)
            self.assertTrue(point_check.validate_geometry(point_check.pointing(model), self.moc))
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            point_check.pointing(dict(self.model, Pointing={}))

    def test_conversion_checks_pointing_on_the_copy(self):
        path = self.root / "demo.model3.json"
        plain = dict(self.model)
        del plain["NolangSchemaVersion"]
        plain["Pointing"] = plain.pop("NolangBody")
        path.write_bytes(nolang.formatted(plain))
        dest = self.root / "video.zip"
        with redirect_stdout(io.StringIO()), patch.object(sys, "argv", ["nolang.py", str(path), "--convert", str(dest)]):
            self.assertEqual(nolang.main(), 0)
        with ZipFile(dest) as z:
            self.assertEqual(json.loads(z.read(path.name)), self.model)
            self.assertEqual(z.read("demo.moc3"), self.moc)
        self.assertEqual(json.loads(path.read_bytes()), plain)

    def test_geometry_checks_are_independent_of_format_metadata(self):
        point = self.model["NolangBody"]
        point["Title"] = "Point"
        self.assertTrue(point_check.validate_geometry(point, self.moc))
        with self.assertRaisesRegex(ValueError, "unknown items"):
            point_check.validate(self.model, self.moc)
        point["Arms"][0]["Finger"]["Tip"] = [[3, 1]]
        with self.assertRaisesRegex(ValueError, "vertex number"):
            point_check.validate_geometry(point, self.moc)

    def test_keys(self):
        point = self.model["NolangBody"]
        arm = point["Arms"][0]
        for obj in (point, arm, arm["Finger"]):
            with patch.dict(obj, Unknown=1), self.assertRaisesRegex(ValueError, "unknown items"):
                point_check.validate(self.model)
            for key in ([] if obj is point else obj.copy()):
                with patch.dict(obj), self.assertRaisesRegex(ValueError, "required"):
                    del obj[key]
                    point_check.validate(self.model)

    def test_unreadable_ref_tables_require_core_before_pack(self):
        path = self.root / "demo.model3.json"
        path.write_bytes(nolang.formatted(self.model))
        archive = self.root / "demo.zip"
        (self.root / "demo.moc3").write_bytes(b"MOC3" + bytes(60))
        with patch.object(sys, "argv", ["nolang.py", str(path), "--pack", str(archive)]):
            with self.assertRaisesRegex(ValueError, "Add --sdk"):
                nolang.main()
            self.assertFalse(archive.exists())

    def test_root_version_only(self):
        with patch.dict(self.model), self.assertRaisesRegex(ValueError, "NolangSchemaVersion"):
            del self.model["NolangSchemaVersion"]
            point_check.validate(self.model, self.moc)
        for version in (0, 2, None, "1", True):
            with patch.dict(self.model, NolangSchemaVersion=version), self.assertRaisesRegex(ValueError, "NolangSchemaVersion"):
                point_check.validate(self.model, self.moc)
        with patch.dict(self.model["NolangBody"], Version=1), self.assertRaisesRegex(ValueError, "unknown items"):
            point_check.validate(self.model, self.moc)

    def test_optional_parts(self):
        body = self.model["NolangBody"]
        for parts in ({"Eyes"}, {"Arms"}, set()):
            partial = {key: body[key] for key in parts}
            self.assertTrue(point_check.validate({"NolangSchemaVersion": 1, "NolangBody": partial}, self.moc))
            if "Arms" not in parts:
                result = point_check._measure(partial, "CANVAS\t64\t64\nMESH\tIrisL\t3\nMESH\tIrisR\t3\n")
                self.assertEqual(result["arms"], [])
        for bad in ({"Eyes": ["IrisL", "Missing"]}, {"Arms": [{}]}, {"Head": {}}, {"Eyes": None}, {"Arms": None}):
            with self.assertRaises(ValueError):
                point_check.validate({"NolangSchemaVersion": 1, "NolangBody": bad}, self.moc)

    def test_types_and_ranges(self):
        point = self.model["NolangBody"]
        arm = point["Arms"][0]
        finger = arm["Finger"]
        for obj, key, malformed in (
            (point, "Version", (1, True, 1.0, None, "1", 2)),
            (point, "Arms", ([], {}, [None])),
            (point, "Eyes", ([], ["IrisL"], ["IrisL", "IrisL"], ["IrisL", "Ghost"])),
            (arm, "Hand", ([], {"Reach": 0}, {"Selector": False}, {"Unknown": 1}, {"Selector": 2})),
            (arm, "Params", ({}, {"Unknown": [0, 1]}, {"Reach": [-61, 60]}, {"Reach": [1, 0]},
                              {"Reach": [0, True]}, {"Reach": [0, float("inf")]})),
            (finger, "Mesh", ("", "Ghost", "Pointer\n")),
            (finger, "Tip", ([], [1], [[3, 1]], [[-1, 1]], [[True, 1]], [[1, 0.5]],
                             [[1, -0.1], [2, 1.1]], [[1, True]], [[1, 0.5], [1, 0.5]], [[1, 0], [1, 1]], finger["Root"])),
        ):
            for value in malformed:
                with self.subTest(key=key, value=value), patch.dict(obj, {key: value}), self.assertRaises(ValueError):
                    point_check.validate(self.model, self.moc)
        with self.assertRaises(ValueError):
            point_check.validate(self.model, self.moc[:-200])

    def test_applied_hand_and_length(self):
        payload = ("CANVAS\t64\t64\nPARAM\tReach\t-60\t60\nPARAM\tSelector\t0\t1\n"
                   "MESH\tIrisL\t3\nMESH\tIrisR\t3\nMESH\tPointer\t3\nARM\t0\t1\n"
                   "V\t0\t0\t0\t0\nV\t4\t0\t1\t0\nV\t2\t6\t.5\t1\n")
        measured = point_check._measure(declaration(), payload)["arms"][0]
        self.assertEqual(measured["length"], 6)
        self.assertEqual(measured["root"], [2, 0])
        for changed in (payload.replace("ARM\t0\t1", "ARM\t0\t0"),
                        payload.replace("V\t2\t6", "V\t2\t0"),
                        payload.replace("MESH\tIrisL", "MESH\tUnknown")):
            with self.assertRaises(ValueError):
                point_check._measure(declaration(), changed)

    def test_round_trip(self):
        path = self.root/"model.model3.json"
        archive = self.root/"test.zip"
        path.write_bytes(nolang.formatted(self.model))
        with redirect_stdout(io.StringIO()), patch.object(sys, "argv", ["nolang.py", str(path), "--pack", str(archive)]):
            self.assertEqual(nolang.main(), 0)
        with ZipFile(archive) as z:
            self.assertEqual(json.loads(z.read(path.name)), self.model)
        self.model["NolangBody"]["Arms"][0]["Finger"]["Tip"] = [[3, 1]]
        path.write_bytes(nolang.formatted(self.model))
        with patch.object(sys, "argv", ["nolang.py", str(path)]), self.assertRaisesRegex(ValueError, "vertex number"):
            nolang.main()


class RecheckTolerance(TestCase):
    def test_last_bits_only(self):
        from produce import close
        saved = {'arms': [{'mesh': 'ArtMeshPointLIndex', 'tip_px': [195.69184809467154, 889.3858140429473],
                           'angle_error_deg': 2.674404560859471e-06}]}
        again = {'arms': [{'mesh': 'ArtMeshPointLIndex', 'tip_px': [195.6918480946715, 889.3858140429475],
                           'angle_error_deg': 2.6744046905735832e-06}]}
        self.assertTrue(close(saved, again))
        again['arms'][0]['tip_px'][1] += .01
        self.assertFalse(close(saved, again))
        self.assertFalse(close(saved, {'arms': []}))
        self.assertFalse(close({'mesh': 'A'}, {'mesh': 'B'}))


if __name__ == "__main__":
    main()

