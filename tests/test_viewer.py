"""The viewer page embeds the model's own files and only points to the user's Core and built Framework."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import gzip
import importlib.util
from io import StringIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

import setup
import viewer
import viewer_catalog

CORE_MARK = "/* stand-in core: must never be copied into a page */"
FRAMEWORK_MARK = "/* stand-in framework: must never be copied into a page */"
# Stand-in Framework sources at the paths framework-entry.js imports (no Live2D code).
STUB_MODULES = {
    "live2dcubismframework.ts": ["CubismFramework", "Option", "LogLevel"],
    "model/cubismusermodel.ts": ["CubismUserModel"],
    "cubismmodelsettingjson.ts": ["CubismModelSettingJson"],
    "math/cubismmatrix44.ts": ["CubismMatrix44"],
    "motion/cubismmotion.ts": ["CubismMotion"],
    "motion/cubismexpressionmotion.ts": ["CubismExpressionMotion"],
    "effect/cubismeyeblink.ts": ["CubismEyeBlink"],
    "physics/cubismphysics.ts": ["CubismPhysics"],
    "rendering/cubismrenderer_webgl.ts": ["CubismRenderer_WebGL"],
}


def write_model(folder, refs_extra=None):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "m.moc3").write_bytes(b"MOC3" + bytes(range(256)) * 4)
    (folder / "t.png").write_bytes(b"\x89PNG\r\n\x1a\nnot-a-real-png")
    (folder / "e").mkdir(exist_ok=True)
    (folder / "e" / "happy.exp3.json").write_text('{"Type":"Live2D Expression","Parameters":[]}')
    refs = {"Moc": "m.moc3", "Textures": ["t.png"],
            "Expressions": [{"Name": "happy", "File": "e/happy.exp3.json"}]}
    refs.update(refs_extra or {})
    (folder / "m.model3.json").write_text(json.dumps({"Version": 3, "FileReferences": refs}))
    return folder / "m.model3.json"


def embedded(page):
    manifest = json.loads(re.search(r'id="l2v-manifest">(.*?)</script>', page, re.S).group(1))
    files = {}
    for name, fid in manifest["files"].items():
        b64 = re.search(rf'id="{fid}">([^<]*)</script>', page).group(1)
        files[name] = gzip.decompress(base64.b64decode(b64))
    return manifest, files


class ViewerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.core = self.root / "sdk" / "live2dcubismcore.min.js"
        self.core.parent.mkdir()
        self.core.write_text(CORE_MARK)
        self.framework = self.root / "sdk" / "framework.js"
        self.framework.write_text(FRAMEWORK_MARK)
        env = patch.dict(os.environ, AGENT_LIVE2D_HOME=str(self.root / "home"))
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CUBISM_WEB_CORE", None)
        os.environ.pop("CUBISM_WEB_FRAMEWORK", None)

    def run_viewer(self, *args):
        err = StringIO()
        with redirect_stdout(StringIO()), redirect_stderr(err):
            code = viewer.main([str(a) for a in args])
        return code, err.getvalue()

    def test_template_names_in_model_data_remain_literal(self):
        model = write_model(self.root / "model")
        title = "A @ASSETS@ and @SCRIPT@"
        page = viewer.page(viewer.Source(model), self.core, self.framework, title)
        manifest, _ = embedded(page)
        self.assertEqual(manifest["title"], title)
        self.assertIn(f'<span class="name" id="model-name">{title}</span>', page)

    def test_page_embeds_model_files_and_links_the_core(self):
        model = write_model(self.root / "model")
        out = self.root / "v.html"
        code, err = self.run_viewer(model, "--out", out, "--core", self.core, "--framework", self.framework)
        self.assertEqual(code, 0, err)
        page = out.read_text(encoding="utf-8")
        self.assertNotIn(CORE_MARK, page)
        self.assertNotIn(FRAMEWORK_MARK, page)
        self.assertIn(f'<script src="{self.core.as_uri()}"></script>', page)
        self.assertIn(f'<script src="{self.framework.as_uri()}"></script>', page)
        self.assertIsNone(re.search(r"@[A-Z_]+@", page))   # every placeholder of the template was filled
        self.assertIn("color-scheme: light;", page)
        self.assertNotIn("data-theme", page)
        self.assertNotIn('id="theme"', page)
        self.assertIn(
            '<a id="credit" href="https://no-lang.com/?utm_source=live2d-preview'
            '&amp;utm_medium=referral&amp;utm_campaign=image-to-live2d" target="_blank" rel="noopener">',
            page,
        )
        manifest, files = embedded(page)
        self.assertEqual(manifest["model3"], "m.model3.json")
        self.assertEqual(manifest["catalog"]["expressions"][0]["label"], {"ja": "笑顔", "en": "Happy"})
        for name in ("m.model3.json", "m.moc3", "t.png", "e/happy.exp3.json"):
            self.assertEqual(files[name], (self.root / "model" / name).read_bytes())

    def test_relative_pose_reference(self):
        model = write_model(self.root / "model", {"Moc": "./m.moc3", "Pose": "./p.pose3.json"})
        (model.parent / "p.pose3.json").write_bytes(b'{"Groups":[]}')
        page = viewer.page(viewer.Source(model), self.core, self.framework, "")
        _, files = embedded(page)
        self.assertEqual(files["p.pose3.json"], b'{"Groups":[]}')
        self.assertIn("m.moc3", files)

    def test_zip_input_matches_the_folder(self):
        folder = self.root / "model"
        write_model(folder)
        zpath = self.root / "m.zip"
        with zipfile.ZipFile(zpath, "w") as z:
            for p in folder.rglob("*"):
                if p.is_file():
                    z.write(p, "inner/" + p.relative_to(folder).as_posix())
        out = self.root / "z.html"
        self.assertEqual(self.run_viewer(zpath, "--out", out, "--core", self.core, "--framework", self.framework)[0], 0)
        _, files = embedded(out.read_text(encoding="utf-8"))
        self.assertEqual(files["inner/m.moc3"], (folder / "m.moc3").read_bytes())

    def test_viewer_title_omits_generic_name_and_preserves_custom_names(self):
        model = write_model(self.root / "model").rename(self.root / "model" / "Live2D.model3.json")
        for i, (args, name) in enumerate((([], ""), (["--title", " live2d "], ""),
                                          (["--title", "A & B"], "A &amp; B"))):
            with self.subTest(args=args):
                out = self.root / f"viewer-{i}.html"
                code, err = self.run_viewer(model, "--out", out, "--core", self.core, "--framework", self.framework, *args)
                self.assertEqual(code, 0, err)
                page = out.read_text(encoding="utf-8")
                self.assertIn(f'id="model-name">{name}</span>', page)
                title = f"{name} — Avatar Viewer" if name else "Avatar Viewer"
                self.assertIn(f"<title>{title}</title>", page)
                self.assertIn('data-lang="ja"', page)
                self.assertIn('data-lang="en"', page)

    def test_stops_without_the_core_or_framework_and_writes_nothing(self):
        model = write_model(self.root / "model")
        for flags in ([], ["--core", self.core], ["--framework", self.framework]):
            out = self.root / "none.html"
            code, err = self.run_viewer(model, "--out", out, *flags)
            self.assertEqual(code, 2)
            self.assertIn("Cubism SDK for Web", err)
            self.assertIn("existing previews", err)
            self.assertFalse(out.exists())

    def test_core_recorded_by_setup_is_used(self):
        home = self.root / "home"
        home.mkdir()
        (home / "config.json").write_text(json.dumps({"web_core": str(self.core), "web_framework": str(self.framework)}))
        out = self.root / "cfg.html"
        self.assertEqual(self.run_viewer(write_model(self.root / "model"), "--out", out)[0], 0)
        self.assertIn(self.core.as_uri(), out.read_text(encoding="utf-8"))
        self.assertIn(self.framework.as_uri(), out.read_text(encoding="utf-8"))

    def test_rejects_references_outside_the_model(self):
        (self.root / "secret.txt").write_text("x")
        model = write_model(self.root / "model", {"Physics": "../secret.txt"})
        code, err = self.run_viewer(model, "--out", self.root / "bad.html", "--core", self.core, "--framework", self.framework)
        self.assertEqual(code, 2)
        self.assertIn("outside the model", err)

    def test_does_not_overwrite(self):
        out = self.root / "exists.html"
        out.write_text("keep")
        code, _ = self.run_viewer(write_model(self.root / "model"), "--out", out, "--core", self.core, "--framework", self.framework)
        self.assertEqual(code, 2)
        self.assertEqual(out.read_text(), "keep")


class CatalogTests(unittest.TestCase):
    """What the page lists comes from the model, so added expressions, gestures and groups show up."""

    def test_export_formats_share_controls_and_keep_their_playback_names(self):
        faces = {"custom_eye_shadow": {"Label": {"ja": "目元に影", "en": "Shadowed eyes"}}}
        gestures = {"custom_wink": {"Label": {"ja": "ウインク", "en": "Wink"}}}
        motions = {"Idle": [{"Type": "L", "File": "listen.motion3.json"}],
                   "Motion": [{"Type": "wave", "File": "wave.motion3.json"},
                              {"Type": "custom_wink", "File": "wink.motion3.json"}]}

        def controls(names, **fields):
            entries = [{"Name": name, "File": f"e/{i}.exp3.json"} for i, name in enumerate(names)]
            catalog = viewer_catalog.catalog({"Version": 3, "FileReferences": {
                "Expressions": entries, "Motions": motions}, **fields})
            self.assertEqual([e.pop("name") for e in catalog["expressions"]], names)
            return catalog

        plain = controls(["happy", "custom_eye_shadow"], CustomExpressions=faces, CustomMotions=gestures)
        tagged = controls(["NOLANG_E_happy_01", "NOLANG_E_custom_eye_shadow"],
                          NolangSchemaVersion=1, NolangCustomExpressions=faces, NolangCustomMotions=gestures)
        self.assertEqual(plain, tagged)
        self.assertEqual([e["label"] for e in plain["expressions"]],
                         [{"ja": "笑顔", "en": "Happy"}, faces["custom_eye_shadow"]["Label"]])
        self.assertEqual(plain["gestures"][1]["label"], gestures["custom_wink"]["Label"])
        self.assertTrue(plain["gestures"][1]["reaction"])

    def test_expression_labels_prefer_names_to_file_numbers(self):
        entries = [{"Name": "softSmile", "File": "e/01.exp3.json"},
                   {"Name": "happy_tears", "File": "e/02.exp3.json"},
                   {"Name": "照れ笑い", "File": "e/03.exp3.json"},
                   {"File": "e/eyes_closed.exp3.json"}]
        items = viewer_catalog.catalog({"FileReferences": {"Expressions": entries}})["expressions"]
        self.assertEqual([e["label"]["ja"] for e in items], ["Soft Smile", "Happy tears", "照れ笑い", "Eyes closed"])
        self.assertEqual([e["name"] for e in items], ["softSmile", "happy_tears", "照れ笑い", "eyes_closed"])

    def test_reactions_keep_motion_indices_and_shortcuts(self):
        settings = {"FileReferences": {"Motions": {
            "Motion": [{"Type": "custom_double_take", "File": "a.motion3.json"},
                       {"Type": "custom_thumbs_up_wink", "File": "b.motion3.json"},
                       {"Tag": "custom_wink", "File": "c.motion3.json"},
                       {"File": "m/custom_laugh_sway.motion3.json"},
                       {"Type": "custom_greeting", "File": "d.motion3.json"}],
            "Idle": [{"Type": "L", "File": "L.motion3.json"}]}}}
        cat = viewer_catalog.catalog(settings)
        motions = cat["gestures"]
        self.assertEqual([m["reaction"] for m in motions], [True, False, True, True, False])
        self.assertEqual([m["index"] for m in motions], list(range(5)))
        self.assertEqual([m["key"] for m in motions], list("QWERT"))
        self.assertEqual([m["tag"] for m in cat["idles"]], ["L"])

    def test_lists_names_and_keys_come_from_the_model(self):
        expressions = [{"Name": "NOLANG_E_custom_shy_smile_01", "File": "e/shy.exp3.json"}]
        expressions += [{"Name": f"NOLANG_E_happy_{k:02d}", "File": f"e/h{k}.exp3.json"} for k in range(11)]
        settings = {
            "FileReferences": {"Expressions": expressions, "Motions": {
                "Idle": [{"Type": "S", "File": "m/s.motion3.json"}],
                "Motion": [{"Type": "nod", "File": "m/nod.motion3.json"},
                           {"Type": "custom_peace", "File": "m/peace.motion3.json"}],
                "Greeting": [{"File": f"m/g{k:02d}.motion3.json"} for k in range(30)]}},
            "NolangCustomExpressions": {"custom_shy": {"Label": {"ja": "照れ", "en": "Shy"}},
                                        "custom_shy_smile": {"Label": {"ja": "照れ笑い", "en": "Shy smile"}}},
            "NolangCustomMotions": {"custom_peace": {"Label": {"ja": "ピース", "en": "Peace sign"}}},
        }
        cdi = {"Parameters": [{"Id": "ParamExtra", "Name": "追加の動き", "GroupId": "G"}],
               "ParameterGroups": [{"Id": "G", "Name": "追加"}]}
        cat = viewer_catalog.catalog(settings, cdi)
        self.assertEqual(len(cat["expressions"]), 12)
        self.assertEqual(cat["expressions"][0]["label"]["ja"], "照れ笑い")
        self.assertEqual([x["key"] for x in cat["expressions"]], list("234567890") + ["", "", ""])
        self.assertEqual(len(cat["gestures"]), 32)
        self.assertEqual([g["label"]["ja"] for g in cat["gestures"][:2]], ["うなずく", "ピース"])
        self.assertEqual(cat["gestures"][2]["label"]["ja"], "g00")
        self.assertEqual(cat["gestures"][25]["key"], "M")
        self.assertEqual(cat["gestures"][26]["key"], "")
        self.assertEqual([i["label"]["ja"] for i in cat["idles"]], ["話す時"])
        self.assertEqual(cat["params"]["names"]["ParamExtra"], {"ja": "追加の動き"})
        self.assertEqual(cat["params"]["groups"]["ParamExtra"], "追加")


# Drives the page's controls in Node with a stand-in stage that records what it is told to do.
TOGGLE_HARNESS = r"""
const assert = require("assert");
require(process.argv[process.argv.length - 1]);
const L2V = globalThis.L2V;
const stage = {
  finished: true, idle: "unset", expression: "unset",
  setExpression(x) { this.expression = x; },
  stopMotions() { this.idle = null; this.finished = true; },
  startIdle(m) { this.idle = m; },
  playGesture(m) { this.finished = false; return m; },
  gestureFinished() { return this.finished; },
  frame() {}, draw() {}, resetPhysics() {},
};
const app = new L2V.App({ catalog: { expressions: [], gestures: [], idles: [], normal: { key: "1" },
  params: { names: {}, groups: {}, layout: [] } } }, {}, {}, {});
