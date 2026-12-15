"""imagegen.py against a local fake API: request shape, key handling and output. No network."""
import base64
from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch
from urllib.request import HTTPSHandler
from urllib.response import addinfourl

import imagegen

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
SCRIPT = Path(imagegen.__file__).resolve()


class ImageGen(TestCase):
    def setUp(self):
        self.seen = []
        self.redirect = False
        transport = patch.object(HTTPSHandler, "https_open", self.respond)
        transport.start()
        self.addCleanup(transport.stop)

    def respond(self, request):
        url = request.full_url
        self.seen.append((url, {k.lower(): v for k, v in request.header_items()}, request.data))
        if self.redirect:
            response = addinfourl(BytesIO(), {"location": "https://example.invalid/"}, url, 302)
            response.msg = "Found"
            return response
        if url.endswith("/images/edits"):
            reply = {"data": [{"b64_json": base64.b64encode(PNG).decode()}], "model": "fake-image"}
        else:
            reply = {"candidates": [{"content": {"parts": [{"text": "ok"},
                     {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(PNG).decode()}}]}}]}
        response = addinfourl(BytesIO(json.dumps(reply).encode()), {}, url, 200)
        response.msg = "OK"
        return response

    def run_tool(self, root, *args, **env):
        argv = [str(SCRIPT), *map(str, args)]
        old = os.getcwd()
        try:
            os.chdir(root)
            with patch.dict(os.environ, env, clear=True), patch.object(sys, "argv", argv), \
                    redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
                code = imagegen.main()
            return subprocess.CompletedProcess(argv, code, out.getvalue(), err.getvalue())
        finally:
            os.chdir(old)

    def test_env_file_parsing(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text('# comment\nexport OPENAI_API_KEY="sk-test"\nGEMINI_API_KEY=\nOTHER=1\n', encoding="utf-8")
            self.assertEqual(imagegen.read_env(path)["OPENAI_API_KEY"], "sk-test")
            old = os.getcwd()
            try:
                os.chdir(tmp)
                saved = {k: os.environ.pop(k) for k in imagegen.NAMES if k in os.environ}
                conf, found = imagegen.settings()
                os.environ.update(saved)
            finally:
                os.chdir(old)
            self.assertEqual(conf, {"OPENAI_API_KEY": "sk-test"})
            self.assertEqual(imagegen.choose(conf), "openai")
            with self.assertRaisesRegex(ValueError, "GEMINI_API_KEY"):
                imagegen.choose(conf, "gemini")
            with self.assertRaisesRegex(ValueError, "No image API key"):
                imagegen.choose({})

    def test_both_providers(self):
        for provider, base, path in (("openai", "https://api.openai.com/v1", "/images/edits"),
                                     ("gemini", "https://generativelanguage.googleapis.com/v1beta",
                                      "/models/gemini-3.1-flash-image:generateContent")):
            with self.subTest(provider=provider), TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "source.png").write_bytes(PNG)
                (root / ".env").write_text("OPENAI_API_KEY=sk-secret\nGEMINI_API_KEY=g-secret\n", encoding="utf-8")
                self.seen.clear()
                check = self.run_tool(root, "--check", "--provider", provider)
                self.assertEqual(check.returncode, 0, check.stderr)
                self.assertNotIn("secret", check.stdout)
                self.assertIn(base, check.stdout)
                self.assertFalse(self.seen)
                done = self.run_tool(root, "--provider", provider, "--image", "source.png",
                                     "--prompt", "Same person, 3x3 angles", "--out", "sheets/angles.png")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual((root / "sheets/angles.png").read_bytes(), PNG)
                log = json.loads((root / "sheets/angles.json").read_text(encoding="utf-8"))
                self.assertEqual(log["provider"], provider)
                self.assertNotIn("secret", json.dumps(log))
                (url, headers, body), = self.seen
                self.assertEqual(url, base + path)
                self.assertIn(b"Same person", body)
                if provider == "openai":
                    self.assertEqual(headers["authorization"], "Bearer sk-secret")
                    self.assertIn(b'name="image[]"; filename="source.png"', body)
                else:
                    self.assertEqual(headers["x-goog-api-key"], "g-secret")
                    self.assertEqual(json.loads(body)["contents"][0]["parts"][1]["inline_data"]["mime_type"], "image/png")
                again = self.run_tool(root, "--provider", provider, "--image", "source.png",
                                      "--prompt", "x", "--out", "sheets/angles.png")
                self.assertNotEqual(again.returncode, 0)
                self.assertEqual(len(self.seen), 1)

    def test_custom_base_cannot_redirect_environment_key(self):
        for prefix in ("OPENAI", "GEMINI"):
            with self.subTest(prefix=prefix), TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / ".env").write_text(f"{prefix}_BASE_URL=https://example.invalid/\n")
                for args in [("--check",), ("--prompt", "x", "--out", "new.png")]:
                    result = self.run_tool(root, *args, **{prefix + "_API_KEY": "secret"})
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(prefix + "_BASE_URL", result.stderr)
                    self.assertNotIn("secret", result.stderr)
                self.assertFalse(self.seen)

    def test_redirect_stops_request_and_releases_outputs(self):
        with TemporaryDirectory() as tmp:
            self.redirect = True
            result = self.run_tool(tmp, "--prompt", "x", "--out", "test.png", OPENAI_API_KEY="k")
            self.assertIn("HTTP 302", result.stderr)
            self.assertEqual(len(self.seen), 1)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_output_conflicts_stop_before_request(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "notes.json").write_text("keep")
            for target in ("notes.png", "notes.json/image.png"):
                result = self.run_tool(root, "--prompt", "x", "--out", target, OPENAI_API_KEY="k")
                self.assertNotEqual(result.returncode, 0)
            self.assertFalse(self.seen)
            self.assertFalse((root / "notes.png").exists())
            self.assertEqual((root / "notes.json").read_text(), "keep")

    def test_character_then_pose_guide(self):
        assets = SCRIPT.parents[1] / "assets"
        prompt = assets / "a-pose.txt"
        text = prompt.read_text(encoding="utf-8")
        guide = (assets / "a-pose.png").read_bytes()
        for provider in ("openai", "gemini"):
            with self.subTest(provider=provider), TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "original.png").write_bytes(PNG)
                (root / ".env").write_text("OPENAI_API_KEY=k\nGEMINI_API_KEY=k\n", encoding="utf-8")
                self.seen.clear()
                done = self.run_tool(root, "--provider", provider, "--image", "original.png",
                                     "--image", assets / "a-pose.png", "--prompt-file", prompt,
                                     "--out", "input/a-pose-1.png")
                self.assertEqual(done.returncode, 0, done.stderr)
                (_, _, body), = self.seen
                if provider == "openai":
                    self.assertIn(text.encode(), body)
                    first = body.index(b'filename="original.png"')
                    second = body.index(b'filename="a-pose.png"')
                    self.assertLess(first, second)
                    self.assertEqual(body[second:].split(b"\r\n\r\n", 1)[1][:len(guide)], guide)
                else:
                    parts = json.loads(body)["contents"][0]["parts"]
                    self.assertEqual(parts[0]["text"], text)
                    self.assertEqual([base64.b64decode(x["inline_data"]["data"]) for x in parts[1:]], [PNG, guide])
                log = json.loads((root / "input/a-pose-1.json").read_text(encoding="utf-8"))
                self.assertEqual([x["file"] for x in log["inputs"]], ["original.png", "a-pose.png"])
                self.assertEqual(log["prompt"], text)

if __name__ == "__main__":
    main()
