"""Cut and attach nested artwork without changing the original canvas."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from PIL import Image
from build_avatar import png, subdivisions
from rigpack import hair


class SubdivisionTests(TestCase):
    def test_nested_cuts_peel_siblings_front_first(self):
        cuts = [dict(name="Back", path="*"),
                dict(name="Tail", parent="Back", path="M0 1 Z"),
                dict(name="Wisp", parent="Tail", path="M1 2 Z", under=0),
                dict(name="Side", parent="Back", path="M2 3 Z", under=4)]
        self.assertEqual(list(subdivisions(dict(cuts=cuts))),
                         [["Back", "Side 4 M2 3 Z", "Tail 3 M0 1 Z"],
                          ["Tail", "Wisp 0 M1 2 Z"]])

    def test_parent_and_path_must_be_valid(self):
        for patch in (dict(parent="Missing"), dict(parent="Tip"),
                      dict(path="M0 0 Z\nExtra 2 *"), dict(under=-1), dict(ink="fff000")):
            child = dict(name="Tip", parent="Tail", path="M0 0 Z")
            child.update(patch)
            with self.assertRaises(ValueError):
                list(subdivisions(dict(files=dict(Tail="tail.png"), cuts=[child])))

    def test_original_must_be_8_bit(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.png"
            Image.new("RGBA", (4, 3)).save(path)
            self.assertEqual(png(path), (4, 3))
            Image.new("I;16", (4, 3)).save(path)
            with self.assertRaisesRegex(ValueError, "8-bit"):
                png(path)

    def test_child_inherits_the_moving_parent(self):
        class Model:
            w = h = 500
            def param(self, *args):
                pass
            def warp(self, name, parent, *args):
                return parent + [name]
        tail = dict(layer="Tail",name="Base",root=[40,50],tip=[140,200])
        tip = dict(layer="Tip",name="End",root=[80,150],tip=[105,200],attach_to="Tail")
        result = hair.setup(Model(),0,[tail,tip],[])
        self.assertEqual(result["Tail"],["WarpHairBase"])
        self.assertEqual(result["Tip"],["WarpHairBase","WarpHairEnd"])
        with self.assertRaises(ValueError):
            hair.setup(Model(),0,[tip,tail],[])
