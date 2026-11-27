"""Unit tests for the vendor-neutral installer and dependency-root config.

Run with:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import _rscore as core  # noqa: E402


SAMPLE_TOML = """
schema_version = 1
[paths]
deps_root = "~/deps-root"   # comment
skills_root = "my-skills"
[python]
base = "python3.12"
prefer_uv = false
[install]
agents = ["agents", "claude"]
mode = "copy"
"""


class TomlTest(unittest.TestCase):
    def test_fallback_matches_stdlib_where_available(self):
        parsed = core.parse_toml_fallback(SAMPLE_TOML)
        self.assertEqual(parsed["paths"]["deps_root"], "~/deps-root")
        self.assertEqual(parsed["python"]["prefer_uv"], False)
        self.assertEqual(parsed["install"]["agents"], ["agents", "claude"])
        try:
            import tomllib
        except ImportError:
            return
        self.assertEqual(parsed, tomllib.loads(SAMPLE_TOML))

    def test_comments_inside_strings_survive(self):
        parsed = core.parse_toml_fallback('a = "x#y"  # real comment\n')
        self.assertEqual(parsed["a"], "x#y")


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        (self.repo / "skills").mkdir(parents=True)
        (self.repo / core.CONFIG_FILENAME).write_text(SAMPLE_TOML, encoding="utf-8")
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        for key in (core.ENV_DEPS_ROOT, core.ENV_DEPS_ROOT_LEGACY, core.ENV_CONFIG):
            os.environ.pop(key, None)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_repo_config_is_loaded(self):
        cfg = core.load_config(self.repo)
        self.assertEqual(cfg["paths"]["deps_root"], "~/deps-root")
        self.assertEqual(cfg["install"]["mode"], "copy")

    def test_env_overrides_repo(self):
        with mock.patch.dict(os.environ, {core.ENV_DEPS_ROOT: "/tmp/rs-env-root"}):
            cfg = core.load_config(self.repo)
        self.assertEqual(cfg["paths"]["deps_root"], "/tmp/rs-env-root")

    def test_machine_config_overrides_repo(self):
        deps = Path(self.tmp.name) / "deps"
        deps.mkdir()
        (deps / "config.toml").write_text(
            '[install]\nmode = "link"\n', encoding="utf-8")
        cfg = core.load_config(self.repo)
        # repo default points at ~/deps-root, so point deps root at our fixture
        with mock.patch.dict(os.environ, {core.ENV_DEPS_ROOT: str(deps)}):
            cfg = core.load_config(self.repo)
        self.assertEqual(cfg["install"]["mode"], "link")
        self.assertEqual(cfg["install"]["agents"], ["agents", "claude"])


class DiscoveryTest(unittest.TestCase):
    def test_real_repo_discovers_all_skills(self):
        skills = core.discover_skills(ROOT)
        names = {s.name for s in skills}
        expected = {
            "lit-review", "wos-research", "literature-ingest", "mineru-ocr",
            "evidence-extraction", "literature-synthesis", "review-writer",
            "review-auditor", "readability-auditor", "prose-editor",
            "paper-fetch-skill", "scansci-pdf",
        }
        self.assertEqual(names, expected)
        for skill in skills:
            self.assertTrue((skill.path / "SKILL.md").is_file())

    def test_duplicate_names_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            for sub in ("a/x", "b/x"):
                d = repo / sub
                d.mkdir(parents=True)
                (d / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
            with self.assertRaises(SystemExit):
                core.discover_skills(repo)


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.skill_dir = self.repo / "skills" / "demo-skill"
        self.skill_dir.mkdir(parents=True)
        (self.skill_dir / "SKILL.md").write_text(
            "---\nname: demo-skill\ndescription: demo\n---\n# demo\n",
            encoding="utf-8")
        (self.skill_dir / "scripts").mkdir()
        (self.skill_dir / "scripts" / "run.py").write_text("print('ok')\n",
                                                           encoding="utf-8")
        self.skill = core.Skill("demo-skill", self.skill_dir.resolve())
        self.target = base / "out" / ".agents" / "skills" / "demo-skill"

    def tearDown(self):
        self.tmp.cleanup()

    def test_copy_install_is_idempotent(self):
        first = core.install_skill(self.skill, self.target, mode="copy")
        self.assertEqual(first["action"], "installed")
        marker = json.loads((self.target / core.INSTALL_MARKER).read_text())
        self.assertEqual(marker["source"], str(self.skill.path))
        second = core.install_skill(self.skill, self.target, mode="copy")
        self.assertEqual(second["action"], "unchanged")

    def test_foreign_directory_needs_force(self):
        self.target.mkdir(parents=True)
        (self.target / "SKILL.md").write_text("user content", encoding="utf-8")
        with self.assertRaises(SystemExit):
            core.install_skill(self.skill, self.target, mode="copy")
        core.install_skill(self.skill, self.target, mode="copy", force=True)
        self.assertTrue((self.target / "SKILL.md").read_text().startswith("---"))

    def test_uninstall_refuses_foreign_directory(self):
        self.target.mkdir(parents=True)
        (self.target / "SKILL.md").write_text("user content", encoding="utf-8")
        with self.assertRaises(SystemExit):
            core.uninstall_skill("demo-skill", self.target)

    @unittest.skipIf(os.name == "nt", "symlink semantics differ; junction covered manually")
    def test_link_install(self):
        record = core.install_skill(self.skill, self.target, mode="link")
        self.assertEqual(record["mode"], "link")
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(self.target.resolve(), self.skill.path.resolve())


class VersionTest(unittest.TestCase):
    def test_requires(self):
        self.assertTrue(core.version_satisfies((3, 11, 4), ">=3.11,<3.13"))
        self.assertFalse(core.version_satisfies((3, 13, 0), ">=3.11,<3.13"))
        self.assertTrue(core.version_satisfies((3, 9, 0), ">=3.9"))
        self.assertTrue(core.version_satisfies((3, 14, 0), ""))


class RegistryTest(unittest.TestCase):
    def test_targets(self):
        cfg = core.load_agents(ROOT)
        self.assertIn("agents", cfg["agents"])
        self.assertIn("claude", cfg["agents"])
        with mock.patch("os.path.expanduser", side_effect=lambda p: p.replace("~", "/home/u")):
            user = core.resolve_agent_target("claude", "user", ROOT)
            project = core.resolve_agent_target("claude", "project", ROOT)
        self.assertEqual(user, Path("/home/u/.claude/skills"))
        self.assertEqual(project, ROOT / ".claude" / "skills")

    def test_unknown_agent(self):
        with self.assertRaises(SystemExit):
            core.resolve_agent_target("nope", "user", ROOT)

    def test_dsh_target(self):
        cfg = core.load_agents(ROOT)
        self.assertIn("dsh", cfg["agents"])
        with mock.patch("os.path.expanduser", side_effect=lambda p: p.replace("~", "/home/u")):
            user = core.resolve_agent_target("dsh", "user", ROOT)
            project = core.resolve_agent_target("dsh", "project", ROOT)
        # DSH's filesystem provider scans .dsh/skills before .agents/skills.
        self.assertEqual(user, Path("/home/u/.dsh/skills"))
        self.assertEqual(project, ROOT / ".dsh" / "skills")


if __name__ == "__main__":
    unittest.main()
