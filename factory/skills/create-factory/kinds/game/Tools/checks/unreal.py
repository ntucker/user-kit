#!/usr/bin/env python3
"""Run Unreal on the project for a check. Every heavy step is a job of one guard.

    python unreal.py clean --project <checkout>
    python unreal.py build --project <checkout> [--game-target]
    python unreal.py test --project <checkout> --out <folder>
    python unreal.py capture <scenario> --project <checkout> --out <folder>

`clean` deletes everything in the checkout that git does not track, except caches, and then runs the game's own
`Tools/restore.py`, if there is one: it makes what the game needs that is not in git, such as a licensed plugin.
`Tools/checks/game.json` in the checkout says how the game's tests are started.

The guard keeps jobs from overloading the computer. It is the `computer` command or, in a game whose computer already
has another guard, a `guard.py` beside this file, which is started the same way:

    python guard.py run --kind <kind> --minutes <limit> [--alone] -- <command>

It waits until there is room, runs the command, passes on its output and exits with its code. It exits with 75 when no
room came up, and with 124 when it ended the command at the limit, which counts from the command's start.
Kind `measure`, the night run's speed comparison, has the computer to itself, except for the jobs its own command starts.
With `--alone`, it exits with 76 when a person used the computer meanwhile.

A scenario is `Scenarios/<name>.json`: {"size": [width, height], "minutes": <longest it may run>}.
The game plays it when started with `-Scenario=<name> -CaptureDir=<folder>`: it runs at a fixed step
from a fixed seed, writes pictures and `result.json` there, and exits by itself. At least one picture is a .png, which
every reviewer can open.

Windows, Python 3.9 or later, standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath

GAME = "Tools/checks/game.json"
OWN_GUARD = Path(__file__).with_name("guard.py")
COMPUTER = Path(os.environ.get("COMPUTER_HOME") or Path.home() / ".factory-computer") / "computer.py"
START_UP = 60  # minutes a game may need before its scenario begins: the first run compiles all shaders
TEST_MINUTES = 60
CLOSING = 120  # seconds the programs of a cancelled run may take to close, and until then they keep their files
TOO_LONG = 124  # what the guard exits with when it ended a command
# a test's whole path, as the macros of Unreal's automation tests and specs take it
TEST = re.compile(r'\b(?:IMPLEMENT_\w*AUTOMATION_TEST\w*|(?:BEGIN_)?DEFINE_SPEC)\s*\([^;")]*"([^".\n][^"\n]*[^".\n])"')
KEYS = {"tests": list, "names": list, "args": list, "logs": list, "neverLogs": list, "map": str, "draws": bool, "sounds": bool}  # of a launch or a group in game.json
QUIET = ["-unattended", "-nopause", "-nosplash", "-NoSound", "-NoEpicPortal"]


class Failed(Exception):
    """The check failed; the message says what was wrong."""


class TooLong(Failed):
    """A job did not end in its time."""


def project_file(project: Path) -> Path:
    found = sorted(project.glob("*.uproject"))
    if len(found) != 1:
        raise Failed(f"expected one .uproject in {project}, found {len(found)}")
    return found[0]


def engine_of(uproject: Path) -> Path:
    """The installed engine the project names, from UNREAL_ENGINE_DIR or the registry."""
    if named := os.environ.get("UNREAL_ENGINE_DIR"):
        return Path(named)
    version = json.loads(uproject.read_text(encoding="utf-8-sig"))["EngineAssociation"]
    import winreg

    places = ((winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\EpicGames\Unreal Engine\{version}", "InstalledDirectory"),
              (winreg.HKEY_CURRENT_USER, r"Software\Epic Games\Unreal Engine\Builds", version))
    for root, key, value in places:
        try:
            with winreg.OpenKey(root, key) as opened:
                return Path(winreg.QueryValueEx(opened, value)[0])
        except OSError:
            continue
    raise Failed(f"Unreal {version}, which {uproject.name} names, is not installed on this computer")


def guarded(kind: str, minutes: float, command: list, *options: str) -> list[str]:
    """The command line that runs the command as a job of the guard."""
    guard = OWN_GUARD if OWN_GUARD.is_file() else COMPUTER
    return [str(part) for part in (sys.executable, guard, "run", "--kind", kind, "--minutes", minutes, *options, "--", *command)]


def run(kind: str, command: list, cwd: Path, log: Path, minutes: float) -> int:
    """One job, its output in `log`."""
    log.parent.mkdir(parents=True, exist_ok=True)
    print(f"{kind}: {subprocess.list2cmdline(map(str, command))}", flush=True)
    with open(log, "wb") as out:
        code = subprocess.run(guarded(kind, minutes, command), cwd=cwd, stdout=out, stderr=subprocess.STDOUT).returncode
    if code == TOO_LONG:
        raise TooLong(f"{kind} had not ended after {minutes:g} minutes:\n{tail(log)}")
    return code


def empty(folder: Path) -> None:
    """Remove what an earlier run left, or fail: it must not be taken for this run's."""
    if folder.exists():
        shutil.rmtree(folder)


