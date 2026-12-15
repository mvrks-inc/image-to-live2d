"""Setup and the model scripts use the same tool directory."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import toolchain


class ToolHomeTests(unittest.TestCase):
    def test_home_precedence_without_creating_files(self):
        scripts = Path(toolchain.__file__).parent
        commands = [[sys.executable, "-B", scripts / "setup.py", "--print-home"]]
        if os.name != "nt":
            commands.append(["sh", scripts / "setup.sh", "--print-home"])

        current = ".image-to-live2d"
        cases = [
            ((), None, current),
            ((current,), None, current),
            ((current,), "custom tools", "custom tools"),
        ]
        for existing, override, expected in cases:
            with self.subTest(existing=existing, override=override), TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                for name in existing:
                    (root / name).mkdir()
                with patch.dict(os.environ, HOME=str(root), USERPROFILE=str(root)):
                    os.environ.pop("AGENT_LIVE2D_HOME", None)
                    if override:
                        os.environ["AGENT_LIVE2D_HOME"] = str(root / override)
                    self.assertEqual(toolchain.home(), root / expected)
                    for cmd in commands:
                        output = subprocess.check_output(cmd, text=True)
                        self.assertEqual(output.strip(), str(root / expected), cmd)
                    self.assertCountEqual(root.rglob("*"), [root / name for name in existing])
