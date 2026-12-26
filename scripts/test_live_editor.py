#!/usr/bin/env python3
"""Tests for the live-editor script of skill "unreal-live-editor", against a stand-in editor: this
same file, which answers the few calls the script makes. A minute lasts a fraction of a second."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "skills/unreal-live-editor/scripts/live_editor.py"
COMPUTER = Path(os.environ.get("COMPUTER_SCRIPT") or SCRIPT.parents[3] / "factory/scripts/computer.py")
MINUTE = 0.5


def pretend_to_be_unreal(arguments: list[str]) -> None:
    flags = dict(a.lstrip("-").replace('"', "").split("=", 1) for a in arguments if "=" in a)
    log = open(flags["abslog"], "a", buffering=1)

    def note(category: str, said: str) -> None:
        now = time.time()
        log.write(time.strftime("[%Y.%m.%d-%H.%M.%S:", time.gmtime(now)) + f"{int(now % 1 * 1000):03d}][  0]{category}: {said}\n")

    if "-Mute" in arguments:
        log = open(os.devnull, "w")
    if "FailToStart" in "".join(arguments):
        sys.exit(3)
    if "-SlowToStart" in arguments:
        time.sleep(3)
    did = types.SimpleNamespace(dirty=["M_Rock"], playing=False, stuck=False, live=False, stubborn=False)

    unreal = types.ModuleType("unreal")
    names = lambda: [types.SimpleNamespace(get_name=lambda n=n: n) for n in did.dirty]  # noqa: E731
    unreal.EditorLoadingAndSavingUtils = types.SimpleNamespace(
        save_dirty_packages=lambda *_: None if did.stubborn else did.dirty.clear(),
        get_dirty_content_packages=names,
        get_dirty_map_packages=list,
    )
    unreal.SystemLibrary = types.SimpleNamespace(execute_console_command=lambda _, c: setattr(did, "live", c == "LiveCoding"))
    unreal.did = did
    unreal.log = lambda said: note("LogPython", said)
    sys.modules["unreal"] = unreal

    def run(tool: str, given: dict) -> str:
        note("LogModelContextProtocol", f"Dispatching tool: 'Some.Toolset.{tool}'")
        if tool == "IsPIERunning":
            return json.dumps({"returnValue": did.playing})
        if tool == "StartPIE":
            note("LogPlay", f"playing with unsaved: {did.dirty}")
            did.playing = True
        elif tool == "execute_python":
            exec(given["script"]["content"], {})
        elif tool == "IsLiveCodingReady":
            return json.dumps({"returnValue": did.live})
        elif tool == "CompileLiveCoding":
            return "Result: Success"
        elif tool == "ExitEditor":
            os._exit(0)
        elif tool == "Hang":
            did.stuck = True
        elif tool == "HangAtWork":
            did.stuck = True
            threading.Thread(target=lambda: all(True for _ in iter(int, 1)), daemon=True).start()
        elif tool == "Refuse":
            raise ValueError("no such asset")
        return "done"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            result = {"protocolVersion": "2025-03-26"}
            describe, takes = ("describe_toolsets", {"toolset_names": ["Any"]}) if "-ManyToolsets" in arguments else ("describe_toolset", {"toolset_name": "Any"})
            if asked["method"] == "tools/list":
                result = {"tools": [{"name": name} for name in ("list_toolsets", describe, "call_tool")]}
            elif asked["method"] == "tools/call":
                name, given = asked["params"]["name"], asked["params"]["arguments"]
                try:
                    if name == "call_tool":
                        said = run(given["tool_name"], given["arguments"])
                    elif (name, given) in (("list_toolsets", {}), (describe, takes)):
                        said = f"answered {name}"
                    else:
                        raise ValueError(f"no tool {name} that takes {given}")
                    bad = False
                except ValueError as error:
                    said, bad = str(error), True
                result = {"content": [{"type": "text", "text": said}], "isError": bad}
            while did.stuck:
                time.sleep(1)
            body = b"" if "id" not in asked else b"event: message\ndata: " + json.dumps({"id": asked["id"], "result": result}).encode() + b"\n\n"
            self.send_response(200)
            self.send_header("Mcp-Session-Id", "one")
            self.send_header("Content-Type", "text/event-stream" if body else "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", int(flags["ModelContextProtocolPort"])), Handler)
    note("LogModelContextProtocol", f"Starting MCP server on port {flags['ModelContextProtocolPort']}\nflags {json.dumps(flags)}")
    server.serve_forever()


class LiveEditor(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="live editor "))  # a space, as many paths have
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.checkout = self.root / "game"
        (self.checkout / "Source").mkdir(parents=True)
        (self.checkout / "Game.uproject").write_text('{"EngineAssociation": "5.9"}')
        windows = os.name == "nt"
        self.editor = self.root / ("editor.cmd" if windows else "editor")
        call = f'"{sys.executable}" "{Path(__file__).resolve()}" unreal'
        self.editor.write_text(f"@{call} %*\n" if windows else f'#!/bin/sh\nexec {call} "$@"\n')
        self.editor.chmod(0o755)
        self.environment = {**os.environ, "LIVE_EDITOR_MINUTE": str(MINUTE), "COMPUTER_HOME": str(self.root / "computer")}

    def run_it(self, *arguments, fails=False, **more) -> str:
        done = subprocess.run(
            [sys.executable, str(SCRIPT), *arguments], cwd=self.checkout / "Source", env={**self.environment, **more},
            capture_output=True, text=True, timeout=90,
        )
        self.assertEqual(done.returncode, int(fails), done.stdout + done.stderr)
        return done.stderr if fails else done.stdout

    def start(self, *more) -> str:
        said = self.run_it("start", "--editor", str(self.editor), *more)
        self.addCleanup(subprocess.run, [sys.executable, str(SCRIPT), "stop"], cwd=self.checkout, env=self.environment, capture_output=True)
        return said

    def python(self, code: str) -> None:
        (self.root / "code.py").write_text(code)
        self.run_it("python", str(self.root / "code.py"))

    def log(self) -> str:
        return (self.checkout / "Saved/LiveEditor/editor.log").read_text()

    def quiet(self) -> None:
        """Nothing happens for longer than 5 minutes, while the watcher goes on asking and writing to the log."""
        time.sleep(5.5 * MINUTE)

    def test_opens_once_and_closes_saved(self):
        said = self.start("--", "-MyFlag=two words", "-ExecCmds=stat fps")
        self.assertIn("Ready", said)
        self.assertIn('"MyFlag": "two words"', self.log())
        self.assertIn('"ExecCmds": "t.MaxFPS 30,stat fps"', self.log())
        self.assertIn("Already open", self.start())
        self.assertIn("with --view 1280x540", self.run_it("start", "--view", "none", fails=True))
        self.assertIn("Unsaved: M_Rock", self.run_it("status"))
        self.assertIn("Saved and closed", self.run_it("stop"))
        self.assertIn("no live editor", self.run_it("status", fails=True))
        self.start()  # and it opens again at the same address

    def test_a_project_with_its_own_guard_is_left_to_its_own_launcher(self):
        guard = self.checkout / "Tools/checks/guard.py"
        guard.parent.mkdir(parents=True)
        self.start()  # one that this script opened before the guard came stays its own
        guard.write_text("")
        self.assertIn("Already open", self.start())
        self.assertIn("Saved and closed", self.run_it("stop"))
        for command in (("start", "--editor", str(self.editor)), ("call",), ("compile",), ("stop",), ("stop", "--lose-unsaved")):
            self.assertIn("the project's own launcher", self.run_it(*command, fails=True))

    def test_an_editor_that_fails_to_start_is_reported(self):
        said = self.run_it("start", "--editor", str(self.editor), "--", "-FailToStart", fails=True)
        self.assertIn("ended with 3 while starting", said)
        # an answer from someone else's editor must not pass for this one's
        said = self.run_it("start", "--editor", str(self.editor), "--", "-Mute", fails=True)
        self.assertIn("this editor did not open it", said)

    def test_a_helper_at_work_keeps_it_open_and_ends_with_a_hung_editor(self):
        self.start()
        self.python("import subprocess, sys, unreal\nunreal.did.dirty.clear()\nunreal.did.helper = subprocess.Popen([sys.executable, '-c', 'while True: pass'])\nopen('helper', 'w').write(str(unreal.did.helper.pid))")
        self.quiet()
        self.assertIn("compiles or builds shaders", self.run_it("reclaim", fails=True))
        self.run_it("call", "Any", "Hang", fails=True)  # the helper still works, so it is not ended yet
        self.assertIn("without saving", self.run_it("stop", "--lose-unsaved"))
        self.assertIsNone(load_script().times(int((self.checkout / "helper").read_text())))

    def test_stays_open_and_risks_nothing_when_it_cannot_save(self):
        self.start()
        self.python("import unreal\nunreal.did.stubborn = True")
        self.assertIn("stays open: M_Rock", self.run_it("stop", fails=True))
        self.assertIn("nothing was compiled: M_Rock", self.run_it("compile", fails=True))
        self.assertIn("did not start: M_Rock", self.run_it("call", "EditorToolset.EditorAppToolset", "StartPIE", fails=True))
        self.assertNotIn("playing", self.log())
        self.python("import unreal\nunreal.did.stubborn = False")

    def test_tools(self):
        self.start()
        self.assertIn("done", self.run_it("call", "Any", "Tool", "{}"))
        self.assertIn("answered describe_toolset", self.run_it("call", "Any"))
        self.assertIn("no such asset", self.run_it("call", "Any", "Refuse", fails=True))
        self.assertIn("not JSON", self.run_it("call", "Any", "Tool", "{", fails=True))
        self.assertIn("could not read", self.run_it("python", "nowhere.py", fails=True))
        self.assertIn("Result: Success", self.run_it("compile"))
        self.python("import unreal\nunreal.did.dirty.append('BP_New')")
        self.run_it("call", "EditorToolset.EditorAppToolset", "StartPIE")
        self.assertIn("playing with unsaved: []", self.log())

    def test_a_compile_that_waited_leaves_a_later_editor_alone(self):
        self.start()
        self.python("import unreal\nunreal.did.dirty.append('BP_New')")
        self.environment["LIVE_EDITOR_TURN"] = "1 1"  # asked for with an editor that has closed since
        self.assertIn("has closed, so nothing was compiled", self.run_it("compile", fails=True))
        self.assertIn("BP_New", self.run_it("status"), "it saved the later editor's work")

    def test_describes_a_toolset_where_the_engine_takes_a_list(self):
        self.start("--", "-ManyToolsets")
        self.assertIn("answered describe_toolsets", self.run_it("call", "Any"))

    def test_closes_for_another_job_only_when_unused(self):
        self.start()
        self.assertIn("used a moment ago", self.run_it("reclaim", fails=True))
        self.quiet()
        self.assertIn("unsaved: M_Rock", self.run_it("reclaim", fails=True))
        self.python("import unreal\nunreal.did.dirty.clear()")
        self.run_it("keep", "40")
        self.quiet()
        self.assertIn("asked to keep it", self.run_it("reclaim", fails=True))
        self.run_it("keep", "0")
        self.python("import unreal\nunreal.did.playing = True")
        self.quiet()
        self.assertIn("a game plays", self.run_it("reclaim", fails=True))
        self.python("import unreal\nunreal.did.playing = False")
        self.quiet()
        self.start()
        self.assertIn("used a moment ago", self.run_it("reclaim", fails=True), "a worker was just told that it is open")
        self.quiet()
        self.run_it("status")  # which looks for unsaved assets, and must not count as use either
        self.assertIn("Saved and closed", self.run_it("reclaim"))

    def test_a_command_at_work_keeps_it_open(self):
        self.start()
        (self.root / "slow.py").write_text(f"import os, time\nwhile not os.path.exists({str(self.root / 'go')!r}): time.sleep(0.05)")
        slow = subprocess.Popen(
            [sys.executable, str(SCRIPT), "python", str(self.root / "slow.py")], cwd=self.checkout, env=self.environment,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.addCleanup(slow.wait)
        until = time.time() + 20
        while not list((self.checkout / "Saved/LiveEditor/busy").glob("*")) and time.time() < until:
            time.sleep(0.02)
        self.assertIn("a command is at work", self.run_it("reclaim", fails=True))
        self.assertIn("a command is at work", self.run_it("stop", fails=True))
        (self.root / "go").touch()

    def test_an_editor_called_without_the_script_is_not_taken_for_unused(self):
        self.start()
        self.python("import unreal\nunreal.did.dirty.clear()")
        self.assertIn("http://127.0.0.1:", self.run_it("address"))
        self.quiet()
        self.run_it("keep", "1")
        self.quiet()
        self.assertIn("calls it without this script", self.run_it("reclaim", fails=True), "a short `keep` cut a longer one off")

    def test_a_command_waits_while_the_editor_may_be_closing(self):
        self.start()
        closing = self.checkout / "Saved/LiveEditor/closing"
        script = load_script()
        closing.write_text(script.MARK)  # this test's own process, which lives
        waiting = subprocess.Popen([sys.executable, str(SCRIPT), "call"], cwd=self.checkout, env=self.environment, stdout=subprocess.PIPE, text=True)
        time.sleep(1.5)
        self.assertIsNone(waiting.poll())
        closing.unlink()  # it was in use after all
        self.assertIn("answered list_toolsets", waiting.communicate(timeout=30)[0])
        closing.write_text("1 1")  # one that died while closing holds nobody up
        self.run_it("call")

    def test_use_during_the_look_keeps_it_open(self):
        self.start()
        self.python("import unreal\nunreal.did.dirty.clear()")
        script, place = load_script(), None
        with mock.patch.object(Path, "cwd", lambda: self.checkout):
            place = script.Place.here()
        self.quiet()
        looked = []

        def why(*_):
            looked.append(place.closing.exists())
            if place.closing.exists():
                place.used_file.touch()  # a command came, and now waits
            return ""

        with mock.patch.object(script, "why_in_use", why), self.assertRaisesRegex(script.Failed, "used a moment ago"):
            script.reclaim(place)
        self.assertEqual(looked, [False, True])
        self.assertIn("Open.", self.run_it("status"))

    def test_an_editor_nobody_watches_is_saved_before_a_new_one_opens(self):
        self.start()
        folder = self.checkout / "Saved/LiveEditor"
        state = json.loads((folder / "state.json").read_text())
        os.kill(state["watcher"], signal.SIGTERM if os.name == "nt" else signal.SIGKILL)
        self.python("import unreal\nunreal.did.stubborn = True")
        self.assertIn("M_Rock", self.run_it("start", "--editor", str(self.editor), fails=True))
        self.python("import unreal\nunreal.did.stubborn = False")
        (folder / "state.json").write_text(json.dumps({**state, "ready": False}))  # its watcher may have ended before
        log = folder / "editor.log"
        said = log.read_text()
        log.write_text("")  # nothing shows that the answer at its address is its own
        self.assertIn("never got ready", self.run_it("start", "--editor", str(self.editor), fails=True))
        log.write_text(said)
        self.start()
        self.assertNotEqual(json.loads((folder / "state.json").read_text())["pid"], state["pid"])

    def test_an_editor_that_was_ended_with_its_watcher_is_reported(self):
        self.start()
        state = json.loads((self.checkout / "Saved/LiveEditor/state.json").read_text())
        script = load_script()
        os.kill(state["watcher"], signal.SIGTERM if os.name == "nt" else signal.SIGKILL)
        script.end_tree(state["pid"])
        again = subprocess.run([sys.executable, str(SCRIPT), "start", "--editor", str(self.editor)], cwd=self.checkout, env=self.environment, capture_output=True, text=True)
        self.assertIn("ended from outside", again.stderr)

    def test_two_starts_at_once_open_one_editor(self):
        self.addCleanup(subprocess.run, [sys.executable, str(SCRIPT), "stop"], cwd=self.checkout, env=self.environment, capture_output=True)
        first = 40000 + os.getpid() % 9000
        both = [
            subprocess.Popen([sys.executable, str(SCRIPT), "start", "--editor", str(self.editor), "--port", str(port)], cwd=self.checkout, env=self.environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for port in (first, first + 9000)
        ]
        said = [each.communicate(timeout=60)[0] for each in both]
        self.assertIn(0, [each.returncode for each in both], said)
        for each, words in zip(both, said):  # the later one is refused, or comes when the first is done
            self.assertRegex(words, "another `start`" if each.returncode else "Ready|Already open")
        self.assertEqual(self.log().count("Starting MCP server"), 1)

    def test_a_start_that_was_cut_off_is_not_started_again_beside_it(self):
        self.addCleanup(subprocess.run, [sys.executable, str(SCRIPT), "stop"], cwd=self.checkout, env=self.environment, capture_output=True)
        folder = self.checkout / "Saved/LiveEditor"
        first = subprocess.Popen([sys.executable, str(SCRIPT), "start", "--item", "game/1", "--editor", str(self.editor), "--", "-SlowToStart"], cwd=self.checkout, env=self.environment, stderr=subprocess.DEVNULL)
        until = time.time() + 20
        while not (folder / "starting").exists() and time.time() < until:
            time.sleep(0.02)
        first.kill(), first.wait()
        self.assertIn("another `start`", self.run_it("start", "--editor", str(self.editor), fails=True))
        while not json.loads((folder / "state.json").read_text()).get("ready") and time.time() < until:
            time.sleep(0.05)
        self.assertIn("already open for game/1", self.run_it("start", "--item", "game/2", fails=True))

    @unittest.skipUnless(COMPUTER.exists(), "the `computer` command is not in this checkout")
    def test_on_a_shared_computer_it_starts_while_nothing_compiles(self):
        shared = {"COMPUTER_POLL_SECONDS": "0.1", "COMPUTER_FAKE_GPU": "32000,30000,0"}
        self.environment |= shared
        subprocess.run([sys.executable, str(COMPUTER), "setup", "--yes"], env=self.environment, check=True, capture_output=True)
        settings = self.root / "computer/computer.json"
        conf = {**json.loads(settings.read_text()), "marginMiB": 0}
        conf["kinds"] = {"compile": {"memoryMiB": 200, "gpuMiB": 1}}  # more than the editor takes here, whose start holds the compiler
        settings.write_text(json.dumps(conf))
        computer = [sys.executable, str(self.root / "computer/computer.py")]
        busy = subprocess.Popen([*computer, "run", "--kind", "compile", "--", sys.executable, "-c", "import time; time.sleep(3)"], env=self.environment)
        self.addCleanup(busy.wait)
        state = lambda: json.loads(subprocess.run([*computer, "status", "--json"], env=self.environment, capture_output=True, text=True).stdout)  # noqa: E731
        while not state()["jobs"]:
            time.sleep(0.05)
        self.start("--view", "none", "--memory-mib", "100", "--item", "game/1")
        self.assertIsNotNone(busy.poll(), "it started beside a compile")
        self.assertEqual([(job["kind"], job["gpuMiB"]) for job in state()["jobs"]], [("editor", 0)], "it gave the compiler back")
        done = self.root / "computer/jobs.jsonl"
        before = done.read_text().count("live_editor.py compile")
        self.run_it("compile")
        self.assertEqual(done.read_text().count("live_editor.py compile"), before + 1, "it took no turn")
        took = {job["command"].split()[-1]: (job["memoryMiB"], job["gpuMiB"]) for job in map(json.loads, done.read_text().splitlines()) if "live_editor.py" in job["command"]}
        self.assertEqual((took["opening"], took["compile"]), ((0, 0), (200, 1)), "only a real compile takes what this computer sets for one")
        subprocess.run([*computer, "release", "game/1"], env=self.environment, check=True, capture_output=True)
        self.assertIn("no live editor", self.run_it("status", fails=True))
        self.assertEqual(state()["jobs"], [])

    def test_closes_with_its_item_even_when_used(self):
        self.start("--item", "game/1")
        self.assertIn("Already open", self.start("--item", "game/1"))
        self.assertIn("already open for game/1", self.run_it("start", "--item", "game/2", fails=True))
        self.python("import unreal\nunreal.did.stubborn = True")
        self.assertIn("M_Rock", self.run_it("reclaim", COMPUTER_RECLAIM="released", fails=True))
        self.assertIn("not everything was saved", (self.checkout / "Saved/LiveEditor/ended.txt").read_text())
        self.python("import unreal\nunreal.did.stubborn = False")
        self.assertIn("Saved and closed", self.run_it("reclaim", COMPUTER_RECLAIM="released"))
        self.assertFalse((self.checkout / "Saved/LiveEditor/ended.txt").exists(), "the warning outlived the save that worked")

    def test_a_hung_editor_is_ended_and_its_log_kept(self):
        # in half a second, two ticks of Windows' processor clock already look like work
        self.environment["LIVE_EDITOR_MINUTE"] = "2"
        self.start()
        said = self.run_it("call", "Any", "Hang", fails=True)
        self.assertIn("The last editor hung", said)
        self.assertTrue((self.checkout / "Saved/LiveEditor/editor-hung.log").exists())
        self.assertIn("The last editor hung", self.run_it("status", fails=True))
        self.start()

    def test_a_silent_editor_at_work_is_left_to_its_worker(self):
        self.start()
        self.assertIn("still works", self.run_it("call", "Any", "HangAtWork", fails=True))
        self.assertIn("did not answer", self.run_it("stop", fails=True))
        self.assertIn("without saving", self.run_it("stop", "--lose-unsaved"))


def load_script():
    spec = importlib.util.spec_from_file_location("live_editor", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    with mock.patch.dict(os.environ, {"LIVE_EDITOR_MINUTE": str(MINUTE)}), mock.patch.object(sys, "dont_write_bytecode", True):
        spec.loader.exec_module(script)
    return script


class LastWork(unittest.TestCase):
    def last(self, *lines: str) -> tuple[float, str]:
        script, folder = load_script(), tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        log = Path(folder.name) / "editor.log"
        minute = lambda n: f"[2026.01.02-10.{n:02d}.00:000][ 12]"  # noqa: E731
        log.write_text("\n".join(minute(int(line.split()[0])) + line.split(" ", 1)[1] for line in lines))
        with mock.patch.object(script, "MINUTE", 60):
            age, said = script.last_work(log)
        return round(age), said

    def test_only_its_own_questions_leave_no_mark(self):
        compiled, alive_ = "1 LogLiveCoding: done", "20 LogModelContextProtocol: Display: Dispatching tool: 'A.B.IsPIERunning'"
        python = "LogModelContextProtocol: Display: Dispatching tool: 'A.B.execute_python'"
        looked = f"LogPython: {load_script().LOOKED}"
        self.assertEqual(self.last(compiled, "9 LogEOSSDK: tick", f"10 {python}", f"10 {looked}", alive_), (19, "LogLiveCoding: done"))
        self.assertEqual(self.last(compiled, f"10 {python}", f"12 {python}", f"12 {looked}", alive_), (10, "a Python call"))
        self.assertEqual(self.last("3 LogEOSSDK: tick", f"10 {python}", f"10 {looked}", alive_), (17, "it opened"))
        self.assertEqual(self.last(compiled, f"15 {python}", alive_), (5, "a Python call"))
        self.assertEqual(self.last(compiled, "16 LogModelContextProtocol: Dispatching tool: 'A.B.AddActor'", alive_)[0], 4)
        self.assertEqual(self.last(compiled, f"10 {python}", "11 LogShaders: built", f"12 {looked}", alive_), (9, "LogShaders: built"))


class Watching(unittest.TestCase):
    def ends_after(self, looks: list[str], kept: bool = False) -> int | None:
        """How many minutes the watcher waits before it calls the editor hung, when each minute shows an
        `a`nswer, processor `w`ork, a new `l`og line, an unreadable log `?`, or nothing."""
        script, minute = load_script(), -1
        script.MINUTE = 60
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        (Path(folder.name) / "Game.uproject").touch()
        place = script.Place(Path(folder.name) / "Game.uproject")
        place.folder.mkdir(parents=True)
        place.log.write_text("open")
        if kept:
            place.keep_file.write_text("1e9")
        clock, work = [0.0], [0.0]

        def wait(_):
            nonlocal minute
            minute += 1
            if minute == len(looks):
                return  # it ended by itself
            clock[0] += script.MINUTE
            work[0] += script.MINUTE * (0.5 if "w" in looks[minute] else 0.014)  # a hung one's threads still wake
            place.log.write_text(place.log.read_text() + "l" * ("l" in looks[minute])) if place.log.exists() else None
            if "?" in looks[minute]:
                place.log.unlink()
            raise subprocess.TimeoutExpired("editor", 1)

        def playing(*_):
            if "x" in looks[minute]:
                raise script.Failed("the tool failed")
            if "e" in looks[minute]:
                raise RuntimeError("something nobody thought of")
            if "a" not in looks[minute]:
                raise script.NoAnswer(OSError())

        process = types.SimpleNamespace(pid=1, wait=wait)
        with mock.patch.multiple(script, playing=playing, Editor=lambda _: None, tree=lambda pid: [pid], processor_seconds=lambda _: {} if "c" in looks[minute] else {1: work[0]}), mock.patch.object(script.time, "time", lambda: clock[0]):
            return minute if script.follow(place, "", process) else None

    def test_only_five_quiet_minutes_in_a_row_are_a_hang(self):
        self.assertEqual(self.ends_after(["a"] + [""] * 10), 5)
        self.assertIsNone(self.ends_after(["a", "w", "l", "w", "l", "", "a"]), "one quiet minute after work")
        self.assertIsNone(self.ends_after(["a", "", "", "", "", "w", "", "", "", "", "l"]))
        self.assertIsNone(self.ends_after(["a", "?", "a"]), "a log that can't be read ends nothing")
        self.assertIsNone(self.ends_after(["a", "", "", "", "", "?", "a"]), "nor does it count as the last quiet minute")
        self.assertIsNone(self.ends_after(["a"] + ["x"] * 10), "an editor that says what is wrong is no hung one")
        self.assertIsNone(self.ends_after(["a", "e", "a"]), "nor does an error in the look itself")
        self.assertIsNone(self.ends_after(["a", "", "", "", "", "c", "a"]), "nor does processor time that can't be read")

    def test_thirty_minutes_without_an_answer_or_a_log_line_end_it_even_at_work(self):
        self.assertEqual(self.ends_after(["a"] + ["w"] * 40), 30)
        self.assertIsNone(self.ends_after(["a"] + ["w"] * 20 + ["l"] + ["w"] * 20))
        self.assertIsNone(self.ends_after(["a"] + ["w"] * 40, kept=True), "its worker asked for longer")


if __name__ == "__main__":
    if sys.argv[1:2] == ["unreal"]:
        pretend_to_be_unreal(sys.argv[2:])
    else:
        unittest.main()
