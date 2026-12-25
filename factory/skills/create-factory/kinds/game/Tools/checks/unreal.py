#!/usr/bin/env python3
"""Run Unreal on the project for a check. Every heavy step goes through the shared `computer` command.

    python unreal.py clean --project <checkout>
    python unreal.py build --project <checkout> [--game-target]
    python unreal.py test --project <checkout> --out <folder>
    python unreal.py capture <scenario> --project <checkout> --out <folder>

`clean` deletes everything in the checkout that git does not track, except caches. `game.json` beside this
file says what it must then restore, and how the game's tests are started.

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
import shutil
import subprocess
import sys
import time
from pathlib import Path

GAME = Path(__file__).with_name("game.json")
COMPUTER = Path(os.environ.get("COMPUTER_HOME") or Path.home() / ".factory-computer") / "computer.py"
START_UP = 60  # minutes a game may need before its scenario begins: the first run compiles all shaders
TEST_MINUTES = 60
TOO_LONG = 124  # what `computer run --minutes` exits with
CLEAN = ["git", "clean", "-ffdx", "--quiet"]  # on Windows, unlike shutil, it also deletes read-only files
QUIET = ["-unattended", "-nopause", "-nosplash", "-NoSound", "-NoEpicPortal"]


class Failed(Exception):
    """The check failed; the message says what was wrong."""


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
    whole = [sys.executable, COMPUTER, "run", "--kind", kind, "--minutes", minutes, "--", *command]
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


def about_game() -> dict:
    return json.loads(GAME.read_text(encoding="utf-8"))


def clean(project: Path) -> None:
    """Leave what git has, the compiler's and the engine's caches, and a new copy of what the game restores."""
    restores = about_game()["restore"]
    for each in restores:  # game.json comes from the default branch, and a pull request may commit such a folder
        if subprocess.run(["git", "ls-files", "--", each["folder"]], cwd=project, check=True, capture_output=True).stdout:
            raise Failed(f"git tracks files in {each['folder']}, so game.json on the default branch must stop restoring it first")
    subprocess.run([*CLEAN, "-e", "Intermediate", "-e", "Binaries", "-e", "DerivedDataCache"], cwd=project, check=True)
    for each in restores:
        restore(project, each["folder"], each["run"])


def restore(project: Path, folder: str, command: list[str]) -> None:
    """Make a folder again from nothing, since an earlier pull request may have changed any of it, caches too."""
    name, *rest = command
    is_path = Path(name).name != name
    program = shutil.which(str(project / name) if is_path else name)  # Windows would look for a path from the caller's folder
    if not program:
        raise Failed(f"{folder} can't be restored: there is no {name} {'in this checkout' if is_path else 'on PATH'}")
    subprocess.run([*CLEAN, "--", folder], cwd=project, check=True)
    code = subprocess.run([program, *rest], cwd=project).returncode
    if code or not (project / folder).is_dir():
        raise Failed(f"{folder} was not restored: `{subprocess.list2cmdline(command)}` ended with {code}")


def build(uproject: Path, engine: Path, out: Path, game_target: bool) -> None:
    targets = [f"{uproject.stem}Editor"] + ([uproject.stem] if game_target else [])
    for target in targets:
        log = out / f"build-{target}.log"
        command = [engine / "Engine/Build/BatchFiles/Build.bat", target, "Win64", "Development", f"-Project={uproject}", "-WaitMutex", "-NoHotReloadFromIDE"]
        if run("compile", command, uproject.parent, log, 120):
            raise Failed(f"{target} does not compile:\n{tail(log)}")


def is_under(path: str, name: str) -> bool:
    """Whether a test's path is this name or starts with it: `Game.Flight.Dock` is under `Game.Flight`."""
    return f"{path}.".lower().startswith(f"{name}.".lower())


def judge_tests(report: Path, names: list[str]) -> int:
    """How many tests passed, when all did and every name stands for at least one: Unreal says nothing
    of a test it left out."""
    try:
        found = json.loads(report.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        raise Failed(f"the test run wrote a report that can't be read: {error}") from None
    ran = [(test["fullTestPath"], test["state"]) for test in found["tests"]]  # one path can have two results
    problems = [f"{path} ended as {state}" for path, state in ran if not state.startswith("Success")]
    problems += [f"{name} never ran" for name in names if not any(is_under(path, name) for path, _ in ran)]
    if not problems:  # the totals can still tell of a test that did not pass and is not in the list
        problems = [f"{found[count]} tests counted as {count}" for count in ("failed", "notRun", "inProcess") if found.get(count)]
    if problems:
        raise Failed("not every test passed: " + ", ".join(problems))
    return len(ran)


def launch_tests(uproject: Path, engine: Path, launch: dict, log: Path, reports: Path) -> int:
    names = launch.get("names") or [uproject.stem]
    where = {"editor": [], "game": ["-game"]}[launch["in"]]
    kind, view, minutes = ("picture", "-RenderOffscreen", START_UP + TEST_MINUTES) if launch["draws"] else ("headless", "-NullRHI", TEST_MINUTES)
    command = [
        engine / "Engine/Binaries/Win64/UnrealEditor-Cmd.exe", uproject, *launch.get("args", []), *where, f"-ExecCmds=Automation RunTests {'+'.join(names)}; Quit", "-TestExit=Automation Test Queue Empty",
        f"-ReportExportPath={reports}", view, *QUIET, "-stdout", "-FullStdOutLogOutput",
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
    for number, launch in enumerate(about_game()["tests"], 1):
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
    try:
        result = json.loads((folder / "result.json").read_text(encoding="utf-8-sig"))
    except ValueError as error:
        raise Failed(f"{scenario} wrote a result.json that can't be read: {error}") from None
    if not isinstance(result, dict):
        raise Failed(f"{scenario} wrote a result.json that is not an object")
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
