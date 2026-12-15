"""Retention applies only to verified draft previews within a character's workspace."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unicodedata
import unittest
from unittest.mock import patch
import zipfile

import retention as rt


class RetentionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.work = self.home / "work"
        self.work.mkdir()
        self.config = self.home / "retention.json"
        env = patch.dict(os.environ, AGENT_LIVE2D_HOME=str(self.home))
        env.start()
        self.addCleanup(env.stop)
        self.now = 1700000000
        for attr, scale in [("time", 1), ("time_ns", 10**9)]:
            clock = patch.object(rt.time, attr, side_effect=lambda factor=scale: self.now * factor)
            clock.start()
            self.addCleanup(clock.stop)
        for redirect in (redirect_stdout, redirect_stderr):
            context = redirect(StringIO())
            context.__enter__()
            self.addCleanup(context.__exit__, None, None, None)

    def cli(self, root, *flags):
        with patch.object(rt.sys, "argv", ["retention.py", str(root), *flags]):
            rt.main()

    def run_folder(self, number, name="sample", review=True, pass_gate=True):
        self.now += 1
        root = self.work / f"run-{number:02d}"
        qa = self.work / f"qa-{number:02d}"
        for folder in ["build", "review/stage", "review/clips"]:
            (root / folder).mkdir(parents=True)
        (root / "build/project.json").write_text(json.dumps({"name": name}))
        (root / "build/source.png").write_bytes(b"art")
        (root / "build/layers.psd").write_bytes(b"source")
        (root / "review/notes.log").write_text("notes")
        (root / "review/stage/model.moc3").write_bytes(b"model")
        (root / "review/clips/001.mp4").write_bytes(b"clip")
        package = root / "build/demo-model.zip"
        with zipfile.ZipFile(package, "w") as z:
            z.writestr("model.moc3", b"model")
        contract = {"sha256": {k: rt.digest(root / k)
                                for k in ("build/demo-model.zip", "review/clips/001.mp4",
                                          "build/source.png", "build/project.json", "build/layers.psd")}}
        for rel in ("contract.json", "build/contract.json"):
            (root / rel).write_text(json.dumps(contract))
        rt.produced(root)
        rt.inspection_started(root)
        (qa / "face/angles").mkdir(parents=True)
        (qa / "face/angles/1.png").write_bytes(b"pose")
        report = dict(status="needs_review", numeric_ok=pass_gate, diagnostic_only=False, failures=[],
                      checks={"package": dict(ok=True, contract_sha256=rt.digest(root / "contract.json"),
                                             zip_sha256=rt.digest(package))})
        (qa / "result.json").write_text(json.dumps(report))
        rt.inspection_passed(root, qa)
        if review:
            self.cli(root, "--reviewed")
        return root

    def test_per_character_and_age_since_visual_review(self):
        old = self.run_folder(1, review=False)
        self.now += rt.DAY
        self.run_folder(2, name="second")
        self.run_folder(3, name="second")
        self.cli(old, "--reviewed")
        previous = self.run_folder(4)
        current = self.run_folder(10)
        self.now += rt.DAY - 3
        self.cli(current, "--apply")
        clip = "review/clips/001.mp4"
        self.assertTrue((old / clip).is_file())
        self.now += 1
        self.cli(current)
        self.assertTrue((old / clip).is_file())
        self.cli(current, "--apply")
        self.assertFalse((old / clip).exists())
        self.assertFalse((old / "review/stage/model.moc3").exists())
        self.assertFalse((self.work / "qa-01/face/angles/1.png").exists())
        for path in ["build/layers.psd", "build/demo-model.zip", "build/project.json",
                     "review/notes.log", "contract.json"]:
            self.assertTrue((old / path).is_file())
        self.assertTrue((self.work / "qa-01/result.json").exists())
        for root in [previous, current, self.work / "run-02", self.work / "run-03"]:
            self.assertTrue((root / clip).is_file())
        self.cli(current, "--apply")
        self.assertEqual(rt.load(old / rt.RECORD)["status"], "cleaned")

    def test_automatic_cleanup_and_unregistered_files(self):
        old = self.run_folder(1)
        extra = old / "review/clips/002.mp4"
        extra.write_bytes(b"added later")
        self.run_folder(2)
        self.run_folder(3)
        self.now += rt.DAY
        self.run_folder(4, review=False)
        self.assertFalse((old / "review/clips/001.mp4").exists())
        self.assertTrue(extra.exists())

    def test_default_on_respects_exclusions(self):
        self.config.write_text(json.dumps({"protect_names": ["reserved"]}))
        self.assertFalse((self.run_folder(1, name="RESERVED-01") / rt.RECORD).exists())
        self.assertTrue((self.run_folder(2) / rt.RECORD).is_file())
        self.config.write_text(json.dumps({"enabled": True, "protect_paths": [str(self.work)]}))
        self.assertFalse((self.run_folder(3) / rt.RECORD).exists())

    def test_protecting_a_preview_folder_keeps_the_whole_run(self):
        old = self.run_folder(1)
        self.run_folder(2)
        current = self.run_folder(3)
        self.now += rt.DAY
        for option in ({"protect_paths": [str(self.work / "run-01/review")]},
                       {"protect_paths": [str(self.work / "qa-01")]},
                       {"protect_paths": [str(self.work / "qa-01/face")]},
                       {"protect_names": ["QA-01"]}):
            with self.subTest(option=option):
                self.config.write_text(json.dumps(option))
                rt.sweep(current, apply=True)
                self.assertTrue((old / "review/clips/001.mp4").exists())
                self.assertTrue((self.work / "qa-01/face/angles/1.png").exists())

    def test_disable_stops_new_registration_and_existing_cleanup(self):
        old = self.run_folder(1)
        self.run_folder(2)
        latest = self.run_folder(3)
        self.now += rt.DAY
        self.config.write_text('{"enabled":false}')
        self.assertFalse((self.run_folder(4) / rt.RECORD).exists())
        self.cli(latest, "--apply")
        rt.sweep(latest, apply=True)
        self.assertTrue((old / "review/clips/001.mp4").is_file())
        self.config.write_text('{"enabled":true}')
        self.run_folder(5, review=False)
        self.assertFalse((old / "review/clips/001.mp4").exists())
        self.assertFalse((self.work / "run-04" / rt.RECORD).exists())

    def test_invalid_configuration_does_not_enable_cleanup(self):
        for content in ('{', '[]', '{"enabled":"false"}', '{"enabled":null}'):
            with self.subTest(content=content):
                self.config.write_text(content)
                self.assertFalse(rt.enabled(self.work / "run-01", "sample"))

    def test_keep_failure_recheck_and_unreviewed(self):
        adopted = self.run_folder(1)
        self.cli(adopted, "--keep")
        failed = self.run_folder(2, review=False, pass_gate=False)
        with self.assertRaises(ValueError):
            self.cli(failed, "--reviewed")
        pending = self.run_folder(3, review=False)
        recheck = self.run_folder(4)
        rt.inspection_started(recheck)
        self.now += rt.DAY
        self.run_folder(5)
        self.run_folder(6)
        for root in (adopted, failed, pending, recheck):
            self.assertTrue((root / "review/stage/model.moc3").is_file())

    def test_changed_sources_busy_and_links(self):
        edited = self.run_folder(1)
        (edited / "review/clips/001.mp4").write_bytes(b"replaced")
        lost = self.run_folder(2)
        (lost / "build/demo-model.zip").unlink()
        locked = self.run_folder(3)
        modified = self.run_folder(4)
        (self.work / "qa-04/result.json").write_text("{}")
        linked = self.run_folder(5)
        outside = self.home / "elsewhere"
        (linked / "review/clips").rename(outside)
        try:
            (linked / "review/clips").symlink_to(outside, target_is_directory=True)
        except OSError:
            pass
        with rt.busy(locked):
            self.now += rt.DAY
            self.run_folder(6)
            self.run_folder(7)
        for root in (edited, lost, locked, modified, linked):
            self.assertTrue((root / "review/stage/model.moc3").is_file())
        self.assertEqual((outside / "001.mp4").read_bytes(), b"clip")

    def test_active_reference_and_replaced_source(self):
        old = self.run_folder(1)
        changed = self.run_folder(2)
        current = self.run_folder(3)
        self.run_folder(4)
        (changed / "build/source.png").write_bytes(b"revised")
        self.now += rt.DAY
        rt.sweep(current, apply=True, references=[old / "contract.json"])
        for run in (old, changed):
            self.assertTrue((run / "review/stage/model.moc3").exists())
        rt.sweep(current, apply=True)
        self.assertFalse((old / "review/stage/model.moc3").exists())
        self.assertTrue((changed / "review/stage/model.moc3").exists())

    def test_protected_folder_aliases(self):
        self.work = self.home / unicodedata.normalize("NFC", "\u304e\u3093\u304c")
        self.work.mkdir()
        old = self.run_folder(1)
        self.run_folder(2)
        current = self.run_folder(3)
        self.now += rt.DAY
        nfd = self.home / unicodedata.normalize("NFD", self.work.name)
        for alias in (nfd, self.work / "run-01/Review", self.work / "QA-01/Face", self.work / "RUN-01"):
            if not alias.exists():
                self.skipTest("Case- and normalization-sensitive filesystem")
            with self.subTest(alias=alias):
                self.config.write_text(json.dumps({"protect_paths": [str(alias)]}))
                rt.sweep(current, apply=True)
                self.assertTrue((old / "review/clips/001.mp4").exists())
                self.assertTrue((self.work / "qa-01/face/angles/1.png").exists())
