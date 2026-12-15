"""Exercise the shell installer with a small skill in an isolated home."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest


NAME = "image-to-live2d"


@unittest.skipUnless(os.name == "posix", "install.sh uses a POSIX shell")
class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        shutil.copyfile(Path(__file__).resolve().parents[1] / "install.sh", self.home / "install.sh")
        self.src = self.home / "skills" / NAME
        (self.src / "scripts").mkdir(parents=True)
        (self.src / "scripts/setup.sh").write_text("echo tools\n")
        (self.src / "SKILL.md").write_text(f"---\nname: {NAME}\n---\n")

    def install(self, *args, success=True):
        env = dict(HOME=str(self.home), PATH=f"{self.home}:/bin:/usr/bin")
        p = subprocess.run(["sh", "install.sh", *args], cwd=self.home, env=env, capture_output=True)
        self.assertEqual(p.returncode == 0, success, p.stderr)

    def test_destinations_are_literal_and_independent(self):
        first, second = "My Project", "手 [12]*"
        for folder in ("My", "Project", "手 1"):
            self.install("--dest", folder)
        args = ("--dest", first, "--dest", second)
        self.install(*args, "--link")
        for folder in (first, second):
            self.assertTrue((self.home / folder / NAME).samefile(self.src))
        self.install("--force", *args)
        self.assertFalse((self.home / first / NAME).is_symlink())
        self.install(*args, "--uninstall")
        for folder in (first, second):
            self.assertFalse((self.home / folder / NAME).exists())
        for folder in ("My", "Project", "手 1", "skills"):
            self.assertTrue((self.home / folder / NAME / "SKILL.md").exists())

    def test_protect_source_and_unrelated_folder(self):
        (self.home / "alias").symlink_to(self.src.parent)
        other = self.home / "elsewhere" / NAME
        other.mkdir(parents=True)
        folders = ["skills", "alias", "elsewhere"]
        if (self.home / "SKILLS").exists():
            folders.append("SKILLS")
        for folder in folders:
            for action in ("--force", "--uninstall"):
                self.install(action, "--dest", folder, success=False)
                self.assertTrue((self.src / "SKILL.md").exists())
                self.assertTrue(other.exists())

    def test_link_to_a_moved_clone_can_be_replaced_or_removed(self):
        dest = self.home / "linked" / NAME
        dest.parent.mkdir()
        dest.symlink_to(self.home / "moved" / NAME)
        self.install("--force", "--dest", "linked")
        self.assertTrue((dest / "SKILL.md").is_file())
        shutil.rmtree(dest)
        dest.symlink_to(self.home / "moved" / NAME)
        self.install("--uninstall", "--dest", "linked")
        self.assertFalse(dest.is_symlink())

    def test_failure_keeps_previous_installation(self):
        self.install("--codex")
        folder = self.home / ".codex/skills"
        old = folder / NAME / "SKILL.md"
        before = old.read_bytes()
        (self.src / "SKILL.md").write_text("updated")
        fail_move = 'case "$1" in */new) exit 1 ;; esac\nexec /bin/mv "$@"'
        for tool, script in [("cp", "exit 1"), ("mv", fail_move)]:
            stub = self.home / tool
            stub.write_text("#!/bin/sh\n" + script + "\n")
            stub.chmod(0o755)
            self.install("--force", success=False)
            stub.unlink()
            self.assertEqual(old.read_bytes(), before)
            self.assertEqual(list(folder.iterdir()), [old.parent])
