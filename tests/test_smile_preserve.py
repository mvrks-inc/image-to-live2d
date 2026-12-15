"""A drawn smile guide may become a pose on the same upper lash."""
from contextlib import redirect_stderr
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import produce


class SmilePreservationTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.project = self.root / "build" / "project.json"
        self.project.parent.mkdir()
        eye = dict(lash="LashL", white="WhiteL", smile_lash="SmileL",
                   top=[[10, 8], [30, 8]], corners=[[10, 12], [30, 12]])
        self.cfg = dict(features=dict(eyes=dict(L=eye)),
                        cuts=[dict(name="SmileL", ink="302020", path="M10 12 Q20 5 30 12")])
        self.pose = dict(lash="LashL", smile_seal=[[10, 12], [20, 9], [30, 12]])
        self.layers = ["LashL", "LashR", "WhiteL"]

    def baseline(self, cfg=None, *, nested=False, **changes):
        self.project.write_text(json.dumps(cfg or self.cfg), encoding="utf8")
        digest = sha256(self.project.read_bytes()).hexdigest()
        old = dict(schema=2, numeric=True, performance={},
                   features=dict(layers=self.layers + ["SmileL"]),
                   sha256={"build/project.json": digest})
        old.update(changes)
        contract = (self.project.parent if nested else self.root) / "contract.json"
        contract.write_text(json.dumps(old), encoding="utf8")
        return produce.baseline(contract)

    def test_either_contract_location_accepts_a_matching_pose(self):
        for nested in (False, True):
            with self.subTest(nested=nested), redirect_stderr(StringIO()) as notice:
                produce.preserve(dict(layers=self.layers), [self.baseline(nested=nested)],
                                 eyes={"L": self.pose})
                self.assertIn("SmileL", notice.getvalue())

    def test_unverified_project_cannot_authorize_removal(self):
        for hashes in ({}, {"build/project.json": "0"*64}):
            with self.subTest(hashes=hashes):
                old = self.baseline(sha256=hashes, ink_guides={"L": ["SmileL", "LashL"]})
                with self.assertRaisesRegex(ValueError, "SmileL"):
                    produce.preserve(dict(layers=self.layers), [old], eyes={"L": self.pose})

    def test_supplied_artwork_is_preserved(self):
        for change in (dict(files={"SmileL": "smile.png"}), dict(inlays=[dict(layer="SmileL")]),
                       dict(cuts=[dict(name="SmileL", path="M10 12 L30 12")])):
            with self.subTest(change=change):
                old = self.baseline(dict(self.cfg, **change))
                with self.assertRaisesRegex(ValueError, "SmileL"):
                    produce.preserve(dict(layers=self.layers), [old], eyes={"L": self.pose})

    def test_requires_the_same_eye_and_lash_with_a_closed_pose(self):
        old = self.baseline()
        for eyes in ({"R": self.pose}, {"L": dict(self.pose, lash="LashR")},
                     {"L": dict(self.pose, smile_seal=[])}, {"L": dict(self.pose, smile_lash="SmileL")}):
            with self.subTest(eyes=eyes), self.assertRaisesRegex(ValueError, "SmileL"):
                produce.preserve(dict(layers=self.layers), [old], eyes=eyes)

    def test_no_other_layer_can_be_removed(self):
        old = self.baseline()
        for name in self.layers:
            current = dict(layers=[layer for layer in self.layers if layer != name])
            with self.subTest(name=name), redirect_stderr(StringIO()):
                with self.assertRaisesRegex(ValueError, name) as error:
                    produce.preserve(current, [old], eyes={"L": self.pose})
                if name == "LashL":
                    self.assertIn("SmileL", str(error.exception))