def tail(log: Path, lines: int = 40) -> str:
    return "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])


def clean(project: Path) -> None:
    """Leave only what git has and the caches of the game and of its plugins, then let the game restore the rest."""
    # beside these files only: elsewhere a cache can be another pull request's
    owners = {PurePosixPath("/", path).parent for path in git_files(project, "--", "*.uproject", "*.uplugin")}
    literal = [re.sub(r"([][*?])", r"\\\1", str(owner)).rstrip("/") for owner in sorted(owners)]  # git reads a pattern
    caches = [f"--exclude={owner}/{cache}" for owner in literal for cache in ("Intermediate", "Binaries", "DerivedDataCache")]
    end = time.monotonic() + CLOSING
    while subprocess.run(["git", "clean", "-ffdx", "--quiet", *caches], cwd=project).returncode:
        if time.monotonic() > end:
            raise Failed("git clean could not delete everything: a program may still use a file")
        time.sleep(5)
    restore = project / "Tools/restore.py"
    if not restore.is_file():
        return
    code = subprocess.run([sys.executable, str(restore)], cwd=project).returncode
    if code:
        raise Failed(f"Tools/restore.py ended with {code}")
    # an unpacked file can be older than what the kept caches made from another version of it, and then
    # Unreal would not compile that again
    for path in git_files(project, "--others", *caches):
        os.utime(project / path)


def git_files(project: Path, *which: str) -> list[str]:
    listed = subprocess.run(["git", "ls-files", "-z", *which], cwd=project, check=True, capture_output=True, encoding="utf-8").stdout
    return [path for path in listed.split("\0") if path]


def build(uproject: Path, engine: Path, out: Path, game_target: bool) -> None:
    targets = [f"{uproject.stem}Editor"] + ([uproject.stem] if game_target else [])
    for target in targets:
        log = out / f"build-{target}.log"
        command = [engine / "Engine/Build/BatchFiles/Build.bat", target, "Win64", "Development", f"-Project={uproject}", "-WaitMutex", "-NoHotReloadFromIDE"]
        if run("compile", command, uproject.parent, log, 120):
            # the compiler goes on with other files after an error, so the error can be far from the log's end
            errors = [line for line in log.read_text(encoding="utf-8", errors="replace").splitlines() if re.search(r"\berror\b", line, re.I)]
            raise Failed("\n".join([f"{target} does not compile:", *errors[:40], "The log's end:", tail(log)]))


def read_object(path: Path, writer: str) -> dict:
    """What the engine, the game or a person wrote, which may be cut off or have a mistake."""
    try:
        found = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise Failed(f"the {path.name} of {writer} can't be read: {error}") from None
    if not isinstance(found, dict):
        raise Failed(f"the {path.name} of {writer} is not an object")
    return found


def is_under(path: str, name: str) -> bool:
    """Whether a test's path is this name or starts with it: `Game.Flight.Dock` is under `Game.Flight`."""
    return f"{path}.".lower().startswith(f"{name}.".lower())


def judge_tests(report: Path, names: list[str]) -> list[str]:
    """The paths of the tests that ran, when all passed and every name stands for at least one: Unreal says
    nothing of a test it left out."""
    found = read_object(report, "the test run")
    try:
        ran = [(str(test["fullTestPath"]), str(test["state"])) for test in found["tests"]]  # one path can have two results
    except (KeyError, TypeError):
        raise Failed(f"the test run wrote a {report.name} without its tests, or one without its path or state") from None
    problems = [f"{path} ended as {state}" for path, state in ran if not state.startswith("Success")]
    problems += [f"{name} never ran" for name in names if not any(is_under(path, name) for path, _ in ran)]
    # the totals can still tell of a test that did not pass and is not in the list
    problems += [f"{found[count]} tests counted as {count}" for count in ("failed", "notRun", "inProcess") if found.get(count)]
    if problems:
        raise Failed("not every test passed: " + ", ".join(problems))
    return [path for path, _ in ran]


