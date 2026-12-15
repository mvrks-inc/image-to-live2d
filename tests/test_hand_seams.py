"""Exercise the actual hand splitter with bare wrists and five separate fingers."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw

from build_avatar import native, png
from rigpack import pieces


class HandSeamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        out = root / 'output'
        cls.parts = out / 'parts'
        cls.parts.mkdir(parents=True)

        # A pose ending at the wrist, with transparent space between the digits.
        xs = [16, 24, 32, 40, 48]
        pose = Image.new('RGBA', (64, 64))
        draw = ImageDraw.Draw(pose)
        draw.rectangle((13, 30, 51, 49), fill='white')
        bones, fingers = [], {}
        for name, x in zip(pieces.FINGERS, xs):
            draw.rectangle((x-2, 13, x+1, 29), fill='white')
            bones.append([x, 30, x, 24, x, 19, x, 14, 2])
            fingers[name] = dict(path=f'M{x-2} 13 L{x+2} 13 L{x+2} 30 L{x-2} 30 Z')
        pose.save(root / 'pose.png')
        spec = dict(sheet='pose.png', box=[0, 0, 64, 64], wrist=[32, 50], width=16, bones=bones)
        arms = {}
        for side, mirror, color in [('L', -1, 'red'), ('R', 1, 'blue')]:
            hand = pose.copy()
            ImageDraw.Draw(hand).rectangle((24, 40, 39, 49), fill=color)
            hand.save(cls.parts / f'Hand{side}.png')
            arms[side] = dict(wrist=[32, 50], width=16, direction=0, mirror=mirror,
                              fingers=fingers, library={'Open': spec}, variants={'Open': 'Open'+side})
        cls.art = native(root, 'art')
        cls.arms, cls.mask = arms, pose.getchannel('A')
        pieces.prepare({'body': {'arms': arms}}, root, out, cls.art,
                       ['64', '64', '128'], png)

    def test_replacement_keeps_its_own_wrist(self):
        for side, channel in [('L', 0), ('R', 2)]:
            with self.subTest(side=side), Image.open(self.parts / f'Open{side}.png') as palm:
                pixel = palm.getpixel((32, 49))
                self.assertEqual(pixel[3], 255)
                self.assertGreater(pixel[channel], pixel[2-channel])
                self.assertEqual(palm.getpixel((32, 38)), (255, 255, 255, 255))
                self.assertEqual(palm.getpixel((32, 50))[3], 0)

    def test_palm_backs_the_roots_without_bridging_fingers(self):
        with Image.open(self.parts / 'HandL.png') as palm:
            for finger, x in zip(pieces.FINGERS, [16, 24, 32, 40, 48]):
                with self.subTest(finger=finger), Image.open(self.parts / f'HandL{finger}.png') as layer:
                    for y in (28, 29):
                        self.assertEqual(palm.getpixel((x, y))[3], 255)
                        self.assertEqual(layer.getpixel((x, y))[3], 255)
                    self.assertEqual(palm.getpixel((x, 27))[3], 0)
                    self.assertEqual(palm.getpixel((x+3, 28))[3], 0)

    def test_hand_tone_matches_each_wrist_without_changing_coverage(self):
        # Ink at the fingertips, a shadow below the knuckles and a lighter palm.
        source = ((94, 46, 52), (160, 100, 92), (220, 160, 152))
        palettes = {'L': ((98, 66, 42), (212, 178, 146), (250, 216, 184)),
                    'R': ((40, 22, 14), (96, 45, 18), (131, 80, 53))}

        def paint(colors):
            ink, shade, skin = colors
            image = Image.new('RGBA', self.mask.size, skin)
            draw = ImageDraw.Draw(image)
            draw.rectangle((0, 13, 63, 15), fill=ink)
            draw.rectangle((0, 32, 63, 37), fill=shade)
            image.putalpha(self.mask)
            image.putpixel((32, 13), (*ink, 96))
            return image

        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            paint(source).save(root / 'pose.png')

            def split(name, **options):
                out = root / name
                parts = out / 'parts'
                parts.mkdir(parents=True)
                arms = {side: dict(arm, **options) for side, arm in self.arms.items()}
                for side, colors in palettes.items():
                    paint(colors).save(parts / f'Hand{side}.png')
                pieces.prepare({'body': {'arms': arms}}, root, out, self.art, ['64', '64', '128'], png)
                return parts

            matched = split('matched')
            kept = split('kept', match_hand_tone=False)
            for side, colors in palettes.items():
                palm = 'Open' + side
                for layer in pieces.drawings(palm):
                    with (self.subTest(layer=layer), Image.open(matched / f'{layer}.png') as after,
                          Image.open(kept / f'{layer}.png') as before):
                        self.assertEqual(after.getchannel('A').tobytes(), before.getchannel('A').tobytes())
                        x = 32 if layer == palm else before.getbbox()[0] + 1
                        samples = [(34, 1), (39, 2)] if layer == palm else [(14, 0), (22, 2)]
                        for y, index in samples:
                            self.assertEqual(before.getpixel((x, y)), (*source[index], 255))
                            self.assertEqual(after.getpixel((x, y)), (*colors[index], 255))
