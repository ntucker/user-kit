"""Regression tests for generated Codex skill policies."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build_claude_plugin as build


class CodexInvocationPolicyTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.plugin = self.root / "claude"
        self.skill = self.root / "skills/example/SKILL.md"
        self.metadata = self.skill.parent / build.CODEX_METADATA
        self.mirror = self.plugin / self.metadata.relative_to(self.root)
        self.skill.parent.mkdir(parents=True)
        self.enterContext(patch.multiple(
            build, ROOT=self.root, PLUGIN=self.plugin, SOURCE=self.root / "agents",
            GENERATED=(self.plugin / "skills",),
        ))
        self.enterContext(patch.object(build, "check_session_line"))
        self.enterContext(patch.object(build, "mirrored_sources", self.sources))

    def sources(self):
        return [path for path in (self.skill, self.metadata) if path.is_file()]

    def configure(self, flag):
        self.skill.write_text(
            f"---\nname: example\ndescription: Example skill\ndisable-model-invocation: {flag}\n---\n"
        )

    def run_build(self, *args):
        with patch.object(build.sys, "argv", ["build_claude_plugin.py", *args]):
            with contextlib.redirect_stdout(io.StringIO()):
                return build.main()

    def test_generates_both_policy_files_and_check_detects_drift(self):
        self.configure("true")
        self.assertEqual(self.run_build("--check"), 1)
        self.assertEqual(self.run_build(), 0)
        for path in (self.metadata, self.mirror):
            self.assertEqual(path.read_bytes(), build.CODEX_EXPLICIT_ONLY)
        self.assertEqual(self.run_build("--check"), 0)
        self.metadata.write_bytes(build.CODEX_POLICY_HEADER + b"policy: {}\n")
        self.assertEqual(self.run_build("--check"), 1)

    def test_removes_policy_when_skill_no_longer_explicit_only(self):
        self.configure("true")
        self.run_build()
        self.configure("false")
        self.assertEqual(self.run_build("--check"), 1)
        self.assertEqual(self.run_build(), 0)
        self.assertFalse(self.metadata.exists())
        self.assertFalse(self.mirror.exists())

    def test_does_not_overwrite_handwritten_metadata(self):
        self.configure("true")
        self.metadata.parent.mkdir()
        self.metadata.write_text("interface: {display_name: Example}\n")
        with self.assertRaisesRegex(SystemExit, "reserved for generated"):
            self.run_build()
        self.assertTrue(self.metadata.read_text().startswith("interface:"))


class ClaudeModelFallbackTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.plugin = self.root / "claude"
        self.agents = self.root / "agents"
        self.agents.mkdir()
        self.generated = self.plugin / "agents" / "advisor.md"
        self.enterContext(patch.multiple(
            build, ROOT=self.root, PLUGIN=self.plugin, SOURCE=self.agents,
            TARGET=self.plugin / "agents", GENERATED=(self.plugin / "agents",),
        ))
        self.enterContext(patch.object(build, "check_session_line"))
        self.enterContext(patch.object(build, "mirrored_sources", lambda: []))

    def write_agent(self, model, description, body=""):
        (self.agents / "advisor.md").write_text(
            f"---\nname: advisor\ndescription: {description}\nmodel: {model}\nreadonly: true\n---\n{body}"
        )

    def run_build(self, *args):
        with patch.object(build.sys, "argv", ["build_claude_plugin.py", *args]):
            with contextlib.redirect_stdout(io.StringIO()):
                return build.main()

    def test_fallback_rewrites_model_effort_and_description(self):
        self.write_agent(
            "gpt-6.3-astra[effort=xhigh]",
            "Visual work. Runs on gpt-6.3-astra at xhigh effort.",
            "<!-- claude-model: claude-opus-5-6[effort=high] -->\n\nBody.\n",
        )
        self.assertEqual(self.run_build(), 0)
        text = self.generated.read_text()
        self.assertIn("description: Visual work. Runs on claude-opus-5-6 at high effort.\n", text)
        self.assertIn("model: claude-opus-5-6\n", text)
        self.assertIn("effort: high\n", text)
        self.assertNotIn("xhigh", text)
        self.assertNotIn("Astra", text)
        self.assertIn("disallowedTools: Write, Edit, NotebookEdit\n", text)
        self.assertNotIn("gpt-6.3-astra", text)
        self.assertNotIn("claude-model", text)
        self.assertNotIn("readonly:", text)
        self.assertIn("\n\nBody.\n", text)
        self.assertEqual(self.run_build("--check"), 0)

    def test_rejects_description_that_does_not_state_the_cursor_model(self):
        self.write_agent(
            "gpt-6.3-astra[effort=xhigh]",
            "Visual work. Runs on gpt-6.3-astra at high effort.",
            "<!-- claude-model: claude-opus-5-6[effort=high] -->\n\nBody.\n",
        )
        with self.assertRaisesRegex(SystemExit, "description must contain"):
            self.run_build()
        self.assertFalse(self.generated.exists())

    def test_rejects_description_that_still_names_the_cursor_model(self):
        self.write_agent(
            "gpt-6.3-astra[effort=xhigh]",
            "Prefers gpt-6.3-astra. Runs on gpt-6.3-astra at xhigh effort.",
            "<!-- claude-model: claude-opus-5-6[effort=high] -->\n\nBody.\n",
        )
        with self.assertRaisesRegex(SystemExit, "still names Cursor model 'gpt-6.3-astra'"):
            self.run_build()

    def test_rejects_a_fallback_that_is_not_a_claude_model(self):
        self.write_agent(
            "gpt-6.3-astra[effort=xhigh]",
            "Runs on gpt-6.3-astra at xhigh effort.",
            "<!-- claude-model: gpt-6.3-astra[effort=xhigh] -->\n\nBody.\n",
        )
        with self.assertRaisesRegex(SystemExit, "claude-model 'gpt-6.3-astra' is not a Claude Code model"):
            self.run_build()

    def test_rejects_a_fallback_effort_outside_the_set(self):
        self.write_agent(
            "gpt-6.3-astra[effort=xhigh]",
            "Runs on gpt-6.3-astra at xhigh effort.",
            "<!-- claude-model: claude-opus-5-6[effort=ludicrous] -->\n\nBody.\n",
        )
        with self.assertRaisesRegex(SystemExit, "effort 'ludicrous' is not one of"):
            self.run_build()

    def test_rejects_a_malformed_fallback_marker(self):
        self.write_agent(
            "gpt-6.3-astra[effort=xhigh]",
            "Runs on gpt-6.3-astra at xhigh effort.",
            "<!-- claude-model: claude-opus-5-6[effort=high] extra -->\n\nBody.\n",
        )
        with self.assertRaisesRegex(SystemExit, "claude-model marker must be its own line"):
            self.run_build()

    def test_omits_a_non_claude_agent_without_a_fallback(self):
        self.write_agent("gpt-6.3-astra[effort=xhigh]", "Runs on gpt-6.3-astra at xhigh effort.", "\nBody.\n")
        self.generated.parent.mkdir(parents=True)
        self.generated.write_text("stale\n")
        self.assertEqual(self.run_build(), 0)
        self.assertFalse(self.generated.exists())

    def test_claude_primary_model_is_unchanged_by_the_fallback_path(self):
        self.write_agent("claude-opus-5-6[effort=high]", "Runs on claude-opus-5-6 at high effort.", "\nBody.\n")
        self.assertEqual(self.run_build(), 0)
        text = self.generated.read_text()
        self.assertIn("model: claude-opus-5-6\n", text)
        self.assertIn("effort: high\n", text)
        self.assertIn("Runs on claude-opus-5-6 at high effort.", text)
        self.assertNotIn("[effort=", text)


if __name__ == "__main__":
    unittest.main()
