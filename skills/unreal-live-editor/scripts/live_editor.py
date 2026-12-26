#!/usr/bin/env python3
"""One live Unreal editor per checkout, driven from the command line. Run it from inside the checkout.

    live_editor.py start [--view none|1280x540] [--item game/41] [-- <more editor flags>]
                                                                      open it, wait until it answers
    live_editor.py call [<toolset> [<tool> [<arguments as JSON>]]]    use a tool; without one, list them
    live_editor.py python <file, or - for stdin>                      run Python inside the editor; a last expression comes
                                                                      back, and what it prints goes to the editor's log
    live_editor.py compile                                            save, then compile C++ into it
    live_editor.py keep <minutes>                                     count it as in use at least that long; 0 lets go
    live_editor.py address                                            for an MCP client that calls it itself
    live_editor.py status                                             state, unsaved assets
    live_editor.py stop [--lose-unsaved]                              save, then close it; or just end it

The editor draws to no window. A hidden process watches it: every minute it asks for a sign of life,
and it ends an editor that hangs, keeping its log. When the computer has the shared `computer`
command set up (~/.factory-computer), the editor starts through it once its memory is free, and may
close for another job that needs the memory, but only when nobody uses it. Its state and logs are in
Saved/LiveEditor. `watch`, `opening` and `reclaim` are for that process and for `computer`, not for you.

A project with a job guard of its own (Tools/checks/guard.py) opens its editors with its own launcher.
There `start` opens none, and this script sees no editor that it did not open.

Exits with 0, with 1 and the reason on stderr, or with 2 for wrong arguments. For Unreal 5.9 on Windows. Python 3.9 or later, standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import http.client
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

WINDOWS = os.name == "nt"
MINUTE = float(os.environ.get("LIVE_EDITOR_MINUTE", "60"))  # seconds; tests shorten it
READY_WITHIN = 10  # minutes for an editor to start answering
QUIET = 5  # minutes without use before it may close for another job
SILENT = 5  # minutes without a sign of life before the watcher looks closer
LOST = 30  # minutes without an answer or a new log line before it is ended whatever it does
PLAYING = 30  # minutes a running game counts as in use
WORKING = 0.03  # share of one core; a hung editor's idle threads were seen to use up to 0.014
APP = "EditorToolset.EditorAppToolset"
PYTHON = "editor_toolset.toolsets.python_scripting.PythonScriptingTools"
LIVE = "LiveCodingToolset.LiveCodingToolset"
STARTS_PLAY = re.compile(r"(?!Is|Stop|End|Get).*(?:PIE|PlayIn|Simulate)")
ADDRESS_KEEP = 60  # minutes an editor stays after `address`, for calls this script can't see
VIEW = "1280x540"
NO_VIEW_MIB = 4096  # reserved when it draws nothing, where a small project peaked at 2.8 GiB; with a picture, the computer's own number for editors
# a server that every editor on the computer shares, though one of them started it
FOR_ALL = ("zenserver.exe",)
BUSY = "another `start` is at work in this checkout, or its editor is just closing"
OWN_GUARD = "Tools/checks/guard.py"  # beside the project file: where a game's checks find the guard its computer already had
ELSEWHERE = (
    f"this project has a job guard of its own ({OWN_GUARD}). This script can't open an editor through it, and sees "
    "no editor that the project's own launcher opened. Open, call, compile into and close the editor the way the project's guides say"
)
SHARED = Path(os.environ.get("COMPUTER_HOME") or Path.home() / ".factory-computer")
THIS = [sys.executable, str(Path(__file__).resolve())]


class Failed(Exception):
    """What went wrong, for whoever ran the command."""


class NoAnswer(Exception):
    """The editor gave no answer that can be read."""

    def __init__(self, error: Exception):
        super().__init__(f"the editor did not answer: {error}")
        self.is_silent = any(isinstance(each, (TimeoutError, socket.timeout)) for each in (error, getattr(error, "reason", None)))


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

    def parents() -> dict[int, tuple[int, str]]:
        """Every process: its parent's id and its program's name."""
        snapshot, entry, found = k32.CreateToolhelp32Snapshot(2, 0), _Entry(), {}
        entry.dwSize = ctypes.sizeof(_Entry)
        more = k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            found[entry.pid] = (entry.parent, entry.name)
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

    def parents() -> dict[int, tuple[int, str]]:
        pids = [int(p.name) for p in Path("/proc").iterdir() if p.name.isdigit()]
        return {pid: (int(stat[1]), "") for pid in pids if (stat := _stat(pid))}


def mark(pid: int) -> str:
    """Names one process in a file, for `held_by`."""
    return f"{pid} {(times(pid) or [0])[0]}"


MARK = mark(os.getpid())


def alive(pid: int | None, started: int | None) -> bool:
    found = times(pid) if pid else None
    return found is not None and found[0] == started


def tree(root: int) -> list[int]:
    """The process and all it started, without what serves other editors too."""
    above, found = parents(), [root]
    for pid in found:
        born = times(pid)
        for child, (parent, name) in above.items():
            if parent == pid and child not in found and name.lower() not in FOR_ALL:
                # Windows gives a dead parent's id to a new process, which is younger than the child
                if born and (its := times(child)) and its[0] >= born[0]:
                    found.append(child)
    return found


def wait_while(condition, seconds: float) -> bool:
    """Whether the condition ended within the time."""
    until = time.time() + seconds
    while condition():
        if time.time() > until:
            return False
        time.sleep(min(0.5, MINUTE))
    return True


def processor_seconds(pids: list[int]) -> dict[int, float]:
    return {pid: found[1] for pid in pids if (found := times(pid))}


def end_tree(pid: int) -> None:
    ending, until = {each: found[0] for each in tree(pid) if (found := times(each))}, time.time() + 20
    if WINDOWS:
        subprocess.run(["taskkill", "/F", *(part for each in ending for part in ("/PID", str(each)))], capture_output=True)
    else:
        for each in reversed(ending):
            with contextlib.suppress(OSError):
                os.kill(each, signal.SIGKILL)
    while left := [each for each, began in ending.items() if alive(each, began)]:
        if time.time() > until:
            raise Failed(f"these processes of the editor could not be ended: {', '.join(map(str, left))}")
        time.sleep(0.1)


@contextlib.contextmanager
def lock(file: Path, held: str):
    """Hold a lock that the system frees when this process ends. Fails with `held` when another has it."""
    file.parent.mkdir(parents=True, exist_ok=True)
    with open(file, "ab") as handle:
        try:
            if WINDOWS:
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Failed(held) from None
        yield  # closing the file frees it


def write_whole(file: Path, text: str) -> None:
    """Replace a file at once, so that nobody reads half of it."""
    fresh = file.with_name(f"{file.name}-{os.getpid()}.new")
    fresh.write_text(text)
    for left in range(20, -1, -1):
        try:
            return os.replace(fresh, file)
        except PermissionError:  # on Windows, while another command reads it
            if not left:
                raise
            time.sleep(0.1)


# --- the checkout and its state ------------------------------------------------------------------------


class Place:
    """The checkout's own folder for the editor's state and logs."""

    def __init__(self, project: Path):
        self.project = project
        self.folder = project.parent / "Saved" / "LiveEditor"
        self.state_file, self.log = self.folder / "state.json", self.folder / "editor.log"
        self.used_file, self.busy_file = self.folder / "used", self.folder / "busy"  # busy: one file for each command at work
        self.keep_file, self.told = self.folder / "keep", self.folder / "ended.txt"
        self.closing, self.turn, self.starting, self.watcher = (self.folder / name for name in ("closing", "turn", "starting", "watcher"))

    @staticmethod
    def here() -> Place:
        for folder in (Path.cwd(), *Path.cwd().parents):
            found = sorted(folder.glob("*.uproject"))
            if len(found) > 1:
                raise Failed(f"{folder} has more than one .uproject file, so which one to open can't be told")
            if found:
                return Place(found[0].resolve())
        raise Failed("run this inside a checkout that has a .uproject file")

    def state(self) -> dict:
        try:
            return json.loads(self.state_file.read_text())
        except (OSError, ValueError):
            return {}

    def save(self, **state) -> None:
        write_whole(self.state_file, json.dumps({**self.state(), **state}, indent=1))

    def running(self) -> dict:
        """The state of the editor that answers for this checkout; raises when there is none."""
        state = self.state()
        if state.get("ready") and alive(state.get("pid"), state.get("started")):
            return state
        ended = self.told.read_text() if self.told.exists() else ""
        raise self.none(f"no live editor is ready for this checkout; use `start`. {ended}".strip())

    def has_own_guard(self) -> bool:
        return (self.project.parent / OWN_GUARD).is_file()

    def none(self, said: str) -> Failed:
        """Why this script has no editor here to use: the project's own launcher may have one open."""
        return Failed(ELSEWHERE if self.has_own_guard() else said)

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

    def ask(self, method: str, params: dict, timeout: float) -> dict:
        try:
            if not self.session:
                hello = {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "live-editor", "version": "1"}}
                answer = self.post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": hello}, min(20, timeout))
                self.session["MCP-Protocol-Version"] = answer["result"]["protocolVersion"]
                self.post({"jsonrpc": "2.0", "method": "notifications/initialized"}, min(20, timeout))
            answer = self.post({"jsonrpc": "2.0", "id": 2, "method": method, "params": params}, timeout)
            if "error" not in answer:
                return answer["result"]
        except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError) as error:
            raise NoAnswer(error) from error
        raise Failed(answer["error"].get("message", str(answer["error"])))

    def use(self, name: str, arguments: dict, timeout: float) -> str:
        result = self.ask("tools/call", {"name": name, "arguments": arguments}, timeout)
        said = "\n".join(part.get("text", "") for part in result.get("content", []))
        if result.get("isError"):
            raise Failed(said)
        return said

    def describe(self, toolset: str, timeout: float) -> str:
        """Engine versions differ in whether this tool takes one toolset or a list, so ask the editor."""
        tools = self.ask("tools/list", {}, timeout).get("tools", [])
        if any(tool["name"] == "describe_toolsets" for tool in tools):
            return self.use("describe_toolsets", {"toolset_names": [toolset]}, timeout)
        return self.use("describe_toolset", {"toolset_name": toolset}, timeout)

    def tool(self, toolset: str, tool: str, arguments: dict | None = None, timeout: float = 20) -> str:
        return self.use("call_tool", {"toolset_name": toolset, "tool_name": tool, "arguments": arguments or {}}, timeout)

    def python(self, code: str, timeout: float = 60) -> str:
        return self.tool(PYTHON, "execute_python", {"script": {"language": "Python", "content": code}}, timeout)


