import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPT = Path(__file__).with_name("skill-groups.py")
spec = importlib.util.spec_from_file_location("skill_groups", SCRIPT)
skill_groups = importlib.util.module_from_spec(spec)
spec.loader.exec_module(skill_groups)
GROUPS = skill_groups.GROUPS

BODY = (
    "Body ---\n"
    "disable-model-invocation is mentioned here.\n"
    "---\n"
)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "skills"
        self.links = Path(self.tmp.name) / "claude-skills"
        self.root.mkdir()
        self.originals = {}
        for router, members in GROUPS.items():
            d = self.root / router
            d.mkdir()
            text = "---\nname: %s\ndescription: router\n---\nMembers: %s\n" % (
                router, ", ".join(members)
            )
            (d / "SKILL.md").write_bytes(text.encode())
        for members in GROUPS.values():
            for name in members:
                d = self.root / name
                (d / "agents").mkdir(parents=True)
                text = (
                    "---\nname: %s\ndescription: |\n  line one\n  line two\n"
                    "metadata:\n  nested: true\n---\n" % name
                ) + BODY
                data = text.encode()
                (d / "SKILL.md").write_bytes(data)
                (d / "agents" / "openai.yaml").write_bytes(b"name: test\ndescription: test\n")
                self.originals[name] = data

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(self.root),
             "--claude-links", str(self.links), *args],
            capture_output=True, text=True,
        )

    def snapshot(self):
        out = {}
        for base in (self.root, self.links):
            if not base.exists():
                continue
            for p in sorted(base.rglob("*")):
                key = (base.name, str(p.relative_to(base)))
                if p.is_symlink():
                    out[key] = ("link", os.readlink(p))
                elif p.is_file():
                    out[key] = ("file", p.read_bytes())
                elif p.is_dir():
                    out[key] = ("dir", None)
        return out


class SkillGroupsTests(Base):
    def test_apply_twice_identical_and_body_untouched(self):
        name = "apple-design"
        original = self.originals[name]
        r = self.cli("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        first = self.snapshot()
        updated = (self.root / name / "SKILL.md").read_bytes()
        self.assertIn(BODY.encode(), updated)
        self.assertIn(b"  line one\n  line two\nmetadata:\n  nested: true\n", updated)
        self.assertEqual(updated.count(b"disable-model-invocation"), 2)
        self.assertIn(b"  nested: true\ndisable-model-invocation: true\n---\n", updated)
        r = self.cli("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.snapshot(), first)
        self.assertEqual((self.root / name / "SKILL.md").read_bytes(), updated)
        self.assertNotEqual(updated, original)
        r = self.cli("--check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(r.stdout.strip().splitlines()), 1)

    def test_existing_policy_true_becomes_false_preserving_rest(self):
        name = "cli-creator"
        yaml_path = self.root / name / "agents" / "openai.yaml"
        yaml_path.write_bytes(
            b"name: cli\ndescription: d\npolicy:\n"
            b"  allow_implicit_invocation: true\n  other: keep\nextra: tail\n"
        )
        os.chmod(yaml_path, 0o640)
        r = self.cli("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(
            yaml_path.read_bytes(),
            b"name: cli\ndescription: d\npolicy:\n"
            b"  allow_implicit_invocation: false\n  other: keep\nextra: tail\n",
        )
        self.assertEqual(os.stat(yaml_path).st_mode & 0o777, 0o640)

    def test_missing_openai_yaml_is_created(self):
        name = "emil-design-eng"
        agents = self.root / name / "agents"
        (agents / "openai.yaml").unlink()
        agents.rmdir()
        r = self.cli("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(
            (agents / "openai.yaml").read_bytes(),
            b"policy:\n  allow_implicit_invocation: false\n",
        )

    def test_apply_then_show_restores_skill_md_byte_for_byte(self):
        name = "ui-research"
        original = self.originals[name]
        r = self.cli("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotEqual((self.root / name / "SKILL.md").read_bytes(), original)
        r = self.cli("--show", name)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.root / name / "SKILL.md").read_bytes(), original)
        yaml = (self.root / name / "agents" / "openai.yaml").read_text()
        self.assertIn("allow_implicit_invocation: true", yaml)

    def test_missing_frontmatter_writes_nothing(self):
        (self.root / "ui-research" / "SKILL.md").write_bytes(b"no frontmatter here\n")
        before = self.snapshot()
        r = self.cli("--apply")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("frontmatter", r.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.links.exists())

    def test_missing_skill_md_writes_nothing(self):
        (self.root / "ui-research" / "SKILL.md").unlink()
        before = self.snapshot()
        r = self.cli("--apply")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.links.exists())

    def test_check_catches_skill_flag_wiped_by_update(self):
        name = "swiftui-pro"
        r = self.cli("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        path = self.root / name / "SKILL.md"
        path.write_bytes(path.read_bytes().replace(b"disable-model-invocation: true\n", b""))
        before = self.snapshot()
        r = self.cli("--check")
        self.assertEqual(r.returncode, 1)
        self.assertIn(name, r.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_existing_non_matching_link_is_not_overwritten(self):
        self.links.mkdir()
        wrong_target = str(Path(self.tmp.name) / "elsewhere")
        os.symlink(wrong_target, self.links / "gamedev")
        (self.links / "design").write_bytes(b"not a link\n")
        before = self.snapshot()
        r = self.cli("--apply")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("link is not", r.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertTrue((self.links / "gamedev").is_symlink())
        self.assertEqual(os.readlink(self.links / "gamedev"), wrong_target)
        self.assertEqual((self.links / "design").read_bytes(), b"not a link\n")

    def test_missing_grouped_member_is_skipped_and_named(self):
        shutil.rmtree(self.root / "apple-design")
        shutil.rmtree(self.root / "roblox-dev-skill")
        r = self.cli("--apply")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.strip().splitlines()
        self.assertIn("not installed: apple-design, roblox-dev-skill", lines)
        self.assertFalse((self.root / "apple-design").exists())
        self.assertTrue((self.root / "ui-research" / "SKILL.md").read_bytes().find(b"disable-model-invocation: true") >= 0)
        r = self.cli("--check")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.strip().splitlines()
        self.assertIn("not installed: apple-design, roblox-dev-skill", lines)
        self.assertEqual(len(lines), 2)

    def test_show_missing_skill_still_errors(self):
        shutil.rmtree(self.root / "ui-research")
        before = self.snapshot()
        r = self.cli("--show", "ui-research")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("error:", r.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_missing_router_folder_fails_apply_before_writes(self):
        shutil.rmtree(self.root / "design")
        before = self.snapshot()
        r = self.cli("--apply")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("design", r.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.links.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
