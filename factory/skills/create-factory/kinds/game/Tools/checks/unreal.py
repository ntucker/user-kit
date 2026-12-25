#!/usr/bin/env python3
"""Run Unreal on the project for a check. Every heavy step goes through the shared `computer` command.

    python unreal.py build --project <checkout> [--game-target]
    python unreal.py test --project <checkout> --out <folder>
    python unreal.py capture <scenario> --project <checkout> --out <folder>

A scenario is `Scenarios/<name>.json`: {"size": [width, height], "minutes": <longest it may run>}.
The game plays it when started with `-Scenario=<name> -CaptureDir=<folder>`: it runs at a fixed step
from a fixed seed, writes pictures and `result.json` there ({"ok": true}, or false with "why"; for a scenario with
"measure": true also "frameMsMedian" and "frameMsP95"), and exits by itself. At least one picture is a .png, which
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

COMPUTER = Path(os.environ.get("COMPUTER_HOME") or Path.home() / ".factory-computer") / "computer.py"
START_UP = 60  # minutes a game may need before its scenario begins: the first run compiles all shaders
TOO_LONG = 124  # what `computer run --minutes` exits with
MAY_SKIP = Path(__file__).with_name("skips.json")  # the full path of each test that may be skipped, and why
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


def build(uproject: Path, engine: Path, out: Path, game_target: bool) -> None:
    targets = [f"{uproject.stem}Editor"] + ([uproject.stem] if game_target else [])
    for target in targets:
        log = out / f"build-{target}.log"
        command = [engine / "Engine/Build/BatchFiles/Build.bat", target, "Win64", "Development", f"-Project={uproject}", "-WaitMutex", "-NoHotReloadFromIDE"]
        if run("compile", command, uproject.parent, log, 120):
            raise Failed(f"{target} does not compile:\n{tail(log)}")


def judge_tests(report: Path, may_skip: dict[str, str]) -> str:
    """A run that found no tests is not a pass, nor is one that skipped a test skips.json does not list."""
    if not report.is_file():
        raise Failed("the test run wrote no report")
    found = json.loads(report.read_text(encoding="utf-8-sig"))
    passed = found.get("succeeded", 0) + found.get("succeededWithWarnings", 0)
    failed = [t.get("fullTestPath", "?") for t in found.get("tests", []) if not (t.get("state", "").startswith("Success") or (t.get("state", "").startswith("Skipped") and t.get("fullTestPath") in may_skip))]
    if found.get("failed") or failed:
        raise Failed("tests failed, were skipped or did not run: " + (", ".join(failed) or "see index.json") + ". Tools/checks/skips.json on the default branch lists those that may be skipped")
    if not passed:
        raise Failed("the run found no tests")
    return f"{passed} tests passed"


def test(uproject: Path, engine: Path, out: Path) -> str:
    log, report = out / "tests.log", out / "tests"
    empty(report)
    command = [engine / "Engine/Binaries/Win64/UnrealEditor-Cmd.exe", uproject, f"-ExecCmds=Automation RunTests {uproject.stem}; Quit", "-TestExit=Automation Test Queue Empty", f"-ReportExportPath={report}", "-NullRHI", *QUIET, "-stdout", "-FullStdOutLogOutput"]
    code = run("headless", command, uproject.parent, log, 60)
    told = judge_tests(report / "index.json", json.loads(MAY_SKIP.read_text(encoding="utf-8")))
    if code:
        raise Failed(f"the tests passed but the engine ended with {code}:\n{tail(log)}")
    return told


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
    command = [*program, f"-Scenario={name}", f"-CaptureDir={folder}", f"-ResX={width}", f"-ResY={height}", "-ForceRes", f"-AbsLog={folder / 'unreal.log'}", *QUIET, *extra]
    code = run("picture", command, cwd, folder / "game.log", start_up + scenario["minutes"])
    if code:
        logs = [log for log in (folder / "unreal.log", folder / "game.log") if log.exists()]  # only the first tells why it crashed
        why = next((line[:300] for log in logs for line in tail(log, 1000).splitlines() if "Fatal error" in line or "Assertion failed" in line), "")
        raise Failed(f"{name} ended with {code}: {why}\n" + "\n".join(map(tail, logs)))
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
    parser.add_argument("do", choices=("build", "test", "capture"))
    parser.add_argument("scenario", nargs="?")
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--game-target", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    try:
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
