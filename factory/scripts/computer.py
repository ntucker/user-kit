#!/usr/bin/env python3
"""Share one computer's scarce resources among many agent sessions, runners and projects.

    computer setup [--yes] [--type gpu=1/2 ...]   measure this computer and install the command
    computer status [--json]                      places, waiting items and running jobs
    computer idle                                 exit with 0 when nobody uses the computer, with 75 otherwise
    computer gate <project>/<item> --needs gpu    wait until every needed place is free, take them all
    computer release <project>/<item>             give the places back and end the item's editor
    computer run --kind <kind> -- <command...>    run one job once the computer has room for it
    computer begin --kind <kind> --process <pid>  the same for work that a running script does itself: prints a ticket
    computer end <ticket>                         that work is done

An item holds a *place* for as long as its work lasts; a *job* is one command that lasts minutes.
Everything is decided under one lock from one state file, by the commands that wait. There is no
service: a waiting command looks again every few seconds, and any command cleans up after dead ones.

One copy per user account is installed in ~/.factory-computer (COMPUTER_HOME overrides it), beside
computer.json, which holds what is true of this computer. Python 3.9 or later, standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import fnmatch
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Iterator, NamedTuple

VERSION = 3
HOME = Path(os.environ.get("COMPUTER_HOME") or Path.home() / ".factory-computer")
CONFIG, STATE, LOCK, LOG = HOME / "computer.json", HOME / "state.json", HOME / "lock", HOME / "jobs.jsonl"
POLL = float(os.environ.get("COMPUTER_POLL_SECONDS", "3"))
WINDOWS = os.name == "nt"
# a job younger than this may not have taken its memory yet, so its reservation still counts in full
WARM_UP = 120
# how often one job that can close early is asked to, and how long it gets to end once it must
ASK_AGAIN = float(os.environ.get("COMPUTER_ASK_SECONDS", "20"))
CLOSE_WAIT = float(os.environ.get("COMPUTER_CLOSE_SECONDS", "60"))
# the processes that are an agent's session: a place belongs to the nearest one above the command
SESSIONS = ("claude", "codex")
# exit codes of `run` that are not the command's: the wait took too long, --alone was not kept, the command took too long
GAVE_UP, NOT_ALONE, TOO_LONG = 75, 76, 124
# above this share of the GPU's time, another program is drawing something that would skew a timing
GPU_BUSY = 10
# how long others wait for the answer of a job that was asked to close, before they ask another one
ANSWER_WAIT = 180
ITEM = re.compile(r"^(?:[\w.-]+/){1,2}[\w.-]+$")

DEFAULTS = {
    "version": VERSION,
    # an item's places by type: how many while the person uses the computer, and otherwise
    "types": {},
    "inUseMinutes": 10,
    "graceMinutes": 30,
    "marginMiB": 2048,
    # programs that a person uses, by name (`*` stands for anything): {"unless": <argument that marks a run by a
    # script>, "holds": "jobs" or "measure"}. While one is open, no job starts, or no measurement does.
    "programs": {},
    # whether setup could read the GPU's memory: then a job that needs some waits when it can't be read
    "watchGpu": False,
    # what one job of each kind takes at its peak. `takes` names things only one job has at a time.
    # A job that needs the whole computer holds every later one back, so its wait has an end. One that
    # `staysOpen` until its owner is done must say how it closes early, for the jobs that wait for its memory.
    "kinds": {
        "compile": {"takes": ["compiler"]},
        "package": {"takes": ["compiler", "packager"]},
        "headless": {"memoryMiB": 4608},
        "picture": {"memoryMiB": 12288, "gpuMiB": 10240},
        "editor": {"memoryMiB": 16384, "gpuMiB": 6144, "staysOpen": True},
        "measure": {"whole": True, "waitMinutes": 60},
        "other": {},
    },
}


class Refused(Exception):
    """A call that can never succeed as it stands; the message says what to change."""

    code = 2


class GaveUp(Refused):
    """The computer stayed busy for as long as the job was willing to wait."""

    code = GAVE_UP


def say(text: str) -> None:
    print(f"computer: {text}", file=sys.stderr, flush=True)


# --- what the operating system knows -------------------------------------------------------------

if WINDOWS:
    import ctypes
    import msvcrt
    from ctypes import wintypes as w

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    k32.OpenProcess.restype = k32.CreateJobObjectW.restype = k32.GetCurrentProcess.restype = w.HANDLE
    k32.CreateToolhelp32Snapshot.restype = w.HANDLE
    k32.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k32.CreateJobObjectW.argtypes = [w.LPVOID, w.LPCWSTR]
    k32.CloseHandle.argtypes = [w.HANDLE]
    k32.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    k32.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4
    k32.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    k32.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
    k32.GetTickCount.restype = w.DWORD
    k32.QueryInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD)]
    k32.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
    k32.IsProcessInJob.argtypes = [w.HANDLE, w.HANDLE, ctypes.POINTER(w.BOOL)]
    k32.GetPackageFullName.argtypes = [w.HANDLE, ctypes.POINTER(w.UINT), w.LPWSTR]

    def made(handle) -> int | None:
        first, *rest = times = [w.FILETIME() for _ in range(4)]
        if not k32.GetProcessTimes(handle, *map(ctypes.byref, times)):
            return None
        return (first.dwHighDateTime << 32) | first.dwLowDateTime

    class _Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t),
            ("module", w.DWORD), ("threads", w.DWORD), ("parent", w.DWORD), ("pri", w.LONG),
            ("flags", w.DWORD), ("name", w.WCHAR * 260),
        ]

    k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(_Entry)]

    class _Memory(ctypes.Structure):
        _fields_ = [("length", w.DWORD), ("load", w.DWORD)] + [
            (n, ctypes.c_ulonglong) for n in ("phys", "physFree", "commit", "commitFree", "virt", "virtFree", "ext")
        ]

    class _LastInput(ctypes.Structure):
        _fields_ = [("cbSize", w.UINT), ("dwTime", w.DWORD)]

    class _Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [
            ("perProcessTime", ctypes.c_longlong), ("perJobTime", ctypes.c_longlong), ("flags", w.DWORD),
            ("minWorkingSet", ctypes.c_size_t), ("maxWorkingSet", ctypes.c_size_t), ("activeProcesses", w.DWORD),
            ("affinity", ctypes.c_size_t), ("priority", w.DWORD), ("scheduling", w.DWORD),
            ("io", ctypes.c_ulonglong * 6), ("processMemory", ctypes.c_size_t), ("jobMemory", ctypes.c_size_t),
            ("peakProcess", ctypes.c_size_t), ("peakJob", ctypes.c_size_t),
        ]

    def started(pid: int, ended: bool = False) -> int | None:
        """When the process started, so a reused id is not taken for it; None when it is gone. With `ended`, also
        of one that ended but whose id is still kept for its parent."""
        handle = k32.OpenProcess(0x101000, False, pid)  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            return None if not ended and k32.WaitForSingleObject(handle, 0) == 0 else made(handle)
        finally:
            k32.CloseHandle(handle)

    def processes() -> dict[int, tuple[int, str]]:
        """Every process: its parent's id and its program's name."""
        snapshot = k32.CreateToolhelp32Snapshot(2, 0)
        entry, found = _Entry(), {}
        entry.dwSize = ctypes.sizeof(_Entry)
        more = k32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            found[entry.pid] = (entry.parent, entry.name)
            more = k32.Process32NextW(snapshot, ctypes.byref(entry))
        k32.CloseHandle(snapshot)
        return found

    class _Text(ctypes.Structure):  # UNICODE_STRING
        _fields_ = [("bytes", w.USHORT), ("room", w.USHORT), ("text", ctypes.c_void_p)]

    query = ctypes.WinDLL("ntdll").NtQueryInformationProcess
    query.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.ULONG, w.LPVOID]

    split = ctypes.WinDLL("shell32").CommandLineToArgvW
    split.argtypes, split.restype = [w.LPCWSTR, ctypes.POINTER(ctypes.c_int)], ctypes.POINTER(w.LPWSTR)
    k32.LocalFree.argtypes = [w.LPVOID]

    def arguments(pid: int) -> list[str] | None:
        """What the process was started with, after its name; None when it can't be read."""
        handle = k32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            found = ctypes.create_string_buffer(1 << 17)
            if query(handle, 60, found, len(found), None):  # ProcessCommandLineInformation
                return None
            line = _Text.from_buffer(found)
            count = ctypes.c_int()
            parts = split(ctypes.wstring_at(line.text, line.bytes // 2), ctypes.byref(count)) if line.bytes else None
            if not parts:
                return None
            try:
                return parts[1 : count.value]
            finally:
                k32.LocalFree(parts)
        finally:
            k32.CloseHandle(handle)

    def memory() -> tuple[int, int]:
        """Commit memory (RAM plus page file), which a program needs to start: MiB in all, and free."""
        status = _Memory()
        status.length = ctypes.sizeof(_Memory)
        k32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.commit >> 20, status.commitFree >> 20

    def idle_minutes() -> float | None:
        """Minutes since the last key or mouse input. An agent's input counts as the person's. A service or
        a remote shell runs apart from the desktop and can't see that input."""
        desktop = w.DWORD()
        if not k32.ProcessIdToSessionId(k32.GetCurrentProcessId(), ctypes.byref(desktop)) or desktop.value == 0:
            return None
        last = _LastInput()
        last.cbSize = ctypes.sizeof(_LastInput)
        if not u32.GetLastInputInfo(ctypes.byref(last)):
            return None
        return ((k32.GetTickCount() - last.dwTime) & 0xFFFFFFFF) / 60000

    _job = None

    def bind_children(together: bool) -> None:
        """Whether everything this process starts ends with it. A job that ends normally unbinds first:
        servers it started for others to share, such as an engine's cache server, then live on."""
        global _job
        if _job is None:
            _job = k32.CreateJobObjectW(None, None)
        limits = _Limits()
        limits.flags = 0x800 | (0x2000 if together else 0)  # BREAKAWAY_OK, KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(_job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            raise ctypes.WinError(ctypes.get_last_error())
        if together and not k32.AssignProcessToJobObject(_job, k32.GetCurrentProcess()):
            raise ctypes.WinError(ctypes.get_last_error())

    def outside(pid: int) -> bool:
        """Whether the process is not in the job object of what this process started."""
        inside, handle = w.BOOL(), k32.OpenProcess(0x1000, False, pid)
        if handle:
            k32.IsProcessInJob(handle, _job, ctypes.byref(inside))
            k32.CloseHandle(handle)
        return not inside.value

    def packaged(pid: int) -> bool:
        """Whether it is a Microsoft Store app, which Windows starts outside the job object of its starter."""
        size, handle = w.UINT(), k32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        found = k32.GetPackageFullName(handle, ctypes.byref(size), None) == 122  # ERROR_INSUFFICIENT_BUFFER: it has a name
        k32.CloseHandle(handle)
        return found

    def ages() -> dict[int, int | None]:
        """When each process started. Read it before anything else about them: an id that changes hands after
        this no longer fits its start time, and `end_process` leaves it alone."""
        return {pid: started(pid) for pid in processes()}

    def tree(roots: dict[int, int | None], spare=lambda pid, parent: False) -> dict[int, int]:
        """The processes `roots`, given with their start times, and what they started, except those that `spare`
        names. Windows uses ids again, so a root counts only while its id is still its own, and a child only if it
        is younger than its parent."""
        born, listed = ages(), processes()
        found = {pid: first for pid, first in roots.items() if first and started(pid, ended=True) == first}
        todo = list(found)
        for parent in todo:
            if started(parent, ended=True) != found[parent]:  # asked after the look, so the id was its own all through it
                del found[parent]
                continue
            for pid, (above, _) in listed.items():
                if above == parent and pid not in found and (born.get(pid) or 0) >= found[parent] and not spare(pid, parent):
                    found[pid] = born[pid]
                    todo.append(pid)
        return found

    def end_process(pid: int, born: int | None) -> None:
        if born and (handle := k32.OpenProcess(0x1001, False, pid)):  # TERMINATE | QUERY_LIMITED_INFORMATION
            if made(handle) == born:
                k32.TerminateProcess(handle, 1)
            k32.CloseHandle(handle)

    def leavers(children: list[dict], in_job):
        """For `tree`: spares what broke away from the job object on purpose, to outlive it. An engine's cache
        server does, as others share it. A Store app left without asking, and what it started is outside with it."""
        away = {child["pid"] for child in children if child.get("outside")}

        def spare(pid: int, parent: int) -> bool:
            if in_job(pid):
                return False
            if parent in away or packaged(pid):
                away.add(pid)
                return False
            return True

        return spare

    def end_children(children: list[dict]) -> None:
        """End what this process started, however deep, but for `leavers`. The list of its job object is exact,
        but lacks what left it, such as a program started by its Microsoft Store name. `tree` finds that."""
        until, others = time.time() + 30, {child["pid"]: child["started"] for child in children}
        spare = leavers(children, lambda pid: not outside(pid))
        while time.time() < until:
            others, age = {**others, **tree(others, spare)}, ages()
            found = (ctypes.c_size_t * 4097)()  # two counts, which fill the first cell, then the ids
            k32.QueryInformationJobObject(_job, 3, found, ctypes.sizeof(found), None)
            left = {pid: age.get(pid) for pid in found[1 : 1 + (found[0] >> 32)] if pid != os.getpid()}
            left |= {pid: born for pid, born in others.items() if born and started(pid) == born}
            if not left:
                return
            for pid, born in left.items():
                end_process(pid, born)
            time.sleep(0.05)

    def end_orphans(child: dict) -> None:
        """The job object of a dead runner has ended all but what left it. If the command itself is gone too,
        nothing tells for sure what that was: by now its id may have been another program's."""
        for pid, born in tree({child["pid"]: child["started"]}, leavers([child], lambda pid: False)).items():
            end_process(pid, born)

    @contextlib.contextmanager
    def locked_file(handle):
        while True:
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)  # tries for ten seconds
                break
            except OSError:
                continue
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def started(pid: int, ended: bool = False) -> int | None:
        if Path("/proc/self/stat").exists():
            try:
                fields = Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()
            except OSError:
                return None
            return None if fields[0] == "Z" and not ended else int(fields[19])
        shown = ["ps", "-o", "stat=,lstart=", "-p", str(pid)]
        found = subprocess.run(shown, env={**os.environ, "LC_ALL": "C"}, capture_output=True, text=True).stdout.split(None, 1)
        if not found or found[0].startswith("Z") and not ended:
            return None
        return int(time.mktime(time.strptime(found[1].strip(), "%a %b %d %H:%M:%S %Y")))

    def processes() -> dict[int, tuple[int, str]]:
        listing = subprocess.run(["ps", "-axo", "pid=,ppid=,comm="], capture_output=True, text=True).stdout
        rows = (line.split(None, 2) for line in listing.splitlines())
        return {int(row[0]): (int(row[1]), whole_name(row[0], os.path.basename(row[2]))) for row in rows if len(row) == 3}

    def whole_name(pid: str, name: str) -> str:
        """Linux cuts a program's name after 15 characters. Its command line has all of it."""
        if len(name) == 15:
            with contextlib.suppress(OSError):
                called = os.path.basename(Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[0].decode(errors="replace"))
                return called if called.startswith(name) else name
        return name

    def arguments(pid: int) -> list[str] | None:
        if sys.platform == "darwin":  # KERN_PROCARGS2: their number, the program's path, then each of them
            import ctypes

            found, size = ctypes.create_string_buffer(1 << 20), ctypes.c_size_t(1 << 20)
            if ctypes.CDLL(None).sysctl((ctypes.c_int * 3)(1, 49, pid), 3, found, ctypes.byref(size), None, 0):
                return None
            count, listed = int.from_bytes(found.raw[:4], sys.byteorder), found.raw[4 : size.value]
            parts = listed.partition(b"\0")[2].lstrip(b"\0").split(b"\0")[:count]
        else:
            try:
                parts = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[:-1]
            except OSError:
                return None
        return [part.decode(errors="replace") for part in parts[1:]] if parts else None

    def memory() -> tuple[int, int]:
        try:
            info = dict(re.findall(r"^(\w+):\s+(\d+)", Path("/proc/meminfo").read_text(), re.M))
            return int(info["MemTotal"]) >> 10, int(info["MemAvailable"]) >> 10
        except (OSError, KeyError):
            total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") >> 20
            shown = subprocess.run(["vm_stat"], capture_output=True, text=True).stdout  # macOS
            pages = sum(int(n) for n in re.findall(r"^Pages (?:free|inactive|speculative):\s+(\d+)", shown, re.M))
            return total, pages * int(re.search(r"page size of (\d+)", shown)[1]) >> 20

    def idle_minutes() -> float | None:
        return None

    def bind_children(together: bool) -> None:
        """The child leads its own process group here, and a dead job's group is ended by `sweep`."""

    def end_process(pid: int, born: int | None) -> None:
        if born and started(pid) == born:
            with contextlib.suppress(ProcessLookupError):  # it ended just now
                os.kill(pid, signal.SIGTERM)

    def end_orphans(child: dict) -> None:
        """End the process group a job's command leads, also what is left of it once the command is gone."""
        if started(child["pid"]) not in (None, child["started"]):
            return  # the id is another's by now
        for end in (os.killpg, os.kill):
            with contextlib.suppress(OSError):
                end(child["pid"], signal.SIGKILL)

    def end_children(children: list[dict]) -> None:
        for child in children:
            end_orphans(child)

    @contextlib.contextmanager
    def locked_file(handle):
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


if fake_memory := os.environ.get("COMPUTER_FAKE_MEMORY"):  # total,free: for tests, also of a game's own front to this command

    def memory() -> tuple[int, int]:
        return tuple(map(int, fake_memory.split(",")))


def gpu_state() -> tuple[int, int, int | None] | None:
    """The first NVIDIA GPU: MiB of memory in all, MiB free, and percent of its time in use, which some
    don't tell; None without one."""
    if fake := os.environ.get("COMPUTER_FAKE_GPU"):  # total,free,busy: for tests
        return tuple(map(int, fake.split(","))) if "," in fake else None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--id=0", "--query-gpu=memory.total,memory.free,utilization.gpu", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=30,
        )
        total, free, busy = (each.strip() for each in out.stdout.split(","))
        return int(total), int(free), int(busy) if busy.isdigit() else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


