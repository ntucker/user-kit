#!/usr/bin/env python3
"""Tests for the live-editor script of skill "unreal-live-editor", against a stand-in editor: this
same file, which answers the few calls the script makes. A minute lasts a fraction of a second."""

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

SCRIPT = Path(__file__).resolve().parent.parent / "skills/unreal-live-editor/scripts/live_editor.py"
COMPUTER = Path(os.environ.get("COMPUTER_SCRIPT") or SCRIPT.parents[3] / "factory/scripts/computer.py")
MINUTE = 0.5


def pretend_to_be_unreal(arguments: list[str]) -> None:
    flags = dict(a.lstrip("-").replace('"', "").split("=", 1) for a in arguments if "=" in a)
    log = open(flags["abslog"], "a", buffering=1)
    if "FailToStart" in "".join(arguments):
        sys.exit(3)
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
    sys.modules["unreal"] = unreal

    def run(tool: str, given: dict) -> str:
        if tool == "IsPIERunning":
            return json.dumps({"returnValue": did.playing})
        if tool == "StartPIE":
            log.write(f"playing with unsaved: {did.dirty}\n")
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
            threading.Thread(target=lambda: [None for _ in iter(int, 1)], daemon=True).start()
        elif tool == "Refuse":
            raise ValueError("no such asset")
        return "done"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            result = {"protocolVersion": "2025-03-26"}
            if asked["method"] == "tools/call":
                given = asked["params"]["arguments"]
                try:
                    said, bad = run(given.get("tool_name", ""), given.get("arguments", {})), False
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
    log.write(f"Starting MCP server on port {flags['ModelContextProtocolPort']}\nflags {json.dumps(flags)}\n")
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
        time.sleep(7 * MINUTE)

    def test_opens_once_and_closes_saved(self):
        said = self.start("--", "-MyFlag=two words")
        self.assertIn("Ready", said)
        self.assertIn('"MyFlag": "two words"', self.log())
        self.assertIn("t.MaxFPS 30", self.log())
        self.assertIn("Already open", self.start())
        self.assertIn("Unsaved: M_Rock", self.run_it("status"))
        self.assertIn("Saved and closed", self.run_it("stop"))
        self.assertIn("no live editor", self.run_it("status", fails=True))
        self.start()  # and it opens again at the same address

    def test_an_editor_that_fails_to_start_is_reported(self):
        said = self.run_it("start", "--editor", str(self.editor), "--", "-FailToStart", fails=True)
        self.assertIn("ended with 3 while starting", said)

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
        self.assertIn("no such asset", self.run_it("call", "Any", "Refuse", fails=True))
        self.assertIn("not JSON", self.run_it("call", "Any", "Tool", "{", fails=True))
        self.assertIn("could not read", self.run_it("python", "nowhere.py", fails=True))
        self.assertIn("Result: Success", self.run_it("compile"))
        self.python("import unreal\nunreal.did.dirty.append('BP_New')")
        self.run_it("call", "EditorToolset.EditorAppToolset", "StartPIE")
        self.assertIn("playing with unsaved: []", self.log())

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
        self.assertIn("Saved and closed", self.run_it("reclaim"))

    def test_a_command_at_work_keeps_it_open(self):
        self.start()
        (self.root / "slow.py").write_text(f"import time\ntime.sleep({12 * MINUTE})")
        slow = subprocess.Popen(
            [sys.executable, str(SCRIPT), "python", str(self.root / "slow.py")], cwd=self.checkout, env=self.environment,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.addCleanup(slow.wait)
        until = time.time() + 20
        while not list((self.checkout / "Saved/LiveEditor/busy").glob("*")) and time.time() < until:
            time.sleep(0.02)
        self.assertIn("a command is at work", self.run_it("reclaim", fails=True))

    def test_an_editor_called_without_the_script_is_not_taken_for_unused(self):
        self.start()
        self.python("import unreal\nunreal.did.dirty.clear()")
        self.assertIn("http://127.0.0.1:", self.run_it("address"))
        self.quiet()
        self.assertIn("calls it without this script", self.run_it("reclaim", fails=True))

    def test_no_command_enters_an_editor_that_closes(self):
        self.start()
        me = Path(f"/proc/{os.getpid()}/stat")
        if not me.exists():
            self.skipTest("the mark of a process is made here from /proc")
        closing = self.checkout / "Saved/LiveEditor/closing"
        closing.write_text(f"{os.getpid()} {me.read_text().rpartition(')')[2].split()[19]}")
        self.assertIn("is closing", self.run_it("call", fails=True))
        closing.write_text("1 1")  # one that died while closing holds nobody up
        self.run_it("call")

    def test_an_editor_nobody_watches_is_saved_before_a_new_one_opens(self):
        self.start()
        folder = self.checkout / "Saved/LiveEditor"
        state = json.loads((folder / "state.json").read_text())
        os.kill(state["watcher"], signal.SIGTERM if os.name == "nt" else signal.SIGKILL)
        self.python("import unreal\nunreal.did.stubborn = True")
        self.assertIn("M_Rock", self.run_it("start", "--editor", str(self.editor), fails=True))
        self.python("import unreal\nunreal.did.stubborn = False")
        self.start()
        self.assertNotEqual(json.loads((folder / "state.json").read_text())["pid"], state["pid"])

    def test_two_starts_at_once_open_one_editor(self):
        self.addCleanup(subprocess.run, [sys.executable, str(SCRIPT), "stop"], cwd=self.checkout, env=self.environment, capture_output=True)
        first = 40000 + os.getpid() % 9000
        both = [
            subprocess.Popen([sys.executable, str(SCRIPT), "start", "--editor", str(self.editor), "--port", str(port)], cwd=self.checkout, env=self.environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for port in (first, first + 9000)
        ]
        said = [each.communicate(timeout=60)[0] for each in both]
        self.assertEqual(sorted(each.returncode for each in both), [0, 1], said)
        self.assertIn("another `start`", "".join(said))

    @unittest.skipUnless(COMPUTER.exists(), "the `computer` command is not in this checkout")
    def test_on_a_shared_computer_it_starts_while_nothing_compiles(self):
        shared = {"COMPUTER_POLL_SECONDS": "0.1", "COMPUTER_FAKE_GPU": "32000,30000,0"}
        self.environment |= shared
        subprocess.run([sys.executable, str(COMPUTER), "setup", "--yes"], env=self.environment, check=True, capture_output=True)
        settings = self.root / "computer/computer.json"
        settings.write_text(json.dumps({**json.loads(settings.read_text()), "marginMiB": 0}))
        computer = [sys.executable, str(self.root / "computer/computer.py")]
        busy = subprocess.Popen([*computer, "run", "--kind", "compile", "--", sys.executable, "-c", "import time; time.sleep(3)"], env=self.environment)
        self.addCleanup(busy.wait)
        state = lambda: json.loads(subprocess.run([*computer, "status", "--json"], env=self.environment, capture_output=True, text=True).stdout)  # noqa: E731
        while not state()["jobs"]:
            time.sleep(0.05)
        self.start("--view", "none", "--item", "game/1")
        self.assertIsNotNone(busy.poll(), "it started beside a compile")
        self.assertEqual([job["kind"] for job in state()["jobs"]], ["editor"], "it gave the compiler back")
        self.run_it("compile")
        subprocess.run([*computer, "release", "game/1"], env=self.environment, check=True, capture_output=True)
        self.assertIn("no live editor", self.run_it("status", fails=True))
        self.assertEqual(state()["jobs"], [])

    def test_closes_with_its_item_even_when_used(self):
        self.start()
        self.assertIn("Saved and closed", self.run_it("reclaim", COMPUTER_RECLAIM="released"))

    def test_a_hung_editor_is_ended_and_its_log_kept(self):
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


if __name__ == "__main__":
    if sys.argv[1:2] == ["unreal"]:
        pretend_to_be_unreal(sys.argv[2:])
    else:
        unittest.main()
