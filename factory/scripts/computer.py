#!/usr/bin/env python3
"""Share one computer's scarce resources among many agent sessions, runners and projects.

    computer setup [--yes] [--type gpu=1/2 ...]   measure this computer and install the command
    computer status [--json]                      places, waiting items and running jobs
    computer gate <project>/<item> --needs gpu    wait until every needed place is free, take them all
    computer release <project>/<item>             give the places back and end the item's editor
    computer run --kind <kind> -- <command...>    run one job once memory, GPU and compiler allow it

An item holds a *place* for as long as its work lasts; a *job* is one command that lasts minutes.
Everything is decided under one lock from one state file, by the commands that wait. There is no
service: a waiting command looks again every few seconds, and any command cleans up after dead ones.

One copy per user account is installed in ~/.factory-computer (COMPUTER_HOME overrides it), beside
computer.json, which holds what is true of this computer. Python 3.9 or later, standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

VERSION = 1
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
ITEM = re.compile(r"^[\w.-]+/[\w.-]+$")

DEFAULTS = {
    "version": VERSION,
    # an item's places by type: how many while the person uses the computer, and otherwise
    "types": {},
    "inUseMinutes": 10,
    "graceMinutes": 30,
    "marginMiB": 2048,
    # whether setup could read the GPU's memory: then a job that needs some waits when it can't be read
    "watchGpu": False,
    # what one job of each kind takes at its peak. `takes` names things only one job has at a time.
    "kinds": {
        "compile": {"takes": ["compiler"]},
        "package": {"takes": ["compiler", "packager"]},
        "headless": {"memoryMiB": 4608},
        "picture": {"memoryMiB": 12288, "gpuMiB": 10240},
        "editor": {"memoryMiB": 16384, "gpuMiB": 6144},
        "measure": {"whole": True},
        "other": {},
    },
}


class Refused(Exception):
    """A call that can never succeed as it stands; the message says what to change."""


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

    def started(pid: int) -> int | None:
        """When the process started, so a reused id is not taken for it; None when it is gone."""
        handle = k32.OpenProcess(0x101000, False, pid)  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            if k32.WaitForSingleObject(handle, 0) == 0:  # ended, though a handle keeps its entry
                return None
            made, *rest = times = [w.FILETIME() for _ in range(4)]
            if not k32.GetProcessTimes(handle, *map(ctypes.byref, times)):
                return None
            return (made.dwHighDateTime << 32) | made.dwLowDateTime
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

    def memory() -> tuple[int, int]:
        """Commit memory (RAM plus page file), which a program needs to start: MiB in all, and free."""
        status = _Memory()
        status.length = ctypes.sizeof(_Memory)
        k32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.commit >> 20, status.commitFree >> 20

    def idle_minutes() -> float | None:
        """Minutes since the last key or mouse input. An agent's input counts as the person's."""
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

    def end_tree(pid: int) -> None:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)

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

    def _stat(pid: int) -> list[str] | None:
        try:
            text = Path(f"/proc/{pid}/stat").read_text()
        except OSError:
            return None
        name = text[text.index("(") + 1 : text.rindex(")")]
        return [name, *text[text.rindex(")") + 2 :].split()]

    def started(pid: int) -> int | None:
        if Path("/proc/self/stat").exists():
            stat = _stat(pid)
            return None if stat is None or stat[1] == "Z" else int(stat[20])
        shown = ["ps", "-o", "stat=,lstart=", "-p", str(pid)]
        found = subprocess.run(shown, env={**os.environ, "LC_ALL": "C"}, capture_output=True, text=True).stdout.split(None, 1)
        if not found or found[0].startswith("Z"):
            return None
        return int(time.mktime(time.strptime(found[1].strip(), "%a %b %d %H:%M:%S %Y")))

    def processes() -> dict[int, tuple[int, str]]:
        listing = subprocess.run(["ps", "-axo", "pid=,ppid=,comm="], capture_output=True, text=True).stdout
        rows = (line.split(None, 2) for line in listing.splitlines())
        return {int(row[0]): (int(row[1]), os.path.basename(row[2])) for row in rows if len(row) == 3}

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

    def end_tree(pid: int) -> None:
        """End the process group a job's command leads, also what is left of it once the command is gone."""
        for end in (os.killpg, os.kill):
            with contextlib.suppress(OSError):
                end(pid, signal.SIGKILL)

    @contextlib.contextmanager
    def locked_file(handle):
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def gpu_memory() -> tuple[int, int] | None:
    """The first NVIDIA GPU's memory: MiB in all, and free; None without one."""
    if fake := os.environ.get("COMPUTER_FAKE_GPU"):  # total,free: for tests
        total, _, free = fake.partition(",")
        return (int(total), int(free)) if free else None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--id=0", "--query-gpu=memory.total,memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=30,
        )
        total, free = out.stdout.strip().split(",")
        return int(total), int(free)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def me(pid: int | None = None) -> dict:
    pid = pid or os.getpid()
    return {"pid": pid, "started": started(pid)}


