"""Turn-dependent clipping of a lateral ornament or strand."""
from unittest import TestCase

from rigpack import binary, occlusion, turn
from rigpack.acting import X
from test_turn import sheet


def profile():
    model = binary.Project(200, 180)
    part = model.part("PartModel")
    model.param(X, turn.keys(X), 0)
    layout = {"Front": (30, 10, 170, 70), "Left": (22, 33, 44, 60),
              "Right": (156, 25, 172, 98), "Middle": (88, 30, 112, 50),
              "Below": (32, 84, 42, 92)}
    roles = dict(Front="bangs", Left="accessory", Right="side",
                 Middle="accessory", Below="side")
    for key, (l, t, r, b) in layout.items():
        model.mesh("ArtMesh"+key, -1, part, [], [(l,t), (r,t), (l,b)],
                   [(0,0), (1,0), (0,1)], [0,2,1], lambda x,y,p: (x,y))
    model.occlusion = roles, 100, 32
    occlusion.bind(model, layout)
    return model


class TestOcclusion(TestCase):
    def test_continuous_facing(self):
        model = profile()
        self.assertEqual(len(model.meshes), 7)
        for target, mesh in enumerate(model.meshes[5:], 1):
            self.assertEqual(model.masks[mesh.mask], target)
            forms = model.mforms[mesh.k0:mesh.k0+mesh.nk]
            self.assertEqual([a for a, _, _ in forms],
                             [1, 1, 0, 0, 0] if target == 1 else [0, 0, 0, 1, 1])
            for _, z, _ in forms:
                self.assertGreater(z, binary.draw_order(target))
                self.assertLess(z, binary.draw_order(target+1))
            self.assertEqual(len({z for _, z, _ in forms}), 1)

    def test_independent_buffers(self):
        model = profile()
        self.assertEqual(len({m.uv for m in model.meshes}), len(model.meshes))
        self.assertEqual(len({m.tr for m in model.meshes}), len(model.meshes))
        self.assertEqual(len({p for _, _, p in model.mforms}), len(model.mforms))
        self.assertEqual(model.encode()[:4], b"MOC3")

    def test_opt_in(self):
        guide = sheet()["body"]["portrait"]
        turn.validate(guide)
        guide["occlusion"] = "false"
        with self.assertRaisesRegex(ValueError, "occlusion"):
            turn.validate(guide)

    def test_packaged_mesh_inventory(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from produce import runtime_meshes

        expected = profile()
        layers = {m.name[7:]: [] for m in expected.meshes[:5]}
        helpers = [m.name for m in expected.meshes[5:]]
        cfg = {"body": {"portrait": {"occlusion": True}}}
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            spec = root/"sample.model3.json"
            spec.write_text(json.dumps({"FileReferences": {"Moc": "sample.moc3"}}))
            (root/"layout.json").write_text(json.dumps(layers))
            moc = root/"sample.moc3"
            expected.save(moc)
            # The layout contains art layers only, even when the MOC
            # includes additional meshes masked by those layers.
            with self.assertRaisesRegex(ValueError, "generated covers"):
                runtime_meshes(root, spec, {"body": {}})
            with patch("build_avatar.png", return_value=(200, 180)), \
                 patch("build_avatar.register", return_value=(expected, 0, layers, {})), \
                 patch("build_avatar.bind"):
                self.assertEqual(runtime_meshes(root, spec, cfg), (sorted(layers), helpers))
                for i, replacement in ((0, "ArtMeshMissing"), (5, "ArtMeshTurnCover42")):
                    changed = profile()
                    changed.meshes[i].name = replacement
                    changed.save(moc)
                    with self.assertRaisesRegex(ValueError, "generated covers"):
                        runtime_meshes(root, spec, cfg)
                changed = profile()
                changed.meshes.pop()
                changed.save(moc)
                with self.assertRaisesRegex(ValueError, "generated covers"):
                    runtime_meshes(root, spec, cfg)
