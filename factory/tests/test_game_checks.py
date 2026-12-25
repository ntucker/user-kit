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


def write(path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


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
            return {"workflow_runs": [{"id": run, "head_sha": "a commit of main", "display_title": f"Game {run.partition(':')[0]}"} for run in self.captures]}
        run = path.split("/")[2]
        return {"artifacts": [{"name": name, "expired": False} for name in self.captures[run].split()]}

    def left(self, names):
        return " ".join(f"{name}.{plan.checks_version()}" for name in names.split())

    def write(self, name, text="x"):
        write(self.repo / name, text)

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

    def test_a_change_to_the_restore_compiles_the_game_too(self):
        self.body = "Scenarios: none (only the installer changed)"
        self.captures = {self.commit("Tools/install_vendor.ps1"): self.left("passed-editor")}
        self.assertTrue(self.plan()["game_target"], "it can bring other source for a plugin")
        self.commit("Tools/checks/game.json", "Content/a.uasset")
        git(self.repo, "rm", "-q", "Tools/install_vendor.ps1")
        self.commit()
        self.assertFalse(self.plan()["game_target"], "nothing left that is compiled into it")

    def test_two_runs_of_one_commit_each_keep_what_they_captured(self):
        self.body = "Scenarios: flight, start"
        commit = self.commit("Content/a.uasset")
        self.captures = {f"{commit}:2": self.left("evidence-start"), f"{commit}:1": self.left("passed-editor evidence-flight")}
        found = self.plan()
        self.assertEqual((found["reused"], found["engine"]), ({"flight": f"{commit}:1", "start": f"{commit}:2"}, False))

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
            *((fine, {count: 1}, ["Game"], f"1 tests counted as {count}") for count in ("failed", "notRun", "inProcess")),
        ):
            with self.subTest(words), self.assertRaisesRegex(unreal.Failed, words):
                unreal.judge_tests(self.report(states, **counts), names)
        cut_off = self.folder / "index.json"
        cut_off.write_text('{"tests": [')
        with self.assertRaisesRegex(unreal.Failed, "can't be read"):
            unreal.judge_tests(cut_off, ["Game"])

    def launches(self, *tests):
        path = self.folder / "game.json"
        path.write_text(json.dumps({"tests": tests}))
        patch = mock.patch.object(unreal, "GAME", path)
        patch.start()
        self.addCleanup(patch.stop)

    def test_every_launch_runs_its_tests_in_its_own_way(self):
        self.launches({"draws": False}, {"draws": True, "names": ["Game.Play", "Game.Sky"], "args": ["/Game/Sea?Calm", "-game"], "sounds": True})
        states, started, after_project = {}, [], []

        def run(kind, command, cwd, log, minutes):
            command = [str(part) for part in command]
            after_project.append(command[2])
            started.append((kind, [part for part in ("-game", "-NullRHI", "-RenderOffscreen", "-NoSound") if part in command]))
            log.parent.mkdir(exist_ok=True)
            log.write_text("Fatal error: no GPU")
            if "crash" in states:
                return 3
            report = Path(next(part for part in command if part.startswith("-ReportExportPath=")).partition("=")[2])
            report.mkdir(parents=True)
            asked = next(part for part in command if part.startswith("-ExecCmds=")).split("RunTests ")[1].split(";")[0].split("+")
            self.report([(f"{name}.One", states.get(name, "Success")) for name in asked]).rename(report / "index.json")
            return states.get("exit", 0)

        look = lambda: unreal.test(self.folder / "Game.uproject", self.folder, self.folder / "out")
        with mock.patch.object(unreal, "run", run):
            self.assertEqual(look(), "3 tests passed")
            self.assertEqual(started, [("headless", ["-NullRHI", "-NoSound"]), ("picture", ["-game", "-RenderOffscreen"])])
            self.assertEqual(after_project[1], "/Game/Sea?Calm", "Unreal opens a map only right after the project")
            states["exit"] = 5
            with self.assertRaisesRegex(unreal.Failed, "tests passed but the engine ended with 5"):
                look()
            states.update({"Game": "Fail", "Game.Sky": "Skipped"})
            with self.assertRaisesRegex(unreal.Failed, r"(?s)launch 1: .*Game.One ended as Fail.*launch 2: .*Game.Sky.One ended as Skipped"):
                look()
            states["crash"] = True
            with self.assertRaisesRegex(unreal.Failed, r"(?s)ended with 3 and wrote no report.*no GPU"):
                look()
            self.launches()
            with self.assertRaisesRegex(unreal.Failed, "names no tests"):
                look()

    def project(self, **scripts):
        """A game in git, with its own `Tools/<name>.py` files."""
        project = self.folder / "p"
        write(project / "Game.uproject", "{}")
        write(project / ".gitignore", "/Plugins/Vendor/\nBinaries/\nIntermediate/\nDerivedDataCache/\n/Saved/\n")
        for name, text in scripts.items():
            write(project / f"Tools/{name}.py", text)
        git(project, "init", "-q", "-b", "main")
        git(project, "add", "-A")
        git(project, "commit", "-qm", "x")
        return project

    def test_a_clean_leaves_only_what_git_has_and_its_caches(self):
        project = self.project()
        write(project / "Plugins/Ours/Ours.uplugin", "{}")
        write(project / "Plugins/Kit[1]/Kit.uplugin", "{}")
        git(project, "add", "-A")
        tracked = {".gitignore", "Game.uproject", "Plugins/Ours/Ours.uplugin", "Plugins/Kit[1]/Kit.uplugin"}
        caches = {"Binaries/Game.dll", "Intermediate/x.obj", "DerivedDataCache/x", "Plugins/Ours/Binaries/Ours.dll", "Plugins/Kit[1]/Binaries/Kit.dll"}
        others = {"Backup.uproject", "Saved/log.txt", "Content/New/Binaries/x", "Plugins/Vendor/Vendor.uplugin", "Plugins/Vendor/Binaries/x.dll", "Plugins/Kit1/Binaries/x.dll", "Cloned/x"}
        for name in caches | others:
            write(project / name)
        git(project / "Cloned", "init", "-q")
        with mock.patch.object(sys, "argv", ["unreal.py", "clean", "--project", str(project)]):
            self.assertEqual(unreal.main(), 0)
        self.assertEqual({path.relative_to(project).as_posix() for path in project.rglob("*") if path.is_file() and ".git" not in path.parts}, tracked | caches)

    def test_a_clean_lets_the_game_restore_what_git_leaves_out(self):
        never_overwrites = "import pathlib; d = pathlib.Path('Plugins/Vendor/Binaries'); d.mkdir(parents=True); (d / 'x.dll').write_text('new')"
        project = self.project(restore=never_overwrites)
        write(project / "Plugins/Vendor/Binaries/x.dll", "an earlier pull request's")
        for _ in range(2):
            unreal.clean(project)
            self.assertEqual((project / "Plugins/Vendor/Binaries/x.dll").read_text(), "new")

    def test_what_was_restored_is_newer_than_the_caches(self):
        unpacks_an_old_file = "import os, pathlib; p = pathlib.Path('Plugins/Vendor/Vendor.h'); p.parent.mkdir(parents=True); p.write_text('x'); os.utime(p, (1, 1))"
        project = self.project(restore=unpacks_an_old_file)
        cache = project / "Intermediate/Game.obj"
        write(cache)
        os.utime(cache, (1000, 1000))
        unreal.clean(project)
        self.assertGreater((project / "Plugins/Vendor/Vendor.h").stat().st_mtime, 1000)
        self.assertEqual(cache.stat().st_mtime, 1000)

    def test_a_restore_that_fails_fails_the_check(self):
        with self.assertRaisesRegex(unreal.Failed, "restore.py ended with 3"):
            unreal.clean(self.project(restore="raise SystemExit(3)"))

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
            game.write_text(f"#!{sys.executable}\nimport sys,json,pathlib\nd=pathlib.Path([a for a in sys.argv if a.startswith('-CaptureDir=')][0][12:])\n(d/'1.png').write_bytes(b'x')\npathlib.Path({str(out / 'played')!r}).open('a').write([a for a in sys.argv if a.startswith('-UserDir=')][0] + chr(10))\n(d/'result.json').write_text(json.dumps({speed['result'] or dict(ok=True, frameMsMedian=speed['ms'], frameMsP95=speed['ms'])}))\n")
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

        def lost(why):
            packages = sorted(builds.iterdir())
            with self.assertRaisesRegex(unreal.Failed, "good.txt names no package", msg=why):
                look()
            self.assertEqual(sorted(builds.iterdir()), packages, "it stops before it packages")

        with mock.patch.multiple(unreal, COMPUTER=computer, package=package, engine_of=lambda _: None), mock.patch.dict(os.environ, {"COMPUTER_HOME": str(self.folder), "GITHUB_SERVER_URL": "https://github.test", "GITHUB_REPOSITORY": "o/g", "GITHUB_RUN_ID": "7"}):
            first = a_night(10)
            self.assertTrue(first["scenarios"]["flight"]["played"])
            with mock.patch.object(night, "make_package", side_effect=night.make_package) as packaged, mock.patch.object(night, "play_packaged") as played:
                again = look()
            self.assertEqual((packaged.call_count, played.call_count), (1, 0))
            self.assertIn("https://github.test/o/g/actions/runs/7", night.as_text(again), "a quiet night links the pictures")
            self.assertIn("- flight: plays", night.as_text(again))
            with mock.patch.object(night, "compare", lambda *_: {"unfinished": "busy"}):
                self.assertIn("not compared: busy", night.as_text({"commit": "x", **a_night(11)}))
            self.assertEqual((builds / "good.txt").read_text(), first["commit"])
            (out / "played").unlink()
            self.assertIn("times", look()["scenarios"]["flight"]["speed"], "the next night finishes what one left")
            settings = (out / "played").read_text().splitlines()
            self.assertEqual((len(settings), len(set(settings))), (1 + 2 * (night.ROUNDS + 1), 2), "each build keeps its own from the warm-up on")
            slower = a_night(12)
            self.assertTrue(slower["scenarios"]["flight"]["speed"]["slower"])
            self.assertEqual(look()["scenarios"], slower["scenarios"], "a slowdown is told until it is fixed or accepted")
            git(project, "checkout", "-q", slower["commit"])
            (builds / "good.txt").unlink()
            lost("a lost file accepts nothing, also for a package that was checked")
            git(project, "checkout", "-q", "main")
            (project / "Scenarios/flight.json").write_text('{"size": [640, 360], "minutes": 1}')
            with self.assertRaisesRegex(unreal.Failed, "good.txt names no package"):
                a_night(12.05)
            self.assertFalse((builds / "good.txt").exists(), "nor on a commit that times nothing")
            (project / "Scenarios/flight.json").write_text('{"size": [640, 360], "minutes": 1, "measure": true}')
            git(project, "commit", "-qam", "times it again")
            git(project, "checkout", "-q", slower["commit"])
            (builds / "good.txt").write_text(slower["commit"][:9] + "\n", encoding="utf-16")
            self.assertEqual(look()["scenarios"], {"flight": {"played": True}}, "the person accepted it")
            back = slower["commit"]
            git(project, "checkout", "-q", "main")
            self.assertFalse(a_night(12.1)["scenarios"]["flight"]["speed"]["slower"])
            git(project, "checkout", "-q", back)
            self.assertFalse(look()["scenarios"]["flight"]["speed"]["slower"], "compared with the good package of today")
            git(project, "checkout", "-q", "main")
            look()
            self.assertEqual((builds / "good.txt").read_text(), git(project, "rev-parse", "HEAD"), "it passed before, and is the last good one again")
            (builds / "good.txt").write_text(first["commit"])
            for ms, result, why in ((1, {"ok": False, "why": "fell"}, "fell"), (2, {"ok": True, "frameMsP95": 9.0}, "does not give"), (3, {"ok": True, "frameMsMedian": 9.0, "frameMsP95": "12.0"}, "does not give")):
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
            times = {"frameMsP95": 9.0, "frameMsMedian": 9.0}
            for bad in ({}, {"frameMsP95": 9.0}, {"frameMsP95": 0, "frameMsMedian": 9.0}):
                for before in (1, 2):
                    plays = iter([times] * before + [bad])
                    with mock.patch.object(unreal, "play", lambda *_: next(plays)):
                        self.assertIn("did not write", night.measure(builds / fixed["commit"], builds / fixed["commit"], {}, "flight", out)["unfinished"], "an old package without every time is not a pass")
            with mock.patch.object(unreal, "play", side_effect=unreal.Failed("flight ended with 3:\nlog")):
                self.assertIn("broke in it: flight ended with 3:", night.measure(builds / fixed["commit"], builds / fixed["commit"], {}, "flight", out)["unfinished"])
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
            self.assertEqual((slow["dock"]["speed"]["times"]["frameMsP95"]["oldMs"], slow["dock"]["speed"]["slower"]), (10.03, True), "the good game times it by now")
            (builds / "good.txt").write_text("0" * 40)
            lost("it names a package that is gone")
            self.assertEqual((builds / "good.txt").read_text(), "0" * 40)
            (builds / "good.txt").write_text(good)
            game = night.game_of(builds / good)
            game.rename(game.with_suffix(".gone"))
            with self.assertRaisesRegex(unreal.Failed, "expected one game"):
                look()
            game.with_suffix(".gone").rename(game)
            self.assertTrue(look()["scenarios"]["flight"]["speed"]["slower"], "the good one is still there to name again")
            (project / "Scenarios/flight.json").unlink()
            (project / "Scenarios/dock.json").unlink()
            before = sorted(builds.iterdir())
            with self.assertRaisesRegex(unreal.Failed, "nothing to play"):
                a_night(4)
            self.assertEqual(sorted(builds.iterdir()), before, "it looks before it packages")
        self.assertFalse(fixed["scenarios"]["flight"]["speed"]["slower"])
        self.assertEqual(fixed["since"], first["commit"], "it compares with the last good build, not the slower one")
        self.assertEqual(len(fixed["merges"]), 9)
        self.assertIn("median frame 10.0 to 10.1 ms; 95th percentile frame 10.0 to 10.1 ms", night.as_text(fixed))

    def test_a_night_asks_the_projects_own_speed_script(self):
        project = self.project()
        write(project / "Scenarios/flight.json", '{"size": [640, 360], "minutes": 1, "measure": true}')
        git(project, "add", "-A")
        git(project, "commit", "-qm", "a scenario")
        self.own(speed="")
        commit = git(project, "rev-parse", "HEAD")
        with mock.patch.object(night, "play_packaged", lambda *_: {"ok": True}), mock.patch.object(night, "compare", lambda *_: {"slower": False, "text": "as fast"}):
            found = night.play_and_compare(project, self.folder, self.folder, Path("flight.json"), commit, "new")
        self.assertEqual(found, {"played": True, "speed": {"slower": False, "text": "as fast"}}, "the game need not write the times that the built-in comparison needs")

    def test_a_night_that_fails_still_reports(self):
        project = self.project()
        done = subprocess.run([sys.executable, CHECKS / "night.py", "--project", project, "--builds", self.folder / "b", "--out", self.folder / "o"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 1, done.stderr)
        report = json.loads((self.folder / "o/report.json").read_text())
        self.assertEqual(report["commit"], git(project, "rev-parse", "HEAD"))
        self.assertTrue(report["failed"])

    def test_a_scenario_that_is_not_there_and_a_crash_say_so(self):
        with self.assertRaisesRegex(unreal.Failed, "no Scenarios/nope.json"):
            unreal.read_scenario(self.folder, "nope")

        def crash(kind, command, cwd, log, minutes):
            log.write_text("only SDK lines")
            Path(next(each for each in command if str(each).startswith("-AbsLog="))[8:]).write_text("Fatal error: no default map")
            return 3

        with mock.patch.object(unreal, "run", crash), self.assertRaisesRegex(unreal.Failed, "^flight ended with 3: Fatal error: no default map\n(?s:.*)SDK"):
            unreal.play(["game"], {"size": [1, 1], "minutes": 1}, "flight", self.folder, self.folder / "x", [])

    def own(self, **scripts):
        """game.json names these scripts of the project's own, with their source."""
        for part, source in scripts.items():
            (self.folder / f"{part}.py").write_text(source)
        (self.folder / "game.json").write_text(json.dumps({"tests": [], **{part: f"{part}.py" for part in scripts}}))
        patch = mock.patch.object(unreal, "GAME", self.folder / "game.json")
        patch.start()
        self.addCleanup(patch.stop)

    def test_every_job_goes_through_the_projects_own_guard(self):
        self.own(guard="import subprocess, sys; print('guarded', *sys.argv[1:6]); sys.exit(subprocess.run(sys.argv[sys.argv.index('--') + 1:]).returncode)")
        log = self.folder / "job.log"
        self.assertEqual(unreal.run("compile", [sys.executable, "-c", "raise SystemExit(3)"], self.folder, log, 5), 3)
        self.assertIn("guarded run --kind compile --minutes 5", log.read_text())
        self.own(guard="raise SystemExit(75)")
        self.assertEqual(night.compare(self.folder, self.folder, self.folder, "flight", 1, "a", "b"), {"unfinished": "the computer stayed busy"})

    def test_a_named_script_must_be_beside_the_checks(self):
        write(self.folder / "checks/game.json")
        write(self.folder / "outside.py")
        patch = mock.patch.object(unreal, "GAME", self.folder / "checks/game.json")
        patch.start()
        self.addCleanup(patch.stop)
        for named in ("gone.py", "../outside.py", 5, str(CHECKS / "unreal.py")):
            unreal.GAME.write_text(json.dumps({"guard": named}))
            with self.subTest(named), self.assertRaisesRegex(unreal.Failed, "not a file beside it"):
                unreal.guard()

    def test_the_projects_own_speed_script_decides_only_with_a_clear_answer(self):
        def answer(source):
            self.own(speed=f"import sys, json, pathlib; a = dict(zip(sys.argv[1::2], sys.argv[2::2])); out = pathlib.Path(a['--out'])\n{source}")
            return night.measure_with(unreal.own_script("speed"), Path("old"), Path("new"), self.folder, "flight", self.folder)

        found = answer("out.write_text(json.dumps({'slower': True, 'text': a['--old'] + '\\nto ' + a['--new']}))")
        self.assertEqual(found, {"slower": True, "text": "old to new"})
        report = {"commit": "x", "placeholders": [], "scenarios": {"flight": {"played": True, "speed": found}}}
        self.assertIn("- flight: plays; old to new (SLOWER)", night.as_text(report))
        night.accept_unless_slower(self.folder / "good.txt", "x", report)
        self.assertFalse((self.folder / "good.txt").exists())
        for source, why in (("pass", "wrote no answer"), ("out.write_text('{}'); sys.exit(2)", "ended with 2"), ("out.write_text('{}')", "did not write"), ("out.write_text('{')", "can't be read"),
                            ("out.write_text(json.dumps({'slower': 'no', 'text': ''}))", "did not write"), ("out.write_text(json.dumps({'unfinished': 'too noisy'}))", "too noisy")):
            with self.subTest(why):
                self.assertIn(why, answer(source)["unfinished"])

    def test_one_slower_time_is_enough(self):
        def plays(median, p95):
            return [{"frameMsMedian": median, "frameMsP95": p95}] * (night.ROUNDS + 1)

        for new, slower in (((5.2, 10), [True, False]), ((5, 10.4), [False, True]), ((5.1, 10.2), [False, False])):
            found = night.verdict({"old": plays(5, 10), "new": plays(*new)})
            self.assertEqual([found["times"][key]["slower"] for key in ("frameMsMedian", "frameMsP95")], slower)
            self.assertEqual(found["slower"], any(slower))

    def test_builds_take_turns_going_first(self):
        self.assertEqual(night.order(3), ["new", "old", "old", "new", "new", "old", "old", "new"])


if __name__ == "__main__":
    unittest.main()