def judge_log(log: Path, launch: dict) -> None:
    """Fail when the log lacks a text in `logs` or has one in `neverLogs`."""
    said = log.read_text(encoding="utf-8", errors="replace")
    problems = [f"its log lacks {text!r}" for text in launch["logs"] if text not in said]
    problems += [f"its log has {text!r}" for text in launch["neverLogs"] if text in said]
    if problems:
        raise Failed("the tests passed but " + ", ".join(problems))


def read_game(project: Path) -> tuple[list[dict], dict]:
    """The launches of the game's tests, and `leftOut`."""
    game = read_object(project / GAME, "this checkout")
    left_out = game.pop("leftOut", {})
    if not isinstance(left_out, dict):
        raise Failed("game.json: `leftOut` is not an object")
    return launches(game), left_out


def launches(entry: dict, where: str = "game.json", shared: dict = {}) -> list[dict]:
    """The launches an entry stands for. One with `tests` is a group, and what it says holds for each of them."""
    refuse_mistakes(entry, where)
    added = {key: entry.get(key, []) + shared.get(key, []) for key in ("args", "logs", "neverLogs")}
    launch = {**shared, **entry, **added}
    if "tests" not in entry:
        return [launch]
    del launch["tests"]
    return [each for number, inner in enumerate(entry["tests"], 1) for each in launches(inner, f"{where}, entry {number}", launch)]


def refuse_mistakes(entry: dict, where: str) -> None:
    """Python would take most mistakes for something else, such as a text for a list of its letters, and the check
    could pass without what the entry asks for."""
    if not isinstance(entry, dict):
        raise Failed(f"{where} is not an object")
    for key, value in entry.items():
        if key.startswith("//"):
            continue
        if key not in KEYS:
            raise Failed(f"{where}: there is no `{key}` here; a note starts with //")
        if not isinstance(value, KEYS[key]):
            raise Failed(f"{where}: `{key}` is {json.dumps(value)}, not a {KEYS[key].__name__}")
        if KEYS[key] is list and key != "tests" and not all(isinstance(text, str) and text for text in value):
            raise Failed(f"{where}: `{key}` is not a list of texts")
    if entry.get("tests") == []:
        raise Failed(f"{where} names no tests to run")


def free_port() -> int:
    with socket.socket() as opened:
        opened.bind(("127.0.0.1", 0))
        return opened.getsockname()[1]


def options(launch: dict, folder: Path) -> list[str]:
    """What the launch adds right after the project, the only place where Unreal takes a map."""
    port = str(free_port())
    args = [arg.replace("{folder}", str(folder)).replace("{port}", port) for arg in launch["args"]]
    return [launch["map"], *args] if launch.get("map") else args


def launch_tests(uproject: Path, engine: Path, launch: dict, out: Path, number: int) -> list[str]:
    log, reports, folder = out / f"tests-{number}.log", out / "tests" / str(number), out / "folders" / str(number)
    names = launch.get("names") or [uproject.stem]
    kind, view, minutes = ("picture", "-RenderOffscreen", START_UP + TEST_MINUTES) if launch.get("draws") else ("headless", "-NullRHI", TEST_MINUTES)
    quiet = [option for option in QUIET if not (launch.get("sounds") and option == "-NoSound")]
    folder.mkdir(parents=True)
    command = [
        engine / "Engine/Binaries/Win64/UnrealEditor-Cmd.exe", uproject, *options(launch, folder), f"-ExecCmds=Automation RunTests {'+'.join(names)}; Quit", "-TestExit=Automation Test Queue Empty",
        f"-ReportExportPath={reports}", view, *quiet, "-stdout", "-FullStdOutLogOutput",
    ]
    code = run(kind, command, uproject.parent, log, minutes)
    report = reports / "index.json"
    if not report.is_file():
        raise Failed(f"the engine ended with {code} and wrote no report:\n{tail(log)}")
    passed = judge_tests(report, names)
    if code:
        raise Failed(f"the tests passed but the engine ended with {code}:\n{tail(log)}")
    judge_log(log, launch)
    return passed


def forgotten_tests(project: Path, ran: list[str], left_out: dict) -> list[str]:
    """The tests in the project's source that no launch ran and `leftOut` does not name."""
    sources = (project / path for path in git_files(project, "--", "*.cpp", "*.h"))
    found = {name for source in sources for name in TEST.findall(source.read_text(encoding="utf-8", errors="replace"))}
    did_run = {name for name in found if any(is_under(path, name) for path in ran)}  # Unreal adds to the path of a test with several cases
    known = {name for name in found if any(is_under(name, group) for group in left_out)}
    return sorted(found - did_run - known)