def alive(process: dict | None) -> bool:
    return bool(process) and process["started"] is not None and started(process["pid"]) == process["started"]


def session_above(pid: int | None = None) -> dict | None:
    """The agent session this command runs in: the nearest ancestor that is one."""
    table = processes()
    pid, seen = pid or os.getpid(), set()
    while pid in table and pid not in seen:
        seen.add(pid)
        parent, name = table[pid]
        if name.lower().removesuffix(".exe") in SESSIONS:
            return me(pid)
        pid = parent
    return None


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
    return conf


@contextlib.contextmanager
def state():
    """The state, held by this process alone and written back if the block changed it."""
    HOME.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a+b") as handle, locked_file(handle):
        text = STATE.read_text(encoding="utf-8") if STATE.exists() else ""
        # places: items that hold them. waiting: items at the gate. jobs: running. queue: jobs that wait.
        # outside: memory that programs other than jobs used, when last no job of that memory ran.
        try:
            now = json.loads(text) if text else {"next": 1, "places": [], "waiting": [], "jobs": [], "queue": [], "outside": {}}
        except ValueError:
            raise Refused(f"{STATE} is damaged: once nothing listed in it runs, delete it") from None
        yield now
        after = json.dumps(now, indent=1)
        if after != text:
            replace(STATE, after)


def replace(path: Path, text: str) -> None:
    """Write a whole file at once, so a reader never sees half of it."""
    fresh = path.with_name(path.name + ".new")
    fresh.write_bytes(text.encode())
    os.replace(fresh, path)


def ticket(now: dict) -> int:
    now["next"] += 1
    return now["next"] - 1


def lost(entry: dict, who: str, grace: float) -> bool:
    """Whether the process `entry[who]` names has been gone for the grace time."""
    if alive(entry[who]):
        entry.pop("goneSince", None)
        return False
    return time.time() - entry.setdefault("goneSince", time.time()) >= grace * 60


def sweep(now: dict, conf: dict) -> None:
    """Drop what dead processes left."""
    grace = conf["graceMinutes"]
    now["places"] = [p for p in now["places"] if not lost(p, "session", grace)]
    # a gate command that was cut off keeps its turn for a while, for the session to ask again
    now["waiting"] = [t for t in now["waiting"] if not lost(t, "waiter", grace)]
    now["queue"] = [t for t in now["queue"] if alive(t["runner"])]
    running = []
    for job in now["jobs"]:
        if alive(job["runner"]):
            running.append(job)
            continue
        child = job.get("child")
        if child and started(child["pid"]) in (None, child["started"]):  # the id is still the command's own
            end_tree(child["pid"])
            if alive(child):
                running.append(job)  # it still holds what it took: look again next time
    now["jobs"] = running


def claim_stale(now: dict, conf: dict) -> list[dict]:
    """Jobs to close whose session is gone. The caller must end them: others leave them alone for a while."""
    stale = [
        j for j in now["jobs"]
        if j["reclaim"] and j["session"] and lost(j, "session", conf["graceMinutes"]) and time.time() - j.get("ending", 0) > 300
    ]
    for job in stale:
        job["ending"] = time.time()
    return stale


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
    # a cut-off command keeps its turn while its session lives, which may ask again
    ahead = [t for t in now["waiting"] if t["ticket"] < mine["ticket"] and (alive(t["waiter"]) or alive(t["session"]))]
    ahead = [t["item"] for t in ahead if not set(t["needs"]).isdisjoint(mine["needs"])]
    full = [t for t in mine["needs"] if sum(t in p["needs"] for p in now["places"]) >= places_of(conf, t, here)]
    why = []
    if full:
        holders = [p["item"] for p in now["places"] if not set(p["needs"]).isdisjoint(full)]
        why.append(f"{', '.join(full)} held by {', '.join(holders) or 'nobody'}")
    if ahead:
        why.append(f"ahead of it: {', '.join(ahead)}")
    return "; ".join(why)


