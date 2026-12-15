"""Pair checkpoints are optional and never replace final verification."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from audition import checkpoint_pair

class ResumeTests(unittest.TestCase):
    def test_inputs_and_completed_data(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            first=root/'first'
            (first/'pairs').mkdir(parents=True)
            src=first/'pairs/001.mp4'
            spec=dict(zip="a",frames=23,physics=True)
            self.assertFalse(checkpoint_pair(src,None,spec,lambda:src.write_bytes(b'complete')))
            dest=root/'001.mp4'
            self.assertTrue(checkpoint_pair(dest,first,spec,lambda:self.fail()))
            self.assertEqual(dest.read_bytes(),src.read_bytes())
            for changed in (dict(zip='b'),dict(physics=False),dict(frames=2),{}):
                dest.unlink()
                if not changed:src.write_bytes(b'truncated')
                self.assertFalse(checkpoint_pair(dest,first,dict(spec,**changed),lambda:dest.write_bytes(b'new')))
                self.assertEqual(dest.read_bytes(),b'new')
