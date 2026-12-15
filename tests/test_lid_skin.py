"""Underpaint closed eyelids without changing the source face or existing layers."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image, ImageDraw

from rigpack import lid_skin


class LidSkinTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.face = Path(folder.name)/"skin.png"
        self.out = Path(folder.name)/"under.png"
        self.eye = dict(corners=[[56, 50], [120, 50]],
                        top=[[56, 50], [88, 34], [120, 50]],
                        bottom=[[56, 50], [68, 70], [88, 72], [108, 70], [120, 50]])
        self.image = Image.new("RGBA", (176, 116))
        draw = ImageDraw.Draw(self.image)
        draw.rectangle((24, 12, 152, 108), fill=(220, 181, 157, 255))
        draw.rectangle((70, 76, 106, 94), fill=(211, 149, 141, 255))
        draw.rectangle((69, 30, 107, 43), fill=(197, 142, 125, 255))
        draw.line((54, 51, 66, 71), fill="white", width=2)
        draw.line((122, 51, 110, 71), fill="white", width=2)
        draw.line((85, 29, 86, 34), fill=(30, 24, 27, 255), width=2)
        self.image.save(self.face)

    def test_soft_edges_cover_the_inner_corner_and_preserve_foreground_hair(self):
        before = self.face.read_bytes()
        for side, x in (("L", 60), ("R", 116)):
            with self.subTest(side=side):
                self.assertTrue(lid_skin.make(self.face, side, self.eye, self.out))
                with Image.open(self.out) as result:
                    self.assertEqual((result.mode, result.size), ("RGBA", self.image.size))
                    self.assertEqual(result.getpixel((x, 61))[3], 255)
                    self.assertLess(result.getpixel((x, 61))[1], 185)
                    self.assertEqual(result.getpixel((88, 54))[3], 255)
                    self.assertLess(result.getpixel((88, 37))[1], result.getpixel((88, 54))[1])
                    self.assertLess(result.getpixel((88, 71))[1], result.getpixel((88, 54))[1])
                    self.assertEqual(result.getpixel((86, 32))[3], 0)
                    self.assertEqual(result.getpixel((88, 90))[3], 0)
                    self.assertTrue(0 < result.getpixel((88, 79))[3] < 255)
                    outer = 176-x
                    self.assertGreater(result.getpixel((x, 61))[1], result.getpixel((outer, 61))[1])
                self.out.unlink()
        self.assertEqual(self.face.read_bytes(), before)

    def test_color_is_sampled_instead_of_assuming_a_skin_tone(self):
        Image.new("RGBA", self.image.size, (77, 53, 42, 255)).save(self.face)
        self.assertTrue(lid_skin.make(self.face, "R", self.eye, self.out))
        with Image.open(self.out) as result:
            self.assertEqual(result.getpixel((88, 54)), (77, 53, 42, 255))

    def test_skips_missing_unreliable_or_obstructed_skin(self):
        self.assertFalse(lid_skin.make(self.out, "L", self.eye, self.out))
        for rect, fill in [((24, 12, 152, 108), (0, 0, 0, 0)),
                           ((70, 76, 106, 94), "navy"), ((38, 55, 54, 76), (0, 0, 0, 0)),
                           ((58, 46, 118, 65), (0, 0, 0, 0))]:
            image = self.image.copy()
            ImageDraw.Draw(image).rectangle(rect, fill=fill)
            image.save(self.face)
            self.assertFalse(lid_skin.make(self.face, "L", self.eye, self.out))
            self.assertFalse(self.out.exists())

    def test_incomplete_crossed_and_unregistered_contours(self):
        self.assertFalse(lid_skin.make(self.face, "X", self.eye, self.out))
        for patch in [dict(bottom=None), dict(top=[[56, 50], [88, float("nan")], [120, 50]]),
                      dict(bottom=[[56, 50], [70, 28], [88, 66], [120, 50]]),
                      dict(top=[[56, 48], [88, 72], [120, 50]]),
                      dict(top=[[56, 50], [88, -3], [120, 50]]),
                      dict(corners=[[56, 7], [120, 8]]),
                      dict(corners=[[26, 50], [62, 50]]), dict(corners=[[120, 50], [56, 50]])]:
            self.assertFalse(lid_skin.make(self.face, "L", dict(self.eye, **patch), self.out))
            self.assertFalse(self.out.exists())

    def test_never_overwrites_a_painted_layer(self):
        self.out.write_bytes(b"custom drawing")
        self.assertFalse(lid_skin.make(self.face, "L", self.eye, self.out))
        self.assertEqual(self.out.read_bytes(), b"custom drawing")