def gate(item: str, needs: list[str], session: dict | None) -> None:
    conf = config()
    names = limited(needs, conf)
    if not names:
        print(f"{item} needs no place: go ahead")
        return
    if session is None:
        raise Refused("found no agent session above this command: pass --session-pid with the process that does the work")
    if not alive(session):
        raise Refused(f"process {session['pid']} is not running: a place belongs to a live session")
    told = None
    with state() as now:
        held = next((p for p in now["places"] if p["item"] == item), None)
        if held and set(names) <= set(held["needs"]):
            held["session"] = session  # the session came back, or a new one took the item over
            held.pop("goneSince", None)
            print(f"{item} already holds {', '.join(held['needs'])}: go ahead")
            return
        # needing more, it gives everything back first, so two items can never each hold what the other needs
        now["places"] = [p for p in now["places"] if p["item"] != item]
        turn = next((t for t in now["waiting"] if t["item"] == item), None)
        if turn and turn["needs"] == names:
            turn.pop("goneSince", None)
            turn.update(waiter=me(), session=session)
        else:
            now["waiting"] = [t for t in now["waiting"] if t["item"] != item]
            turn = {"item": item, "needs": names, "ticket": ticket(now), "session": session, "waiter": me()}
            now["waiting"].append(turn)
    while True:
        conf = config()
        here = person_is_here(conf)
        with state() as now:
            sweep(now, conf)
            # only its own command gives an item its places, so none goes to a command that can't hear it
            mine = next((t for t in now["waiting"] if t["ticket"] == turn["ticket"] and t["waiter"] == me()), None)
            if mine is None:
                raise Refused(f"{item} was released, or another command took over its turn")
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
    end_jobs(jobs, "released")
    print(f"{item} {'gave its places back' if held or jobs else 'held nothing'}")


# --- jobs ------------------------------------------------------------------------------------------


def ask_to_close(job: dict, reason: str) -> bool:
    """Run the job's own command for closing early. It decides: 0 means it closed or will now."""
    try:
        done = subprocess.run(job["reclaim"], cwd=job["folder"], env={**os.environ, "COMPUTER_RECLAIM": reason}, capture_output=True, timeout=180)
        return done.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def end_jobs(jobs: list[dict], reason: str = "session-gone") -> None:
    """End jobs nobody owns any more: ask first, so they can save, then end what is left."""
    for job in jobs:
        ask_to_close(job, reason)
        until = time.time() + CLOSE_WAIT
        while alive(job["runner"]) and time.time() < until:
            time.sleep(min(1, CLOSE_WAIT))
        if alive(job["runner"]):
            say(f"{job['kind']} of {job['item'] or 'no item'} did not close when asked, so it was ended")
            os.kill(job["runner"]["pid"], signal.SIGTERM)


def room(key: str, now: dict, measured: tuple[int, int], margin: int) -> int:
    """MiB a new job can have. Two limits hold at once: every running job at its peak, beside what other
    programs use, must fit; and what is free now must cover the new job and those too young to have
    taken theirs."""
    total, free = measured
    reserved = [(j[key], j["since"]) for j in now["jobs"] if j[key]]
    if not reserved:
        now["outside"][key] = total - free
    young = sum(size for size, since in reserved if time.time() - since < WARM_UP)
    return min(total - now["outside"].get(key, 0) - sum(size for size, _ in reserved), free - young) - margin


def blocked_by(job: dict, now: dict, conf: dict, mem: tuple[int, int], gpu: tuple[int, int] | None) -> dict[str, str]:
    """What keeps `job` from starting, by the thing it lacks."""
    why = {}
    running = now["jobs"]
    if job["whole"] and running:
        why["whole"] = "other jobs run: " + ", ".join(j["kind"] for j in running)
    if any(j["whole"] for j in running):
        why["whole"] = "a job has the whole computer"
    for name in job["takes"]:
        if any(name in j["takes"] for j in running):
            why[name] = f"another job has the {name}"
    for key, measured, label in (("memoryMiB", mem, "memory"), ("gpuMiB", gpu, "GPU memory")):
        if not job[key] or key == "gpuMiB" and not conf["watchGpu"]:
            continue
        if not measured:
            why[key] = f"the {label} could not be read"
        elif job[key] > (left := room(key, now, measured, conf["marginMiB"])):
            why[key] = f"needs {job[key]} MiB of {label} and {max(left, 0)} is left"
    return why