class Look(NamedTuple):
    """What a waiting job sees of the computer. Memory is MiB in all and free; `open` are programs a person uses."""

    memoryMiB: tuple[int, int]
    gpuMiB: tuple[int, int, int | None] | None
    open: list[dict]


def open_programs(conf: dict) -> list[dict]:
    """The programs of the setting `programs` that a person has open, and what each holds back."""
    if not conf["programs"]:
        return []
    found = []
    for pid, (_, name) in processes().items():
        rules = [rule for pattern, rule in conf["programs"].items() if fnmatch.fnmatch(name.lower(), pattern.lower())]
        if not rules:
            continue
        given = arguments(pid)
        if given is None and pid not in processes():
            continue  # it closed meanwhile; another that can't be read may be the person's
        holds = {rule["holds"] for rule in rules if given is None or rule["unless"].lower() not in map(str.lower, given)}
        if holds:
            found.append({"program": name, "pid": pid, "holds": "jobs" if "jobs" in holds else "measure"})
    return found


def me(pid: int | None = None) -> dict:
    pid = pid or os.getpid()
    return {"pid": pid, "started": started(pid)}


def alive(process: dict | None) -> bool:
    return bool(process) and process["started"] is not None and started(process["pid"]) == process["started"]


def above() -> Iterator[tuple[int, str]]:
    """The ids and names of this command's process and those it was started from, the nearest first."""
    table = processes()
    # under Git Bash the chain of parents has gaps, so the `computer` script names the outermost shell
    for pid in (os.getpid(), int(os.environ.get("COMPUTER_SHELL") or 0)):
        seen, child_started = set(), None
        while pid in table and pid not in seen:
            seen.add(pid)
            mine = started(pid)
            if child_started and mine and mine > child_started:
                break  # the parent has ended, and another process got its id
            parent, name = table[pid]
            yield pid, name
            pid, child_started = parent, mine


