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


if __name__ == "__main__":
    unittest.main()
