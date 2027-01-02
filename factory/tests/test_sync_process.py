"""Updates repositories set up from an older kit, with the kit as a local repository."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).parents[1] / "skills" / "create-factory"
SCRIPT = SKILL / "scripts" / "sync_process.py"
FOLDER = "factory/skills/create-factory"
SHARED = f"{FOLDER}/templates"
RECORDS = ".agents/projects"


def git(cwd, *args):
    who = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false")
    return subprocess.run(["git", *who, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


class SyncTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.kit, self.repo = Path(folder.name) / "kit", Path(folder.name) / "repo"
        for each in (self.kit, self.repo):
            each.mkdir()
            git(each, "init", "-q", "-b", "main")
        shutil.copytree(SKILL / "templates", self.kit / SHARED)
        self.commit(self.kit)

    def commit(self, where):
        git(where, "add", "-A")
        git(where, "commit", "-qm", "x", "--allow-empty")

    def kit_file(self, name, text):
        path = self.kit / FOLDER / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        self.commit(self.kit)

    def sync(self, *args, code=0):
        done = subprocess.run([sys.executable, SCRIPT, self.repo, *args], env={**os.environ, "USER_KIT_URL": str(self.kit)}, capture_output=True, text=True)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def set_up(self, *args):
        self.sync(*args)
        self.commit(self.repo)

    def read(self, name):
        return (self.repo / name).read_text()

    def test_a_repository_takes_no_kind_it_did_not_ask_for(self):
        self.kit_file("kinds/game/.agents/projects/game.md", "one\n")
        self.set_up()
        self.assertFalse((self.repo / RECORDS / "game.md").exists())
        self.kit_file("kinds/game/.agents/projects/game.md", "two\n")
        self.assertIn("Already at the newest", self.sync())
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def test_a_kind_is_added_once_and_then_updated_with_the_rest(self):
        self.kit_file("kinds/game/.agents/projects/game.md", "one\n\n\n\nend\n")
        self.set_up("--kind", "game")
        (self.repo / RECORDS / "game.md").write_text("one\n\n\n\nours\n")
        self.commit(self.repo)
        self.kit_file("kinds/game/.agents/projects/game.md", "two\n\n\n\nend\n")
        self.kit_file("kinds/game/Tools/new.py", "pass\n")
        out = self.sync()
        self.assertEqual(self.read(f"{RECORDS}/game.md"), "two\n\n\n\nours\n")
        self.assertIn("added     Tools/new.py", out)
        self.assertNotIn("PROJECTS.md", out)
        self.commit(self.repo)
        self.assertIn("Already at the newest", self.sync())

    def test_a_kind_can_join_a_repository_that_already_has_the_process(self):
        self.set_up()
        self.kit_file("kinds/game/.agents/projects/game.md", "one\n")
        self.assertIn("added     .agents/projects/game.md", self.sync("--kind", "game"))

    def test_a_kind_whose_record_would_not_be_found_again_is_refused(self):
        for kind in ("Game", "game_v2", "..", ""):
            self.kit_file("kinds/Game/.agents/projects/Game.md", "one\n")
            self.assertIn("in lower case", self.sync("--kind", kind, code=2))
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def test_an_unknown_kind_changes_nothing(self):
        self.assertIn("kinds/toaster", self.sync("--kind", "toaster", code=1))
        self.assertEqual([p.name for p in self.repo.iterdir()], [".git"])

    def test_a_clash_leaves_markers_and_stops_the_next_run(self):
        self.kit_file("kinds/game/.agents/projects/game.md", "one\n")
        self.set_up("--kind", "game")
        (self.repo / RECORDS / "game.md").write_text("ours\n")
        self.commit(self.repo)
        self.kit_file("kinds/game/.agents/projects/game.md", "two\n")
        self.assertIn("CONFLICT", self.sync(code=1))
        self.assertIn("Resolve the conflict markers first", self.sync(code=1))

    def test_files_a_repository_had_are_recorded_only_when_it_says_so(self):
        self.kit_file("kinds/game/.agents/projects/game.md", "one\n")
        self.set_up()
        (self.repo / RECORDS / "game.md").write_text("mine\n")
        self.commit(self.repo)
        said = self.sync("--kind", "game", code=1)
        self.kit_file("kinds/game/build.md", "came after the comparison\n")
        self.sync(*said.split("rerun with ")[1].strip().rstrip(".").split())
        self.assertTrue((self.repo / RECORDS / "template-version-game").exists())
        self.commit(self.repo)
        self.assertIn("added     build.md", self.sync())

    def test_a_file_that_already_reads_as_its_new_template_is_not_kept(self):
        self.set_up()
        (self.repo / "new.md").write_text("x\n")
        self.commit(self.repo)
        self.kit_file("templates/new.md", "x\n")
        self.assertNotIn("kept", self.sync())

    def test_recording_never_moves_a_version_or_records_files_that_are_not_there(self):
        self.kit_file("kinds/game/.agents/projects/game.md", "one\n")
        self.set_up()
        self.assertIn("never took", self.sync("--kind", "game", "--record", code=1))
        before = self.read(f"{RECORDS}/template-version")
        self.kit_file("templates/new.md", "x\n")
        self.sync("--record")
        self.assertEqual(self.read(f"{RECORDS}/template-version"), before)

    def test_a_base_serves_only_the_set_whose_version_is_lost(self):
        start = git(self.kit, "rev-parse", "HEAD").strip()
        self.kit_file("kinds/game/.agents/projects/game.md", "one\n")
        self.set_up("--kind", "game")
        (self.repo / RECORDS / "template-version").write_text("0" * 40 + "\n")
        self.commit(self.repo)
        self.kit_file("kinds/game/.agents/projects/game.md", "two\n")
        self.kit_file("templates/new.md", "x\n")
        self.assertIn("pass --base", self.sync(code=1))
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.sync("--base", start)
        self.assertEqual((self.read("new.md"), self.read(f"{RECORDS}/game.md")), ("x\n", "two\n"))

    def test_an_update_brings_the_process_filter_and_its_marks(self):
        shared = self.kit / SHARED
        (shared / RECORDS / "read.py").unlink()
        for path in shared.rglob("*.md"):
            lines = path.read_text().splitlines(keepends=True)
            path.write_text("".join(line for line in lines if "<!-- for: " not in line and "<!-- /for -->" not in line))
        self.commit(self.kit)
        self.set_up()
        shutil.copytree(SKILL / "templates", shared, dirs_exist_ok=True)
        self.commit(self.kit)
        self.assertIn(f"added     {RECORDS}/read.py", self.sync())
        self.commit(self.repo)
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        script = git(self.repo, "show", f"origin/main:{RECORDS}/read.py")
        part = subprocess.run([sys.executable, "-", "coordinator", "cursor"], input=script, cwd=self.repo, check=True, capture_output=True, text=True).stdout
        self.assertIn("## Follow-ups", part)
        self.assertNotIn("## PR lifecycle", part)

    def test_a_file_that_only_looks_like_a_record_is_left_alone(self):
        self.set_up()
        (self.repo / RECORDS / "template-version-game.orig").write_text("x\n")
        self.assertIn("Already at the newest", self.sync())

    def test_no_kind_replaces_a_shared_file(self):
        shared = {p.relative_to(SKILL / "templates") for p in (SKILL / "templates").rglob("*") if p.is_file()}
        for kind in (SKILL / "kinds").glob("*"):
            files = {p.relative_to(kind) for p in kind.rglob("*") if p.is_file()}
            self.assertEqual(files & shared, set())
            self.assertIn(Path(RECORDS) / f"{kind.name}.md", files)


if __name__ == "__main__":
    unittest.main()