def session_above() -> dict | None:
    """The agent session this command runs in: the nearest ancestor that is one."""
    return next((me(pid) for pid, name in above() if name.lower().removesuffix(".exe") in SESSIONS), None)


# --- the shared state ------------------------------------------------------------------------------


def config() -> dict:
    if not CONFIG.exists():
        raise Refused(f"this computer is not set up: run `{Path(__file__).name} setup`")
    try:
        found = json.loads(CONFIG.read_text(encoding="utf-8"))
    except ValueError as error:
        raise Refused(f"{CONFIG} is not valid JSON: {error}") from None
    conf = {**DEFAULTS, **found}
    # one setting of a kind changes that one alone: a memory number must not make compiles overlap
    kinds = found.get("kinds", {})
    conf["kinds"] = {name: {**DEFAULTS["kinds"].get(name, {}), **kinds.get(name, {})} for name in {**DEFAULTS["kinds"], **kinds}}
    numbers = [conf[k] for k in ("inUseMinutes", "graceMinutes", "marginMiB")]
    numbers += [kind[k] for kind in conf["kinds"].values() for k in ("memoryMiB", "gpuMiB") if k in kind]
    if any(n < 0 for n in numbers):
        raise Refused(f"{CONFIG} has a negative number")
    for name, rule in conf["programs"].items():
        if not rule.get("unless") or rule.get("holds") not in ("jobs", "measure"):
            raise Refused(f'{CONFIG}: the program {name!r} needs "unless", an argument, and "holds", which is "jobs" or "measure"')
    return conf


# places: items that hold them. waiting: items at the gate. jobs: running. queue: jobs that wait.
# outside: memory that programs other than jobs use, as far as that can be told. ended: when the last job did.
EMPTY = {"next": 1, "places": [], "waiting": [], "jobs": [], "queue": [], "outside": {}, "ended": 0}


@contextlib.contextmanager
def state():
    """The state, held by this process alone and written back if the block changed it."""
    HOME.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a+b") as handle, locked_file(handle):
        text = STATE.read_text(encoding="utf-8") if STATE.exists() else ""
        try:
            now = {**json.loads(json.dumps(EMPTY)), **json.loads(text or "{}")}
        except ValueError:
            raise Refused(f"{STATE} is damaged: once nothing listed in it runs, delete it") from None
        yield now
        after = json.dumps(now, indent=1)
        if after != text:
            replace(STATE, after)


def replace(path: Path, text: str) -> None:
    """Write a whole file at once, so a reader never sees half of it."""
    fresh = path.with_name(path.name + ".new")
    with open(fresh, "wb") as file:
        file.write(text.encode())
        file.flush()
        os.fsync(file.fileno())  # else a power cut can leave a new file without its contents
    for last in (*[False] * 20, True):
        try:
            return os.replace(fresh, path)
        except PermissionError:  # on Windows, a virus scanner can have the file open for a moment
            if last or not WINDOWS:
                raise
            time.sleep(0.05)


def ticket(now: dict) -> int:
    now["next"] += 1
    return now["next"] - 1


def lost(entry: dict, who: str, grace: float) -> bool:
    """Whether the process `entry[who]` names has been gone for the grace time."""
    since = f"{who}GoneSince"
    if alive(entry[who]):
        entry.pop(since, None)
        return False
    return time.time() - entry.setdefault(since, time.time()) >= grace * 60


def sweep(now: dict, conf: dict) -> None:
    """Drop what dead processes left."""
    grace = conf["graceMinutes"]
    now["places"] = [p for p in now["places"] if not lost(p, "session", grace)]
    # a gate command that was cut off keeps its turn for a while, for the session to ask again
    now["waiting"] = [t for t in now["waiting"] if not (lost(t, "waiter", grace) or lost(t, "session", grace))]
    # an editor whose session is gone would open for nobody
    now["queue"] = [t for t in now["queue"] if alive(t["runner"]) and not (t["reclaim"] and t["session"] and lost(t, "session", grace))]
    running = []
    for job in now["jobs"]:
        if alive(job["runner"]):
            running.append(job)
            continue
        child = job.get("child")
        if child:
            end_orphans(child)
            if alive(child):
                running.append(job)  # it still holds what it took: look again next time
    if len(running) < len(now["jobs"]):
        now["ended"] = time.time()
    now["jobs"] = running


def ending(job: dict) -> bool:
    """Whether a command is closing it for good. The mark runs out, in case that command was cut off."""
    return time.time() - job.get("ending", 0) < 300


def claim_stale(now: dict, conf: dict) -> list[dict]:
    """Jobs to close whose session is gone. The caller must end them: others leave them alone for a while."""
    stale = [
        j for j in now["jobs"]
        if j["reclaim"] and j["session"] and lost(j, "session", conf["graceMinutes"]) and not ending(j)
    ]
    for job in stale:
        job["ending"] = time.time()
    return stale