app.stage = stage;
app.expressions = [{ key: "2", stage: "smile" }, { key: "3", stage: "shy" }];
app.gestures = [{ key: "Q", stage: { duration: 2 } }, { key: "W", stage: { duration: 1 }, reaction: true }];
app.idles = [{ stage: "breath" }, { stage: "listen" }];
app.idle = app.idles[0];
app.buildKeys();
app.pins.set(4, 0.5);
const press = (key, more = {}) => {
  const e = { key, target: null, prevented: false, preventDefault() { this.prevented = true; }, ...more };
  app.key(e);
  return e;
};

// Expressions: choosing the chosen one goes back to the normal face; the normal face stays.
press("2");
assert.strictEqual(app.expressionIndex, 0);
press("2");
assert.strictEqual(app.expressionIndex, -1);
assert.strictEqual(stage.expression, null);
press("3"); press("2");
assert.strictEqual(app.expressionIndex, 0);
app.toggleExpression(-1); app.toggleExpression(-1);
assert.strictEqual(app.expressionIndex, -1);

// A held key repeats, through a shortcut or on a focused button, and switches nothing.
press("2");
assert.ok(press("2", { repeat: true }).prevented);
assert.strictEqual(app.expressionIndex, 0);
assert.ok(press("Enter", { repeat: true, target: { closest: () => ({}) } }).prevented);
press("Q");
press("Q", { repeat: true });
assert.strictEqual(app.oneShot.entry, app.gestures[0]);