def uses(job: dict) -> set[str]:
    return {"whole", *job["takes"], *(k for k in ("memoryMiB", "gpuMiB") if job[k])}


def reasons(job: dict, now: dict, conf: dict, mem, gpu) -> dict[str, str]:
    """`blocked_by`, or an earlier waiting job that this one would hold up by going first."""
    for other in sorted(now["queue"], key=lambda t: t["ticket"]):
        if other["ticket"] >= job["ticket"]:
            break
        lacks = {"whole"} if other["whole"] else set(blocked_by(other, now, conf, mem, gpu)) or uses(other) - {"whole"}
        if lacks & uses(job) or job["whole"]:
            return {"turn": f"an earlier {other['kind']} job waits first"}
    return blocked_by(job, now, conf, mem, gpu)


def to_ask(now: dict, why: dict[str, str]) -> list[dict]:
    """Jobs that can close early and hold what a waiting job lacks: all of them for the whole computer,
    else one at a time, so no more closes than is needed."""
    can = [j for j in now["jobs"] if j["reclaim"] and time.time() - j.get("asked", 0) > ASK_AGAIN]
    asked = can if "whole" in why else [j for j in can if any(j[k] for k in ("memoryMiB", "gpuMiB") if k in why)][:1]
    for job in asked:
        job["asked"] = time.time()
    return asked


def make_job(args: argparse.Namespace, conf: dict) -> dict:
    kinds = conf["kinds"]
    if args.kind not in kinds:
        raise Refused(f"no kind {args.kind!r}: use one of {', '.join(kinds)}, or add it to {CONFIG}")
    kind = kinds[args.kind]
    if min(args.memory_mib or 0, args.gpu_mib or 0) < 0:
        raise Refused("memory can't be negative")
    reclaim = None
    if args.reclaim:
        with contextlib.suppress(ValueError):
            reclaim = json.loads(args.reclaim)
        if not (isinstance(reclaim, list) and reclaim and all(isinstance(part, str) for part in reclaim)):
            raise Refused("--reclaim takes a command as a JSON list of strings")
    return {
        "kind": args.kind,
        "item": args.item,
        "takes": kind.get("takes", []),
        "whole": kind.get("whole", False),
        "memoryMiB": kind.get("memoryMiB", 0) if args.memory_mib is None else args.memory_mib,
        "gpuMiB": kind.get("gpuMiB", 0) if args.gpu_mib is None else args.gpu_mib,
        "reclaim": reclaim,
        "folder": os.getcwd(),
        "session": me(args.session_pid) if args.session_pid else session_above(),
        "runner": me(),
        "command": " ".join(args.command)[:200],
    }


def outer_job(now: dict) -> dict | None:
    """The job this command already runs in: waiting for what that one holds would never end."""
    return next((j for j in now["jobs"] if str(j["ticket"]) == os.environ.get("COMPUTER_JOB") and alive(j["runner"])), None)


def run_inside(job: dict, command: list[str]) -> int | None:
    """Run it within the job around it, which must hold what it needs; None when there is none. Jobs
    side by side in one job share what that one holds, so they take turns as jobs do elsewhere."""
    while True:
        with state() as now:
            outer = outer_job(now)
            if outer is None:
                return None
            if not outer["whole"] and (
                job["whole"] or not set(job["takes"]) <= set(outer["takes"]) or any(job[k] > outer[k] for k in ("memoryMiB", "gpuMiB"))
            ):
                raise Refused(f"a {job['kind']} job inside a {outer['kind']} job would wait for itself: start it after, or give the outer job what both need")
            beside = [j for j in outer.setdefault("inner", []) if alive(j["runner"])]
            fits = all(outer["whole"] or job[k] + sum(j[k] for j in beside) <= outer[k] for k in ("memoryMiB", "gpuMiB"))
            shared = any(job["whole"] or j["whole"] or set(j["takes"]) & set(job["takes"]) for j in beside)
            if fits and not shared:
                mine = {k: job[k] for k in ("runner", "whole", "takes", "memoryMiB", "gpuMiB")}
                outer["inner"] = [*beside, mine]
                break
        time.sleep(POLL)
    try:
        return subprocess.run([shutil.which(command[0]) or command[0], *command[1:]]).returncode
    finally:
        with state() as now:
            outer = outer_job(now)
            if outer:
                outer["inner"] = [j for j in outer["inner"] if j["runner"] != job["runner"]]


