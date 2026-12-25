#!/usr/bin/env python3
"""Run Unreal on the project for a check. Every heavy step goes through the computer's job guard.

    python unreal.py clean --project <checkout>
    python unreal.py build --project <checkout> [--game-target]
    python unreal.py test --project <checkout> --out <folder>
    python unreal.py capture <scenario> --project <checkout> --out <folder>

`clean` deletes everything in the checkout that git does not track, except caches, and then runs the game's own
`Tools/restore.py`, if there is one: it makes what the game needs that is not in git, such as a licensed plugin.
`game.json` beside this file says how the game's tests are started. Its `guard` names a script of the project's own,
beside it, that is started in place of the `computer` command:

    python <guard> run --kind <kind> --minutes <limit> [--alone] -- <command>

It runs the command when the computer has room, hands on its output, and exits with its exit code, or with 75 when the
computer stayed busy, 76 when a person used the computer during an `--alone` job, and 124 when it ended the job, with
all that it started, at the limit. The limit counts from the command's start. `--alone` keeps every other job out, but
a job started inside it runs.

A scenario is `Scenarios/<name>.json`: {"size": [width, height], "minutes": <longest it may run>}.
The game plays it when started with `-Scenario=<name> -CaptureDir=<folder>`: it runs at a fixed step
from a fixed seed, writes pictures and `result.json` there ({"ok": true}, or false with "why"; for a scenario with
"measure": true also "frameMsMedian" and "frameMsP95", unless the project compares speed with its own script), and
exits by itself. At least one picture is a .png, which every reviewer can open.

Windows, Python 3.9 or later, standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath

GAME = Path(__file__).with_name("game.json")
COMPUTER = Path(os.environ.get("COMPUTER_HOME") or Path.home() / ".factory-computer") / "computer.py"
START_UP = 60  # minutes a game may need before its scenario begins: the first run compiles all shaders
TEST_MINUTES = 60
TOO_LONG = 124  # what `computer run --minutes` exits with
QUIET = ["-unattended", "-nopause", "-nosplash", "-NoSound", "-NoEpicPortal"]


class Failed(Exception):
    """The check failed; the message says what was wrong."""


def own_script(part: str) -> Path | None:
    """The project's own script for a part of the checks, if game.json names one. It is beside that file, where a
    pull request can't change what judges it."""
    named = json.loads(GAME.read_text(encoding="utf-8")).get(part)
    if not named:
        return None
    script = GAME.parent / str(named)
    if script.parent != GAME.parent or not script.is_file():
        raise Failed(f"game.json names {named} as `{part}`, but that is not a file beside it")
    return script


def guard() -> Path:
    """What every heavy job goes through."""
    return own_script("guard") or COMPUTER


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


def run(kind: str, command: list, cwd: Path, log: Path, minutes: float) -> int:
    """One job, its output in `log`. The time counts from its start, not from the wait for the computer."""
    log.parent.mkdir(parents=True, exist_ok=True)
    whole = [sys.executable, guard(), "run", "--kind", kind, "--minutes", minutes, "--", *command]
    print(f"{kind}: {subprocess.list2cmdline(map(str, command))}", flush=True)
    with open(log, "wb") as out:
        code = subprocess.run([str(part) for part in whole], cwd=cwd, stdout=out, stderr=subprocess.STDOUT).returncode
    if code == TOO_LONG:
        raise Failed(f"{kind} had not ended after {minutes:g} minutes:\n{tail(log)}")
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
    if subprocess.run(["git", "clean", "-ffdx", "--quiet", *caches], cwd=project).returncode:
        raise Failed("git clean could not delete everything: a program may still use a file")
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
            raise Failed(f"{target} does not compile:\n{tail(log)}")


def read_object(path: Path, writer: str) -> dict:
    """What the engine or the game wrote, which may be cut off."""
    try:
        found = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        raise Failed(f"{writer} wrote a {path.name} that can't be read: {error}") from None
    if not isinstance(found, dict):
        raise Failed(f"{writer} wrote a {path.name} that is not an object")
    return found


def is_under(path: str, name: str) -> bool:
    """Whether a test's path is this name or starts with it: `Game.Flight.Dock` is under `Game.Flight`."""
    return f"{path}.".lower().startswith(f"{name}.".lower())


