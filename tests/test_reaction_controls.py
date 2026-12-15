"""Test shadow geometry and the boundary between gesture, expression and speech channels."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image

from edition import check_axes
from rigpack.eye_shadow import prepare


class ReactionTest(TestCase):
    def test_shadow_shape_and_existing_art(self):
        face = {'skin':'Skin', 'eyes':{
            'R':{'bottom':[[20, 102], [40, 104], [60, 102]]},
            'L':{'bottom':[[100, 102], [120, 104], [140, 102]]}}}
        with TemporaryDirectory() as folder:
            root = Path(folder)
            prepare(face, 'Shade', root, None, (160,160))
            with Image.open(root/'Shade.png') as image:
                self.assertEqual(image.size, (160,160))
                self.assertGreater(image.getpixel((40,110))[3], image.getpixel((80,110))[3])
                self.assertEqual(image.getpixel((40,150))[3],0)
            new = root/'next'
            new.mkdir()
            prepare({'skin':'Skin'}, 'Shade', new, root, (160,160))
            self.assertFalse((new/'Shade.png').exists())
            with self.assertRaises(ValueError):
                prepare({'skin':'Skin'}, 'Shade', new, None, (160,160))

    def test_only_animated_face_controls_can_be_shared(self):
        def check(tag, pid, *, group='Motion', lip='ParamMouthOpenY'):
            return check_axes({lip},{pid},[(group,{'Type':tag,'File':'test'}, {pid})])
        for tag, pid in [('custom_star_bounce','ParamEyeStar'), ('custom_stunned','ParamEyeShadow'),
                         ('custom_head_sway','ParamEyeBallX'), ('custom_wink','ParamEyeLSmile'),
                         ('custom_laugh_sway','ParamMouthForm'), ('custom_cheek_puff','ParamCheekPuffL'),
                         ('custom_cheek_puff','ParamCheekPuffR')]:
            with self.subTest(tag=tag,pid=pid):
                self.assertEqual(check(tag,pid)['shared_face_controls'],{'test':[pid]})
        with self.assertRaises(ValueError):
            check('custom_star_bounce','ParamEyeStar',lip='ParamEyeStar')
        with self.assertRaises(ValueError):
            check('custom_star_bounce','ParamEyeStar',group='Idle')
        for tag, pid in [('wave','ParamEyeStar'), ('custom_sulk','ParamEyeStar'),
                         ('custom_cheek_puff','ParamAngleZ'), ('custom_head_sway','ParamCheekPuffL'),
                         ('custom_wink','ParamMouthOpenY'), ('custom_laugh_sway','ParamBodyAngleX'),
                         ('custom_star_bounce','ParamBodyLift'), ('custom_sulk','ParamMouthOpenY')]:
            with self.subTest(tag=tag,pid=pid), self.assertRaises(ValueError):
                check(tag,pid)