SAVE = "import unreal\nunreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)"
DIRTY = """import json, unreal
found = unreal.EditorLoadingAndSavingUtils
names = [p.get_name() for p in [*found.get_dirty_content_packages(), *found.get_dirty_map_packages()]]
open({path!r}, "w").write(json.dumps(names))
unreal.log({looked!r})"""
LOOKED = "live_editor.py looked for unsaved assets"  # tells this call from a worker's own, for `last_work`


def unsaved(editor: Editor, place: Place) -> list[str]:
    """Assets with changes no file holds. Asked through a file, since a tool's text can hold more."""
    answer = place.folder / f"unsaved-{os.getpid()}.json"
    try:
        editor.python(DIRTY.format(path=answer.as_posix(), looked=LOOKED))
        return json.loads(answer.read_text())
    except (OSError, ValueError) as error:
        raise Failed(f"the editor did not say what is unsaved: {error}") from None
    finally:
        answer.unlink(missing_ok=True)


def save_all(editor: Editor, place: Place, otherwise: str, timeout: float = 2 * MINUTE) -> None:
    editor.python(SAVE, timeout)
    if left := unsaved(editor, place):
        raise Failed(f"these could not be saved, so {otherwise}: {', '.join(left)}")


def playing(editor: Editor, timeout: float = 20) -> bool:
    return "true" in editor.tool(APP, "IsPIERunning", timeout=timeout).lower()


