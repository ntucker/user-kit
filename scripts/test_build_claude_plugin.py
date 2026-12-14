"""Regression tests for shared skill invocation policy validation."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build_claude_plugin as build


class CodexInvocationPolicyTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(build, "ROOT", self.root))
        self.skill = self.root / "skills/example/SKILL.md"
        self.metadata = self.skill.parent / "agents/openai.yaml"
        self.metadata.parent.mkdir(parents=True)

    def check(self, explicit_only=False, metadata=None):
        if metadata is not None:
            self.metadata.write_text(metadata, encoding="utf-8")
        build.check_codex_invocation(self.skill, {"disable-model-invocation": explicit_only})

    def test_ordinary_skill_can_omit_metadata(self):
        self.check()

    def test_explicit_only_skill_requires_matching_metadata(self):
        with self.assertRaisesRegex(SystemExit, "invocation policies disagree"):
            self.check(explicit_only=True)
        self.check(explicit_only=True, metadata="policy:\n  allow_implicit_invocation: false\n  products:\n    - codex\n")

    def test_implicit_skill_rejects_codex_only_opt_out(self):
        with self.assertRaisesRegex(SystemExit, "invocation policies disagree"):
            self.check(metadata="policy: {allow_implicit_invocation: false}\n")

    def test_rejects_non_boolean_policy_scalars(self):
        for value in ("no", "off", "yes", "on", '"false"'):
            with self.subTest(value=value), self.assertRaisesRegex(SystemExit, "must be a boolean"):
                self.check(explicit_only=True, metadata=f"policy: {{allow_implicit_invocation: {value}}}\n")


if __name__ == "__main__":
    unittest.main()
