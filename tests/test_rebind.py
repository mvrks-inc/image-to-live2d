"""Rebinding must reproduce the original MOC exactly, or refuse."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

from build_avatar import bind
from rigpack import binary, rebind, turn


LAYOUT = {name: (0, 0, 4, 4, 8, 8, 0) for name in ('BrowBase', 'Lip', 'Hair')}


def fixture():
    model = binary.Project(16, 16)
    part = model.part('PartModel')
    model.mapping = {'BrowBase': 'PartFace', 'Lip': 'PartMouth', 'Hair': 'PartHair'}
    for group in sorted(set(model.mapping.values())):
        model.part(group)
    layers = {name: ([], lambda x, y, p: (x, y), lambda p: 1, 4, None, -1)
              for name in LAYOUT}
    return model, part, layers, {}


class RebindTests(TestCase):
    def test_view_grids(self):
        from test_turn import sheet
        cfg = sheet()
        cfg['order'].insert(0, 'Hair')
        guide = cfg['body']['portrait']
        guide['tracks'] = [dict(layers=['Jewel'], views=[v['eyes'][0] for v in guide['views']])]

        def rig(*args):
            model, part, layers, expressions = fixture()
            for axis in turn.EXTENT:
                model.param(axis, [-1,0,1], 0)
            turn.install(model, part, cfg, -1, {})
            dims = {w.name:w.cols for w in model.warps}
            self.assertEqual(dims['WarpViewEyeL'], 22)
            self.assertEqual(dims['WarpViewPin0'], 22)
            self.assertEqual(dims['WarpViewContour'], 48)
            return model, part, layers, expressions

        with TemporaryDirectory() as root, patch('build_avatar.png',return_value=(16,16)), \
                patch('build_avatar.register',side_effect=rig):
            meshfile = Path(root) / 'original.moc3'
            model, part, layers, _ = rig()
            bind(model, part, layers, LAYOUT, 32)
            model.save(meshfile)
            found = rebind.verified(root, meshfile, cfg, LAYOUT, 32)
            result = Path(root) / 'result.moc3'
            found.save(result)
            self.assertEqual(result.read_bytes(), meshfile.read_bytes())
            meshfile.write_bytes(meshfile.read_bytes()[:-1]+b'!')
            with self.assertRaisesRegex(ValueError, 'do not match'):
                rebind.verified(root, meshfile, cfg, LAYOUT, 32)

    def test_match_or_reject(self):
        with TemporaryDirectory() as root, patch('build_avatar.png',return_value=(16,16)), \
                patch('build_avatar.register',side_effect=lambda *_: fixture()):
            meshfile = Path(root) / 'original.moc3'
            cfg = {'order': ['Hair', '@face']}
            model, part, layers, _ = fixture()
            bind(model, part, layers, LAYOUT, 32)
            model.save(meshfile)
            prior = meshfile.read_bytes()
            rebound = rebind.verified(root, meshfile, cfg, LAYOUT, 32)
            self.assertEqual(rebound.mapping, model.mapping)
            self.assertEqual(rebound.parts, model.parts)
            self.assertEqual(meshfile.read_bytes(), prior)
            meshfile.write_bytes(prior[:-1] + b'!')
            with self.assertRaisesRegex(ValueError, 'do not match'):
                rebind.verified(root, meshfile, cfg, LAYOUT, 32)


if __name__ == '__main__':
    main()