def run(args: argparse.Namespace) -> int:
    conf = config()
    job = make_job(args, conf)
    code = run_inside(job, args.command)
    if code is not None:
        return code
    mem, gpu = memory(), gpu_memory() if job["gpuMiB"] else None
    for need, measured, label in ((job["memoryMiB"], mem, "memory"), (job["gpuMiB"], gpu, "GPU memory")):
        if need and measured and need > measured[0] - conf["marginMiB"]:
            raise Refused(f"{need} MiB of {label} never fits: this computer has {measured[0]}, less {conf['marginMiB']} kept free")
    with state() as now:
        job["ticket"] = ticket(now)
        now["queue"].append(job)
    told = None
    try:
        while True:
            conf, mem = config(), memory()
            gpu = gpu_memory() if any(j["gpuMiB"] for j in [job, *now["queue"]]) else None
            with state() as now:
                sweep(now, conf)
                if all(t["ticket"] != job["ticket"] for t in now["queue"]):
                    raise Refused(f"{job['item']} was released while its {job['kind']} waited")
                why = reasons(job, now, conf, mem, gpu)
                if not why:
                    now["queue"] = [t for t in now["queue"] if t["ticket"] != job["ticket"]]
                    job["since"] = time.time()
                    now["jobs"].append(job)
                    break
                stale = claim_stale(now, conf)
                asked = to_ask(now, why)
            end_jobs(stale)
            for other in asked:
                ask_to_close(other, "needed")
            text = "; ".join(why.values())
            if text != told:
                say(f"{job['kind']} waits: {text}")
                told = text
            time.sleep(POLL)
        return start(job, args.command, conf)
    finally:
        with state() as now:
            for name in ("queue", "jobs"):
                now[name] = [t for t in now[name] if t["ticket"] != job["ticket"]]


def start(job: dict, command: list[str], conf: dict) -> int:
    bind_children(True)
    program = shutil.which(command[0]) or command[0]
    was_here = person_is_here(conf)
    child = None

    def stop(*_):
        if child:
            end_tree(child.pid)
        raise SystemExit(130)

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)
    child = subprocess.Popen(
        [program, *command[1:]], env={**os.environ, "COMPUTER_JOB": str(job["ticket"])}, start_new_session=not WINDOWS
    )
    try:
        with state() as now:
            for entry in now["jobs"]:
                if entry["ticket"] == job["ticket"]:
                    entry["child"] = me(child.pid)
        code = child.wait()
    except BaseException:  # nobody else would know of it
        end_tree(child.pid)
        raise
    if code < 0 or code >= 0x80000000:  # it was killed or crashed, so what it started has no owner
        end_tree(child.pid)
    else:
        bind_children(False)
    if job["whole"] and idle_minutes() is not None and (was_here or person_is_here(conf)):
        say("someone used this computer during the job, so its timings may be off")
    line = {k: job[k] for k in ("kind", "item", "memoryMiB", "gpuMiB", "command")}
    line |= {"started": round(job["since"]), "seconds": round(time.time() - job["since"], 1), "exit": code}
    with contextlib.suppress(OSError), open(LOG, "a", encoding="utf-8") as log:
        log.write(json.dumps(line) + "\n")
    return 128 - code if code < 0 else code  # as a shell reports a signal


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
    mem, gpu = memory(), gpu_memory()
    if as_json:
        print(json.dumps({**now, "personIsHere": here, "memoryMiB": mem, "gpuMiB": gpu, "types": conf["types"]}, indent=1))
        return
    idle = idle_minutes()
    print(f"In use by the person: {'yes' if here else 'no'}" + (f" (last input {idle:.0f} min ago)" if idle is not None else " (idle time unknown)"))
    print(f"Memory: {mem[1]} of {mem[0]} MiB free" + (f"; GPU memory: {gpu[1]} of {gpu[0]} MiB free" if gpu else "; no NVIDIA GPU found"))
    for name in conf["types"]:
        holders = [p["item"] + (" (session gone)" if "goneSince" in p else "") for p in now["places"] if name in p["needs"]]
        print(f"{name}: {len(holders)} of {places_of(conf, name, here)} places held" + (f" by {', '.join(holders)}" if holders else ""))
    for t in now["waiting"]:
        print(f"waiting: {t['item']} for {', '.join(t['needs'])}")
    for j in now["jobs"]:
        print(f"running: {j['kind']} {j['item'] or ''} for {(time.time() - j['since']) / 60:.0f} min: {j['command']}")
    for j in now["queue"]:
        print(f"queued: {j['kind']} {j['item'] or ''}: {j['command']}")