// Gestures and reactions: choosing the playing one stops it and goes back to the chosen idle.
press("Q");
assert.strictEqual(app.oneShot, null);
assert.strictEqual(app.current, null);
assert.strictEqual(stage.idle, "breath");
assert.strictEqual(app.expressionIndex, 0);     // independent of the expression
press("W"); press("Q");
assert.strictEqual(app.oneShot.entry, app.gestures[0]);

// Stopped while paused or scrubbed, it stays stopped; play and the time bar do not bring it back.
app.togglePause();
assert.ok(app.paused);
press("Q");
assert.ok(!app.paused);
assert.strictEqual(app.oneShot, null);
app.togglePause(); app.togglePause();
assert.strictEqual(app.oneShot, null);
app.replayTo(1);
assert.strictEqual(app.oneShot, null);
app.toggleGesture(1);
app.replayTo(0.5);
assert.ok(app.paused);
app.toggleGesture(1);
assert.ok(!app.paused);
assert.strictEqual(app.oneShot, null);
app.frame(0.1);
assert.strictEqual(app.oneShot, null);

// A finished one plays again, and the time bar still shows any moment of it.
press("Q");
stage.finished = true;
app.frame(0.1);
assert.strictEqual(app.oneShot, null);
assert.strictEqual(app.current, app.gestures[0]);
app.replayTo(1.5);
assert.strictEqual(app.oneShot.entry, app.gestures[0]);
app.togglePause();
stage.finished = true;
app.frame(0.1);
press("Q");
assert.strictEqual(app.oneShot.entry, app.gestures[0]);

