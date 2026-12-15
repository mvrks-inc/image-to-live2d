"""Windows paths in the build environment and production records."""
import os
from pathlib import Path, PureWindowsPath
import unittest
from unittest.mock import patch

import produce
import toolchain


class WindowsTest(unittest.TestCase):
    def test_contract_paths_use_forward_slashes(self):
        root = PureWindowsPath("C:/My Project/run-01")
        with patch.object(produce, "record", return_value={"sha256": "abc"}):
            hashes = produce.contract_hashes(root, [root / "build/avatar-model.zip"])
        self.assertEqual(hashes, {"build/avatar-model.zip": "abc"})

    def test_child_finds_core_before_other_dlls(self):
        dll = Path("SDK with spaces/Live2DCubismCore.dll").resolve()
        env = toolchain.library_env(dll, {"PATH": "tools"})
        self.assertEqual(env["PATH"], str(dll.parent) + os.pathsep + "tools")
