"""Offline tests for tools/export.py. Run: python3 -B tools/export_tests.py"""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export


class ExportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.tools = self.root / "tools"
        (self.tools / "templates").mkdir(parents=True)
        self.source = self.root / "source"
        self.skills = self.root / "skills"
        self.roblox = self.root / "roblox"
        self.private = self.root / "private" / "private.json"
        self.private.parent.mkdir()
        self.private.write_text(json.dumps({"FakePrivate": "REDACTED"}))
        self.manifest = {}
        for skill in export.SKILLS:
            self.write(self.skills / skill / "SKILL.md", f"{skill} body\n")
        self.write(self.skills / "gamedev/SKILL.md", "gamedev body\n")
        for name in export.ASSETS:
            self.write(self.skills / name, "" if name.endswith("_tests.py") else f"asset {name}\n")
        self.write(self.skills / "gamedev/references/roblox-visual-pass.md", "visual t3-pstack\n")
        self.write(self.skills / "gamedev/references/first-10-minutes.md", "minutes\n")
        for name in export.ROBLOX_FILES:
            self.write(self.roblox / "tools/roblox-toolchain" / name, f"tool {name}\n")

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run_main(self, *args):
        self.write(self.tools / "edits.json", json.dumps(self.manifest))
        self.slots = (mock.patch.object(export, "TOOLS", self.tools),
                      mock.patch.object(export, "PRIVATE", self.private),
                      mock.patch.object(export, "TEMPLATES", {}),
                      mock.patch.object(sys, "argv", ["export.py", *args]))
        for slot in self.slots:
            slot.start()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                export.main()
        finally:
            for slot in reversed(self.slots):
                slot.stop()

    def out_files(self, out):
        return [] if not out.exists() else sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())

    def common_args(self, out):
        return ["--source", str(self.source), "--skills", str(self.skills),
                "--roblox-root", str(self.roblox), "--out", str(out)]

    def test_temporary_sections(self):
        name = "AGENTS.global.md"
        out = self.root / "out"
        self.manifest[name] = []
        sonnet = "## Temporary: Sonnet 5.6 worker (2x Claude usage)\nKeep this.\n"
        self.write(self.source / name, "Start\n## Temporary: middle\n### Nested\nHide this.\n"
                   "## Permanent\nKeep me.\n" + sonnet + "## Temporary: last\nHide to EOF.")
        self.run_main(*self.common_args(out), "--only", name)
        self.assertEqual((out / name).read_text(), "Start\n## Permanent\nKeep me.\n" + sonnet)

    def test_stale_coordinator_anchor_preserves_output(self):
        name = "AGENTS.global.md"
        out = self.root / "out"
        self.manifest[name] = [[23, 0, 1, 0, "0" * 64, ""]]
        self.write(self.source / name, "Changed private rule\n")
        self.write(out / name, "Published\n")
        with self.assertRaisesRegex(ValueError, r"AGENTS.global.md near original line\(s\) 23: missing"):
            self.run_main(*self.common_args(out), "--only", name)
        self.assertEqual((out / name).read_text(), "Published\n")

    def test_references_exported(self):
        out = self.root / "out"
        self.run_main(*self.common_args(out))
        refs = ("skills/gamedev/references/roblox-visual-pass.md",
                "skills/gamedev/references/first-10-minutes.md",
                "skills/gamedev/references/random-rewards-check.md",
                "skills/gamedev/references/3d-style-picker.md",
                "skills/gamedev/references/blueprintbin.md")
        for rel in refs:
            self.assertIn(rel, self.out_files(out))
        self.assertEqual((out / refs[0]).read_text(), "visual mstack\n")
        self.assertEqual((out / refs[1]).read_text(), "minutes\n")
        for rel in refs[2:]:
            self.assertEqual((out / rel).read_text(), f"asset {rel[len('skills/'):]}\n")

    def test_skill_edits_apply_and_fail_when_stale(self):
        name = "skills/gamedev/SKILL.md"
        out = self.root / "out"
        digest = hashlib.sha256(b"gamedev body\n").hexdigest()
        self.manifest[name] = [[1, 0, 1, 0, digest, "public body\n"]]
        self.run_main(*self.common_args(out), "--only", name)
        self.assertEqual((out / name).read_text(), "public body\n")
        self.write(self.skills / "gamedev/SKILL.md", "changed body\n")
        with self.assertRaisesRegex(ValueError, "missing or ambiguous"):
            self.run_main(*self.common_args(out), "--only", name)
        self.assertEqual((out / name).read_text(), "public body\n")

    def test_only_writes_just_match(self):
        out = self.root / "out"
        self.run_main("--only", "skills/gamedev/SKILL.md", *self.common_args(out))
        self.assertEqual(self.out_files(out), ["skills/gamedev/SKILL.md"])
        self.assertEqual((out / "skills/gamedev/SKILL.md").read_text(), "gamedev body\n")

    def test_only_succeeds_with_stale_elsewhere(self):
        self.manifest = {"a.txt": [[1, 0, 1, 0, "0" * 64, "x"]], "b.txt": []}
        self.write(self.source / "b.txt", "b\n")
        out = self.root / "out"
        self.run_main("--only", "skills/gamedev/SKILL.md", *self.common_args(out))
        self.assertEqual(self.out_files(out), ["skills/gamedev/SKILL.md"])

    def test_full_reports_two_stale_and_writes_nothing(self):
        bad = [[1, 0, 1, 0, "0" * 64, "x"]]
        self.manifest = {"a.txt": bad, "b.txt": bad, "c.txt": []}
        for name in ("a.txt", "b.txt", "c.txt"):
            self.write(self.source / name, "text\n")
        out = self.root / "out"
        with self.assertRaises(ValueError) as caught:
            self.run_main(*self.common_args(out))
        message = str(caught.exception)
        self.assertIn("a.txt", message)
        self.assertIn("b.txt", message)
        self.assertIn("--only", message)
        self.assertFalse(out.exists())

    def test_unknown_only_errors(self):
        out = self.root / "out"
        with self.assertRaises(ValueError) as caught:
            self.run_main("--only", "skills/nope/", *self.common_args(out))
        self.assertIn("skills/nope/", str(caught.exception))
        self.assertFalse(out.exists())

    def test_only_repeated_exports_all_matches(self):
        out = self.root / "out"
        self.run_main("--only", "skills/gamedev/SKILL.md", "--only", "skills/design/SKILL.md",
                      *self.common_args(out))
        self.assertEqual(self.out_files(out),
                         ["skills/design/SKILL.md", "skills/gamedev/SKILL.md"])

    def test_only_repeated_with_unknown_errors(self):
        out = self.root / "out"
        with self.assertRaises(ValueError) as caught:
            self.run_main("--only", "skills/gamedev/SKILL.md", "--only", "skills/nope/",
                          *self.common_args(out))
        self.assertIn("skills/nope/", str(caught.exception))
        self.assertFalse(out.exists())

    def test_selected_private_literal_rejected(self):
        self.write(self.skills / "gamedev/SKILL.md", "contains fakeprivate word\n")
        out = self.root / "out"
        with self.assertRaises(ValueError) as caught:
            self.run_main("--only", "skills/gamedev/SKILL.md", *self.common_args(out))
        self.assertIn("leak gate", str(caught.exception))
        self.assertEqual(self.out_files(out), [])

    def test_selected_email_rejected(self):
        self.write(self.skills / "gamedev/SKILL.md", "mail " + "user" + "@" + "mail.invalid" + "\n")
        out = self.root / "out"
        with self.assertRaises(ValueError) as caught:
            self.run_main("--only", "skills/gamedev/SKILL.md", *self.common_args(out))
        self.assertIn("leak gate", str(caught.exception))
        self.assertEqual(self.out_files(out), [])


if __name__ == "__main__":
    unittest.main()
