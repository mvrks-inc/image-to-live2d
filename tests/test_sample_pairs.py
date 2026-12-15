"""Sampling must cover the advertised controls without passing for a full run."""
from contextlib import redirect_stderr
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from audition import pair_plan, pair_report, representative_pairs, selection, table, verify_pairs, record


class ModelPreviews(TestCase):
    def test_reel_uses_all_groups_and_untagged_files(self):
        refs = {"Motions": {
            "TapBody": [{"File": "motions/tap.motion3.json"}],
            "Idle": [{"Type": "S", "File": "talk.motion3.json"},
                     {"File": "motions/slow.motion3.json"}, {"Tag": "L", "File": "listen.motion3.json"}],
            "Expression": [{"File": "blink.motion3.json"}],
            "Motion": [{"Type": "wave", "File": "greeting.motion3.json"}],
        }}
        rows = selection(refs, None)
        self.assertEqual([row[1] for row in rows], ["slow", "L", "tap", "blink", "wave", "S"])
        self.assertEqual(selection(refs, ["Idle/S", "tap", "Idle/slow"]), [rows[5], rows[2], rows[0]])
        self.assertEqual(selection({"Motions": {"Idle": [{"File": "breath.motion3.json"}]}}, None),
                         [("Idle", "breath", "breath.motion3.json")])

    def test_held_expressions_across_groups(self):
        refs = {
            "Expressions": [{"Name": name} for name in ("笑顔", "NOLANG_P_tint", "happy")],
            "Motions": {
                "Motion": [{"File": "motions/wave.motion3.json"}],
                "Tap": [{"File": "tap.motion3.json", "Type": "greet"}],
                "Idle": [{"File": "breath.motion3.json"}],
                "Expression": [{"File": "blink.motion3.json"}],
            },
        }
        package = BytesIO()
        with ZipFile(package, "w") as z:
            z.writestr("model/item.model3.json", json.dumps({"FileReferences": refs}))
            for entries in refs["Motions"].values():
                for entry in entries:
                    z.writestr("model/" + entry["File"], json.dumps({"Meta": {"Duration": 1}}))
        with redirect_stderr(StringIO()) as warning:
            all_pairs = pair_plan(package, None)
            sample = pair_plan(package, None, sample=True)
            with self.assertRaisesRegex(ValueError, "one-shot"):
                pair_plan(package, ["Idle/breath"])
        self.assertIn("moving expressions", warning.getvalue())
        self.assertEqual([(name, tag) for name, tag, _, _ in all_pairs],
                         [("笑顔", "wave"), ("笑顔", "greet"), ("happy", "wave"), ("happy", "greet")])
        self.assertEqual(sample, [("happy", "wave", "motions/wave.motion3.json", 30),
                                  ("笑顔", "greet", "tap.motion3.json", 30)])


class PairSampling(TestCase):
    def test_standard_uses_and_aliases(self):
        names = [f"NOLANG_E_{t}_01" for t in "happy surprise thinking sad angry excited".split()]
        auto = "wave custom_present point custom_think shake_head fist_pump custom_finger_heart".split()
        standard = "wave emphasize point thinking shake_head fist_pump".split()
        for actions, picks in ((auto, (0, 1, 2, 3, 4, 5, 0)), (standard, (0, 1, 2, 3, 4, 5))):
            rows = representative_pairs(names, [(a, a+".json", 30) for a in actions])
            self.assertEqual([r[0] for r in rows], [names[i] for i in picks])
            self.assertEqual([r[1] for r in rows], actions)

    def test_reactions_use_registered_expression_names(self):
        names = [f"NOLANG_E_{t}_01" for t in "happy surprise thinking sad angry excited".split()]
        effects = {"shadow_smile": "eye_shadow", "blank_stare": "dull_eyes",
                   "star_bounce": "star_eyes", "tear_up": "tears",
                   "stunned": "stunned_eyes", "cheek_puff": "puffed_cheeks"}
        names.extend("NOLANG_E_custom_" + x for x in reversed(effects.values()))
        actions = "wave custom_present point custom_finger_heart".split()
        actions.extend("custom_" + x for x in [*effects, "double_take", "sulk", "ear_flick"])
        actions.extend(["point", "point"])
        rows = representative_pairs(names, [(a, f"{i}.json", 30) for i, a in enumerate(actions)])
        self.assertEqual({r[0] for r in rows}, set(names))
        self.assertEqual([r[1] for r in rows], actions)
        paired = {r[1]:r[0] for r in rows}
        for tag, face in effects.items():
            self.assertEqual(paired["custom_" + tag], "NOLANG_E_custom_" + face)

    def test_custom_counts_and_same_tag_different_files(self):
        for e, m in [(1, 1), (5, 2), (2, 5), (4, 4)]:
            names = [f"NOLANG_E_custom_{i}" for i in range(e)]
            motions = [("repeat", str(i)+".json", 60+i) for i in range(m)]
            rows = representative_pairs(names, motions)
            self.assertEqual({r[0] for r in rows}, set(names))
            self.assertEqual({r[1:] for r in rows}, set(motions))
            self.assertEqual(len(rows), max(m, e))
            self.assertEqual(len(rows), len(set(rows)))

    def test_scopes_are_not_interchangeable(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root/"test.zip"
            faces = [{"Name": "NOLANG_E_"+x+"_01"} for x in ("one","two")]
            actions = [{"Type": x, "File": x+".json"} for x in ("left","right")]
            refs = {"Expressions": faces, "Motions": {"Motion": actions}}
            with ZipFile(package, "w") as z:
                z.writestr("item.model3.json", json.dumps({"FileReferences": refs}))
                for item in actions:
                    z.writestr(item["File"], json.dumps({"Meta": {"Duration": 1}}))
            self.assertEqual(len(pair_plan(package, None)), 4)
            subset = pair_plan(package, None, sample=True)
            self.assertEqual(len(subset), 2)
            self.assertEqual({r[1] for r in pair_plan(package, ["left"], sample=True)}, {"left"})
            (root/"pairs").mkdir()
            rows = [["expression", "motion", "frames", "clip"]]
            for i, (name, tag, _, n) in enumerate(subset, 1):
                file = f"pairs/{i:03d}.mp4"
                (root/file).write_bytes(b"test")
                rows.append([name, tag, n, file])
            table(root/"pairs.tsv",rows)
            with patch("audition.frames", return_value=30):
                report = pair_report(root,subset,None)
                def save(label):
                    data = {"package":record(package),"fps":30,label:report}
                    (root/"index.json").write_text(json.dumps(data),encoding="utf-8")
                save("sample_pairs")
                verify_pairs(package, root, sample=True)
                with self.assertRaisesRegex(ValueError, "scope"):
                    verify_pairs(package, root)
                save("pairs")
                with self.assertRaisesRegex(ValueError, "missing"):
                    verify_pairs(package, root)
                with self.assertRaisesRegex(ValueError, "scope"):
                    verify_pairs(package, root, sample=True)
                save("sample_pairs")
                (root/"pairs/001.mp4").write_bytes(b"altered")
                with self.assertRaisesRegex(ValueError, "match the record"):
                    verify_pairs(package, root, sample=True)