def setup(yes: bool, types: list[str]) -> None:
    mem, gpu, disk = memory(), gpu_memory(), shutil.disk_usage(Path.home())
    before = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    conf = {**DEFAULTS, **before, "version": VERSION, "watchGpu": bool(gpu) or before.get("watchGpu", False)}
    if gpu and not before:
        conf["types"] = {"gpu": {"inUse": 1, "away": 2 if gpu[0] >= 24000 else 1}}
    for each in types:
        found = re.fullmatch(r"([a-z][a-z0-9-]*)=(\d+)/(\d+)", each)
        if not found:
            raise Refused(f"{each!r}: write --type name=<places while in use>/<places otherwise>, such as gpu=1/2")
        conf["types"] = {**conf["types"], found[1]: {"inUse": int(found[2]), "away": int(found[3])}}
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
    if not yes:
        print("\nNothing was written. Show the person these numbers, change them with --type, then run again with --yes.")
        return
    HOME.mkdir(parents=True, exist_ok=True)
    installed = HOME / "computer.py"
    if installed.exists() and Path(__file__).resolve() != installed.resolve():
        theirs = re.search(r"^VERSION = (\d+)", installed.read_text(encoding="utf-8"), re.M)
        if theirs and int(theirs[1]) > VERSION:
            raise Refused(f"{installed} is version {theirs[1]}, newer than this copy ({VERSION}): update the plugin")
    keep = {k: v for k, v in conf.items() if k != "kinds"}
    if before.get("kinds"):
        keep["kinds"] = before["kinds"]
    shim = HOME / "computer"
    with state():  # no other command is between reading and writing while the program changes
        if Path(__file__).resolve() != installed.resolve():
            replace(installed, Path(__file__).read_text(encoding="utf-8"))
        # the interpreter by its full path: `python` in another shell can be a different version
        replace(HOME / "computer.cmd", f'@"{sys.executable}" "%~dp0computer.py" %*\r\n')
        replace(shim, f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "$(dirname "$0")/computer.py" "$@"\n')
        shim.chmod(0o755)
        replace(CONFIG, json.dumps(keep, indent=2) + "\n")
    print(f"\nInstalled: {shim} (in PowerShell or cmd: {HOME / 'computer.cmd'}). Settings: {CONFIG}")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="computer", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=str(VERSION))
    commands = parser.add_subparsers(dest="do", required=True)
    each = commands.add_parser("setup")
    each.add_argument("--yes", action="store_true", help="write the settings and install the command")
    each.add_argument("--type", action="append", default=[], metavar="NAME=IN_USE/AWAY")
    commands.add_parser("status").add_argument("--json", action="store_true")
    for name in ("gate", "release"):
        each = commands.add_parser(name)
        each.add_argument("item", help="<project>/<item number>")
        if name == "gate":
            each.add_argument("--needs", required=True, help="the queue item's needs, separated by commas")
            each.add_argument("--session-pid", type=int, help="the process whose life the places follow (default: the agent session above)")
    each = commands.add_parser("run")
    each.add_argument("--kind", required=True)
    each.add_argument("--item", help="<project>/<item number>, when the job belongs to one")
    each.add_argument("--memory-mib", type=int, help="its peak, when it differs from the kind's")
    each.add_argument("--gpu-mib", type=int, help="its peak, when it differs from the kind's")
    each.add_argument("--reclaim", help="for a job that can close early: a command, as a JSON list, that closes it if it is unused and exits 0 if so")
    each.add_argument("--session-pid", type=int)
    each.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        if getattr(args, "item", None) and not ITEM.match(args.item):
            raise Refused(f"{args.item!r}: name an item as <project>/<number>, so two projects' items never mix")
        if args.do != "setup" and Path(__file__).resolve() != (HOME / "computer.py").resolve() and CONFIG.exists():
            raise Refused(f"use the installed copy, which every project here shares: {HOME / 'computer'}")
        if args.do == "setup":
            setup(args.yes, args.type)
        elif args.do == "status":
            status(args.json)
        elif args.do == "gate":
            gate(args.item, [n.strip() for n in args.needs.split(",") if n.strip()], me(args.session_pid) if args.session_pid else session_above())
        elif args.do == "release":
            release(args.item)
        else:
            args.command = args.command[1:] if args.command[:1] == ["--"] else args.command
            if not args.command:
                raise Refused("run needs a command after --")
            return run(args)
        return 0
    except Refused as error:
        say(str(error))
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