LOG_LINE = re.compile(r"\[(\d{4}\.\d\d\.\d\d-\d\d\.\d\d\.\d\d:\d{3})\]\[[ \d]+\](\w+): ?(.*)")
CALLED = re.compile(r"Dispatching tool: '(?:.*\.)?(\w+)'")


def last_work(log: Path) -> tuple[float, str]:
    """The last log line that shows work: how many minutes old it is, and what it says. Asking whether the
    editor lives and what is unsaved writes lines too, and those must not keep it open."""
    newest = python = ""
    work = ("", "")
    for line in log.read_text(errors="replace").splitlines():
        if not (found := LOG_LINE.match(line)):
            continue  # more of the line before
        newest, category, said = found.groups()
        work = work if work[0] else (newest, "it opened")
        if LOOKED in said:
            python = ""  # so that call was this script's
        elif category == "LogModelContextProtocol":
            tool = (called := CALLED.search(said)) and called[1]
            if tool == "execute_python":
                work, python = max(work, (python, "a Python call")), newest
            elif tool and tool != "IsPIERunning":
                work = (newest, said)
        elif category != "LogEOSSDK":  # writes every few minutes for as long as an editor is open
            work = (newest, f"{category}: {said}")
    at, said = max(work, (python, "a Python call"))
    if not at:
        return minutes_since(log), "its log"
    # by the log's own clock, which may not be this computer's local time
    newest_at, work_at = (datetime.strptime(each, "%Y.%m.%d-%H.%M.%S:%f") for each in (newest, at))
    return (newest_at - work_at).total_seconds() / MINUTE + minutes_since(log), said


