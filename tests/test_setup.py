"""SDK selection and read-only setup checks."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import setup


class SetupTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.tools = self.home / "tools"
        self.downloads = self.home / "Downloads"
        self.downloads.mkdir()
        self.config = self.tools / "config.json"
        env = patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                         AGENT_LIVE2D_HOME=str(self.tools))
        env.start()
        self.addCleanup(env.stop)

    def run_setup(self, *args):
        with (patch.object(sys, "argv", ["setup.py", *args]), patch.object(setup, "say"),
              patch.object(setup, "compilers", return_value=("system", {"c++": "c++"})),
              patch.object(setup, "build_native", return_value=self.tools / "native"),
              patch.object(setup.platform, "system", return_value="Linux"),
              patch.object(setup, "machine", return_value="x86_64"),
              patch.object(subprocess, "call", return_value=0)):
            return setup.main()

    def test_only_one_download_is_selected_automatically(self):
        project = self.home / "CubismSdkForNative-project.zip"
        project.touch()
        with patch.object(Path, "cwd", return_value=self.home):
            self.assertIsNone(setup.find_sdk(None))
        extracted = self.downloads / "CubismSdkForNative-first"
        extracted.mkdir()
        self.assertEqual(setup.find_sdk(None), extracted)
        first = self.downloads / "CubismSdkForNative-first.zip"
        first.touch()
        self.assertEqual(setup.find_sdk(None), first)   # the zip and the folder it was extracted into
        (self.downloads / "CubismSdkForNative-second").mkdir()
        with self.assertRaisesRegex(SystemExit, "--sdk-zip"):
            setup.find_sdk(None)
        self.assertEqual(setup.find_sdk(str(project)), project)

    def test_extracted_folder_is_copied_and_checked(self):
        folder = self.downloads / "CubismSdkForNative-test"
        (folder / "Framework/src").mkdir(parents=True)
        (folder / "Framework/src/CubismFramework.hpp").touch()
        with self.assertRaisesRegex(SystemExit, "Core/include/Live2DCubismCore.h"):
            self.run_setup()
        self.assertFalse(self.config.exists())
        (folder / "Core/include").mkdir(parents=True)
        (folder / "Core/include/Live2DCubismCore.h").touch()
        core = folder / setup.CORES["Linux", "x86_64"]
        core.parent.mkdir(parents=True)
        core.write_text("core")
        if os.name != "nt":
            (folder / "outside").symlink_to(self.home)
            with self.assertRaisesRegex(SystemExit, "Unsafe link"):
                self.run_setup()
            (folder / "outside").unlink()
        self.assertEqual(self.run_setup(), 0)
        conf = json.loads(self.config.read_text())
        self.assertEqual(Path(conf["sdk"]), self.tools / "sdk" / folder.name)
        self.assertEqual(Path(conf["core"]).read_text(), "core")

    def test_reuse_configured_sdk_until_explicitly_replaced(self):
        sdk = self.downloads / "CubismSdkForNative-test.zip"
        for version in ("one", "two"):
            with ZipFile(sdk, "w") as z:
                z.writestr("Framework/src/CubismFramework.hpp", "")
                z.writestr("Core/include/Live2DCubismCore.h", "")
                z.writestr(setup.CORES["Linux", "x86_64"], version)
            self.assertEqual(self.run_setup(), 0)
            self.assertEqual(Path(json.loads(self.config.read_text())["core"]).read_text(), "one")
        self.assertEqual(self.run_setup("--sdk-zip", str(sdk)), 0)
        self.assertEqual(Path(json.loads(self.config.read_text())["core"]).read_text(), "two")

    def test_optional_web_failure_preserves_native_settings(self):
        web = self.downloads / "CubismSdkForWeb-test.zip"
        web.write_bytes(b"bad zip")
        self.assertEqual(self.run_setup(), 0)
        self.assertEqual(json.loads(self.config.read_text())["python"], sys.executable)
        self.assertEqual(self.run_setup("--web-only"), 1)
        web.unlink()
        self.config.write_text(json.dumps(dict(web_core="missing.js", web_framework="missing.js")))
        self.assertEqual(self.run_setup("--web-only"), 1)

    @unittest.skipIf(os.name == "nt", "Unix setup script")
    def test_keeps_a_venv_that_setup_did_not_make(self):
        venv = self.tools / "venv"
        venv.mkdir(parents=True)
        (venv / "pyvenv.cfg").write_text("home = /usr/bin\n")
        result = subprocess.run(["sh", setup.HERE / "setup.sh"], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("AGENT_LIVE2D_HOME", result.stderr)
        self.assertEqual(sorted(p.name for p in self.tools.rglob("*")), ["pyvenv.cfg", "venv"])

    @unittest.skipIf(os.name == "nt", "Unix setup script")
    def test_check_does_not_install_or_update_python(self):
        command = ["sh", setup.HERE / "setup.sh", "--check"]
        result = subprocess.run(command, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.tools.exists())
        python = self.tools / "venv/bin/python"
        python.parent.mkdir(parents=True)
        python.write_text("#!/bin/sh\necho checked\n")
        python.chmod(0o755)
        self.assertEqual(subprocess.check_output(command, text=True), "checked\n")
        self.assertFalse((self.tools / "uv").exists())

    def test_diagnose_packages_without_importing_project_files(self):
        from contextlib import chdir
        import doctor
        (self.home / "numpy.py").touch()
        with chdir(self.home), patch.object(doctor, "report") as report:
            doctor.check_python({})
        self.assertEqual(report.call_args.args[0], doctor.OK)
