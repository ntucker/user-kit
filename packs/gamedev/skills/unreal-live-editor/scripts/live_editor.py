#!/usr/bin/env python3
"""One live Unreal editor per checkout, driven from the command line. Run it from inside the checkout.

    live_editor.py start [--view none|small|full] [--item game/41] [-- <more editor flags>]
                                                                      open it, wait until it answers
    live_editor.py call [<toolset> [<tool> [<arguments as JSON>]]]    use a tool; without one, list them
    live_editor.py python <file, or - for stdin>                      run Python inside the editor
    live_editor.py compile                                            save, then compile C++ into it
    live_editor.py keep <minutes>                                     count it as in use for longer
    live_editor.py status                                             address, state, unsaved assets
    live_editor.py stop [--lose-unsaved]                              save, then close it; or just end it

The editor draws to no window. A hidden process watches it: every minute it asks for a sign of life,
and it ends an editor that hangs, keeping its log. When the computer has the shared `computer`
command set up (~/.factory-computer), the editor starts through it once its memory is free, and may
close for another job that needs the memory, but only when nobody uses it. Its state and logs are in
Saved/LiveEditor.

For Unreal 5.9 on Windows. Python 3.9 or later, standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import http.client
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

WINDOWS = os.name == "nt"
MINUTE = float(os.environ.get("LIVE_EDITOR_MINUTE", "60"))  # seconds; tests shorten it
READY_WITHIN = 10  # minutes for an editor to start answering
QUIET = 5  # minutes without use before it may close for another job
SILENT = 5  # minutes without a sign of life before the watcher looks closer
LOST = 30  # minutes without an answer or a new log line before it is ended whatever it does
PLAYING = 30  # minutes a running game counts as in use
APP = "EditorToolset.EditorAppToolset"
PYTHON = "editor_toolset.toolsets.python_scripting.PythonScriptingTools"
LIVE = "LiveCodingToolset.LiveCodingToolset"
STARTS_PLAY = re.compile(r"(?!.*(?:Is|Stop|End|Get))(?=.*(?:PIE|PlayIn|Simulate))", re.I)
# width, height, then its peak in MiB: memory and GPU memory. Measured in one game at UE 5.9.
VIEWS = {"none": (0, 0, 7168, 0), "small": (1280, 540, 16384, 6144), "full": (5120, 2160, 17664, 10240)}
SHARED = Path(os.environ.get("COMPUTER_HOME") or Path.home() / ".factory-computer")


class Failed(Exception):
    """What went wrong, for whoever ran the command."""


# --- processes ---------------------------------------------------------------------------------------

if WINDOWS:
    import ctypes
    from ctypes import wintypes as w

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = k32.CreateToolhelp32Snapshot.restype = w.HANDLE
    k32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k32.CloseHandle.argtypes = [w.HANDLE]
    k32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    k32.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4

    class _Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t),
            ("module", w.DWORD), ("threads", w.DWORD), ("parent", w.DWORD), ("pri", w.LONG),
            ("flags", w.DWORD), ("name", w.WCHAR * 260),
        ]

    k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(_Entry)]

    def times(pid: int) -> tuple[int, float] | None:
        """When the process started, and the processor seconds it has used; None once it is gone."""
        handle = k32.OpenProcess(0x101000, False, pid)
        if not handle:
            return None
        try:
            found = [w.FILETIME() for _ in range(4)]
            if k32.WaitForSingleObject(handle, 0) == 0 or not k32.GetProcessTimes(handle, *map(ctypes.byref, found)):
                return None
            made, _, kernel, user = ((f.dwHighDateTime << 32) | f.dwLowDateTime for f in found)
            return made, (kernel + user) / 1e7
        finally:
            k32.CloseHandle(handle)

    def parents() -> dict[int, int]:
        snapshot, entry, found = k32.CreateToolhelp32Snapshot(2, 0), _Entry(), {}
        entry.dwSize = ctypes.sizeof(_Entry)
        more = k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            found[entry.pid] = entry.parent
            more = k32.Process32NextW(snapshot, ctypes.byref(entry))
        k32.CloseHandle(snapshot)
        return found

else:  # for the tests, which run a stand-in editor

    def _stat(pid: int) -> list[str] | None:
        try:
            return Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()
        except OSError:
            return None

    def times(pid: int) -> tuple[int, float] | None:
        stat = _stat(pid)
        if stat is None or stat[0] == "Z":
            return None
        return int(stat[19]), (int(stat[11]) + int(stat[12])) / os.sysconf("SC_CLK_TCK")

    def parents() -> dict[int, int]:
        pids = [int(p.name) for p in Path("/proc").iterdir() if p.name.isdigit()]
        return {pid: int(stat[1]) for pid in pids if (stat := _stat(pid))}


def alive(pid: int | None, started: int | None) -> bool:
    found = times(pid) if pid else None
    return found is not None and found[0] == started


def tree(root: int) -> list[int]:
    above, found = parents(), [root]
    for pid in found:
        found += [child for child, parent in above.items() if parent == pid and child not in found]
    return found


def processor_seconds(pids: list[int]) -> dict[int, float]:
    return {pid: found[1] for pid in pids if (found := times(pid))}


def end_tree(pid: int) -> None:
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        return
    for each in reversed(tree(pid)):
        try:
            os.kill(each, signal.SIGKILL)
        except OSError:
            pass


# --- the checkout and its state ------------------------------------------------------------------------


class Place:
    """The checkout's own folder for the editor's state and logs."""

    def __init__(self, project: Path):
        self.project = project
        self.folder = project.parent / "Saved" / "LiveEditor"
        self.state_file, self.log = self.folder / "state.json", self.folder / "editor.log"
        self.used_file, self.busy_file = self.folder / "used", self.folder / "busy"  # busy: one file for each command at work
        self.keep_file, self.told = self.folder / "keep", self.folder / "ended.txt"

    @staticmethod
    def here() -> Place:
        for folder in (Path.cwd(), *Path.cwd().parents):
            found = sorted(folder.glob("*.uproject"))
            if found:
                return Place(found[0].resolve())
        raise Failed("run this inside a checkout that has a .uproject file")

    def state(self) -> dict:
        try:
            return json.loads(self.state_file.read_text())
        except (OSError, ValueError):
            return {}

    def save(self, **state) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        fresh = self.state_file.with_suffix(".new")
        fresh.write_text(json.dumps({**self.state(), **state}, indent=1))
        for left in range(20, -1, -1):
            try:
                return os.replace(fresh, self.state_file)
            except PermissionError:  # on Windows, while another command reads it
                if not left:
                    raise
                time.sleep(0.1)

    def running(self) -> dict:
        """The state of the editor that answers for this checkout; raises when there is none."""
        state = self.state()
        if state.get("ready") and alive(state.get("pid"), state.get("started")):
            return state
        ended = self.told.read_text() if self.told.exists() else ""
        raise Failed(f"no live editor is ready for this checkout; use `start`. {ended}".strip())

    def port(self) -> int:
        """The same for one checkout every time, so a saved address stays right."""
        return 20000 + int(hashlib.sha256(str(self.project).lower().encode()).hexdigest(), 16) % 20000


def minutes_since(path: Path) -> float:
    try:
        return (time.time() - path.stat().st_mtime) / MINUTE
    except OSError:
        return float("inf")


# --- talking to the editor -----------------------------------------------------------------------------


class Editor:
    """Just enough MCP to use one editor's tools."""

    def __init__(self, url: str):
        self.url, self.session = url, {}

    def post(self, body: dict, timeout: float) -> dict:
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", **self.session}
        request = urllib.request.Request(self.url, json.dumps(body).encode(), headers)
        # the editor is on this computer: a proxy meant for the internet must not see the call
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=timeout) as reply:
            if given := reply.headers.get("Mcp-Session-Id"):
                self.session["Mcp-Session-Id"] = given
            text = reply.read().decode()
            if (reply.headers.get("Content-Type") or "").startswith("text/event-stream"):
                text = [line[5:] for line in text.splitlines() if line.startswith("data:")][-1]
        return json.loads(text) if text.strip() else {}

    def use(self, name: str, arguments: dict, timeout: float) -> str:
        if not self.session:
            hello = {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "live-editor", "version": "1"}}
            answer = self.post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": hello}, min(20, timeout))
            self.session["MCP-Protocol-Version"] = answer["result"]["protocolVersion"]
            self.post({"jsonrpc": "2.0", "method": "notifications/initialized"}, min(20, timeout))
        answer = self.post({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": arguments}}, timeout)
        if "error" in answer:
            raise Failed(answer["error"].get("message", str(answer["error"])))
        said = "\n".join(part.get("text", "") for part in answer["result"].get("content", []))
        if answer["result"].get("isError"):
            raise Failed(said)
        return said

    def tool(self, toolset: str, tool: str, arguments: dict | None = None, timeout: float = 20) -> str:
        return self.use("call_tool", {"toolset_name": toolset, "tool_name": tool, "arguments": arguments or {}}, timeout)

    def python(self, code: str, timeout: float = 60) -> str:
        return self.tool(PYTHON, "execute_python", {"script": {"language": "Python", "content": code}}, timeout)


UNREACHABLE = (OSError, http.client.HTTPException, ValueError, KeyError, IndexError)
SAVE = "import unreal\nunreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)"
DIRTY = """import json, unreal
found = unreal.EditorLoadingAndSavingUtils
names = [p.get_name() for p in [*found.get_dirty_content_packages(), *found.get_dirty_map_packages()]]
open({path!r}, "w").write(json.dumps(names))"""


def unsaved(editor: Editor, place: Place) -> list[str]:
    """Assets with changes no file holds. Asked through a file, since a tool's text can hold more."""
    answer = place.folder / "unsaved.json"
    answer.unlink(missing_ok=True)
    editor.python(DIRTY.format(path=answer.as_posix()))
    return json.loads(answer.read_text())


def playing(editor: Editor, timeout: float = 20) -> bool:
    return "true" in editor.tool(APP, "IsPIERunning", timeout=timeout).lower()


@contextlib.contextmanager
def in_use(place: Place):
    """Marks this command as at work, so the editor isn't closed under it."""
    place.busy_file.mkdir(exist_ok=True)
    mine = place.busy_file / str(os.getpid())
    mine.write_text(str(times(os.getpid())[0]))
    place.used_file.touch()
    try:
        yield
    finally:
        place.used_file.touch()
        mine.unlink(missing_ok=True)


def command_at_work(place: Place) -> bool:
    for each in place.busy_file.glob("*"):
        with contextlib.suppress(OSError, ValueError):  # it may end while this looks
            if alive(int(each.name), int(each.read_text())):
                return True
    return False


def patiently(place: Place, state: dict, work):
    """Run `work(timeout)`. When the editor stops answering, say what became of it."""
    with in_use(place):
        try:
            return work(SILENT * MINUTE)
        except UNREACHABLE as error:
            silent = any(isinstance(each, (TimeoutError, socket.timeout)) for each in (error, getattr(error, "reason", None)))
            failed = error
    # the process ends a moment after its connection does, and the watcher looks once a minute
    until = time.time() + (2 * MINUTE if silent else 5)
    while alive(state["pid"], state["started"]):
        if time.time() > until:
            break
        time.sleep(min(1, MINUTE))
    else:
        time.sleep(min(2, MINUTE))  # for the watcher to write down why
        raise Failed(place.told.read_text() if place.told.exists() else f"the editor ended during this command. Its log: {place.log}")
    if not silent:
        raise Failed(f"the editor did not take the command: {failed}")
    raise Failed(
        f"no answer for {SILENT} minutes, but the editor still works or writes to its log ({place.log}). Look at what it does, "
        "then wait and use `status`, or `stop --lose-unsaved`. If this same command stalls it twice, the command is the cause"
    )


# --- opening it, and watching it -------------------------------------------------------------------------


def engine_of(project: Path) -> Path:
    if named := os.environ.get("UNREAL_ENGINE_DIR"):
        return Path(named)
    version = json.loads(project.read_text(encoding="utf-8-sig"))["EngineAssociation"]
    import winreg

    for root, key, value in (
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\EpicGames\Unreal Engine\{version}", "InstalledDirectory"),
        (winreg.HKEY_CURRENT_USER, r"Software\Epic Games\Unreal Engine\Builds", version),
    ):
        try:
            with winreg.OpenKey(root, key) as opened:
                return Path(winreg.QueryValueEx(opened, value)[0])
        except OSError:
            continue
    raise Failed(f"Unreal {version} is not installed here; name its folder in UNREAL_ENGINE_DIR")


def editor_command(place: Place, args: argparse.Namespace) -> list[str] | str:
    program = args.editor or engine_of(place.project) / "Engine/Binaries/Win64/UnrealEditor.exe"
    width, height, *_ = VIEWS[args.view]
    draw = ["-RenderOffscreen", "-Windowed", f"-ResX={width}", f"-ResY={height}"] if width else ["-NullRHI"]
    flags = [
        "-unattended", "-NoSplash", "-NoSound", "-NoEpicPortal",
        "-NoTraceServer", "-UDPMESSAGING_TRANSPORT_ENABLE=0",  # what editors side by side would share
        f"-UserDir={place.folder / 'User'}", f"-abslog={place.log}", f"-ModelContextProtocolPort={args.port}",
        f"-ExecCmds=t.MaxFPS {args.max_fps}", *draw, *args.flags,
    ]
    if not WINDOWS:
        return [str(program), str(place.project), *flags]
    # Unreal reads a value with a space only when the quotes come after the equals sign
    quoted = [re.sub(r"^(-[^=]+=)(.* .*)$", r'\1"\2"', flag) for flag in flags]
    return " ".join([f'"{program}"', f'"{place.project}"', *quoted])


def start(place: Place, args: argparse.Namespace) -> str:
    state = place.state()
    if alive(state.get("watcher"), state.get("watcherStarted")):
        if state.get("ready"):
            return f"Already open at {state['url']}"
        raise Failed(f"already starting; see {place.folder / 'watcher.log'}")
    if alive(state.get("pid"), state.get("started")):
        end_tree(state["pid"])  # nobody watches it any more
    port = args.port or place.port()
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise Failed(f"port {port} is taken: pass --port")
    place.folder.mkdir(parents=True, exist_ok=True)
    for old in (place.state_file, place.log, place.told, place.keep_file):
        old.unlink(missing_ok=True)
    watch = [sys.executable, str(Path(__file__).resolve()), "watch", "--view", args.view, "--port", str(port), "--max-fps", str(args.max_fps)]
    watch += [*(["--editor", args.editor] if args.editor else []), "--", *args.flags]
    if (SHARED / "computer.json").exists():
        _, _, memory, gpu = VIEWS[args.view]
        reclaim = json.dumps([sys.executable, str(Path(__file__).resolve()), "reclaim"])
        guard = [sys.executable, str(SHARED / "computer.py"), "run", "--kind", "editor", "--memory-mib", str(memory), "--gpu-mib", str(gpu), "--reclaim", reclaim]
        watch = [*guard, *(["--item", args.item] if args.item else []), "--", *watch]
    # its own output file: a hidden process that kept this command's pipes would keep it from ending
    with open(place.folder / "watcher.log", "wb") as out:
        options = {"cwd": place.project.parent, "stdin": subprocess.DEVNULL, "stdout": out, "stderr": out}
        if WINDOWS:
            hidden = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
            try:  # outside the job of the shell that runs this command, whose end would take it along
                holder = subprocess.Popen(watch, creationflags=hidden | subprocess.CREATE_BREAKAWAY_FROM_JOB, **options)
            except PermissionError:
                holder = subprocess.Popen(watch, creationflags=hidden, **options)
        else:
            holder = subprocess.Popen(watch, start_new_session=True, **options)
    told = ""
    while not place.state().get("ready"):
        log = (place.folder / "watcher.log").read_text(errors="replace").strip()
        if holder.poll() is not None:
            raise Failed(f"the editor did not start: {log or 'no output'}\nIts log: {place.log}")
        last = log.splitlines()[-1] if log else ""
        if last != told:
            print(last, file=sys.stderr, flush=True)
            told = last
        time.sleep(min(1, MINUTE))
    return f"Ready at {place.state()['url']}. Its log: {place.log}"


def watch(place: Place, args: argparse.Namespace) -> None:
    """The hidden process: opens the editor, says when it is ready, and ends it if it hangs."""
    url = f"http://127.0.0.1:{args.port}/mcp"
    process = subprocess.Popen(editor_command(place, args), cwd=place.project.parent)
    try:
        mine, its = times(os.getpid()), times(process.pid)
        place.save(watcher=os.getpid(), watcherStarted=mine and mine[0], pid=process.pid, started=its and its[0], url=url, ready=False)
        until = time.time() + READY_WITHIN * MINUTE
        # its server is up before it takes calls, so only a real answer counts
        while not answers(url):
            if process.poll() is not None:
                raise Failed(f"the editor ended with {process.returncode} while starting")
            if time.time() > until:
                raise Failed(f"the editor did not answer within {READY_WITHIN} minutes")
            time.sleep(min(3, MINUTE))
        if f"Starting MCP server on port {args.port}" not in place.log.read_text(errors="replace"):
            raise Failed(f"port {args.port} answers, but this editor did not open it")
        place.used_file.touch()
        place.save(ready=True)
        why = follow(place, url, process)
        if why:
            place.told.write_text(why)
            print(why, flush=True)
    finally:
        if process.poll() is None:
            end_tree(process.pid)
        place.save(ready=False)


def answers(url: str) -> bool:
    try:
        playing(Editor(url), min(20, MINUTE))
        return True
    except (*UNREACHABLE, Failed):
        return False


def follow(place: Place, url: str, process: subprocess.Popen) -> str:
    """Ask for a sign of life every minute until the editor ends by itself, or hangs: then say so."""
    answered = grew = time.time()
    size = -1
    used: dict[int, float] = {}
    while True:
        try:
            process.wait(MINUTE)
            return ""
        except subprocess.TimeoutExpired:
            pass
        now_size = place.log.stat().st_size if place.log.exists() else 0
        now_used = processor_seconds(tree(process.pid))
        # a hung editor's idle threads still wake now and then: a hundredth of one core is not work
        works = sum(max(0, now_used[pid] - used.get(pid, 0)) for pid in now_used) > MINUTE / 100
        writes = now_size != size
        size, used = now_size, now_used
        if writes:
            grew = time.time()
        if answers(url):
            answered = time.time()
            continue
        silent = (time.time() - answered) / MINUTE
        kept = place.log.with_name("editor-hung.log")
        if silent >= SILENT and not works and not writes or silent >= LOST and time.time() - grew >= LOST * MINUTE:
            if place.log.exists():
                kept.write_bytes(place.log.read_bytes())
            return f"The last editor hung: no answer for {silent:.0f} minutes. It was ended, and unsaved work since the last save is lost. Its log: {kept}. Start a new one; if the same command hangs it again, look for the cause."


# --- closing it ------------------------------------------------------------------------------------------


def quit_editor(place: Place, state: dict) -> str:
    editor = Editor(state["url"])
    editor.python(SAVE, 2 * MINUTE)
    if left := unsaved(editor, place):
        raise Failed(f"these could not be saved, so it stays open: {', '.join(left)}")
    with contextlib.suppress(*UNREACHABLE, Failed):  # it drops the connection as it quits
        editor.tool(APP, "ExitEditor")
    until = time.time() + MINUTE
    while alive(state["pid"], state["started"]):
        if time.time() > until:
            end_tree(state["pid"])
            return "Everything was saved. It did not close when asked, so it was ended."
        time.sleep(min(0.5, MINUTE))
    return "Saved and closed."


def why_in_use(place: Place, state: dict) -> str:
    """Why the editor must stay, by its own account; empty when nobody uses it."""
    if command_at_work(place):
        return "a command is at work"
    if minutes_since(place.used_file) < QUIET:
        return "it was used a moment ago"
    with contextlib.suppress(OSError, ValueError):
        if time.time() < float(place.keep_file.read_text()):
            return "its worker asked to keep it"
    editor = Editor(state["url"])
    if playing(editor) and minutes_since(place.used_file) < PLAYING:
        return "a game plays in it"
    if left := unsaved(editor, place):
        return f"unsaved: {', '.join(left)}"
    if minutes_since(place.log) < QUIET:
        return "its log still grows"
    helpers = [pid for pid in tree(state["pid"]) if pid != state["pid"]]
    before = processor_seconds(helpers)
    time.sleep(min(5, MINUTE))
    if any(used - before.get(pid, 0) > 0.1 for pid, used in processor_seconds(helpers).items()):
        return "it compiles or builds shaders"
    return ""


def reclaim(place: Place) -> str:
    """Another job needs the memory, or the editor's item is over. Closes it only when that loses nothing."""
    state = place.running()
    if os.environ.get("COMPUTER_RECLAIM", "needed") == "needed":
        if why := why_in_use(place, state):
            raise Failed(f"in use: {why}")
    return quit_editor(place, state)


# --- commands --------------------------------------------------------------------------------------------


def call(place: Place, toolset: str | None, tool: str | None, arguments: str) -> str:
    state = place.running()
    editor = Editor(state["url"])
    if toolset is None:
        return patiently(place, state, lambda t: editor.use("list_toolsets", {}, t))
    if tool is None:
        return patiently(place, state, lambda t: editor.use("describe_toolset", {"toolset_name": toolset}, t))
    given = json.loads(arguments)
    if STARTS_PLAY.match(tool):
        patiently(place, state, lambda t: editor.python(SAVE, t))  # a game can take the editor down
    return patiently(place, state, lambda t: editor.tool(toolset, tool, given, t))


def compile_live(place: Place) -> str:
    state = place.running()
    editor = Editor(state["url"])

    def work(timeout: float) -> str:
        editor.python(SAVE, timeout)
        if "true" not in editor.tool(LIVE, "IsLiveCodingReady").lower():
            # an unattended editor leaves it off until this console command
            editor.python("import unreal\nunreal.SystemLibrary.execute_console_command(None, 'LiveCoding')")
            until = time.time() + 2 * MINUTE
            while "true" not in editor.tool(LIVE, "IsLiveCodingReady").lower():
                if time.time() > until:
                    raise Failed("Live Coding did not start")
                time.sleep(min(2, MINUTE))
        return editor.tool(LIVE, "CompileLiveCoding", timeout=max(timeout, 30 * MINUTE))

    if (SHARED / "computer.json").exists() and not os.environ.get("LIVE_EDITOR_TURN"):
        # one compile at a time on this computer: run this same command again inside a turn
        turn = [sys.executable, str(SHARED / "computer.py"), "run", "--kind", "compile", "--", sys.executable, str(Path(__file__).resolve()), "compile"]
        with in_use(place):
            code = subprocess.run(turn, env={**os.environ, "LIVE_EDITOR_TURN": "1"}).returncode
        if code:
            raise Failed("the live compile did not succeed")
        return ""
    said = patiently(place, state, work)
    if not re.search(r"Result: (Success|NoChanges)", said):
        raise Failed(f"the live compile did not succeed:\n{said}")
    return said


def status(place: Place) -> str:
    state = place.running()
    editor = Editor(state["url"])
    if not answers(state["url"]):
        return f"Open at {state['url']}, but it does not answer now. Its log: {place.log}"
    left = unsaved(editor, place)
    why = why_in_use(place, state)
    return "\n".join([
        f"Open at {state['url']}. Its log: {place.log}",
        f"Unsaved: {', '.join(left) or 'nothing'}",
        f"In use: {why}" if why else "Not in use: it may close if another job needs its memory",
    ])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="do", required=True, metavar="command")
    for name in ("start", "watch"):
        each = commands.add_parser(name)
        each.add_argument("--view", choices=VIEWS, default="small", help="how much it draws: none for code and data, small to see where things are, full to judge a look")
        each.add_argument("--port", type=int)
        each.add_argument("--max-fps", type=int, default=30)
        each.add_argument("--editor", help="the editor program, when it isn't the installed one the project names")
        each.add_argument("--item", help="<project>/<number> of the work item it belongs to")
        each.add_argument("flags", nargs="*", help="after --: more flags for the editor")
    each = commands.add_parser("call")
    each.add_argument("toolset", nargs="?")
    each.add_argument("tool", nargs="?")
    each.add_argument("arguments", nargs="?", default="{}")
    commands.add_parser("python").add_argument("file")
    commands.add_parser("keep").add_argument("minutes", type=float)
    commands.add_parser("stop").add_argument("--lose-unsaved", action="store_true", help="for an editor that doesn't answer or can't save")
    for name in ("compile", "status", "reclaim"):
        commands.add_parser(name)
    args = parser.parse_args()
    try:
        place = Place.here()
        if args.do == "start":
            said = start(place, args)
        elif args.do == "watch":
            said = watch(place, args)
        elif args.do == "call":
            said = call(place, args.toolset, args.tool, args.arguments)
        elif args.do == "python":
            code = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
            state = place.running()
            said = patiently(place, state, lambda timeout: Editor(state["url"]).python(code, timeout))
        elif args.do == "compile":
            said = compile_live(place)
        elif args.do == "keep":
            place.running()
            place.keep_file.write_text(str(time.time() + args.minutes * MINUTE))
            said = f"It counts as in use for {args.minutes:g} minutes."
        elif args.do == "status":
            said = status(place)
        elif args.do == "stop":
            state = place.running()
            if args.lose_unsaved:
                end_tree(state["pid"])
                said = "Ended without saving."
            else:
                said = quit_editor(place, state)
        else:
            said = reclaim(place)
        if said:
            print(said)
        return 0
    except Failed as error:
        print(f"live_editor: {error}", file=sys.stderr)
    except UNREACHABLE as error:
        print(f"live_editor: the editor did not answer: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
