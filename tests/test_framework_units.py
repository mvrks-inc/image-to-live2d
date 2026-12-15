"""The Framework sources the previews compile follow what the SDK version has."""
from pathlib import Path
import tempfile
import unittest

from run_probe import framework_units

BASE = ["CubismFramework", "CubismDefaultParameterId", "CubismModelSettingJson",
        "Model/CubismMoc", "Model/CubismModel", "Motion/CubismMotion"]
COLOR = "Model/CubismModelMultiplyAndScreenColor"


def tree(root, names):
    for name in names:
        path = root / (name + ".cpp")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
    return root


class FrameworkUnits(unittest.TestCase):
    def test_sources_only_newer_sdks_have_are_compiled_when_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = [p.name for p in framework_units(tree(Path(tmp) / "old", BASE))]
            new = [p.name for p in framework_units(tree(Path(tmp) / "new", BASE + [COLOR]))]
        self.assertNotIn("CubismModelMultiplyAndScreenColor.cpp", old)
        self.assertIn("CubismModelMultiplyAndScreenColor.cpp", new)
        self.assertEqual(sorted(old + ["CubismModelMultiplyAndScreenColor.cpp"]), sorted(new))

    def test_prebuilt_objects_skip_a_source_without_its_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = tree(Path(tmp) / "src", BASE + [COLOR])
            objects = Path(tmp) / "obj"
            objects.mkdir()
            units = framework_units(src, objects)
        self.assertTrue(all(p.parent == objects and p.suffix == ".o" for p in units))
        self.assertNotIn("CubismModelMultiplyAndScreenColor.o", [p.name for p in units])


if __name__ == "__main__":
    unittest.main()
