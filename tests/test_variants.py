"""Test optional face drawings on synthetic spans without art or the SDK."""
from unittest import TestCase, main

from build_avatar import bind, register
from rigpack import binary, features


def fixture(width=100, variants=True):
    def line(y):
        return [[width*x, width*y] for x in (.25, .75)]

    eyes = dict(L=dict(corners=line(.4), top=line(.3), white="A", iris="B", lash="C"),
                R=dict(corners=line(.4), open="D", closed="E"))
    face = dict(skin="Base", eyes=eyes, mouth=dict(corners=line(.6), open="F", closed="G"))
    if variants:
        face.update(nose=dict(front="H", left="I", right="J"), blush="K")
        for side in eyes:
            eyes[side]["smile_lash"] = "Smile"+side
    return dict(order=["@face"], features=face, body=dict(
        head=[width/2, width/2, width, width], shoulder=[width/2, width], waist=[width/2, 2*width]))


class VariantTests(TestCase):
    def test_nose_angle_keys(self):
        model = binary.Project(100, 200)
        model.param("ParamAngleX", [-30, -20, 0, 20, 30], 0)
        layers = {}
        def add(name, ids=(), **kw):
            layers[name] = (ids, kw)
        features.build(dict(nose=fixture()["features"]["nose"], skin="Base"), model, add, -1)
        self.assertEqual(list(layers), ["Base", "H", "I", "J"])
        self.assertEqual(len(model.params), 1)
        for key, expected in (("H", [0,0,1,0,0]), ("I", [1,1,0,0,0]), ("J", [0,0,0,1,1])):
            ids, args = layers[key]
            self.assertEqual(ids, ["ParamAngleX"])
            self.assertEqual([args["opacity"](p) for p in model.keyset(ids)[1]], expected)

    def test_lids_and_cheek(self):
        for width in (48, 317):
            model, part, layers, poses = register(fixture(width), width, 2*width)
            layout = {k:(0,0,3,3,6,6,0) for k in layers}
            bind(model, part, layers, layout, 512)
            by_key = dict(zip(layers, model.meshes))
            self.assertEqual(model.mapping["K"], "PartFace")
            self.assertEqual(layers["K"][2](poses["embarrassed"]), 1)
            self.assertEqual(layers["K"][2](poses["angry"]), 0)
            for side, regular in (("L", "C"), ("R", "E")):
                special = "Smile"+side
                opened, smile = f"ParamEye{side}Open", f"ParamEye{side}Smile"
                self.assertNotIn(opened, poses["happy"])
                self.assertEqual(model.mapping[special], "PartEyes")
                self.assertEqual(layers[special][0], [opened, smile])
                self.assertEqual(layers[special][-1], layers["Base"][-1])
                mesh = by_key[special]
                keys = model.keyset([opened, smile])[1]
                self.assertEqual(mesh.nk, len(keys))
                self.assertIn({opened:0, smile:poses["happy"][smile]}, keys)
                for i, p in enumerate(keys):
                    a = model.mforms[mesh.k0+i][0]
                    b = model.mforms[by_key[regular].k0+i][0]
                    expected = 1 if side == "L" else max(0, 1-p[opened]/.32)
                    self.assertAlmostEqual(a+b, expected)
                    if p[opened] == 0 and p[smile] >= poses["happy"][smile]:
                        self.assertEqual((a, b), (1, 0))
                    if p[opened] >= .32 or p[smile] <= poses["embarrassed"][smile]:
                        self.assertEqual(a, 0)

    def test_source_and_without_variants(self):
        face = fixture()["features"]
        hidden = {"I", "J", "K", "SmileL", "SmileR", "E"}
        self.assertEqual(features.source_hidden(face), hidden | {"G"})
        face["mouth"]["source_state"] = "closed"
        self.assertEqual(features.source_hidden(face), hidden | {"F"})
        cfg = fixture(variants=False)
        model, _, layers, poses = register(cfg, 100, 200)
        self.assertEqual(features.source_hidden(cfg["features"]), {"E", "G"})
        params = {p.name:p.keys for p in model.params}
        self.assertNotIn("ParamCheek", params)
        self.assertTrue(all("ParamCheek" not in pose for pose in poses.values()))
        self.assertEqual(params["ParamEyeLSmile"], [-1, 0, 1])
        self.assertEqual(layers["C"][2](dict(ParamEyeLOpen=0, ParamEyeLSmile=1)), 1)

    def test_closed_art_excludes_open_layers(self):
        cfg=fixture()
        face=cfg["features"]
        face["mouth"].update(source_state="closed",tongue="Tongue",rim="Rim")
        self.assertEqual(features.source_hidden(face) & {"F","G","Tongue","Rim"}, {"F","Tongue","Rim"})
        face["mouth"]["source_state"]="open"
        self.assertEqual(features.source_hidden(face) & {"F","G","Tongue","Rim"}, {"G"})

    def test_separate_crease_fades_with_aperture(self):
        cfg=fixture()
        cfg["features"]["eyes"]["L"]["crease"]="Fold"
        _,_,layers,_=register(cfg,100,200)
        _,move,alpha,*_=layers["Fold"]
        for a in (0,.5,1):
            p=dict(ParamEyeLOpen=a,ParamEyeLSmile=0)
            self.assertEqual(alpha(p),a)
            self.assertAlmostEqual(move(50,27,p)[1],27+(.5-.5*a)*(layers["C"][1](50,30,dict(p,ParamEyeLOpen=0))[1]-30))

    def test_invalid_drawings(self):
        for key, value in (("nose", {"front":"A"}), ("nose", []), ("blush", "A"),
                           ("blush", None), ("blush", "SmileR")):
            cfg = fixture()
            cfg["features"][key] = value
            with self.assertRaisesRegex(ValueError, "features"):
                register(cfg, 100, 200)


if __name__ == "__main__":
    main()