def judge_tests(report: Path, names: list[str]) -> int:
    """How many tests passed, when all did and every name stands for at least one: Unreal says nothing
    of a test it left out."""
    found = read_object(report, "the test run")
    ran = [(test["fullTestPath"], test["state"]) for test in found["tests"]]  # one path can have two results
    problems = [f"{path} ended as {state}" for path, state in ran if not state.startswith("Success")]
    problems += [f"{name} never ran" for name in names if not any(is_under(path, name) for path, _ in ran)]
    # the totals can still tell of a test that did not pass and is not in the list
    problems += [f"{found[count]} tests counted as {count}" for count in ("failed", "notRun", "inProcess") if found.get(count)]
    if problems:
        raise Failed("not every test passed: " + ", ".join(problems))
    return len(ran)


def launch_tests(uproject: Path, engine: Path, launch: dict, log: Path, reports: Path) -> int:
    names = launch.get("names") or [uproject.stem]
    kind, view, minutes = ("picture", "-RenderOffscreen", START_UP + TEST_MINUTES) if launch.get("draws") else ("headless", "-NullRHI", TEST_MINUTES)
    quiet = [option for option in QUIET if not (launch.get("sounds") and option == "-NoSound")]
    command = [
        engine / "Engine/Binaries/Win64/UnrealEditor-Cmd.exe", uproject, *launch.get("args", []), f"-ExecCmds=Automation RunTests {'+'.join(names)}; Quit", "-TestExit=Automation Test Queue Empty",
        f"-ReportExportPath={reports}", view, *quiet, "-stdout", "-FullStdOutLogOutput",
    ]
    code = run(kind, command, uproject.parent, log, minutes)
    report = reports / "index.json"
    if not report.is_file():
        raise Failed(f"the engine ended with {code} and wrote no report:\n{tail(log)}")
    passed = judge_tests(report, names)
    if code:
        raise Failed(f"the tests passed but the engine ended with {code}:\n{tail(log)}")
    return passed


def test(uproject: Path, engine: Path, out: Path) -> str:
    """Every launch runs, also after one failed, so that one check tells all that is wrong."""
    empty(out / "tests")
    passed, problems = 0, []
    for number, launch in enumerate(json.loads(GAME.read_text(encoding="utf-8"))["tests"], 1):
        try:
            passed += launch_tests(uproject, engine, launch, out / f"tests-{number}.log", out / "tests" / str(number))
        except Failed as error:
            problems.append(f"test launch {number}: {error}")
    if problems:
        raise Failed("\n".join(problems))
    if not passed:
        raise Failed("game.json names no tests to run")
    return f"{passed} tests passed"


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


def why_it_ended(logs: list[Path]) -> str:
    """The first line in which the engine says that it crashed."""
    lines = (line for log in logs for line in tail(log, 1000).splitlines())
    return next((line[:300] for line in lines if "Fatal error" in line or "Assertion failed" in line), "")


def play(program: list, scenario: dict, name: str, cwd: Path, folder: Path, extra: list[str], start_up: float = START_UP) -> dict:
    empty(folder)
    folder.mkdir(parents=True)
    width, height = scenario["size"]
    command = [*program, f"-Scenario={name}", f"-CaptureDir={folder}", f"-ResX={width}", f"-ResY={height}", "-ForceRes", f"-AbsLog={folder / 'unreal.log'}", *QUIET, *extra]
    code = run("picture", command, cwd, folder / "game.log", start_up + scenario["minutes"])
    if code:
        logs = [log for log in (folder / "unreal.log", folder / "game.log") if log.exists()]  # only the first tells why it crashed
        raise Failed(f"{name} ended with {code}: {why_it_ended(logs)}\n" + "\n".join(map(tail, logs)))
    return judge_capture(folder, name)


def read_scenario(project: Path, name: str) -> dict:
    file = project / "Scenarios" / f"{name}.json"
    if not file.is_file():
        raise Failed(f"there is no Scenarios/{name}.json")
    try:
        return json.loads(file.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        raise Failed(f"Scenarios/{name}.json can't be read: {error}") from None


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
