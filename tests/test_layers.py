"""Checks of layers.py. Synthetic data only. Run with python -B -m unittest test_layers."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

import layers

HERE = Path(layers.__file__).resolve().parent


class Rounding(unittest.TestCase):
    def test_math_round(self):
        x = np.array([0.5, 1.5, 2.5, -0.5, -1.5, -2.5, 0.49999999999999994, 2.4999999999999996, -2.6])
        self.assertEqual(layers.jsround(x).tolist(), [1, 2, 3, 0, -1, -2, 0, 2, -3])

    def test_number_text(self):
        cases = {0.1: "0.1", 123.0: "123", 1e21: "1e+21", 1e-7: "1e-7", 1.234e-7: "1.234e-7", 0.000001: "0.000001",
                 1e20: "100000000000000000000", 2 / 3: "0.6666666666666666", -0.25: "-0.25", 5e-324: "5e-324"}
        for x, text in cases.items():
            self.assertEqual(layers.js_number(x), text)
        self.assertEqual(layers.js_json({"a": [1, 0.5], "b": None, "c": []}, 2),
                         '{\n  "a": [\n    1,\n    0.5\n  ],\n  "b": null,\n  "c": []\n}')


class PackBits(unittest.TestCase):
    def test_round_trip(self):
        rng = np.random.default_rng(3)
        for w in (1, 2, 3, 4, 127, 128, 129, 130, 300, 1000):
            plane = rng.integers(0, 3, (4, w), dtype=np.uint8)
            plane[1] = 7
            plane[2, : w // 2] = rng.integers(0, 256, w // 2)
            enc = layers.packbits(plane)
            counts = np.frombuffer(enc[:8], ">u2").tolist()
            data, end = layers.unpackbits(enc, 8, counts, w)
            self.assertEqual(end, len(enc))
            self.assertEqual(data, plane.tobytes())


class Psd(unittest.TestCase):
    def test_same_bytes_as_ag_psd(self):
        w, h = 5, 3
        def plate(f):
            return np.array([f(i) for i in range(w * h)], dtype=np.uint8).reshape(h, w, 4)
        a = plate(lambda i: [200, 10, i * 9, 255 if i % 2 else 0])
        b = plate(lambda i: [1, 2, 3, 128 if i > 7 else 0])
        c = plate(lambda i: [50, 60, 70, 255])
        psd = layers.write_psd(w, h, c, [("Back", a), ("Fröntß", b)])
        self.assertEqual(hashlib.sha256(psd).hexdigest(), "086b7710d5f8145939d5c64ba80dc15b7f5ccc0a5c15828e75f20d372dc611e5")
        layers.reread(psd, w, h, [("Back", a), ("Fröntß", b)])

    def test_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = np.zeros((20, 30, 4), np.uint8)
            src[4:16, 5:25] = (180, 120, 90, 255)
            back = src.copy()
            back[4:16, 15:25] = 0
            front = np.zeros_like(src)
            front[4:16, 15:25] = (180, 120, 90, 255)
            for name, arr in (("src", src), ("back", back), ("front", front)):
                Image.fromarray(arr, "RGBA").save(tmp / f"{name}.png")
            out = tmp / "out"
            r = subprocess.run([sys.executable, HERE / "layers.py", "--source", tmp / "src.png", "--out", out,
                                f"Back={tmp / 'back.png'}", f"Front={tmp / 'front.png'}"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            report = json.loads((out / "report.json").read_text())
            self.assertEqual(report["metrics"], {"silhouetteIoU": 1, "meanPremultipliedError": 0, "highErrorPixels": 0})
            self.assertEqual(report["verifiedPsdSha256"], hashlib.sha256((out / "layers.psd").read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