@contextlib.contextmanager
def in_use(place: Place):
    """Marks this command as at work, so the editor isn't closed under it. The mark comes before the look
    at `closing`, and `closing` does the two the other way round, so one of them always sees the other."""
    place.busy_file.mkdir(exist_ok=True)
    mine = place.busy_file / str(os.getpid())
    try:
        mine.write_text(MARK)
        while held_by(place.closing):  # it may turn out to be in use, and stay
            place.used_file.touch()  # which `reclaim` sees when the mark is gone
            mine.unlink()
            time.sleep(min(0.5, MINUTE))
            place.running()
            mine.write_text(MARK)
        place.used_file.touch()
        try:
            yield
        finally:
            place.used_file.touch()
    finally:
        mine.unlink(missing_ok=True)


@contextlib.contextmanager
def closing(place: Place):
    """Holds new commands back while the editor is looked at and closed."""
    with lock(place.folder / "closing.lock", "it is being closed already"):
        write_whole(place.closing, MARK)
        try:
            yield
        finally:
            place.closing.unlink(missing_ok=True)


def held_by(mark: Path) -> bool:
    """Whether the process that made this mark still runs. A mark holds the process's id and start."""
    with contextlib.suppress(OSError, ValueError):  # it may end while this looks
        pid, began = mark.read_text().split()
        return alive(int(pid), int(began))
    return False


def command_at_work(place: Place) -> bool:
    return any(held_by(each) for each in place.busy_file.glob("*") if each.name != str(os.getpid()))


