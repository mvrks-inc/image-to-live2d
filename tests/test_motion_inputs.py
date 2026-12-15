"""Motion authoring checks the supplied parameter IDs and expression controls."""
from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from make_motion import make_motion


class MotionInputs(TestCase):
    def test_model_without_display_info_uses_probed_ranges(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = root/"item.model3.json"
            model.write_text(json.dumps({"FileReferences": {}}))
            rig = root/"rig.json"
            rig.write_text(json.dumps({"parameters": [{"id": "Turn", "minimum": -1, "maximum": 1}]}))
            spec = {"poses": [{"t": 0, "Turn": 0}, {"t": 1, "Turn": 1}]}
            self.assertEqual(make_motion(model, spec, rig)["Curves"][0]["Id"], "Turn")
            with self.assertRaisesRegex(ValueError, "--rig"):
                make_motion(model, spec, None)
            spec["poses"][1]["Turn"] = 2
            with self.assertRaisesRegex(ValueError, "outside"):
                make_motion(model, spec, rig)

    def test_conflict_warnings_cover_ordinary_and_fixed_expressions(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = root/"item.model3.json"
            expressions = []
            params = ["ParamCheek", "ParamBrowY"]
            for name, parameter in zip(["smile", "NOLANG_P_tint"], params):
                path = root/(name + ".exp3.json")
                path.write_text(json.dumps({"Parameters": [{"Id": parameter, "Value": 1}]}))
                expressions.append({"Name": name, "File": path.name})
            cdi = root/"item.cdi3.json"
            cdi.write_text(json.dumps({"Parameters": [{"Id": p} for p in params]}))
            model.write_text(json.dumps({"FileReferences": {"DisplayInfo": cdi.name, "Expressions": expressions}}))
            poses = [{"t": t, "ParamCheek": t, "ParamBrowY": t} for t in (0, 1)]
            with redirect_stderr(StringIO()) as warning:
                make_motion(model, {"poses": poses}, None)
            for parameter in params:
                self.assertIn(f"{parameter} overlaps", warning.getvalue())