// Idle: choosing the chosen one goes to none, without stopping a gesture that plays.
app.toggleIdle(0);
assert.strictEqual(app.idle, null);
assert.strictEqual(app.oneShot.entry, app.gestures[0]);
app.toggleIdle(-1);
assert.strictEqual(app.idle, null);
press("Q");
assert.strictEqual(stage.idle, null);
app.toggleIdle(1); app.toggleIdle(1);
assert.strictEqual(app.idle, null);
app.toggleIdle(0);
assert.strictEqual(stage.idle, "breath");

// Values moved by hand stay.
assert.deepStrictEqual([...app.pins], [[4, 0.5]]);
"""


@unittest.skipIf(shutil.which("node") is None, "needs Node.js")
class ToggleTests(unittest.TestCase):
    """Pressing a chosen expression, gesture, reaction or idle again lets it go."""

    def test_buttons_and_shortcuts_switch_on_and_off(self):
        app = Path(viewer.__file__).resolve().parent / "viewer" / "app.js"
        run = subprocess.run(["node", "-e", TOGGLE_HARNESS, str(app)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_auto_blink_preserves_a_wink(self):
        stage = Path(viewer.__file__).resolve().parent / "viewer" / "stage.js"
        script = """
        require(process.argv[1]);
        const s = Object.create(L2V.Stage.prototype), eyes = [0, 1];
        s.model = { loadParameters() {}, update() {}, getParameterValueById: i => eyes[i],
                    multiplyParameterValueById: (i, value) => eyes[i] *= value };
        const manager = { updateMotion() {} };
        s.user = { motionManager: () => manager, expressionManager: () => manager, pose: () => null };
        s.blinkIds = [0, 1];
        s.eyeBlink = { updateParameters: () => eyes.fill(0.5) };
        s.frame(1 / 30, { blink: true, pins: [] }, false);
        require("node:assert").deepStrictEqual(eyes, [0, 0.5]);
        """
        subprocess.run(["node", "-e", script, str(stage)], check=True)


class WebSetupTests(unittest.TestCase):
    @unittest.skipIf(importlib.util.find_spec("esbuild_bin") is None, "esbuild is installed by setup --web-only")
    def test_keeps_only_the_core_and_the_built_framework(self):
        with TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            zpath = tmp / "CubismSdkForWeb-5-r.5.zip"
            top = "CubismSdkForWeb-5-r.5/"
            with zipfile.ZipFile(zpath, "w") as z:
                z.writestr(top + "CHANGELOG.md", "# Changelog\n\n## [5-r.5] - 2026-04-02\n")
                z.writestr(top + "Core/live2dcubismcore.min.js", CORE_MARK)
                z.writestr(top + "Core/LICENSE.md", "license")
                z.writestr(top + "Framework/LICENSE.md", "framework license")
                for path, names in STUB_MODULES.items():
                    z.writestr(top + "Framework/src/" + path, "".join(f"export class {n} {{}}\n" for n in names))
                z.writestr(top + "Framework/Shaders/WebGL/stub.frag", "void main() {}")
                z.writestr(top + "Samples/Resources/x.moc3", "sample")
            with zipfile.ZipFile(zpath) as z:
                z.extractall(tmp / "extracted")
            for src in (zpath, tmp / "extracted" / top):   # the zip, or the folder it was extracted into
                home = tmp / f"home-{src.suffix or 'folder'}"
                with self.subTest(src=src.name), redirect_stdout(StringIO()):
                    core, framework, version = setup.install_web(src, home)
                self.assertEqual(core.read_text(), CORE_MARK)
                self.assertEqual(version, "[5-r.5] - 2026-04-02")
                built = framework.read_text()
                self.assertIn("L2VFramework", built)
                self.assertIn('"stub.frag"', built)   # shaders come with the bundle for file:// pages
                kept = sorted(p.relative_to(home).as_posix() for p in home.rglob("*") if p.is_file())
                self.assertEqual(kept, ["web/CubismSdkForWeb-5-r.5/Core/LICENSE.md",
                                        "web/CubismSdkForWeb-5-r.5/Core/live2dcubismcore.min.js",
                                        "web/CubismSdkForWeb-5-r.5/Framework-LICENSE.md",
                                        "web/CubismSdkForWeb-5-r.5/framework.js",
                                        "web/CubismSdkForWeb-5-r.5/framework.stamp.json"])


if __name__ == "__main__":
    unittest.main()