def patiently(place: Place, state: dict, work):
    """Run `work(timeout)`. When the editor stops answering, say what became of it."""
    with in_use(place):
        try:
            return work(SILENT * MINUTE)
        except NoAnswer as error:
            failed = error
    # the process ends a moment after its connection does, and the watcher needs some looks to be sure
    if wait_while(lambda: alive(state["pid"], state["started"]), 4 * MINUTE if failed.is_silent else 5):
        wait_while(lambda: not place.told.exists() and alive(state["watcher"], state["watcherStarted"]), 10)  # it writes down why
        raise Failed(place.told.read_text() if place.told.exists() else f"the editor ended during this command. Its log: {place.log}")
    if not failed.is_silent:
        raise Failed(str(failed))
    raise Failed(
        f"no answer in time, but the editor still works or writes to its log ({place.log}). Look at what it does, "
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
    if args.view == "none":
        draw = ["-NullRHI"]
    else:
        width, height = args.view.split("x")
        draw = ["-RenderOffscreen", "-Windowed", f"-ResX={width}", f"-ResY={height}"]
    own = "-ExecCmds="  # Unreal reads this flag once, so the project's commands join these
    commands = [f"t.MaxFPS {args.max_fps}", *(flag[len(own):] for flag in args.flags if flag.startswith(own))]
    flags = [
        "-unattended", "-NoSplash", "-NoSound", "-NoEpicPortal",
        "-NoTraceServer", "-UDPMESSAGING_TRANSPORT_ENABLE=0",  # what editors side by side would share
        f"-UserDir={place.folder / 'User'}", f"-abslog={place.log}", f"-ModelContextProtocolPort={args.port}",
        own + ",".join(commands), *draw, *(flag for flag in args.flags if not flag.startswith(own)),
    ]
    if not WINDOWS:
        return [str(program), str(place.project), *flags]
    # Unreal reads a value with a space only when the quotes come after the equals sign
    quoted = [re.sub(r"^(-[^=]+=)(.* .*)$", r'\1"\2"', flag) for flag in flags]
    return " ".join([f'"{program}"', f'"{place.project}"', *quoted])


def has_computer() -> bool:
    return (SHARED / "computer.json").exists()


def computer_job(kind: str, options: list[str], command: list[str]) -> list[str]:
    """The command that runs another as a job of the shared computer, once its turn comes."""
    return [sys.executable, str(SHARED / "computer.py"), "run", "--kind", kind, *options, "--", *command]


def watch_command(args: argparse.Namespace, port: int) -> list[str]:
    """The command that opens the editor and stays with it, as a job of the shared computer where there is one."""
    watch = [*THIS, "watch", "--view", args.view, "--port", str(port), "--max-fps", str(args.max_fps)]
    item = ["--item", args.item] if args.item else []
    watch += [*item, *(["--editor", args.editor] if args.editor else []), "--", *args.flags]
    if not has_computer():
        return watch
    memory, gpu = args.memory_mib, args.gpu_mib
    if args.view == "none":
        memory, gpu = NO_VIEW_MIB if memory is None else memory, gpu or 0
    options = ["--reclaim", json.dumps([*THIS, "reclaim"]), *item]
    for flag, size in (("--memory-mib", memory), ("--gpu-mib", gpu)):
        options += [] if size is None else [flag, str(size)]
    return computer_job("editor", options, watch)


def leave_running(command: list[str], folder: Path, log: Path) -> subprocess.Popen:
    """Start a hidden process that outlives this one."""
    # its own output file: a hidden process that kept this command's pipes would keep it from ending
    with open(log, "wb") as out:
        options = {"cwd": folder, "stdin": subprocess.DEVNULL, "stdout": out, "stderr": out}
        if not WINDOWS:
            return subprocess.Popen(command, start_new_session=True, **options)
        hidden = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        try:  # outside the job of the shell that runs this command, whose end would take it along
            return subprocess.Popen(command, creationflags=hidden | subprocess.CREATE_BREAKAWAY_FROM_JOB, **options)
        except PermissionError:
            return subprocess.Popen(command, creationflags=hidden, **options)


def start(place: Place, args: argparse.Namespace) -> str:
    # The lock ends with this command. Should it be cut off, `starting` names what it left behind, and the
    # watcher holds a lock of its own for as long as it lives.
    with lock(place.folder / "start.lock", BUSY):
        return start_alone(place, args)


def start_alone(place: Place, args: argparse.Namespace) -> str:
    state, until = place.state(), time.time() + 2 * MINUTE
    while alive(state.get("watcher"), state.get("watcherStarted")):
        if alive(state.get("pid"), state.get("started")):
            if state.get("ready"):
                if args.view not in (None, state["view"]):
                    raise Failed(f"already open, with --view {state['view']}: `stop` it first, or use it as it is")
                if args.item and state.get("item") != args.item:
                    raise Failed(f"already open for {state.get('item') or 'no item'}, so it would not close with {args.item}: `stop` it first")
                with in_use(place):  # counts as use, and fails if the editor closes just now
                    place.running()
                return "Already open."
            break
        if time.time() > until:
            raise Failed(f"the last editor has ended, but process {state['watcher']}, which watched it, has not")
        time.sleep(min(0.5, MINUTE))  # it is writing down how the editor ended
        state = place.state()
    # what an earlier `start` left behind may be about to end
    if not wait_while(lambda: held_by(place.starting), min(5, 2 * MINUTE)) or alive(state.get("watcher"), state.get("watcherStarted")):
        raise Failed(f"{BUSY}; see {place.folder / 'watcher.log'}")
    if alive(state.get("pid"), state.get("started")):  # nobody watches it any more: it may hold someone's work
        try:
            quit_editor(place, whatever_runs=False)
        except NoAnswer:
            raise Failed("the last editor is still open and doesn't answer. `stop --lose-unsaved` ends it") from None
    elif state.get("ready"):  # a watcher that ends by itself takes this back
        print("The last editor and its watcher were ended from outside. Unsaved work since its last save is lost.", file=sys.stderr, flush=True)
    if place.has_own_guard():  # that guard would not know of a new editor's memory, nor hold the compiler while it starts
        raise Failed(ELSEWHERE)
    args.view = args.view or VIEW
    port = args.port or place.port()
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            raise Failed(f"port {port} is taken: pass --port")
    if place.told.exists():
        print(place.told.read_text(), file=sys.stderr, flush=True)  # else nobody would see it
    for old in (place.state_file, place.log, place.told, place.keep_file):
        old.unlink(missing_ok=True)
    holder = leave_running(watch_command(args, port), place.project.parent, place.folder / "watcher.log")
    write_whole(place.starting, mark(holder.pid))
    wait_until_ready(place, holder)
    alone = args.item and not has_computer()
    return f"Ready. Its log: {place.log}" + ("\nThis computer has no `computer` command to close it with its item: `stop` it yourself." if alone else "")


def wait_until_ready(place: Place, holder: subprocess.Popen) -> None:
    """Pass on what the watcher says, such as what it waits for, until the editor takes calls."""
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


def opening(place: Place) -> None:
    """Holds the computer's compiler while the editor starts, which looks at its build and fails beside a
    compile. Runs as a job inside the editor's own, until the watcher takes the mark away or ends."""
    place.turn.write_text(place.turn.read_text() + " held")
    while place.turn.exists() and held_by(place.watcher):
        time.sleep(min(1, MINUTE))


@contextlib.contextmanager
def compiler_held(place: Place):
    if not has_computer():
        yield
        return
    place.turn.write_text("asked")
    place.watcher.write_text(MARK)
    # it compiles nothing, so it takes no memory, whatever this computer sets for a compile
    turn = subprocess.Popen(computer_job("compile", ["--memory-mib", "0", "--gpu-mib", "0"], [*THIS, "opening"]))
    try:
        while "held" not in place.turn.read_text():
            if turn.poll() is not None:
                raise Failed("the editor could not have the compiler to itself while it starts")
            time.sleep(min(1, MINUTE))
        yield
    finally:
        place.turn.unlink(missing_ok=True)
        turn.wait()


def watch(place: Place, args: argparse.Namespace) -> None:
    """The hidden process: opens the editor, says when it is ready, and ends it if it hangs."""
    with lock(place.folder / "watch.lock", BUSY):
        watch_alone(place, args)


def watch_alone(place: Place, args: argparse.Namespace) -> None:
    url = f"http://127.0.0.1:{args.port}/mcp"
    process = None
    try:
        with compiler_held(place):
            process = subprocess.Popen(editor_command(place, args), cwd=place.project.parent)
            mine, its = times(os.getpid()), times(process.pid)
            place.save(watcher=os.getpid(), watcherStarted=mine and mine[0], pid=process.pid, started=its and its[0], url=url, view=args.view, item=args.item, ready=False)
            until = time.time() + READY_WITHIN * MINUTE
            # its server is up before it takes calls, so only a real answer counts
            while not answers(url):
                if process.poll() is not None:
                    raise Failed(f"the editor ended with {process.returncode} while starting")
                if time.time() > until:
                    raise Failed(f"the editor did not answer within {READY_WITHIN} minutes")
                time.sleep(min(3, MINUTE))
        if not opened(place, url):
            raise Failed(f"port {args.port} answers, but this editor did not open it")
        place.used_file.touch()
        place.save(ready=True)
        why = follow(place, url, process)
        if why:
            write_whole(place.told, why)
            print(why, flush=True)
    finally:
        try:
            if process and process.poll() is None:
                end_tree(process.pid)
        finally:
            place.save(ready=False)


def opened(place: Place, url: str) -> bool:
    """Whether the last editor started here opened that address: another checkout's may answer there."""
    port = url.rsplit(":", 1)[1].split("/")[0]
    return place.log.exists() and bool(re.search(rf"Starting MCP server on port {port}\b", place.log.read_text(errors="replace")))


def answers(url: str, an_error_counts: bool = False) -> bool:
    try:
        playing(Editor(url), min(20, MINUTE))
        return True
    except Failed:  # it said that something is wrong, which a hung one can't
        return an_error_counts
    except NoAnswer:
        return False


def follow(place: Place, url: str, process: subprocess.Popen) -> str:
    """Ask for a sign of life every minute until the editor ends by itself, or hangs: then say so."""
    # minutes without an answer, without a new log line, and without any sign of life at all
    silent = still = quiet = 0.0
    size, used, looked = -1, {}, time.time()
    while True:
        try:
            process.wait(MINUTE)
            return ""
        except subprocess.TimeoutExpired:
            pass
        answered = False
        # while the computer slept nobody could answer, so one look never counts for more than two minutes
        passed, looked = min(2, (time.time() - looked) / MINUTE), time.time()
        try:
            answered = answers(url, an_error_counts=True)
            now_size, now_used = place.log.stat().st_size, processor_seconds(tree(process.pid))
            if process.pid not in now_used:
                raise OSError("no processor time of the editor")
        except Exception:  # what can't be seen may be work, and an error here must not end the editor
            silent = 0 if answered else silent + passed
            still = quiet = 0
            continue
        # a hung editor's idle threads still wake now and then, and one tick of the clock that counts is no work either
        works = sum(max(0, now_used[pid] - used.get(pid, 0)) for pid in now_used) > max(WORKING * passed * MINUTE, 0.03)
        silent = 0 if answered else silent + passed
        still = 0 if now_size != size else still + passed
        quiet = 0 if answered or works or now_size != size else quiet + passed
        size, used = now_size, now_used
        if quiet >= SILENT or silent >= LOST and still >= LOST and not kept(place):
            hung = place.log.with_name("editor-hung.log")
            with contextlib.suppress(OSError):
                shutil.copyfile(place.log, hung)
            return f"The last editor hung: no answer for {silent:.0f} minutes. It was ended, and unsaved work since the last save is lost. Its log: {hung}. Start a new one; if the same command hangs it again, look for the cause."


# --- closing it ------------------------------------------------------------------------------------------


def quit_editor(place: Place, whatever_runs: bool) -> str:
    """Save and close it, once the commands at work have ended or had a minute to."""
    with closing(place):
        if not wait_while(lambda: command_at_work(place), MINUTE) and not whatever_runs:
            raise Failed("a command is at work, so it stays open. Try again after it, or use `stop --lose-unsaved`")
        state = place.state()  # also of one that never got ready
        if not alive(state.get("pid"), state.get("started")):
            state = place.running()
        if not opened(place, state["url"]):
            raise Failed("the last editor still runs and never got ready, so it can't save. `stop --lose-unsaved` ends it")
        return save_and_quit(place, state)


def save_and_quit(place: Place, state: dict) -> str:
    editor = Editor(state["url"])
    save_all(editor, place, "it stays open")
    place.told.unlink(missing_ok=True)  # an earlier try may have failed
    with contextlib.suppress(NoAnswer, Failed):  # it drops the connection as it quits
        editor.tool(APP, "ExitEditor")
    if not wait_while(lambda: alive(state["pid"], state["started"]), MINUTE):
        end_tree(state["pid"])
        return "Everything was saved. It did not close when asked, so it was ended."
    return "Saved and closed."


def kept(place: Place, for_minutes: float = 0) -> bool:
    with contextlib.suppress(OSError, ValueError):
        return time.time() + for_minutes * MINUTE < float(place.keep_file.read_text())
    return False


def used_now(place: Place) -> str:
    if command_at_work(place):
        return "a command is at work"
    if minutes_since(place.used_file) < QUIET:
        return "it was used a moment ago"
    return ""


def why_in_use(place: Place, state: dict, editor: Editor) -> str:
    """Why the editor must stay, by its own account; empty when nobody uses it."""
    if why := used_now(place):
        return why
    if kept(place):
        return "its worker asked to keep it, or calls it without this script"
    if playing(editor) and minutes_since(place.used_file) < PLAYING:
        return "a game plays in it"
    if left := unsaved(editor, place):
        return f"unsaved: {', '.join(left)}"
    age, said = last_work(place.log)
    if age < QUIET:
        return f"its log still grows: {said[:200]}"
    helpers = lambda: processor_seconds([pid for pid in tree(state["pid"]) if pid != state["pid"]])  # noqa: E731
    before = helpers()
    time.sleep(min(5, MINUTE))
    if any(used - before.get(pid, 0) > 0.1 for pid, used in helpers().items()):
        return "it compiles or builds shaders"
    return ""


def reclaim(place: Place) -> str:
    """Another job needs the memory, or the editor's item is over. Closes it only when that loses nothing."""
    if os.environ.get("COMPUTER_RECLAIM", "needed") != "needed":
        # said first, as `computer` may cut this off; a save that worked takes it back
        write_whole(place.told, "The last editor's item ended, and it is not known that everything was saved.")
        try:
            return quit_editor(place, whatever_runs=True)  # `computer` ends it in a minute, so better saved than not
        except (Failed, NoAnswer) as error:
            write_whole(place.told, f"The last editor's item ended, and not everything was saved: {error}")
            raise

    def must_be_unused() -> dict:
        state = place.running()
        if why := why_in_use(place, state, Editor(state["url"])) or used_now(place):
            raise Failed(f"in use: {why}")
        return state

    must_be_unused()
    with closing(place):
        state = must_be_unused()  # someone may have used it since, and nobody can from here on
        said = save_and_quit(place, state)
        place.told.write_text("The last editor was closed, with everything saved: nobody used it, and another job needed its memory.")
        return said


# --- commands --------------------------------------------------------------------------------------------


def call(place: Place, toolset: str | None, tool: str | None, arguments: str) -> str:
    state = place.running()
    editor = Editor(state["url"])
    if toolset is None:
        return patiently(place, state, lambda t: editor.use("list_toolsets", {}, t))
    if tool is None:
        return patiently(place, state, lambda t: editor.describe(toolset, t))
    try:
        given = json.loads(arguments)
    except ValueError as error:
        raise Failed(f"the arguments are not JSON: {error}") from None
    if STARTS_PLAY.match(tool):  # a game can take the editor down
        patiently(place, state, lambda t: save_all(editor, place, "the game did not start", t))
    return patiently(place, state, lambda t: editor.tool(toolset, tool, given, t))


def python(place: Place, file: str) -> str:
    try:
        code = sys.stdin.read() if file == "-" else Path(file).read_text(encoding="utf-8")
    except (OSError, ValueError) as error:
        raise Failed(f"could not read {file}: {error}") from None
    state = place.running()
    return patiently(place, state, lambda timeout: Editor(state["url"]).python(code, timeout))


def compile_live(place: Place) -> str:
    state = place.running()
    editor = Editor(state["url"])
    this_editor, asked_for = f"{state['pid']} {state['started']}", os.environ.get("LIVE_EDITOR_TURN")
    if asked_for and asked_for != this_editor:  # it waited for its turn, and what is open now may be someone else's
        raise Failed("the editor this compile was for has closed, so nothing was compiled")

    def work(timeout: float) -> str:
        save_all(editor, place, "nothing was compiled", timeout)  # a live compile can take the editor down
        if "true" not in editor.tool(LIVE, "IsLiveCodingReady").lower():
            # an unattended editor leaves it off until this console command
            editor.python("import unreal\nunreal.SystemLibrary.execute_console_command(None, 'LiveCoding')")
            if not wait_while(lambda: "true" not in editor.tool(LIVE, "IsLiveCodingReady").lower(), 2 * MINUTE):
                raise Failed("Live Coding did not start")
        return editor.tool(LIVE, "CompileLiveCoding", timeout=max(timeout, 30 * MINUTE))

    if has_computer() and not asked_for:
        # one compile at a time on this computer: run this same command again inside a turn
        turn = computer_job("compile", [], [*THIS, "compile"])
        with in_use(place):
            code = subprocess.run(turn, env={**os.environ, "LIVE_EDITOR_TURN": this_editor}).returncode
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
    try:
        playing(editor)  # answers soon, or not at all
        left = unsaved(editor, place)
        why = why_in_use(place, state, editor)
    except NoAnswer:
        return f"Open, but it does not answer now. Its log: {place.log}"
    return "\n".join([
        f"Open. Its log: {place.log}",
        f"Unsaved: {', '.join(left) or 'nothing'}",
        f"In use: {why}" if why else "Not in use: it may close if another job needs its memory",
    ])


def keep(place: Place, for_minutes: float) -> None:
    """For at least that long: `address` or an earlier call may hold it longer. 0 lets go."""
    place.running()
    if for_minutes and kept(place, for_minutes):
        return
    with in_use(place):
        write_whole(place.keep_file, str(time.time() + for_minutes * MINUTE))


def address(place: Place) -> str:
    state = place.running()
    # calls that don't come through this script can't be seen, so it must not close for being unused
    keep(place, ADDRESS_KEEP)
    return f"{state['url']}\nIt counts as in use for at least {ADDRESS_KEEP} minutes; for longer, use `keep` in time. `stop` it when you are done."


def stop(place: Place, lose_unsaved: bool) -> str:
    if not lose_unsaved:
        place.running()
        return quit_editor(place, whatever_runs=False)
    state = place.state()  # also one that never got ready
    if not alive(state.get("pid"), state.get("started")):
        raise place.none("no live editor runs for this checkout")
    end_tree(state["pid"])
    return "Ended without saving."


def minutes(text: str) -> float:
    if not 0 <= (value := float(text)) < float("inf"):
        raise ValueError
    return value


def view(text: str) -> str:
    if text != "none" and not re.fullmatch(r"[1-9]\d*x[1-9]\d*", text):
        raise ValueError
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="do", required=True, metavar="command")
    for name in ("start", "watch"):
        each = commands.add_parser(name)
        each.add_argument("--view", type=view, metavar="none|WIDTHxHEIGHT", help=f"the size it opens at, {VIEW} when not given; none for code and data")
        each.add_argument("--port", type=int)
        each.add_argument("--max-fps", type=int, default=30)
        each.add_argument("--editor", help="the editor program, when it isn't the installed one the project names")
        each.add_argument("--item", help="<project>/<number> of the work item it belongs to")
        if name == "start":
            for size in ("--memory-mib", "--gpu-mib"):
                each.add_argument(size, type=int, help="for the `computer` command: what the editor takes at its peak, when that isn't its number for editors")
        each.add_argument("flags", nargs="*", help="after --: more flags for the editor")
    each = commands.add_parser("call")
    each.add_argument("toolset", nargs="?")
    each.add_argument("tool", nargs="?")
    each.add_argument("arguments", nargs="?", default="{}")
    commands.add_parser("python").add_argument("file")
    commands.add_parser("keep").add_argument("minutes", type=minutes)
    commands.add_parser("stop").add_argument("--lose-unsaved", action="store_true", help="for an editor that doesn't answer or can't save")
    for name in ("compile", "address", "status", "reclaim", "opening"):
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
            said = python(place, args.file)
        elif args.do == "compile":
            said = compile_live(place)
        elif args.do == "keep":
            keep(place, args.minutes)
            said = f"It counts as in use for at least {args.minutes:g} minutes."
        elif args.do == "address":
            said = address(place)
        elif args.do == "opening":
            said = opening(place)
        elif args.do == "status":
            said = status(place)
        elif args.do == "stop":
            said = stop(place, args.lose_unsaved)
        else:
            said = reclaim(place)
        if said:
            print(said)
        return 0
    except (Failed, NoAnswer, OSError) as error:
        print(f"live_editor: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
