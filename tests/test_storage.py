"""Staging must reproduce the archive exactly and leave editable files independent."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import asset_storage as storage
import model_package


class StorageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "export" / "demo.moc3"
        self.source.parent.mkdir()
        self.data = b"MOC3" + bytes(131072)
        self.source.write_bytes(self.data)
        self.output = self.root / "copy.moc3"

    def test_staging_and_editing_are_independent(self):
        package = self.root / "demo-model.zip"
        with ZipFile(package, "w") as archive:
            archive.writestr(self.source.name, self.data)
        stage = self.root / "stage"
        def inspect(z, *_):
            return {self.source.name: z.read(self.source.name)}, []
        with patch.object(model_package, "inspect", side_effect=inspect), patch.object(
                sys, "argv", ["model_package.py", str(package), "--stage", str(stage)]):
            self.assertEqual(model_package.main(), 0)
        copy = stage / self.source.name
        self.assertEqual(copy.read_bytes(), self.data)
        self.assertFalse(copy.is_symlink() or copy.samefile(self.source))
        copy.write_bytes(b"edited")
        self.assertEqual(self.source.read_bytes(), self.data)

    def test_same_size_changed_export_uses_archive_bytes(self):
        self.source.write_bytes(b"x" * len(self.data))
        with patch.object(sys, "platform", "darwin"), patch.object(
                storage, "_clone", side_effect=shutil.copyfile) as clone:
            storage.write_new(self.output, self.data, export=self.source)
        clone.assert_called_once()
        self.assertEqual(self.output.read_bytes(), self.data)

    def test_non_regular_export_is_ignored(self):
        with patch.object(sys, "platform", "darwin"), patch.object(storage, "_clone") as clone:
            storage.write_new(self.output, self.data, export=self.source.parent)
        clone.assert_not_called()
        self.assertEqual(self.output.read_bytes(), self.data)

    def test_clone_error_leaves_no_partial_file(self):
        def failed(source, target):
            target.write_bytes(b"partial")
            raise OSError("cloning unavailable")
        with patch.object(sys, "platform", "linux"), patch.object(storage, "_clone", side_effect=failed):
            storage.write_new(self.output, self.data, export=self.source)
        self.assertEqual(self.output.read_bytes(), self.data)
        self.assertEqual(set(self.root.iterdir()), {self.output, self.source.parent})

    def test_bad_compression_or_timeout_keeps_original_bytes(self):
        data = self.data * 10
        def broken(command, **kwargs):
            command[-1].write_bytes(b"too short")
            return subprocess.CompletedProcess(command, 0)
        for i, failure in enumerate([broken, subprocess.TimeoutExpired("ditto", 30), PermissionError()]):
            with self.subTest(i=i), patch.object(sys, "platform", "darwin"), patch.object(
                    subprocess, "run", side_effect=failure):
                path = self.root / f"test-{i}.moc3"
                storage.write_new(path, data)
                self.assertEqual(path.read_bytes(), data)

    def test_existing_destination_is_never_replaced(self):
        self.output.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            storage.write_new(self.output, self.data, export=self.source)
        self.assertEqual(self.output.read_bytes(), b"keep")
