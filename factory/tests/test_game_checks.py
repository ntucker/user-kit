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
import unreal  # noqa: E402


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def write(path, text="x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def option(command, name):
    return next(part for part in command if part.startswith(f"{name}=")).partition("=")[2]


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
        self.assertEqual(unreal.judge_tests(self.report(fine), ["Game.Flight", "game.play"]), ["Game.Flight", "Game.Play.Dock"])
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
        for text in ("{}", '{"tests": null}', '{"tests": [{"fullTestPath": "Game.Hull"}]}'):
            cut_off.write_text(text)
            with self.subTest(text), self.assertRaisesRegex(unreal.Failed, "without its tests"):
                unreal.judge_tests(cut_off, ["Game"])

    def export(self, tests, command):
        """Puts the report where Unreal would, given this command."""
        folder = Path(option(command, "-ReportExportPath"))
        folder.mkdir(parents=True)
        self.report(tests).rename(folder / "index.json")

    def game_json(self, *tests, **shared):
        write(self.folder / "p" / unreal.GAME, json.dumps({"tests": tests, **shared}))

    def test_every_launch_runs_its_tests_in_its_own_way(self):
        self.game_json({"draws": False}, {"draws": True, "names": ["Game.Play", "Game.Sky"], "map": "/Game/Sea?Calm", "args": ["-game"], "sounds": True})
        states, started, after_project = {}, [], []

        def run(kind, command, cwd, log, minutes):
            command = [str(part) for part in command]
            after_project.append(command[2])
            started.append((kind, [part for part in ("-game", "-NullRHI", "-RenderOffscreen", "-NoSound") if part in command]))
            log.parent.mkdir(exist_ok=True)
            log.write_text("Fatal error: no GPU")
            if "crash" in states:
                return 3
            asked = option(command, "-ExecCmds").split("RunTests ")[1].split(";")[0].split("+")
            self.export([(f"{name}.One", states.get(name, "Success")) for name in asked], command)
            return states.get("exit", 0)

        project = self.project()
        look = lambda: unreal.test(project / "Game.uproject", self.folder, self.folder / "out")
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

    def test_a_group_holds_what_its_launches_share(self):
        alone, first, second = unreal.launches({
            "args": ["-Quiet"], "tests": [
                {"names": ["Game"]},
                {"draws": True, "names": ["Game.Play"], "args": ["-game"], "logs": ["ready"], "tests": [{"names": ["Game.Sea"], "args": ["-Calm"]}, {"draws": False}]},
            ],
        })
        self.assertEqual((alone["args"], alone["names"], alone.get("draws")), (["-Quiet"], ["Game"], None))
        self.assertEqual((first["args"], first["names"], first["draws"], first["logs"]), (["-Calm", "-game", "-Quiet"], ["Game.Sea"], True, ["ready"]))
        self.assertEqual((second["args"], second["names"], second["draws"]), (["-game", "-Quiet"], ["Game.Play"], False))

    def one_launch(self, log="", ran="Game.One", before=lambda command: None):
        """Runs the tests with an engine that writes this log and reports one passed test in each launch."""
        def run(kind, command, cwd, path, minutes):
            command = [str(part) for part in command]
            before(command)
            path.write_text(log)
            self.export([(ran, "Success")], command)
            return 0

        (self.folder / "out").mkdir(exist_ok=True)
        with mock.patch.object(unreal, "run", run):
            unreal.test(self.folder / "p/Game.uproject", self.folder, self.folder / "out")

    def test_each_launch_gets_a_new_folder_and_a_port(self):
        self.project()
        self.game_json({"args": ["-UserDir={folder}/user"]}, {}, args=["-Log={folder}", "-Port={port}"])
        seen = []

        def before(command):
            folder = Path(option(command, "-Log"))
            self.assertEqual(list(folder.iterdir()), [], "nothing from an earlier run")
            write(folder / "user/settings.ini")
            self.assertGreater(int(option(command, "-Port")), 1023)
            seen.append((folder, f"-UserDir={folder}/user" in command))

        for _ in range(2):
            self.one_launch(before=before)
        self.assertEqual([named for _, named in seen], [True, False] * 2)
        self.assertNotEqual(seen[0][0], seen[1][0])

    def test_a_mistake_in_game_json_is_named(self):
        self.project()
        started = []
        self.game_json()
        with self.assertRaisesRegex(unreal.Failed, "game.json names no tests"):
            self.one_launch(before=started.append)
        for entry, words in (
            ("Game.Play", "entry 2 is not an object"),
            ({"tests": ["Game.Play"]}, "entry 2, entry 1 is not an object"),
            ({"tests": {}}, "entry 2: `tests` is {}, not a list"),
            ({"map": ["/Game/Sea"]}, "entry 2: `map`"),
            ({"draws": "false"}, "entry 2: `draws`"),
            ({"leftOut": {"Game.Sea": "needs two players"}}, "entry 2: there is no `leftOut` here"),
            ({"neverLog": ["Fatal error"]}, "entry 2: there is no `neverLog`"),
            ({"tests": []}, "entry 2 names no tests"),
            ({"logs": "ready", "tests": [{"logs": "done"}]}, "entry 2: `logs`"),
            ({"args": [None]}, "entry 2: `args`"),
            ({"names": "Game.Play"}, "entry 2: `names`"),
            ({"neverLogs": [""]}, "entry 2: `neverLogs`"),
        ):
            self.game_json({}, entry)
            with self.subTest(entry), self.assertRaisesRegex(unreal.Failed, words):
                self.one_launch(before=started.append)
        self.game_json({}, leftOut=["Game.Sea"])
        with self.assertRaisesRegex(unreal.Failed, "`leftOut` is not an object"):
            self.one_launch(before=started.append)
        write(self.folder / "p" / unreal.GAME, '{"tests": [{},]}')
        with self.assertRaisesRegex(unreal.Failed, "game.json of this checkout can't be read"):
            self.one_launch(before=started.append)
        (self.folder / "p" / unreal.GAME).unlink()
        with self.assertRaisesRegex(unreal.Failed, "game.json of this checkout can't be read"):
            self.one_launch(before=started.append)
        self.assertEqual(started, [], "no launch is started for a file with a mistake")

    def test_a_launch_is_judged_by_its_log_too(self):
        self.project()
        self.game_json({"logs": ["renderer ready"]}, neverLogs=["Failed to compile Material"])
        self.one_launch("the renderer ready now")
        for log, words in (("", "lacks 'renderer ready'"), ("renderer ready\nFailed to compile Material x", "has 'Failed to compile Material'")):
            with self.subTest(words), self.assertRaisesRegex(unreal.Failed, words):
                self.one_launch(log)

    def test_a_launch_that_hangs_is_the_last(self):
        self.project()
        self.game_json({}, {}, {})
        started = []
        with mock.patch.object(unreal.subprocess, "run", lambda *_, **__: mock.Mock(returncode=unreal.TOO_LONG)), self.assertRaises(unreal.TooLong):
            unreal.run("headless", ["Unreal"], self.folder, self.folder / "x.log", 1)

        def before(command):
            started.append(command)
            if len(started) == 2:
                raise unreal.TooLong("headless had not ended")

        with self.assertRaisesRegex(unreal.Failed, "launch 2, after which none was started: headless had not ended"):
            self.one_launch(before=before)
        self.assertEqual(len(started), 2)

    def test_a_test_that_no_launch_ran_fails_the_check(self):
        project = self.project()
        write(project / "Source/Game/Tests.cpp", """
            IMPLEMENT_SIMPLE_AUTOMATION_TEST(FOne, "Game.One", Flags)
            IMPLEMENT_COMPLEX_AUTOMATION_TEST(FMaps, "Game.Maps",
                Flags)
            IMPLEMENT_CUSTOM_SIMPLE_AUTOMATION_TEST(FDock, FBase, TEXT("Game.Play.Dock"), Flags)
            IMPLEMENT_SIMPLE_AUTOMATION_TEST(F##Name, "Game." #Name, Flags)
            IMPLEMENT_SIMPLE_AUTOMATION_TEST(FNamed, NAME, Flags)
            bool FNamed::RunTest(const FString&) { TestTrue("the ship docks", true); }
            IMPLEMENT_SIMPLE_AUTOMATION_TEST(FPart, PREFIX ".Dock", Flags)
            BEGIN_DEFINE_SPEC(FSea, "Game.Sea.Calm", Flags)
            DEFINE_SPEC(FSky, "Game.Sky", Flags)
            DEFINE_LATENT_AUTOMATION_COMMAND(FWait); Say("Game.Words");
        """)
        git(project, "add", "-A")
        self.game_json({"// why": "a note"}, leftOut={"Game.Sea": "needs two players"})
        with self.assertRaisesRegex(unreal.Failed, "no launch ran Game.Maps, Game.Play.Dock, Game.Sky:"):
            self.one_launch()
        with self.assertRaisesRegex(unreal.Failed, "no launch ran Game.One, Game.Play.Dock, Game.Sky:"):  # Unreal adds what a test of many is run with
            self.one_launch(ran="Game.Maps.Harbour")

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

    def test_a_clean_waits_for_a_cancelled_run_to_let_go_of_its_files(self):
        project = self.project()
        write(project / "Saved/log.txt")
        in_use = [True, True]
        run = subprocess.run

        def git_clean(command, **options):
            if command[:2] == ["git", "clean"] and in_use:
                return subprocess.CompletedProcess(command, 1)
            return run(command, **options)

        with mock.patch.object(subprocess, "run", git_clean), mock.patch.object(unreal.time, "sleep", lambda _: in_use.pop()):
            unreal.clean(project)
            self.assertFalse((project / "Saved/log.txt").exists())
            in_use.append(True)
            with mock.patch.object(unreal, "CLOSING", -1), self.assertRaisesRegex(unreal.Failed, "may still use a file"):
                unreal.clean(project)

    def test_a_failed_compile_shows_an_error_far_from_the_logs_end(self):
        def compile(kind, command, cwd, log, minutes):
            log.write_text("[1/99] Compile A.cpp\nA.cpp(4,2): error C2248: 'Fly': cannot access private member\n" + "[2/99] Compile B.cpp\n" * 90)
            return 6

        with mock.patch.object(unreal, "run", compile), self.assertRaisesRegex(unreal.Failed, r"^GameEditor does not compile:\nA.cpp\(4,2\): error C2248"):
            unreal.build(self.folder / "Game.uproject", self.folder, self.folder, False)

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
            (out / "scenarios/flight/1.png").unlink()
            self.assertEqual((look()["scenarios"], (out / "scenarios/flight/1.png").exists()), (first["scenarios"], True), "a night started again plays again, since its report may never have been kept")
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
            self.assertEqual(look()["scenarios"], {"flight": {"played": True}}, "an accepted package has nothing to be compared with")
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
        project = self.project()
        done = subprocess.run([sys.executable, CHECKS / "night.py", "--project", project, "--builds", self.folder / "b", "--out", self.folder / "o"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 1, done.stderr)
        report = json.loads((self.folder / "o/report.json").read_text())
        self.assertEqual(report["commit"], git(project, "rev-parse", "HEAD"))
        self.assertTrue(report["failed"])

    def test_a_night_starts_for_the_person_or_for_a_commit_without_a_report(self):
        with mock.patch.object(unreal, "idle", return_value=False) as asked:
            self.assertTrue(night.may_start("now", reported=True), "the person started it")
            self.assertFalse(night.may_start("overdue", reported=True), "GitHub deleted the report, and the branch did not change")
            self.assertTrue(night.may_start("overdue", reported=False), "a week without a report")
            asked.assert_not_called()
            self.assertFalse(night.may_start("free", reported=False), "someone uses the computer")
            asked.return_value = True
            self.assertTrue(night.may_start("free", reported=False))
            self.assertFalse(night.may_start("free", reported=True))

    def test_the_computer_knows_a_reported_commit_after_github_deleted_the_report(self):
        project = self.project()

        def night_py(*options):
            return subprocess.run([sys.executable, CHECKS / "night.py", "--project", project, "--builds", self.folder / "b", *options], check=True, capture_output=True, text=True).stdout

        self.assertEqual(night_py("--may-start", "overdue"), "start=true\n", "no night has reported, or one broke before GitHub had its report")
        night_py("--reported")
        self.assertEqual(night_py("--may-start", "overdue"), "start=false\n")
        git(project, "commit", "-qm", "next", "--allow-empty")
        self.assertEqual(night_py("--may-start", "overdue"), "start=true\n", "a new commit needs its own night")

    def test_a_games_own_guard_takes_the_place_of_the_computer_command(self):
        with mock.patch.object(unreal, "OWN_GUARD", self.folder / "guard.py"):
            self.assertEqual(unreal.guarded("compile", 5, [])[1], str(unreal.COMPUTER))
            write(unreal.OWN_GUARD, "")
            self.assertEqual(unreal.guarded("measure", 5, ["build", "it"], "--alone"),
                             [sys.executable, str(unreal.OWN_GUARD), "run", "--kind", "measure", "--minutes", "5", "--alone", "--", "build", "it"])

    def test_the_guard_says_whether_the_computer_is_in_use(self):
        write(self.folder / "guard.py", "import sys; print('noise'); sys.exit(int(open(__file__ + '.code').read()))")
        with mock.patch.object(unreal, "OWN_GUARD", self.folder / "guard.py"):
            for code, idle in ((0, True), (75, False)):
                write(self.folder / "guard.py.code", str(code))
                self.assertIs(unreal.idle(), idle)
            write(self.folder / "guard.py.code", "2")
            with self.assertRaisesRegex(unreal.Failed, "ended with 2"):
                unreal.idle()

    def test_builds_take_turns_going_first(self):
        self.assertEqual(night.order(3), ["new", "old", "old", "new", "new", "old", "old", "new"])


if __name__ == "__main__":
    unittest.main()
