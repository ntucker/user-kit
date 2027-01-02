"""The process filter that every factory gets, and the marks in the templates it reads."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).parents[1] / "skills/create-factory"
sys.path.insert(0, str(SKILL / "templates/.agents/projects"))
sys.dont_write_bytecode = True  # a cache folder would become a template
import read  # noqa: E402

FILE = """# Process
For all.
<!-- for: worker -->
## Work
Worker only.
<!-- for: claude -->
Worker in Claude.
<!-- /for -->
<!-- /for -->
<!-- for: coordinator -->
Coordinator only.
<!-- /for -->
"""


class Part(unittest.TestCase):
    def test_each_reader_gets_its_text(self):
        self.assertEqual(read.part(FILE, "worker", "cursor")[0], "# Process\nFor all.\n## Work\nWorker only.")
        self.assertIn("Worker in Claude.", read.part(FILE, "worker", "claude")[0])
        self.assertEqual(read.part(FILE, "coordinator", "claude")[0], "# Process\nFor all.\nCoordinator only.")

    def test_without_a_tool_both_tools_text_shows(self):
        self.assertIn("Worker in Claude.", read.part(FILE, "worker", None)[0])

    def test_names_what_it_left_out(self):
        self.assertEqual(read.part(FILE, "coordinator", "cursor")[1], [("Work", "worker")])

    def test_broken_marks_raise(self):
        for text in ("<!-- for: worker -->\na", "a\n<!-- /for -->", "<!-- for: wroker -->\na\n<!-- /for -->", "a <!-- for: worker -->"):
            with self.subTest(text), self.assertRaises(ValueError):
                read.part(text, "worker", "cursor")


class Command(unittest.TestCase):
    """The whole command, piped as agents run it, against an origin whose main differs from the checkout."""

    def run_it(self, text, *args):
        with tempfile.TemporaryDirectory() as tmp:
            git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=tmp, check=True, capture_output=True)
            git("init", "-q")
            Path(tmp, "PROJECTS.md").write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
            git("add", ".")
            git("commit", "-qm", "main")
            git("update-ref", "refs/remotes/origin/main", "HEAD")
            Path(tmp, "PROJECTS.md").write_text("the checkout's copy")
            script = Path(read.__file__).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")  # a Windows console
            return subprocess.run([sys.executable, "-", *args], input=script, cwd=tmp, env=env, capture_output=True)

    def test_reads_main_and_prints_any_character(self):
        done = self.run_it("caf\u00e9 \u2192\n", "worker", "cursor")
        self.assertTrue(done.stdout.decode("utf-8").startswith("caf\u00e9 \u2192\n"))

    def test_ends_with_the_version_it_printed(self):
        text = b"a rule\n"
        blob = subprocess.run(["git", "hash-object", "--stdin"], input=text, capture_output=True, check=True).stdout.strip()
        self.assertIn(b"PROJECTS.md, version " + blob + b".", self.run_it(text, "worker", "cursor").stdout)

    def test_broken_marks_print_the_whole_file(self):
        done = self.run_it("a\n<!-- for: coordinator -->\nb\n", "worker", "cursor")
        self.assertIn(b"b", done.stdout)
        self.assertIn(b"Tell the coordinator", done.stderr)

    def test_damaged_text_still_prints(self):
        self.assertIn(b"rule", self.run_it(b"rule \xff\n", "worker", "cursor").stdout)

    def test_no_role_prints_no_process(self):
        done = self.run_it("a\n")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn(b"Name your role", done.stderr)


class Templates(unittest.TestCase):
    def test_every_line_reaches_a_reader(self):
        for path in sorted([*SKILL.glob("templates/**/*.md"), *SKILL.glob("kinds/**/*.md")]):
            text = path.read_text(encoding="utf-8")
            with self.subTest(path.relative_to(SKILL)):
                seen = {line for role in read.ROLES for tool in read.TOOLS for line in read.part(text, role, tool)[0].splitlines()}
                self.assertEqual([line for line in text.splitlines() if line.strip() and not read.MARK.fullmatch(line) and line not in seen], [])

    def test_autoland_gives_the_brief_to_the_last_reviewer_and_the_rest_to_the_worker(self):
        text = (SKILL / "templates/.agents/projects/autoland.md").read_text(encoding="utf-8")
        reviewer, worker = (read.part(text, role, "cursor")[0].splitlines() for role in ("last-reviewer", "worker"))
        self.assertEqual(reviewer[:3], ["# Autoland", "", "Brief:"])
        self.assertNotIn("Brief:", worker)
        for heading in ("## When a PR may land", "## Review", "## Land"):
            self.assertIn(heading, worker)
            self.assertNotIn(heading, reviewer)


if __name__ == "__main__":
    unittest.main()