def session_of(args: argparse.Namespace) -> dict | None:
    return me(args.session_pid) if args.session_pid else session_above()


def person_is_here(conf: dict) -> bool:
    """Input in the last minutes. Unknown counts as here, which opens fewer places."""
    idle = idle_minutes()
    return idle is None or idle < conf["inUseMinutes"]


def places_of(conf: dict, kind: str, here: bool) -> int:
    return conf["types"][kind]["inUse" if here else "away"]


# --- places ----------------------------------------------------------------------------------------


def limited(needs: list[str], conf: dict) -> list[str]:
    """The needs that have places here. `computer` and `file:` are held by the queue item alone."""
    names = sorted({n for n in needs if n != "computer" and not n.startswith("file:")})
    for name in names:
        if name not in conf["types"]:
            known = ", ".join(conf["types"]) or "none"
            raise Refused(f"no type {name!r} on this computer (it has: {known}); add it with `computer setup --type {name}=1/1`")
        if max(conf["types"][name].values()) < 1:
            raise Refused(f"{name} has no places on this computer: see {CONFIG}")
    return names


def must_wait(mine: dict, now: dict, conf: dict, here: bool) -> str:
    """Why the waiting item `mine` can't have its places yet; empty when it can."""
    # a cut-off command keeps its turn while its session lives, which may ask again; one without a session can't be served
    ahead = [t for t in now["waiting"] if t["ticket"] < mine["ticket"] and alive(t["session"])]
    ahead = [t["item"] for t in ahead if not set(t["needs"]).isdisjoint(mine["needs"])]
    full = [t for t in mine["needs"] if sum(t in p["needs"] for p in now["places"]) >= places_of(conf, t, here)]
    why = []
    if not alive(mine["session"]):  # it may come back within the grace time; a place for a dead one helps nobody
        why.append("its session is gone")
    if full:
        holders = [p["item"] for p in now["places"] if not set(p["needs"]).isdisjoint(full)]
        why.append(f"{', '.join(full)} held by {', '.join(holders) or 'nobody'}")
    if ahead:
        why.append(f"ahead of it: {', '.join(ahead)}")
    return "; ".join(why)


def being_closed(item: str, now: dict) -> bool:
    """Whether a job of the item is closing, so that nobody can take it over."""
    return any(j["item"] == item and alive(j["runner"]) and (alive(j.get("closer")) or closing(j)) for j in now["jobs"])


def take_over(item: str, session: dict, now: dict) -> dict | None:
    """What the item left open belongs to this session now. Returns the places among it."""
    held = next((p for p in now["places"] if p["item"] == item), None)
    for each in [*now["jobs"], *now["queue"], *([held] if held else [])]:
        if each["item"] == item:
            each["session"] = session
            each.pop("sessionGoneSince", None)
            each.pop("ending", None)
            if each is not held and alive(each["runner"]) and alive(each["process"]):
                print(f"the {each['kind']} job of process {each['process']['pid']} belongs to this session now")
    return held


def line_up(item: str, names: list[str], session: dict, now: dict) -> dict:
    """The item's one entry in the line for places."""
    turn = next((t for t in now["waiting"] if t["item"] == item), None)
    if turn and turn["needs"] == names:
        turn.update(waiter=me(), session=session)
    else:
        now["waiting"] = [t for t in now["waiting"] if t["item"] != item]
        turn = {"item": item, "needs": names, "ticket": ticket(now), "session": session, "waiter": me()}
        now["waiting"].append(turn)
    return turn


def my_turn(turn: dict, now: dict) -> dict:
    """The entry again, which only its own command may use: none goes to a command that can't hear it."""
    mine = next((t for t in now["waiting"] if t["ticket"] == turn["ticket"] and t["waiter"] == me()), None)
    if mine is None:
        raise Refused(f"{turn['item']} was released, or another command took over its turn")
    return mine


def take_turn(item: str, names: list[str], session: dict) -> dict | None:
    """Take over what the item left open, and line up for its places. None when it holds them already or needs none."""
    turn = None
    while True:
        with state() as now:
            if turn:
                my_turn(turn, now)
            if not alive(session):
                raise Refused(f"process {session['pid']} ended while {item} waited: a place belongs to a live session")
            if not being_closed(item, now):
                held = take_over(item, session, now)
                if not names or held and set(names) <= set(held["needs"]):
                    now["waiting"] = [t for t in now["waiting"] if t["item"] != item]
                    return None
                # needing more, it gives everything back first, so two items can never each hold what the other needs
                now["places"] = [p for p in now["places"] if p["item"] != item]
                return line_up(item, names, session, now)
            if not turn:
                say(f"{item} waits: a job that it left open is closing")
                turn = line_up(item, names, session, now)  # already now, so that a release ends this wait too
        time.sleep(POLL)


def gate(item: str, needs: list[str], session: dict | None) -> None:
    conf = config()
    names = limited(needs, conf)
    if not names:
        if session and alive(session):
            take_turn(item, names, session)
        elif not session:
            print("found no agent session above this command, so no job changed hands")
        print(f"{item} needs no place: go ahead")
        return
    if session is None:
        raise Refused("found no agent session above this command: pass --session-pid with the process that does the work")
    if not alive(session):
        raise Refused(f"process {session['pid']} is not running: a place belongs to a live session")
    turn = take_turn(item, names, session)
    if turn is None:
        print(f"{item} already holds {', '.join(names)}: go ahead")
        return
    told = None
    while True:
        conf = config()
        here = person_is_here(conf)
        with state() as now:
            sweep(now, conf)
            mine = my_turn(turn, now)
            why = must_wait(mine, now, conf, here)
            if not why:
                now["waiting"].remove(mine)
                now["places"].append({"item": item, "needs": names, "session": session, "since": time.time()})
                print(f"{item} holds {', '.join(names)}: go ahead")
                return
            stale = claim_stale(now, conf)
        end_jobs(stale)
        why = f"{item} waits for {', '.join(names)}: {why}"
        if why != told:
            say(why)
            told = why
        time.sleep(POLL)


def release(item: str) -> None:
    with state() as now:
        held = any(e["item"] == item for e in now["places"] + now["waiting"])
        now["places"] = [p for p in now["places"] if p["item"] != item]
        now["waiting"] = [t for t in now["waiting"] if t["item"] != item]
        now["queue"] = [t for t in now["queue"] if t["item"] != item or not t["reclaim"]]
        jobs = [j for j in now["jobs"] if j["item"] == item and j["reclaim"]]
        for job in jobs:
            job["ending"] = time.time()
    end_jobs(jobs, "released")
    print(f"{item} {'gave its places back' if held or jobs else 'held nothing'}")


# --- jobs ------------------------------------------------------------------------------------------


