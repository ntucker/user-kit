"""The game kind's check scripts, without an engine or GitHub: a real git repository, and stand-ins for both."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

CHECKS = Path(__file__).parents[1] / "skills/create-factory/kinds/game/Tools/checks"
sys.path.insert(0, str(CHECKS))
sys.dont_write_bytecode = True
import night  # noqa: E402
import plan  # noqa: E402
import unreal  # noqa: E402

REACH = json.loads((CHECKS / "reach.json").read_text())


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class PlanTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name)
        git(self.repo, "init", "-q", "-b", "main")
        self.write("Scenarios/flight.json", "{}")
        self.write("Scenarios/start.json", "{}")
        self.commit()
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.body, self.captures, self.head = "Scenarios: flight", {}, None  # no head: the one checked out
        patch = mock.patch.object(plan, "api", self.api)
        patch.start()
        self.addCleanup(patch.stop)

    def api(self, path):
        """What GitHub would answer, for the calls the script makes."""
        path = path.partition("?")[0].removeprefix("repos/o/g/") + ("?" + path.partition("?")[2])
        if path.startswith("pulls/9"):
            return {"base": {"ref": "main"}, "head": {"sha": self.head or git(self.repo, "rev-parse", "HEAD")}, "body": self.body}
        if path.startswith("actions/workflows/game.yml/runs?"):
            self.assertIn("event=pull_request_target", path)  # a run whose workflow the pull request could write proves nothing
            commit = path.partition("head_sha=")[2].partition("&")[0]
            return {"workflow_runs": [{"id": commit}] if commit in self.captures else []}
        run = path.split("/")[2]
        return {"artifacts": [{"name": name, "expired": False} for name in self.captures[run].split()]}

    def left(self, names):
        return " ".join(f"{name}.{plan.checks_version()}" for name in names.split())

    def write(self, name, text="x"):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, *names):
        for name in names:
            self.write(name, os.urandom(4).hex())
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "x")
        return git(self.repo, "rev-parse", "HEAD")

    def plan(self):
        return plan.plan("o/g", 9, self.repo)

    def refused(self, words):
        with self.assertRaises(plan.Refused) as caught:
            self.plan()
        self.assertIn(words, str(caught.exception))

    def test_documentation_needs_no_workstation_and_no_scenarios(self):
        self.body = ""
        self.commit("README.md", "docs/plans/x.md", ".github/workflows/x.yml")
        found = self.plan()
        self.assertEqual((found["engine"], found["scenarios"]), (False, []))

    def test_an_unknown_path_affects_the_game(self):
        self.commit("Whatever/new.thing")
        found = self.plan()
        self.assertEqual((found["engine"], found["game_target"], found["scenarios"]), (True, False, ["flight"]))

    def test_source_compiles_the_game_too_and_rules_are_tested(self):
        self.commit("Source/Game/Ship.cpp", "Rules/score.cpp")
        found = self.plan()
        self.assertTrue(found["game_target"] and found["rules"])

    def test_the_description_must_name_scenarios_that_exist(self):
        self.commit("Content/a.uasset")
        for body, words in (("", "needs a line"), ("Scenarios: nope", "no Scenarios/nope.json"), ("Scenarios: none", "reason"), ("Scenarios: none, flight", "stands alone"), ("Scenarios: none-flight", "no Scenarios/none-flight.json"), ("Scenarios: flight\nScenarios: start", "more than one"), ("<!--\nScenarios: none (never closed)", "needs a line"), ("````\n```\nScenarios: none (docs only)\n````", "needs a line"), ("Scenarios: ../../x", "not a scenario name"), *((example, "needs a line") for example in ("```\nScenarios: none (docs only)\n```", "~~~\nScenarios: none (docs only)", "> Scenarios: none (quoted)", "    Scenarios: none (indented)", "- Scenarios: none (a bullet)"))):
            self.body = body
            self.refused(words)
        self.body = "<!-- Scenarios: none (an example) -->\n**Scenarios:** `flight`, start\r\nmore"
        self.assertEqual(self.plan()["scenarios"], ["flight", "start"])
        self.body = "Scenarios: none (only a log line changed)"
        self.assertEqual(self.plan()["scenarios"], [])

    def test_a_capture_outlives_only_changes_that_cannot_affect_it(self):
        self.body = "Scenarios: flight, start"
        first = self.commit("Content/a.uasset")
        names = self.plan()
        self.assertEqual(f"{names['passed']} {names['evidence']}", self.left("passed-editor evidence-flight+start"))
        self.captures = {first: f"{names['passed']} {names['evidence']}"}
        self.commit("README.md")
        found = self.plan()
        self.assertEqual((found["scenarios"], found["reused"], found["engine"]), ([], {"flight": first, "start": first}, False))
        with mock.patch.object(plan, "REACH", self.repo / ".git" / "reach.json"):
            (self.repo / ".git" / "reach.json").write_text(json.dumps({**REACH, "scenarios": {"start": ["Source/Audio/*"]}}))
            self.commit("Source/Audio/x.cpp")
            self.body = "Scenarios: start"
            self.assertTrue(self.plan()["engine"], "its picture still holds, but nothing has compiled this")
            self.body = "Scenarios: flight, start"
            found = self.plan()
        self.assertEqual((found["scenarios"], found["reused"]), (["flight"], {"start": first}))
        self.assertTrue(found["engine"] and found["game_target"])

    def test_a_run_stops_once_the_pull_request_has_a_newer_commit(self):
        checked_out = self.commit("Content/a.uasset")
        self.assertEqual(self.plan()["scenarios"], ["flight"])
        self.body = "Scenarios: start"
        self.assertEqual(self.plan()["scenarios"], ["start"], "a new description for the same commit counts")
        self.head = self.commit("Content/b.uasset")
        git(self.repo, "checkout", "-q", checked_out)
        self.refused(f"now at {self.head[:9]}")
        git(self.repo, "reset", "-q", "--hard", "origin/main")
        self.commit("README.md")
        self.refused(f"now at {self.head[:9]}")  # also when nothing in it needs the workstation

    def test_the_diff_leaves_out_what_the_base_branch_gained(self):
        mine = self.commit("README.md")
        git(self.repo, "checkout", "-q", "origin/main")
        git(self.repo, "update-ref", "refs/remotes/origin/main", self.commit("Source/Game/Ship.cpp"))
        git(self.repo, "checkout", "-q", mine)
        self.assertFalse(self.plan()["engine"])

    def test_the_same_game_is_not_built_twice(self):
        self.body = "Scenarios: none (only a log line changed)"
        first = self.commit("Source/Game/Ship.cpp")
        self.captures = {first: self.left("passed-editor")}
        self.assertTrue(self.plan()["game_target"], "only the editor has compiled")
        self.captures = {first: self.plan()["passed"]}
        self.assertFalse(self.plan()["engine"])
        with mock.patch.object(plan, "checks_version", lambda: "newer"):
            self.assertTrue(self.plan()["engine"], "other checks may find something else")
        self.commit("Content/a.uasset")
        self.assertTrue(self.plan()["engine"])


class UnrealTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def report(self, states, **counts):
        """An index.json as Unreal 5.9 writes it, from pairs of a test's path and state."""
        path = self.folder / "index.json"
        path.write_text(json.dumps({"succeeded": len(states), "succeededWithWarnings": 0, "failed": 0, "notRun": 0, "inProcess": 0, **counts, "tests": [{"fullTestPath": name, "state": state} for name, state in states]}), encoding="utf-8-sig")
        return path

    def test_only_a_run_in_which_every_test_passed_is_a_pass(self):
        fine = [("Game.Flight", "Success"), ("Game.Play.Dock", "Success")]
        self.assertEqual(unreal.judge_tests(self.report(fine), ["Game.Flight", "game.play"]), 2)
        for states, counts, names, words in (
            ([], {}, ["Game"], "Game never ran"),
            *(([("Game.Hull", state), ("Game.Hull", "Success"), *fine], {}, ["Game"], f"Game.Hull ended as {state}") for state in ("Skipped", "Fail", "NotRun", "InProcess")),
            (fine, {}, ["Game", "Game.Play.Race"], "Game.Play.Race never ran"),
            (fine, {}, ["Game.Fli"], "Game.Fli never ran"),
            (fine, {"notRun": 1}, ["Game"], "1 tests counted as notRun"),
        ):
            with self.subTest(words), self.assertRaisesRegex(unreal.Failed, words):
                unreal.judge_tests(self.report(states, **counts), names)
        cut_off = self.folder / "index.json"
        cut_off.write_text('{"tests": [')
        with self.assertRaisesRegex(unreal.Failed, "can't be read"):
            unreal.judge_tests(cut_off, ["Game"])

    def about(self, **said):
        path = self.folder / "game.json"
        path.write_text(json.dumps({"tests": [], "restore": [], **said}))
        patch = mock.patch.object(unreal, "GAME", path)
        patch.start()
        self.addCleanup(patch.stop)

    def test_every_launch_runs_its_tests_in_its_own_way(self):
        self.about(tests=[{"in": "editor", "draws": False}, {"in": "game", "draws": True, "names": ["Game.Play", "Game.Sky"], "args": ["/Game/Sea?Calm", "-Fast"]}])
        states, started = {}, []

        def run(kind, command, cwd, log, minutes):
            command = [str(part) for part in command]
            self.assertEqual("/Game/Sea?Calm" in command, command[2] == "/Game/Sea?Calm", "Unreal opens a map only right after the project")
            started.append((kind, [part for part in ("-game", "-NullRHI", "-RenderOffscreen", "-Fast") if part in command]))
            log.parent.mkdir(exist_ok=True)
            log.write_text("Fatal error: no GPU")
            if "crash" in states:
                return 3
            report = Path(next(part for part in command if part.startswith("-ReportExportPath=")).partition("=")[2])
            report.mkdir(parents=True)
            asked = next(part for part in command if part.startswith("-ExecCmds=")).split("RunTests ")[1].split(";")[0].split("+")
            self.report([(f"{name}.One", states.get(name, "Success")) for name in asked]).rename(report / "index.json")
            return 0

        look = lambda: unreal.test(self.folder / "Game.uproject", self.folder, self.folder / "out")
        with mock.patch.object(unreal, "run", run):
            self.assertEqual(look(), "3 tests passed")
            self.assertEqual(started, [("headless", ["-NullRHI"]), ("picture", ["-game", "-RenderOffscreen", "-Fast"])])
            states.update({"Game": "Fail", "Game.Sky": "Skipped"})
            with self.assertRaisesRegex(unreal.Failed, r"(?s)launch 1: .*Game.One ended as Fail.*launch 2: .*Game.Sky.One ended as Skipped"):
                look()
            states["crash"] = True
            with self.assertRaisesRegex(unreal.Failed, r"(?s)ended with 3 and wrote no report.*no GPU"):
                look()
            self.about()
            with self.assertRaisesRegex(unreal.Failed, "names no tests"):
                look()

    def project_with_a_vendor_folder(self):
        """A checkout whose `Plugins/Vendor` git ignores, after a run for another pull request."""
        project = self.folder / "p"
        project.mkdir()
        git(project, "init", "-q", "-b", "main")
        (project / ".gitignore").write_text("/Plugins/Vendor/\n")
        (project / "Game.uproject").write_text("{}")
        git(project, "add", "-A")
        git(project, "commit", "-qm", "x")
        for name in ("Plugins/Vendor/Binaries/x.dll", "Plugins/Vendor/Source/x.cpp", "Binaries/Game.dll", "Saved/log.txt"):
            (project / name).parent.mkdir(parents=True, exist_ok=True)
            (project / name).write_text("an earlier pull request's")
        return project

    def restore_vendor_with(self, *command):
        self.about(restore=[{"folder": "Plugins/Vendor", "run": command}])

    def program(self, path):
        """A program that makes the vendor's folder where it is started."""
        path.parent.mkdir(parents=True)
        path.write_text("#!/bin/sh\nmkdir -p Plugins/Vendor\n")
        path.chmod(0o755)

    def files(self, project):
        return {path.relative_to(project).as_posix() for path in project.rglob("*") if path.is_file() and ".git" not in path.parts}

    def test_a_clean_restores_what_git_leaves_out(self):
        project = self.project_with_a_vendor_folder()
        never_overwrites = "import pathlib; d = pathlib.Path('Plugins/Vendor/Binaries'); d.mkdir(parents=True); (d / 'x.dll').open('x').write('new')"
        self.restore_vendor_with(sys.executable, "-c", never_overwrites)
        for _ in range(2):
            unreal.clean(project)
            self.assertEqual(self.files(project), {".gitignore", "Game.uproject", "Binaries/Game.dll", "Plugins/Vendor/Binaries/x.dll"})
            self.assertEqual((project / "Plugins/Vendor/Binaries/x.dll").read_text(), "new")

    def test_a_restore_that_makes_nothing_fails(self):
        project = self.project_with_a_vendor_folder()
        for script in ("raise SystemExit(3)", "pass"):
            self.restore_vendor_with(sys.executable, "-c", script)
            with self.assertRaisesRegex(unreal.Failed, "Plugins/Vendor was not restored"):
                unreal.clean(project)

    def test_a_clean_never_replaces_what_git_tracks(self):
        project = self.project_with_a_vendor_folder()
        git(project, "add", "-f", "Plugins/Vendor/Source/x.cpp")
        before = self.files(project)
        self.restore_vendor_with(sys.executable, "-c", "raise SystemExit('started')")
        with self.assertRaisesRegex(unreal.Failed, "git tracks files in Plugins/Vendor"):
            unreal.clean(project)
        self.assertEqual(self.files(project), before)

    def test_a_clean_removes_a_second_project_file(self):
        project = self.project_with_a_vendor_folder()
        self.about()
        (project / "Backup.uproject").write_text("{}")
        with mock.patch.object(sys, "argv", ["unreal.py", "clean", "--project", str(project)]):
            self.assertEqual(unreal.main(), 0)
        self.assertEqual(unreal.project_file(project).name, "Game.uproject")

    @unittest.skipIf(os.name == "nt", "the stand-in program is a Unix script")
    def test_a_restore_can_use_a_program_of_the_games_own(self):
        project = self.project_with_a_vendor_folder()
        self.program(project / "Tools/make")
        git(project, "add", "Tools")
        self.restore_vendor_with("Tools/make")
        with mock.patch.object(unreal.subprocess, "run", wraps=subprocess.run) as started:
            unreal.clean(project)
        self.assertEqual(started.call_args.args[0], [str(project / "Tools/make")], "by its full path, wherever the caller is")

    @unittest.skipIf(os.name == "nt", "the program is a Unix script")
    def test_a_restore_never_uses_the_program_of_the_callers_folder(self):
        project, caller = self.project_with_a_vendor_folder(), self.folder / "caller"
        self.program(caller / "Tools/make")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(caller)
        self.restore_vendor_with("Tools/make")
        with self.assertRaisesRegex(unreal.Failed, "no Tools/make in this checkout"):
            unreal.clean(project)
        self.restore_vendor_with("no-such-program")
        with self.assertRaisesRegex(unreal.Failed, "no no-such-program on PATH"):
            unreal.clean(project)

    def test_a_capture_needs_a_picture_and_the_games_own_ok(self):
        judge = lambda: unreal.judge_capture(self.folder, "flight")
        with self.assertRaisesRegex(unreal.Failed, "no .png picture"):
            judge()
        (self.folder / "1.png").write_bytes(b"x")
        with self.assertRaisesRegex(unreal.Failed, "did not reach its end"):
            judge()
        (self.folder / "result.json").write_text('{"ok": false, "why": "fell through the floor"}')
        with self.assertRaisesRegex(unreal.Failed, "fell through the floor"):
            judge()
        (self.folder / "result.json").write_text('{"ok": tr')
        with self.assertRaisesRegex(unreal.Failed, "can't be read"):
            judge()
        (self.folder / "result.json").write_text('{"ok": true}')
        self.assertEqual(judge()["pictures"], ["1.png"])

    @unittest.skipIf(os.name == "nt", "the stand-in game is a Unix script")
    def test_a_night_with_a_stand_in_game(self):
        """Packages, plays and compares with a game that is a script and a `computer` that only runs."""
        project, builds, out = self.folder / "p", self.folder / "b/Game", self.folder / "o"
        for each in (project / "Scenarios", builds, out):
            each.mkdir(parents=True)
        git(project, "init", "-q", "-b", "main")
        (project / "Game.uproject").write_text("{}")
        (project / "Scenarios/flight.json").write_text('{"size": [640, 360], "minutes": 1, "measure": true}')
        computer = self.folder / "computer.py"
        computer.write_text("import os,sys; command=sys.argv[sys.argv.index('--')+1:]; os.execv(command[0], command)")
        speed = {"ms": 10, "result": None}

        old_leftover = builds / "unfinished-1"
        old_leftover.mkdir()
        os.utime(old_leftover, (1, 1))

        def package(uproject, engine, folder, log):
            self.assertFalse(old_leftover.exists(), "a package that failed days ago takes no space from this one")
            game = folder / "Windows" / "Game.exe"
            game.parent.mkdir(parents=True)
            game.write_text(f"#!{sys.executable}\nimport sys,json,pathlib\nd=pathlib.Path([a for a in sys.argv if a.startswith('-CaptureDir=')][0][12:])\n(d/'1.png').write_bytes(b'x')\npathlib.Path({str(out / 'played')!r}).open('a').write([a for a in sys.argv if a.startswith('-UserDir=')][0] + chr(10))\n(d/'result.json').write_text(json.dumps({speed['result'] or dict(ok=True, frameMsP95=speed['ms'])}))\n")
            game.chmod(game.stat().st_mode | stat.S_IEXEC)

        def look():
            report = {"scenarios": {}}
            night.look(project, builds, out, report)
            return report

        def a_night(ms):
            speed["ms"] = ms
            (project / "a.txt").write_text(str(ms))
            git(project, "add", "-A")
            git(project, "commit", "-qm", f"now {ms} 🏁")
            return look()

        run_child = subprocess.run
        with mock.patch.multiple(unreal, COMPUTER=computer, package=package, engine_of=lambda _: None), mock.patch.dict(os.environ, {"COMPUTER_HOME": str(self.folder)}):
            first = a_night(10)
            self.assertTrue(first["scenarios"]["flight"]["played"])
            self.assertIn("nothing has merged", look()["note"])
            with mock.patch.object(night, "compare", lambda *_: {"unfinished": "busy"}):
                self.assertIn("not compared: busy", night.as_text({"commit": "x", **a_night(11)}))
            self.assertEqual((builds / "good.txt").read_text(), first["commit"])
            (out / "played").unlink()
            self.assertIn("ratio", look()["scenarios"]["flight"]["speed"], "the next night finishes what one left")
            settings = (out / "played").read_text().splitlines()
            self.assertEqual((len(settings), len(set(settings))), (1 + 2 * (night.ROUNDS + 1), 2), "each build keeps its own from the warm-up on")
            slower = a_night(12)
            self.assertTrue(slower["scenarios"]["flight"]["speed"]["slower"])
            self.assertEqual(look()["scenarios"], slower["scenarios"], "a slowdown is told until it is fixed or accepted")
            (builds / "good.txt").unlink()
            self.assertEqual(look()["scenarios"], slower["scenarios"], "a lost file accepts nothing")
            self.assertIn("good.txt names no package", night.as_text({"placeholders": [], **a_night(12.05)}), "nor on the next commit")
            self.assertFalse((builds / "good.txt").exists())
            git(project, "checkout", "-q", slower["commit"])
            (builds / "good.txt").write_text(slower["commit"][:9] + "\n", encoding="utf-16")
            self.assertEqual(look()["scenarios"], {})
            back = slower["commit"]
            git(project, "checkout", "-q", "main")
            self.assertFalse(a_night(12.1)["scenarios"]["flight"]["speed"]["slower"])
            git(project, "checkout", "-q", back)
            self.assertFalse(look()["scenarios"]["flight"]["speed"]["slower"], "compared with the good package of today")
            git(project, "checkout", "-q", "main")
            look()
            self.assertEqual((builds / "good.txt").read_text(), git(project, "rev-parse", "HEAD"), "it passed before, and is the last good one again")
            (builds / "good.txt").write_text(first["commit"])
            for ms, result, why in ((1, {"ok": False, "why": "fell"}, "fell"), (2, {"ok": True}, "no frameMsP95"), (3, {"ok": True, "frameMsP95": "12.0"}, "no frameMsP95")):
                speed["result"] = result
                a_night(ms)
                self.assertIn(why, look()["scenarios"]["flight"]["why"], "a failure is told every night, not once")
                self.assertEqual((builds / "good.txt").read_text(), first["commit"])
            git(project, "checkout", "-q", first["commit"])
            look()
            self.assertEqual((builds / "latest.txt").read_text(), first["commit"], "the branch went back to it")
            git(project, "checkout", "-q", "main")
            speed["result"] = None
            fixed = a_night(10.1)
            with mock.patch.object(unreal, "play", lambda *_: {"frameMsP95": None}):
                self.assertIn("no frameMsP95", night.measure(builds / first["commit"], builds / first["commit"], {}, "flight", out)["unfinished"])
            with mock.patch.object(unreal, "play", side_effect=unreal.Failed("flight ended with 3:\nlog")):
                self.assertIn("broke in it: flight ended with 3:", night.measure(builds / first["commit"], builds / first["commit"], {}, "flight", out)["unfinished"])
            self.assertEqual(list(builds.glob("unfinished-*")), [])
            (project / "Scenarios/dock.json").write_text('{"size": [640, 360], "minutes": 1, "measure": true}')
            self.assertEqual(a_night(10)["scenarios"]["dock"], {"played": True, "new": True}, "the good game from before has no such scenario")
            (project / "Scenarios/dock.json").write_text('{"size": [640, 360], "minutes": 1}')
            a_night(10.02)
            (project / "Scenarios/dock.json").write_text('{"size": [640, 360], "minutes": 1, "measure": true}')
            self.assertEqual(a_night(10.03)["scenarios"]["dock"], {"played": True, "new": True}, "nor did the good game time it")
            good = (builds / "good.txt").read_text()
            slow = a_night(14)["scenarios"]
            self.assertTrue(slow["flight"]["speed"]["slower"])
            self.assertEqual((slow["dock"]["speed"]["oldMs"], slow["dock"]["speed"]["slower"]), (10.03, True), "the good game times it by now")
            (builds / "good.txt").write_text("0" * 40)
            with mock.patch.object(night, "KEEP", 1):
                a_night(12.06), a_night(12.07)
            self.assertIn("good.txt names no package", night.as_text({"placeholders": [], **a_night(12.08)}), "nor once old packages are gone")
            (builds / "good.txt").write_text(good)
            self.assertTrue(look()["scenarios"]["flight"]["speed"]["slower"], "the good one is still there to name again")
            (project / "Scenarios/flight.json").unlink()
            (project / "Scenarios/dock.json").unlink()
            with self.assertRaisesRegex(unreal.Failed, "nothing was played"):
                a_night(4)
        self.assertFalse(fixed["scenarios"]["flight"]["speed"]["slower"])
        self.assertEqual(fixed["since"], first["commit"], "it compares with the last good build, not the slower one")
        self.assertEqual(len(fixed["merges"]), 8)
        self.assertIn("frame time 10.0 to 10.1 ms", night.as_text(fixed))

    def test_a_night_that_fails_still_reports(self):
        project = self.folder / "p"
        project.mkdir()
        git(project, "init", "-q", "-b", "main")
        (project / "Game.uproject").write_text("{}")
        git(project, "add", "-A")
        git(project, "commit", "-qm", "x")
        done = subprocess.run([sys.executable, CHECKS / "night.py", "--project", project, "--builds", self.folder / "b", "--out", self.folder / "o"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 1, done.stderr)
        report = json.loads((self.folder / "o/report.json").read_text())
        self.assertEqual(report["commit"], git(project, "rev-parse", "HEAD"))
        self.assertTrue(report["failed"])

    def test_builds_take_turns_going_first(self):
        self.assertEqual(night.order(3), ["new", "old", "old", "new", "new", "old", "old", "new"])


if __name__ == "__main__":
    unittest.main()
