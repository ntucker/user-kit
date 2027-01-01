"""Regression tests for generated Codex skill policies, agent model fallbacks, and skill packs."""

import contextlib
import io
import json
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
        self.enterContext(patch.object(build, "check_cursor_plugin"))
        self.enterContext(patch.object(build, "mirrored_sources", self.sources))
        self.enterContext(patch.object(build, "pack_mod_sources", lambda: []))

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
        self.enterContext(patch.object(build, "check_cursor_plugin"))
        self.enterContext(patch.object(build, "mirrored_sources", lambda: []))
        self.enterContext(patch.object(build, "pack_mod_sources", lambda: []))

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


class SkillPackTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.plugin = self.root / "claude"
        self.packs = self.root / "packs"
        for name in ("core", "ui"):
            skill = self.root / f"skills/{name}/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(f"---\nname: {name}\ndescription: Use for <{name}> work | always\n---\n")
        (self.plugin / ".claude-plugin").mkdir(parents=True)
        (self.plugin / ".claude-plugin/plugin.json").write_text('{"name": "user-kit", "license": "MIT"}')
        (self.root / ".claude-plugin").mkdir()
        self.market({"name": "user-kit-web", "source": "./packs/web"})
        self.write_packs({"web": {"description": "Web skills.", "skills": ["ui"]}})
        self.enterContext(patch.multiple(
            build, ROOT=self.root, PLUGIN=self.plugin, SOURCE=self.root / "agents", PACKS=self.packs,
            PACK_MODS=self.root / "pack-mods", GENERATED=(self.plugin / "skills", self.packs),
        ))
        self.enterContext(patch.object(build, "check_session_line"))
        self.enterContext(patch.object(build, "check_cursor_plugin"))
        self.enterContext(patch.object(build, "mirrored_sources", lambda: sorted((self.root / "skills").rglob("*.md"))))
        self.enterContext(patch.object(
            build, "pack_mod_sources", lambda: sorted(p for p in (self.root / "pack-mods").rglob("*") if p.is_file()),
        ))

    def write_mod(self, path, text="{}"):
        file = self.root / "pack-mods" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)

    def market(self, *plugins):
        (self.root / ".claude-plugin/marketplace.json").write_text(json.dumps({"plugins": [{"name": "user-kit", "source": "./claude"}, *plugins]}))

    def write_packs(self, packs):
        (self.root / "packs.json").write_text(json.dumps(packs))

    def run_build(self):
        with patch.object(build.sys, "argv", ["build_claude_plugin.py"]):
            return build.main()

    def test_pack_skills_move_to_a_pack_plugin(self):
        self.assertEqual(self.run_build(), 0)
        self.assertTrue((self.plugin / "skills/core/SKILL.md").exists())
        self.assertFalse((self.plugin / "skills/ui").exists())
        self.assertTrue((self.packs / "web/skills/ui/SKILL.md").exists())
        manifest = json.loads((self.packs / "web/.claude-plugin/plugin.json").read_text())
        self.assertEqual((manifest["name"], manifest["license"]), ("user-kit-web", "MIT"))
        self.assertNotIn("defaultEnabled", manifest)  # on by default; a project turns it off
        readme = (self.packs / "web/README.md").read_text()
        self.assertIn("| `ui` | Use for &lt;ui&gt; work \\| always |", readme)

    def test_leaving_a_pack_moves_the_skill_back(self):
        self.run_build()
        self.write_packs({})
        with self.assertRaisesRegex(SystemExit, "does not define"):
            self.run_build()  # the marketplace still lists the removed pack
        self.market()
        self.assertEqual(self.run_build(), 0)
        self.assertTrue((self.plugin / "skills/ui/SKILL.md").exists())
        self.assertFalse((self.packs / "web").exists())

    def test_rejects_a_marketplace_pack_folder_packs_json_lacks(self):
        self.market({"name": "user-kit-web", "source": "./packs/web"}, {"name": "user-kit-game", "source": "packs/game"})
        with self.assertRaisesRegex(SystemExit, "does not define"):
            self.run_build()

    def test_requires_a_marketplace_entry(self):
        self.market()
        with self.assertRaisesRegex(SystemExit, "must list 'user-kit-web'"):
            self.run_build()

    def test_a_packs_mod_ships_in_the_pack_and_leaves_with_its_source(self):
        self.write_mod("web/hooks/hooks.json", '{ "modules": ["./register.ts"] }')
        self.write_mod("web/tests/tool.test.ts", "// test")
        self.assertEqual(self.run_build(), 0)
        self.assertEqual((self.packs / "web/hooks/hooks.json").read_text(), '{ "modules": ["./register.ts"] }')
        self.assertTrue((self.packs / "web/tests/tool.test.ts").exists())
        self.assertTrue((self.packs / "web/skills/ui/SKILL.md").exists())
        (self.root / "pack-mods/web/tests/tool.test.ts").unlink()
        self.assertEqual(self.run_build(), 0)
        self.assertFalse((self.packs / "web/tests").exists())

    def test_rejects_a_mod_for_no_pack_or_outside_its_folders(self):
        self.write_mod("game/hooks/hooks.json")
        with self.assertRaisesRegex(SystemExit, "defines no pack 'game'"):
            self.run_build()
        (self.root / "pack-mods/game/hooks/hooks.json").unlink()
        # Nor may a mod stand in for a skill, the manifest or the README that this script generates.
        for stray in ("web/skills/ui/SKILL.md", "web/.claude-plugin/plugin.json", "web/README.md", "README.md"):
            self.write_mod(stray)
            with self.assertRaisesRegex(SystemExit, "under hooks, tests, types"):
                self.run_build()
            (self.root / "pack-mods" / stray).unlink()
        self.assertEqual(self.run_build(), 0)
        self.assertEqual(json.loads((self.packs / "web/.claude-plugin/plugin.json").read_text())["name"], "user-kit-web")

    def test_leaves_the_types_claude_code_lays_in_a_pack(self):
        self.run_build()
        laid = self.packs / "web/.claude-plugin/types/claude-code/index.d.ts"
        laid.parent.mkdir(parents=True)
        laid.write_text("// laid by Claude Code")
        with patch.object(build.sys, "argv", ["build_claude_plugin.py", "--check"]):
            self.assertEqual(build.main(), 0)
        self.assertEqual(self.run_build(), 0)
        self.assertTrue(laid.exists())

    def test_rejects_unknown_and_duplicate_skills(self):
        self.write_packs({"web": {"description": "d", "skills": ["nope"]}})
        with self.assertRaisesRegex(SystemExit, "not in skills/"):
            self.run_build()
        self.write_packs({"web": {"description": "d", "skills": ["ui"]}, "game": {"description": "d", "skills": ["ui"]}})
        with self.assertRaisesRegex(SystemExit, "in both"):
            self.run_build()


class CursorPluginTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for folder in (".cursor-plugin", "agents"):
            (self.root / folder).mkdir()
        self.write()
        self.enterContext(patch.multiple(build, ROOT=self.root, SOURCE=self.root / "agents"))

    def write(self, manifest=None, plugins=({"name": "user-kit", "source": "."},), agent="advisor", description="Advises on design", body=""):
        (self.root / ".cursor-plugin/plugin.json").write_text(json.dumps({"name": "user-kit", **(manifest or {})}))
        (self.root / ".cursor-plugin/marketplace.json").write_text(json.dumps({"name": "user-kit", "plugins": plugins}))
        (self.root / "agents/advisor.md").write_text(f"---\nname: {agent}\ndescription: {description}\n---\n{body}")

    def test_accepts_the_shape_the_snapshot_and_cursor_need(self):
        build.check_cursor_plugin()
        for change in (
            {"description": '"Advises: design"'},
            {"description": "Null\n  results explained"},
            {"description": ">\n  Advises\n  on design"},
            {"body": "```yaml\ndescription: # TODO\n```\n"},
        ):
            with self.subTest(change):
                self.write(**change)
                build.check_cursor_plugin()

    def test_rejects_what_breaks_a_snapshot_or_hides_a_part_from_cursor(self):
        entry = {"name": "user-kit", "source": "."}
        for change, said in (
            ({"manifest": {"name": "kit"}}, "must be named"),
            ({"plugins": []}, "must be named"),
            ({"plugins": [entry, {"name": "factory", "source": "factory"}]}, "must be named"),
            ({"manifest": {"skills": "./claude/skills"}}, "plugin.json declares"),
            ({"plugins": [{**entry, "agents": "./claude/agents"}]}, "marketplace.json declares"),
            ({"agent": "other"}, "Cursor needs the name"),
            ({"description": ""}, "and a description"),
            ({"description": "\n  - Advises"}, "and a description"),
            ({"description": "# TODO"}, "and a description"),
            ({"description": "null"}, "and a description"),
            ({"description": "false"}, "and a description"),
            ({"description": "12"}, "and a description"),
            ({"description": "[Advises, designs]"}, "and a description"),
            ({"description": "{to: advise}"}, "and a description"),
            ({"description": '"  "'}, "and a description"),
        ):
            with self.subTest(change):
                self.write(**change)
                with self.assertRaisesRegex(SystemExit, said):
                    build.check_cursor_plugin()

    def test_rejects_an_agent_that_only_cursor_would_load(self):
        for name in ("hidden.mdc", "hidden.markdown"):
            with self.subTest(name):
                file = self.root / "agents" / name
                file.write_text("---\nname: hidden\ndescription: Advises\n---\n")
                with self.assertRaisesRegex(SystemExit, "hidden.md"):
                    build.check_cursor_plugin()
                file.unlink()


class ReleaseContentsTests(unittest.TestCase):
    def test_a_plugins_tests_stay_out_of_the_release(self):
        import build_release

        for path in ("packs/gamedev/tests/unreal.test.ts", "mods/pr-steward/tests/pr-steward.test.ts", "factory/tests/test_computer.py"):
            self.assertTrue(build_release.excluded(path), path)
        for path in ("packs/gamedev/hooks/register.ts", "packs/gamedev/skills/game-testing/SKILL.md", "mods/pr-steward/hooks/pr.ts"):
            self.assertFalse(build_release.excluded(path), path)


if __name__ == "__main__":
    unittest.main()