def test(uproject: Path, engine: Path, out: Path) -> str:
    """Every launch runs, also after one failed, so that one check tells all that is wrong. Only one that
    hangs ends it, since the others would most likely hang too."""
    empty(out / "tests")
    empty(out / "folders")
    started, left_out = read_game(uproject.parent)
    passed, problems = [], []
    for number, launch in enumerate(started, 1):
        try:
            passed += launch_tests(uproject, engine, launch, out, number)
        except TooLong as error:
            problems.append(f"test launch {number}, after which none was started: {error}")
            break
        except Failed as error:
            problems.append(f"test launch {number}: {error}")
    if problems:
        raise Failed("\n".join(problems))
    if forgotten := forgotten_tests(uproject.parent, passed, left_out):
        raise Failed(f"no launch ran {', '.join(forgotten)}: name each in game.json for a launch that can run it, or in its `leftOut` with the reason")
    return f"{len(passed)} tests passed"


def judge_capture(folder: Path, scenario: str) -> dict:
    """What the game said about its own run, once it has something to show."""
    pictures = sorted(p.name for p in folder.iterdir() if p.suffix.lower() == ".png" and p.stat().st_size)
    if not pictures:
        raise Failed(f"{scenario} made no .png picture")
    if not (folder / "result.json").is_file():
        raise Failed(f"{scenario} did not reach its end: it wrote no result.json")
    result = read_object(folder / "result.json", scenario)
    if result.get("ok") is not True:
        raise Failed(f"{scenario} failed: {result.get('why', 'result.json does not say ok')}")
    return {**result, "pictures": pictures}


def play(program: list, scenario: dict, name: str, cwd: Path, folder: Path, extra: list[str], start_up: float = START_UP) -> dict:
    empty(folder)
    folder.mkdir(parents=True)
    width, height = scenario["size"]
    command = [*program, f"-Scenario={name}", f"-CaptureDir={folder}", f"-ResX={width}", f"-ResY={height}", "-ForceRes", *QUIET, *extra]
    code = run("picture", command, cwd, folder / "game.log", start_up + scenario["minutes"])
    if code:
        raise Failed(f"{name} ended with {code}:\n{tail(folder / 'game.log')}")
    return judge_capture(folder, name)


def read_scenario(project: Path, name: str) -> dict:
    return json.loads((project / "Scenarios" / f"{name}.json").read_text(encoding="utf-8-sig"))


def commit_of(project: Path) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=project, check=True, capture_output=True, text=True).stdout.strip()


def capture(uproject: Path, engine: Path, out: Path, name: str) -> str:
    folder = out / name
    program = [engine / "Engine/Binaries/Win64/UnrealEditor-Cmd.exe", uproject, "-game"]
    # evidence.json is ours, not the game's: which commit and engine made the pictures
    result = play(program, read_scenario(uproject.parent, name), name, uproject.parent, folder, ["-RenderOffscreen"])
    version = json.loads((engine / "Engine/Build/Build.version").read_text(encoding="utf-8-sig"))
    evidence = {
        "scenario": name, "commit": commit_of(uproject.parent), "captured": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "engine": ".".join(str(version[k]) for k in ("MajorVersion", "MinorVersion", "PatchVersion")), "result": result,
    }
    (folder / "evidence.json").write_text(json.dumps(evidence, indent=1), encoding="utf-8")
    return f"{name}: {len(result['pictures'])} pictures"


def package(uproject: Path, engine: Path, out: Path, log: Path) -> None:
    command = [engine / "Engine/Build/BatchFiles/RunUAT.bat", "BuildCookRun", "-WaitForUATMutex", f"-project={uproject}", "-noP4", "-platform=Win64", "-clientconfig=Development", "-build", "-cook", "-stage", "-pak", "-archive", f"-archivedirectory={out}", "-utf8output"]
    if run("package", command, uproject.parent, log, 240) or "BUILD SUCCESSFUL" not in log.read_text(encoding="utf-8", errors="replace"):
        raise Failed(f"the package failed:\n{tail(log)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("do", choices=("clean", "build", "test", "capture"))
    parser.add_argument("scenario", nargs="?")
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--game-target", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    sys.stdout.reconfigure(errors="backslashreplace")  # Windows can't print every character of a log or a test's path
    try:
        if args.do == "clean":  # first, since a project file that an earlier run left would be a second one
            clean(args.project.resolve())
            return 0
        uproject = project_file(args.project.resolve())
        engine = engine_of(uproject)
        if args.do == "build":
            build(uproject, engine, out, args.game_target)
            print("it compiles")
        elif args.do == "test":
            print(test(uproject, engine, out))
        else:
            print(capture(uproject, engine, out, args.scenario))
    except Failed as error:
        print(f"::error::{str(error).splitlines()[0]}")
        print(error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