def ask_to_close(job: dict, reason: str) -> bool:
    """Run the job's own command for closing early. It decides: 0 means it closed or will now."""
    try:
        # no pipes: something it leaves running would keep them open, and this waiting
        done = subprocess.run(
            job["reclaim"], cwd=job["folder"], env={**os.environ, "COMPUTER_RECLAIM": reason}, timeout=ANSWER_WAIT,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        agreed = done.returncode == 0
    except (OSError, ValueError, subprocess.TimeoutExpired):
        agreed = False
    answered(job, agreed)
    return agreed


def answered(job: dict, agreed: bool) -> None:
    with state() as now:
        for entry in now["jobs"]:
            if entry["ticket"] == job["ticket"]:
                entry["answer"] = {"agreed": agreed, "at": time.time()}


def together(work, jobs: list[dict]) -> None:
    """`work(job)` for all of them at once, as each may take minutes."""
    threads = [threading.Thread(target=work, args=(job,), daemon=True) for job in jobs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()


def end_jobs(jobs: list[dict], reason: str = "session-gone") -> None:
    """End jobs nobody owns any more: ask first, so they can save, then end what is left."""

    def unowned(job: dict, now: dict) -> dict | None:
        """The job, unless it ended, or a session came back to the item or took it over, which clears the mark."""
        return next((j for j in now["jobs"] if j["ticket"] == job["ticket"] and "ending" in j and alive(j["runner"])), None)

    def claim(job: dict) -> bool:
        """Become its closer, after whoever else is closing it. Meanwhile nobody can take it over."""
        while True:
            with state() as now:
                mine = unowned(job, now)
                if not mine:
                    return False
                if mine.get("closer") == me() or not (alive(mine.get("closer")) or closing(mine)):
                    # `closing` goes by the second: this command may be cut off, and its request go on
                    mine.update(closer=me(), asked=time.time())
                    mine.pop("answer", None)
                    return True
            time.sleep(POLL)

    def let_go(job: dict) -> None:
        with state() as now:
            mine = unowned(job, now)
            if mine and mine.get("closer") == me():
                del mine["closer"]

    def still_there(job: dict) -> bool:
        with state() as now:
            return bool(unowned(job, now))

    def close(job: dict) -> None:
        if not claim(job):
            return
        if not ask_to_close(job, reason):
            let_go(job)
        until = time.time() + CLOSE_WAIT
        # a script that began the job ends it and goes on
        while there := still_there(job):
            if time.time() >= until:
                break
            time.sleep(min(1, CLOSE_WAIT))
        if not there:
            return
        if job.get("begun"):  # its process is the caller's own script, which nobody else may end
            answered(job, False)  # so that other jobs are asked meanwhile
            let_go(job)
            say(f"{job['kind']} of {job['item'] or 'no item'} did not close when asked: process {job['runner']['pid']} still has it")
        elif claim(job):
            say(f"{job['kind']} of {job['item'] or 'no item'} did not close when asked, so it was ended")
            end_process(job["runner"]["pid"], job["runner"]["started"])

    together(close, jobs)


def ancestors(job: dict, now: dict) -> list[dict]:
    """The running jobs that `job` runs in, the nearest first."""
    found, by_ticket = [], {j["ticket"]: j for j in now["jobs"]}
    while job := by_ticket.get(job.get("parent")):
        found.append(job)
    return found


def lender(job: dict, now: dict) -> dict | None:
    """The job around this one whose memory it uses; None when it takes the computer's own. A job with
    the whole computer has reserved no memory, so what runs in it takes the computer's."""
    return next((j for j in ancestors(job, now) if not j["whole"]), None)


def sharers(job: dict, key: str, now: dict) -> list[dict]:
    """The other jobs that take `key` from the same memory: that of the job around them, or the computer's."""
    lends, around = lender(job, now), ancestors(job, now)
    return [j for j in now["jobs"] if j[key] and j not in around and lender(j, now) == lends]


def room(key: str, now: dict, measured: tuple[int, ...], margin: int) -> int:
    """MiB a new job can have. Two limits hold at once: every running job at its peak, beside what other
    programs use, must fit; and what is free now must cover the new job and those too young to have
    taken theirs. How much of the memory in use is a job's own can't be told, so another program that
    grows while jobs run is noticed only once more is in use than the jobs reserved."""
    total, free = measured[:2]
    reserved = [(j[key], j["since"]) for j in now["jobs"] if j[key] and not lender(j, now)]
    peak, used = sum(size for size, _ in reserved), total - free
    outside = now["outside"]
    outside[key] = max(min(outside.get(key, used), used), used - peak)
    young = sum(size for size, since in reserved if time.time() - since < WARM_UP)
    return min(total - outside[key] - peak, free - young) - margin


def spare(job: dict, key: str, now: dict, conf: dict, look: Look) -> int:
    """MiB that must stay free beside one more job that stays open until its owner is done: the most a job
    of another kind takes, of those that can run here at all. Else a few busy editors would keep every
    render waiting for hours."""
    if not job["reclaim"] or not any(j["reclaim"] and j[key] for j in now["jobs"]):
        return 0
    fits = lambda kind: all(kind.get(k, 0) <= found[0] - conf["marginMiB"] for k, found in (("memoryMiB", look.memoryMiB), ("gpuMiB", look.gpuMiB)) if found)  # noqa: E731
    return max((kind.get(key, 0) for name, kind in conf["kinds"].items() if name != job["kind"] and fits(kind)), default=0)


def blocked_by(job: dict, now: dict, conf: dict, look: Look) -> dict[str, str]:
    """What keeps `job` from starting, by the thing it lacks. A `?` after the thing means that another job
    that closes would not help."""
    why = {}
    around = ancestors(job, now)
    beside = [j for j in now["jobs"] if j not in around]
    if any(j["whole"] for j in beside):  # nothing else matters until it ends, and `run` measures nothing then
        return {"whole?": "a job has the whole computer"}
    if not around:
        for each in look.open:
            if each["holds"] == "jobs":
                why["person?"] = f"a person uses {each['program']} ({each['pid']})"
            elif job["whole"]:
                why["open?"] = f"a person has {each['program']} open ({each['pid']})"
    if job["whole"] and beside:
        mine = [j for j in beside if j["session"] and j["session"] == job["session"]]
        why["whole"] = "other jobs run: " + ", ".join(j["kind"] + (" (your own)" if j in mine else "") for j in beside)
    if job["whole"] and not around and conf["watchGpu"]:
        busy = look.gpuMiB and look.gpuMiB[2]
        if busy is None:
            why["whole?"] = "how busy the GPU is could not be read"
        elif busy > GPU_BUSY and not beside:  # else it may be those jobs
            why["whole?"] = f"another program uses {busy}% of the GPU"
    for name in job["takes"]:
        if any(name in j["takes"] for j in beside):
            why[name] = f"another job has the {name}"
    lends = lender(job, now)
    for key, label in (("memoryMiB", "memory"), ("gpuMiB", "GPU memory")):
        measured = getattr(look, key)
        if not job[key]:
            continue
        if lends:
            left = lends[key] - sum(j[key] for j in sharers(job, key, now))
            if job[key] > left:
                why[key] = f"needs {job[key]} MiB of {label} and the {lends['kind']} job around it has {left} left"
        elif key == "gpuMiB" and not conf["watchGpu"]:
            continue
        elif not measured:
            why[key + "?"] = f"the {label} could not be read"
        elif job[key] > (left := room(key, now, measured, conf["marginMiB"])):
            why[key] = f"needs {job[key]} MiB of {label} and {max(left, 0)} is left"
        elif job[key] > left - (kept := spare(job, key, now, conf, look)):
            why[f"spare {key}"] = f"needs {job[key]} MiB of {label}, and of the {left} left {kept} is kept for shorter jobs"
    return why


def uses(job: dict) -> set[str]:
    sizes = [k for k in ("memoryMiB", "gpuMiB") if job[k]]
    return {"whole", *job["takes"], *sizes, *(f"spare {k}" for k in sizes if job["reclaim"])}


def memory_lacked(why: dict[str, str]) -> list[str]:
    return [k for k in ("memoryMiB", "gpuMiB") if k in why or f"spare {k}" in why]


def refused(job: dict) -> bool:
    """Whether this job was asked to close and is still in use, so nobody can say when it ends."""
    return bool(job["reclaim"]) and job.get("answer", {}).get("agreed") is False


def endless(job: dict, why: dict[str, str], now: dict) -> bool:
    """Whether `job` waits for what may stay in use for as long as someone likes."""
    beside = [j for j in now["jobs"] if j not in ancestors(job, now)]
    if any(need.endswith("?") for need in why):  # another program is busy, or a reading fails
        return True
    if "whole" in why and any(map(refused, beside)):
        return True
    holders = [sharers(job, key, now) for key in memory_lacked(why)]
    return any(held and all(map(refused, held)) for held in holders)


def reasons(job: dict, now: dict, conf: dict, look: Look) -> dict[str, str]:
    """`blocked_by`, or an earlier waiting job that this one would hold up by going first. What runs inside
    a job goes before all others: the job around it holds its things until then. An earlier job holds
    nothing back while its own wait has no end in sight."""
    order = lambda t: (t.get("parent") is None, t["ticket"])  # noqa: E731
    wants = uses(job) - {name for j in ancestors(job, now) for name in j["takes"]}
    for other in sorted(now["queue"], key=order):
        if order(other) >= order(job):
            break
        why = blocked_by(other, now, conf, look)
        if endless(other, why, now):
            continue
        lacks = {"whole"} if other["whole"] else {k.rstrip("?") for k in why} or uses(other) - {"whole"}
        if other.get("parent") != job["parent"]:
            lacks &= set(other["takes"])  # the rest it shares only with what runs in the same job
        elif job["whole"]:
            lacks = wants
        if lacks & wants:
            return {"turn": f"an earlier {other['kind']} job waits first"}
    return blocked_by(job, now, conf, look)


def closing(job: dict) -> bool:
    """Whether this job may be about to close: it has not answered yet, or it agreed a moment ago."""
    answer = job.get("answer")
    if answer:
        return answer["agreed"] and time.time() - answer["at"] < CLOSE_WAIT
    return time.time() - job.get("asked", 0) < ANSWER_WAIT


def to_ask(job: dict, now: dict, why: dict[str, str]) -> list[dict]:
    """Jobs that can close early and hold what the waiting `job` lacks: all of them for the whole computer,
    else one at a time, so no more closes than is needed, and the one asked longest ago first, so one
    that is in use doesn't hide the others. None while something is lacking that no close would bring."""
    if any(need.endswith("?") for need in why):
        return []
    clock = time.time()
    can = [j for j in now["jobs"] if j["reclaim"] and not ending(j)]
    due = sorted((j for j in can if clock - j.get("asked", 0) > ASK_AGAIN and not closing(j)), key=lambda j: j.get("asked", 0))
    if "whole" not in why:
        holders = [j for key in memory_lacked(why) for j in sharers(job, key, now)]
        if any((ending(j) and not (j.get("begun") and refused(j))) or closing(j) for j in holders):
            return []  # its room may be enough
        due = [j for j in due if j in holders][:1]
    for asked in due:
        asked["asked"] = clock
        asked.pop("answer", None)
    return due


def make_job(args: argparse.Namespace, conf: dict) -> dict:
    kinds = conf["kinds"]
    if args.kind not in kinds:
        raise Refused(f"no kind {args.kind!r}: use one of {', '.join(kinds)}, or add it to {CONFIG}")
    kind = kinds[args.kind]
    if min(args.memory_mib or 0, args.gpu_mib or 0) < 0:
        raise Refused("memory can't be negative")
    takes = {*kind.get("takes", []), *args.takes}
    for name in takes:
        if name == "whole" or not re.fullmatch(r"[a-z][a-z0-9-]*", name):  # `blocked_by` has its own names beside these
            raise Refused(f"a job can't take {name!r}: use a name of small letters, digits and -, other than whole")
    reclaim = None
    if args.reclaim:
        try:
            reclaim = json.loads(Path(args.reclaim[1:]).read_text(encoding="utf-8-sig") if args.reclaim[0] == "@" else args.reclaim)
        except OSError as error:
            raise Refused(f"can't read the --reclaim file: {error}")
        except ValueError:
            pass
        if not (isinstance(reclaim, list) and reclaim and all(isinstance(part, str) for part in reclaim)):
            raise Refused("--reclaim takes a command as a JSON list of strings, or @<file> with that list")
    elif kind.get("staysOpen"):
        raise Refused(f"a job of kind {args.kind} needs --reclaim: the command that closes it early, for a job that needs its memory")
    return {
        "kind": args.kind,
        "item": args.item,
        "takes": sorted(takes),
        "whole": kind.get("whole", False),
        "memoryMiB": kind.get("memoryMiB", 0) if args.memory_mib is None else args.memory_mib,
        "gpuMiB": kind.get("gpuMiB", 0) if args.gpu_mib is None else args.gpu_mib,
        "reclaim": reclaim,
        "folder": os.getcwd(),
        "session": session_of(args),
        "runner": me(),
        "parent": None,
        # a job of `begin` has no command of its own
        "command": " ".join(args.command)[:200] if args.do == "run" else f"in process {args.process}",
        "begun": args.do == "begin",
    }


def place_inside(job: dict, now: dict, parents: list[int]) -> None:
    """Note the job this command already runs in, and refuse what could wait for itself. `parents` are the
    processes above it: a script can forget to set COMPUTER_JOB after `begin`."""
    named = os.environ.get("COMPUTER_JOB")
    running = [j for j in now["jobs"] if alive(j["runner"])]
    outer = next((j for j in running if str(j["ticket"]) == named), None)
    if outer is None:
        around = next((j for pid in parents for j in reversed(running) if j.get("begun") and j["runner"]["pid"] == pid), None)  # the innermost
        if around and not named:  # it may be older than that turn and have nothing to do with it: only the caller knows
            raise Refused(
                f"process {around['runner']['pid']}, which started this, has the turn of a {around['kind']} job, so this could wait for itself: "
                f"set COMPUTER_JOB={around['ticket']} if it is part of that job, else COMPUTER_JOB=0"
            )
        return
    job["parent"] = outer["ticket"]
    lends = lender(job, now)
    held = {name for j in ancestors(job, now) for name in j["takes"]}
    # a job that holds one thing never waits for a second, so no two jobs can wait for each other
    if (job["whole"] and not outer["whole"]) or (held and not set(job["takes"]) <= held) or (lends and any(job[k] > lends[k] for k in ("memoryMiB", "gpuMiB"))):
        raise Refused(f"a job of kind {job['kind']} inside one of kind {outer['kind']} would wait for itself: start it after, or give the outer job what both need")


def check_fits(job: dict, conf: dict, mem: tuple[int, ...] | None, gpu: tuple[int, ...] | None) -> None:
    """Refuse a job that would wait for ever, and hold up those behind it."""
    for need, measured, label in ((job["memoryMiB"], mem, "memory"), (job["gpuMiB"], gpu, "GPU memory")):
        if need and measured and need > measured[0] - conf["marginMiB"]:
            raise Refused(f"{need} MiB of {label} never fits: this computer has {measured[0]}, less {conf['marginMiB']} kept free")


def drop(ticket: int) -> dict | None:
    """Take a job out of the state, waiting or running. Returns the one that ran."""
    with state() as now:
        ran = next((j for j in now["jobs"] if j["ticket"] == ticket), None)
        if ran:
            now["ended"] = time.time()
        for name in ("queue", "jobs"):
            now[name] = [t for t in now[name] if t["ticket"] != ticket]
    return ran


def wait_turn(job: dict, limit: float | None, runner: dict) -> dict:
    """Wait until the job can start, and note it as running in the process `runner`. Until then it is this
    command's, so a wait that is cut off leaves nothing."""
    until = None if limit is None else time.time() + limit * 60

    def around(mine: dict, now: dict) -> tuple[bool, bool]:
        """Whether another job has the whole computer, and whether this one runs inside a job."""
        outer = ancestors(mine, now)
        return any(j["whole"] for j in now["jobs"] if j not in outer), bool(outer)

    parents = [pid for pid, _ in above()]
    with state() as now:
        place_inside(job, now, parents)
        queued = {**job, "ticket": ticket(now), "process": runner}  # whose job it will be: while it waits, `runner` is this command
        now["queue"].append(queued)
        timed, inside = around(queued, now)
    job["ticket"] = queued["ticket"]  # only now that it is written: until then another job could get this number
    told, why, playing, looked, gpu, gpu_read = None, {}, False, time.time(), None, False
    while True:
        conf, mem = config(), memory()
        opened = [] if inside else open_programs(conf)
        # reading the GPU could skew the timings of a job that has the computer to itself, and take frames from a player
        if timed or not conf["watchGpu"]:
            gpu, gpu_read = None, False
        elif not gpu_read or not any(each["holds"] == "jobs" for each in opened):
            gpu, gpu_read = gpu_state(), True
        look = Look(mem, gpu, opened)
        check_fits(job, conf, mem, gpu)
        with state() as now:
            sweep(now, conf)
            queued = next((t for t in now["queue"] if t["ticket"] == job["ticket"]), None)
            if queued is None:
                raise Refused(f"{job['item']} was released, or its session ended, while its {job['kind']} waited")
            own = next((j for j in reversed(now["jobs"]) if j["runner"] == runner), None)  # the innermost
            if own and own["ticket"] != queued.get("parent"):
                raise Refused(f"process {runner['pid']} already has a {own['kind']} job, so this one could wait for itself: `end` that first, or set COMPUTER_JOB={own['ticket']} for what runs inside it")
            if not alive(runner):
                raise Refused(f"process {runner['pid']} ended while its {job['kind']} waited")
            was_timed, was_inside = timed, inside
            timed, inside = around(queued, now)
            if was_timed and not timed or was_inside and not inside:
                continue  # it ended: look again, now also at what was left out
            if until and playing:
                until += time.time() - looked  # a person may play for hours, which is no reason to give up
            looked, playing = time.time(), any(each["holds"] == "jobs" for each in look.open)
            why = reasons(queued, now, conf, look)
            # before others are asked to close, and also when it could start by now but too late
            if until is not None and time.time() >= until and (why or told):
                raise GaveUp(f"{job['kind']} did not start within {limit:g} minutes: {'; '.join(why.values()) or told}")
            if not why:
                # what waited, as another session may have taken it over
                started_job = {**queued, "since": time.time(), "runner": runner}
                now["queue"].remove(queued)
                now["jobs"].append(started_job)
                return started_job
            stale = claim_stale(now, conf)
            asked = [] if stale else to_ask(queued, now, why)  # whoever is asked counts as closing from now on, and ending those can take minutes
        text = "; ".join(why.values())
        end_jobs(stale)
        together(lambda other: ask_to_close(other, "needed"), asked)
        if text != told:
            say(f"{job['kind']} waits: {text}")
            told = text
        time.sleep(POLL if until is None else min(POLL, max(0, until - time.time())))


def wait_limit(args: argparse.Namespace, conf: dict) -> float | None:
    return conf["kinds"][args.kind].get("waitMinutes") if args.wait_minutes is None else args.wait_minutes


def run(args: argparse.Namespace) -> int:
    conf = config()
    job = make_job(args, conf)
    if not (program := shutil.which(args.command[0])):
        raise Refused(f"found no program {args.command[0]!r}")
    if WINDOWS and "windowsapps" in program.lower():
        say(f"{program} is a Microsoft Store app: if it fails, what it started can live on. Better give the full path of a program that isn't one, for Python its `sys.executable`")
    try:
        job = wait_turn(job, wait_limit(args, conf), me())
        return start(job, [program, *args.command[1:]], args)
    finally:
        if "ticket" in job:
            drop(job["ticket"])


def begin(args: argparse.Namespace) -> None:
    """Take a job's turn for a process that already runs and does the work itself."""
    conf = config()
    runner = me(args.process)
    if args.process < 1 or not alive(runner):
        raise Refused(f"process {args.process} is not running: name the one that does the work")
    job = make_job(args, conf)
    try:
        wait_turn(job, wait_limit(args, conf), runner)
        print(job["ticket"], flush=True)
    except BaseException:  # nobody else would know its ticket
        if "ticket" in job:
            drop(job["ticket"])
        raise


def end(number: int, only: str | None) -> None:
    """End a job that `begin` started, or give back one thing that a running job took. Harmless when repeated."""
    with state() as now:
        job = next((j for j in now["jobs"] if j["ticket"] == number), None)
        if job and only is not None:
            if only not in job["takes"]:
                say(f"job {number} doesn't hold {only!r}, so nothing was given back. It holds {', '.join(job['takes']) or 'nothing by name'}")
            job["takes"] = [name for name in job["takes"] if name != only]
    if not job or only is not None:
        return
    if not job.get("begun"):
        raise Refused(f"job {number} is a command of `run`: it ends with that")
    if ran := drop(number):  # else another `end` was faster
        note(ran, None)


# Off Windows, the command's process waits for a byte before it becomes the command: if the runner dies
# before it has written down which process that is, the command never starts.
HOLD = "import os, sys; fd = int(sys.argv[1]); go = os.read(fd, 1); os.close(fd); go and os.execv(sys.argv[2], sys.argv[2:])"


def launch(command: list[str], env: dict, record) -> subprocess.Popen:
    """Start the command and tell `record` its process before anything can be lost."""
    if WINDOWS:  # `bind_children` already ends it with this process
        child = subprocess.Popen(command, env=env)
        record(child)
        return child
    held, go = os.pipe()
    try:
        child = subprocess.Popen([sys.executable, "-IS", "-c", HOLD, str(held), *command], env=env, start_new_session=True, pass_fds=[held])
        record(child)
        os.write(go, b"1")
        return child
    finally:
        os.close(held)
        os.close(go)


def start(job: dict, command: list[str], args: argparse.Namespace) -> int:
    bind_children(True)
    command_process = None

    def end_all() -> None:
        """The command and what it started, also jobs inside it, which lead process groups of their own."""
        with state() as now:
            inside = [j["child"] for j in now["jobs"] if j.get("child") and any(a["ticket"] == job["ticket"] for a in ancestors(j, now))]
        end_children([command_process, *inside])

    def stop(*_):
        raise SystemExit(130)

    def record(process: subprocess.Popen) -> None:
        nonlocal command_process
        command_process = {"pid": process.pid, "started": started(process.pid, ended=True), "outside": WINDOWS and outside(process.pid)}
        with state() as now:
            for entry in now["jobs"]:
                if entry["ticket"] == job["ticket"]:
                    entry["child"] = command_process

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    try:
        child = launch(command, {**os.environ, "COMPUTER_JOB": str(job["ticket"])}, record)  # kept, as that keeps its id
        code = child.wait(args.minutes and args.minutes * 60)
    except subprocess.TimeoutExpired:
        say(f"{job['kind']} had not ended after {args.minutes:g} minutes, so it was ended")
        code = TOO_LONG
    except BaseException:  # nobody else would know of it
        if command_process:
            end_all()
        raise
    if code == 0:
        bind_children(False)
    else:  # it failed, crashed or was killed, which look alike on Windows: what it started has no owner
        end_all()
    if args.alone and idle_minutes() is None:
        say("whether someone used this computer during the job could not be told")
    disturbed = note(job, code)
    if args.alone and disturbed and code == 0:
        return NOT_ALONE
    return 128 - code if code < 0 else code  # as a shell reports a signal


def note(job: dict, code: int | None) -> bool:
    """Log a job that ended. Returns whether someone used the computer while it had all of it."""
    idle = idle_minutes()
    disturbed = job["whole"] and idle is not None and idle * 60 < time.time() - job["since"]
    if disturbed:
        say("someone used this computer during the job, so its timings may be off")
    line = {k: job.get(k) for k in ("kind", "item", "memoryMiB", "gpuMiB", "command")}
    line |= {"started": round(job["since"]), "seconds": round(time.time() - job["since"], 1), "exit": code}
    with contextlib.suppress(OSError), open(LOG, "a", encoding="utf-8") as log:
        log.write(json.dumps(line) + "\n")
    return disturbed


# --- setup and status --------------------------------------------------------------------------------


def status(as_json: bool) -> None:
    conf = config()
    here = person_is_here(conf)
    with state() as now:
        sweep(now, conf)
        stale = claim_stale(now, conf)
    if stale:
        end_jobs(stale)
        with state() as now:
            sweep(now, conf)
    mem, gpu, look = memory(), gpu_state(), open_programs(conf)
    if as_json:
        print(json.dumps({**now, "personIsHere": here, "open": look, "memoryMiB": mem, "gpuMiB": gpu and gpu[:2], "gpuBusyPercent": gpu and gpu[2], "types": conf["types"]}, indent=1))
        return
    idle = idle_minutes()
    print(f"In use by the person: {'yes' if here else 'no'}" + (f" (last input {idle:.0f} min ago)" if idle is not None else " (idle time unknown)"))
    print(f"Memory: {mem[1]} of {mem[0]} MiB free" + (f"; GPU memory: {gpu[1]} of {gpu[0]} MiB free" if gpu else "; no NVIDIA GPU found"))
    for each in look:
        print(f"open: {each['program']} ({each['pid']}), which holds {'every new job' if each['holds'] == 'jobs' else 'measurements'} back")
    for name in conf["types"]:
        holders = [p["item"] + (" (session gone)" if "sessionGoneSince" in p else "") for p in now["places"] if name in p["needs"]]
        print(f"{name}: {len(holders)} of {places_of(conf, name, here)} places held" + (f" by {', '.join(holders)}" if holders else ""))
    for t in now["waiting"]:
        print(f"waiting: {t['item']} for {', '.join(t['needs']) or 'its job to close'}")
    for j in now["jobs"]:
        print(f"running: {j['kind']} {j['item'] or ''} for {(time.time() - j['since']) / 60:.0f} min: {j['command']}")
    for j in now["queue"]:
        print(f"queued: {j['kind']} {j['item'] or ''}: {j['command']}")


def nobody_here(minutes: float | None = None) -> bool:
    """No person uses the computer, and no session holds a place, waits for one, or runs or queues a job, or did
    until a moment ago: one between two jobs is still at work."""
    conf = config()
    if minutes is not None:
        conf["inUseMinutes"] = minutes
    with state() as now:
        sweep(now, conf)
    recent = time.time() - now["ended"] < conf["inUseMinutes"] * 60
    return not (recent or person_is_here(conf) or open_programs(conf) or any(now[each] for each in ("places", "waiting", "jobs", "queue")))


def settings(types: list[str], programs: dict[str, dict], gpu: tuple[int, int, int | None] | None) -> dict:
    """What setup writes: the settings there are, with what was measured and asked for added."""
    before = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    conf = {**{k: v for k, v in DEFAULTS.items() if k not in ("kinds", "watchGpu")}, **before, "version": VERSION}
    if gpu:
        conf.setdefault("watchGpu", True)
    if gpu and not before:
        conf["types"] = {"gpu": {"inUse": 1, "away": 2 if gpu[0] >= 24000 else 1}}
    for each in types:
        found = re.fullmatch(r"([a-z][a-z0-9-]*)=(\d+)/(\d+)", each)
        if not found:
            raise Refused(f"{each!r}: write --type name=<places while in use>/<places otherwise>, such as gpu=1/2")
        conf["types"] = {**conf["types"], found[1]: {"inUse": int(found[2]), "away": int(found[3])}}
    conf["programs"] = {**conf["programs"], **programs}
    return conf


# Git Bash starts a program in a process whose own parent has often ended, so it looks up the outermost shell
SHIM = """#!/bin/sh
if [ -r /proc/$$/winpid ]; then
  shell=$$
  while up=$(cat "/proc/$shell/ppid" 2>/dev/null) && [ "$up" -gt 1 ]; do shell=$up; done
  COMPUTER_SHELL=$(cat "/proc/$shell/winpid") && export COMPUTER_SHELL
fi
exec "{python}" "$(dirname "$0")/computer.py" "$@"
"""


def programs_named(named: list[str], holds: str) -> dict[str, dict]:
    found = {}
    for each in named:
        name, _, unless = each.partition("=")
        if not name or not unless:
            raise Refused(f"{each!r}: write <program name>=<argument that a script starts it with>, such as MyGame*=-unattended")
        found[name] = {"unless": unless, "holds": holds}
    return found


def setup(yes: bool, types: list[str], programs: dict[str, dict]) -> None:
    mem, gpu, disk = memory(), gpu_state(), shutil.disk_usage(Path.home())
    conf = settings(types, programs, gpu)
    print(f"Memory a program can use (RAM plus page file): {mem[0]} MiB")
    print(f"GPU memory: {gpu[0]} MiB" if gpu else "GPU: no NVIDIA GPU found")
    print(f"Free disk where the home folder is: {disk.free >> 30} GiB")
    if WINDOWS and gpu and mem[0] < 100_000:
        print("Advice: with less than about 100 GB in all, jobs wait for memory. A larger page file, which the person sets, fixes it.")
    print("Places by type, while the person uses the computer / otherwise:")
    for name, each in conf["types"].items():
        print(f"  {name}: {each['inUse']} / {each['away']}")
    if not conf["types"]:
        print("  none; add one with --type")
    print("Programs that a person uses, and what waits while one is open:")
    for name, rule in conf["programs"].items():
        print(f"  {name} without {rule['unless']}: {'every new job' if rule['holds'] == 'jobs' else 'measurements'}")
    if not conf["programs"]:
        print("  none; add one with --game or --editor")
    if not yes:
        print("\nNothing was written. Show the person these numbers, change them with the options of setup, then run again with --yes.")
        return
    installed, shim = HOME / "computer.py", HOME / "computer"
    with state() as now:  # no other command is between reading and writing while the program changes
        if Path(__file__).resolve() != installed.resolve():
            theirs = installed.exists() and re.search(r"^VERSION = (\d+)", installed.read_text(encoding="utf-8"), re.M)
            if theirs and int(theirs[1]) > VERSION:
                raise Refused(f"{installed} is version {theirs[1]}, newer than this copy ({VERSION}): update the plugin")
            if theirs and int(theirs[1]) < 3 and (now["queue"] or now["waiting"] or now["jobs"]):
                raise Refused("a command of version 2 still runs or waits, and doesn't know about scripts that begin a job: start none, and run setup again once `computer status` shows none")
            replace(installed, Path(__file__).read_text(encoding="utf-8"))
        # the interpreter by its full path: `python` in another shell can be a different version
        replace(HOME / "computer.cmd", f'@"{sys.executable}" "%~dp0computer.py" %*\r\n')
        replace(shim, SHIM.format(python=Path(sys.executable).as_posix()))
        shim.chmod(0o755)
        replace(CONFIG, json.dumps(settings(types, programs, gpu), indent=2) + "\n")
    print(f"\nInstalled: {shim} (in PowerShell or cmd: {HOME / 'computer.cmd'}). Settings: {CONFIG}")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="computer", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=str(VERSION))
    commands = parser.add_subparsers(dest="do", required=True)
    each = commands.add_parser("setup")
    each.add_argument("--yes", action="store_true", help="write the settings and install the command")
    each.add_argument("--type", action="append", default=[], metavar="NAME=IN_USE/AWAY")
    each.add_argument("--game", action="append", default=[], metavar="PROGRAM=ARGUMENT", help="a person's game: no job starts while it is open, unless it was started with the argument, as scripts do; `*` in the name stands for anything")
    each.add_argument("--editor", action="append", default=[], metavar="PROGRAM=ARGUMENT", help="the same for a program that only a measurement waits for")
    commands.add_parser("status").add_argument("--json", action="store_true")
    commands.add_parser("idle").add_argument("--minutes", type=float, help="how long nobody must have used it (default: the setting inUseMinutes)")
    for name in ("gate", "release"):
        each = commands.add_parser(name)
        each.add_argument("item", help="<project>/<item number>")
        if name == "gate":
            each.add_argument("--needs", required=True, help="the queue item's needs, separated by commas")
            each.add_argument("--session-pid", type=int, help="the process whose life the places follow (default: the agent session above)")
    for name in ("run", "begin"):
        each = commands.add_parser(name)
        each.add_argument("--kind", required=True)
        each.add_argument("--item", help="<project>/<item number>, when the job belongs to one")
        each.add_argument("--memory-mib", type=int, help="its peak, when it differs from the kind's")
        each.add_argument("--gpu-mib", type=int, help="its peak, when it differs from the kind's")
        each.add_argument("--takes", action="append", default=[], metavar="NAME", help="something that only one job has at a time, beside what the kind takes: `compiler`, or any name that your jobs agree on, such as `desktop`: small letters, digits and -, a letter first, and not `whole`")
        each.add_argument("--reclaim", help="for a job that can close early: a command, as a JSON list or @<file with that list>, that closes it if it is unused and exits 0 if so")
        each.add_argument("--session-pid", type=int)
        each.add_argument("--wait-minutes", type=float, help=f"give up, with exit code {GAVE_UP}, if it could not start by then")
        if name == "begin":
            each.add_argument("--process", type=int, required=True, help="the running process that does the work: the job ends with it, or with `end`")
            continue
        each.add_argument("--minutes", type=float, help=f"end the command if it runs longer than this, with exit code {TOO_LONG}; the wait to start does not count")
        each.add_argument("--alone", action="store_true", help=f"exit with {NOT_ALONE} if someone used the computer while it ran, for a job with the whole computer")
        each.add_argument("command", nargs=argparse.REMAINDER)
    each = commands.add_parser("end")
    each.add_argument("ticket", type=int, help="what `begin` printed")
    each.add_argument("--only", metavar="NAME", help="give back just this one thing that it takes, such as `compiler`, and go on")
    args = parser.parse_args(argv)
    try:
        if getattr(args, "item", None) and not ITEM.match(args.item):
            raise Refused(f"{args.item!r}: name an item as <project>/<number>, so two projects' items never mix")
        if args.do != "setup" and Path(__file__).resolve() != (HOME / "computer.py").resolve() and CONFIG.exists():
            raise Refused(f"use the installed copy, which every project here shares: {HOME / 'computer'}")
        if args.do == "setup":
            setup(args.yes, args.type, {**programs_named(args.game, "jobs"), **programs_named(args.editor, "measure")})
        elif args.do == "status":
            status(args.json)
        elif args.do == "idle":
            return 0 if nobody_here(args.minutes) else GAVE_UP
        elif args.do == "gate":
            gate(args.item, [n.strip() for n in args.needs.split(",") if n.strip()], session_of(args))
        elif args.do == "release":
            release(args.item)
        elif args.do == "begin":
            begin(args)
        elif args.do == "end":
            end(args.ticket, args.only)
        else:
            args.command = args.command[1:] if args.command[:1] == ["--"] else args.command
            if not args.command:
                raise Refused("run needs a command after --")
            return run(args)
        return 0
    except Refused as error:
        say(str(error))
        return error.code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
