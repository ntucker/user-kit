#!/usr/bin/env python3
"""The night run: package the default branch, play every scenario, compare speed.

    python night.py --project <checkout> --builds <folder that keeps the packages of all games>
    python night.py --project <checkout> --builds <the same folder> --package-only

Each package is `<builds>/<game>/<commit>`. Beside them, `latest.txt` names the newest, and `good.txt`
the last one that played every scenario without getting slower, which the next night compares with.
Writes `report.json` and `report.md` to --out, also when it failed. Exits 0 even when the game got
worse: the report says so, and a worker reads it. Exits 1 when it could not look.

`speed` in `game.json` names a script of the project's own, beside it, that compares the speed instead:

    python <speed> --old <package> --new <package> --scenario <name> --project <checkout> --out <file>

It plays both packages itself, while nothing else runs on the computer, and writes {"slower": true or false,
"text": <what it found, in one line>} to the file. It starts each game as a `picture` job, as `unreal.play` does:
the `computer` command takes any other game that closes for a person at the computer. When it can't tell, it exits with an error or writes
{"unfinished": <why>}, and the next night compares again.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

import placeholders
import plan
import unreal

ROUNDS = 6  # both builds play each scenario this often, after one warm-up each
WARM_START = 10  # minutes a build may need before its scenario begins, once it has played before
SLOWER = 1.03  # a smaller difference is not told apart from noise in this many rounds
# The usual frame and the slow ones. Either alone can hide a slowdown: in one test, 5 ms more work in each
# frame took the median from 1.8 to 5.5 ms, but evened out the spikes that made up the 95th percentile.
TIMES = {"frameMsMedian": "median", "frameMsP95": "95th percentile"}
KEEP = 5
# why `computer run` did not give a comparison
NOT_MEASURED = {75: "the computer stayed busy", unreal.TOO_LONG: "it took too long", 76: "someone used the computer meanwhile"}


def game_of(package: Path) -> Path:
    found = [p for p in package.glob("Windows*/*.exe")]
    if len(found) != 1:
        raise unreal.Failed(f"expected one game in {package}, found {len(found)}")
    return found[0]


def order(rounds: int) -> list[str]:
    """Which build plays when. It alternates who goes first, so a drift in the computer's speed cancels."""
    pairs = [("old", "new") if i % 2 else ("new", "old") for i in range(rounds + 1)]
    return [each for pair in pairs for each in pair]


def verdict(times: dict[str, list[dict[str, float]]]) -> dict:
    """Compare the medians of each build's rounds, without the warm-up round. One slower time is enough."""
    found = {}
    for key in TIMES:
        old, new = (statistics.median(play[key] for play in times[each][1:]) for each in ("old", "new"))
        found[key] = {"oldMs": round(old, 3), "newMs": round(new, 3), "ratio": round(new / old, 4), "slower": new / old >= SLOWER}
    return {"times": found, "slower": any(each["slower"] for each in found.values())}


def frame_times(result: dict) -> dict[str, float] | None:
    """What a play measured; None when the game did not write every time that is compared."""
    found = {key: result.get(key) for key in TIMES}
    # no game draws a frame in a hundredth of a millisecond
    return found if all(type(each) in (int, float) and 0.01 < each < float("inf") for each in found.values()) else None


def play_packaged(package: Path, scenario: dict, name: str, out: Path, shown: str, extra: list[str], start_up: float = unreal.START_UP) -> dict:
    """Play it, with what it shows in `out / shown`, and with saved games and settings apart from those of a
    person who plays the same package. Its plays of one scenario share them, so the first can warm up the rest."""
    game, user = game_of(package), out / "user" / f"{package.name[:9]}-{name}"
    return unreal.play([game], scenario, name, game.parent, out / shown, [f"-UserDir={user}", *extra], start_up)


def measure(old: Path, new: Path, scenario: dict, name: str, out: Path) -> dict:
    """Play both builds in turn. The caller holds the whole computer, so nothing else runs meanwhile."""
    times: dict[str, list[dict[str, float]]] = {"old": [], "new": []}
    for i, which in enumerate(order(ROUNDS)):
        package = old if which == "old" else new
        start_up = unreal.START_UP if i < 2 else WARM_START  # the first two warm each build up
        try:
            result = play_packaged(package, scenario, name, out, f"speed/{name}-{i}-{which}", ["-windowed"], start_up)  # else it takes the desktop's size
        except unreal.Failed as error:
            return {"unfinished": f"{package.name[:9]} broke in it: {str(error).splitlines()[0]}"}
        if (took := frame_times(result)) is None:
            return {"unfinished": f"{package.name[:9]} did not write {' and '.join(TIMES)}"}
        times[which].append(took)
    return verdict(times)


def measure_with(script: Path, old: Path, new: Path, project: Path, name: str, out: Path) -> dict:
    """Let the project's own script compare the speed. Only a clear answer counts as one."""
    answer = out / f"{name}-answer.json"
    answer.unlink(missing_ok=True)
    code = subprocess.run([sys.executable, script, "--old", old, "--new", new, "--scenario", name, "--project", project, "--out", answer]).returncode
    if code or not answer.is_file():
        return {"unfinished": f"{script.name} ended with {code}" + ("" if code else " and wrote no answer")}
    try:
        found = unreal.read_object(answer, script.name)
    except unreal.Failed as error:
        return {"unfinished": str(error)}
    if "unfinished" in found:
        return {"unfinished": str(found["unfinished"])}
    if type(found.get("slower")) is not bool or not isinstance(found.get("text"), str):
        return {"unfinished": f"{script.name} did not write `slower` as true or false, and `text`"}
    return {"slower": found["slower"], "text": " ".join(found["text"].split())}


def newest_first(project: Path, since: str | None) -> list[str]:
    span = f"{since}..HEAD" if since else "-20"
    return plan.git(project, "log", "--first-parent", "--format=%h %s", span).splitlines()


def read_commit(file: Path, project: Path, builds: Path) -> str | None:
    """The commit a file names, if its package and its place in the history are still there."""
    raw = file.read_bytes() if file.exists() else b""
    # PowerShell 5.1 writes UTF-16 with `>`
    named = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", errors="replace").replace("\0", "").strip()
    if not named:
        return None
    # a person may have written a short one
    found = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{named}^{{commit}}"], cwd=project, capture_output=True, text=True)
    commit = found.stdout.strip()
    return commit if commit and (builds / commit / "built.json").exists() else None


def compare(project: Path, builds: Path, out: Path, name: str, minutes: float, before: str, commit: str) -> dict:
    """One scenario's speed beside the last good package's, or why that is not known."""
    again = [sys.executable, __file__, "--measure", name, "--project", project, "--out", out, "--old", builds / before, "--new", builds / commit]
    # each play has its own limit, but not its wait for memory, and meanwhile nobody else can use the computer
    limit = 2 * (unreal.START_UP + minutes) + 2 * ROUNDS * (WARM_START + minutes)
    code = subprocess.run([sys.executable, unreal.guard(), "run", "--kind", "measure", "--alone", "--minutes", str(limit), "--", *again]).returncode
    if code:
        return {"unfinished": NOT_MEASURED.get(code, f"the comparison ended with {code}")}
    return json.loads((out / f"{name}-speed.json").read_text())


def make_package(project: Path, builds: Path, commit: str, log: Path) -> None:
    """Make the checkout's package the latest, whether or not an earlier run built it."""
    drop_unfinished(builds)
    if not (builds / commit / "built.json").exists():
        build_package(project, builds, commit, log)
    (builds / "latest.txt").write_text(commit)  # also when the branch went back to a commit packaged before


def build_package(project: Path, builds: Path, commit: str, log: Path) -> None:
    """The package gets its name when it is whole, so a person and a night that package at the same time
    can't take each other's away."""
    unfinished, package = builds / f"unfinished-{os.getpid()}", builds / commit
    unreal.empty(unfinished)
    uproject = unreal.project_file(project)
    unreal.package(uproject, unreal.engine_of(uproject), unfinished, log)
    (unfinished / "built.json").write_text(json.dumps({"commit": commit}))
    for left in range(30, -1, -1):
        try:  # a rename never replaces a folder with something in it
            unfinished.rename(package)
            return
        except OSError:
            if (package / "built.json").exists():  # someone else was faster, and it may be played right now
                return unreal.empty(unfinished)
            if not left:
                raise
            unreal.empty(package)  # what is left of a deleted one
            time.sleep(1)  # on Windows, a virus scanner may still read the new files


def checked(package: Path) -> dict | None:
    """What a night found that saw everything in this package play; until then, each night plays it again."""
    return json.loads((package / "built.json").read_text()).get("checked")


def drop_old(builds: Path, keep: set[str | None]) -> None:
    packages = sorted((p for p in builds.iterdir() if (p / "built.json").is_file()), key=lambda p: p.stat().st_mtime)
    for package in packages[:-KEEP]:
        if package.name not in keep:
            gone = builds / f"unfinished-{package.name}"  # so one deleted in part is not taken for whole
            shutil.rmtree(gone, ignore_errors=True)  # what an earlier night could not delete
            with contextlib.suppress(OSError):  # someone plays it: another night deletes it
                package.rename(gone)
                (gone / "built.json").unlink()
                shutil.rmtree(gone, ignore_errors=True)


def drop_unfinished(builds: Path) -> None:
    for left in builds.glob("unfinished-*"):
        if time.time() - left.stat().st_mtime > 86400:  # its night was cut off
            shutil.rmtree(left, ignore_errors=True)


def play_and_compare(project: Path, builds: Path, out: Path, path: Path, before: str | None, commit: str) -> dict:
    """What one scenario showed in tonight's package."""
    name, scenario, package = path.stem, unreal.read_scenario(project, path.stem), builds / commit
    try:
        result = play_packaged(package, scenario, name, out, f"scenarios/{name}", ["-RenderOffscreen"])
    except unreal.Failed as error:
        return {"played": False, "why": str(error)}
    if not scenario.get("measure"):
        return {"played": True}
    if not unreal.own_script("speed") and frame_times(result) is None:
        return {"played": False, "why": f"it has `measure`, but its result.json does not give {' and '.join(TIMES)}"}
    if before in (None, commit):
        return {"played": True}
    earlier = plan.git(project, "ls-tree", "--name-only", before, f"Scenarios/{path.name}")
    if not earlier or not json.loads(plan.git(project, "show", f"{before}:Scenarios/{path.name}").lstrip("\ufeff")).get("measure"):
        return {"played": True, "new": True}  # the last good game can't play it, or doesn't time it
    return {"played": True, "speed": compare(project, builds, out, name, scenario["minutes"], before, commit)}


def accept_unless_slower(good: Path, commit: str, report: dict) -> None:
    if not any(each.get("speed", {}).get("slower") for each in report["scenarios"].values()):
        good.write_text(commit)


def this_run() -> str | None:
    """The address of the workflow run this is part of."""
    parts = [os.environ.get(name) for name in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID")]
    return "{}/{}/actions/runs/{}".format(*parts) if all(parts) else None


def last_good(good: Path, project: Path, builds: Path) -> str | None:
    """The commit of the package to compare with. None is right only for the first package ever checked."""
    commit = read_commit(good, project, builds)
    if commit:
        game_of(builds / commit)  # a package without its game compares nothing
    elif good.exists() or any(checked(p.parent) for p in builds.glob("*/built.json")):
        raise unreal.Failed(f"{good} names no package that is still here, so a slower game would go unnoticed. With the person's yes, write the commit of the package to compare with into it or, if none is left, delete it")
    return commit


def repeat(seen: dict, accepted: bool, report: dict) -> None:
    """Tell again what an earlier night found in the same package."""
    report.update(seen)
    report["note"] = "Nothing has merged since the run that played and compared everything" + (f", which kept its pictures for 14 days: {seen['run']}" if seen["run"] else "")
    if accepted:  # a person made it the good one, with what was slower in it
        for each in report["scenarios"].values():
            each.pop("speed", None)


def look(project: Path, builds: Path, out: Path, report: dict) -> None:
    """Fill `report` step by step, so that what was found before a failure is in it."""
    commit = report["commit"] = unreal.commit_of(project)
    report["placeholders"] = placeholders.lines(project)
    good, package = builds / "good.txt", builds / commit
    scenarios = sorted((project / "Scenarios").glob("*.json"))
    if not scenarios:
        raise unreal.Failed("Scenarios/ is empty, so there is nothing to play")
    before = last_good(good, project, builds)
    make_package(project, builds, commit, out / "package.log")
    seen = checked(package)
    if seen and before in (commit, seen["since"]):  # not when it was compared with another package
        repeat(seen, before == commit, report)
        accept_unless_slower(good, commit, report)  # the branch may have gone back to it
        return
    report["since"], report["merges"], report["run"] = before, newest_first(project, before), this_run()
    for path in scenarios:
        report["scenarios"][path.stem] = play_and_compare(project, builds, out, path, before, commit)
    found = report["scenarios"].values()
    speeds = [each.get("speed", {}) for each in found]
    if all(each["played"] for each in found) and not any("unfinished" in speed for speed in speeds):
        (package / "built.json").write_text(json.dumps({"commit": commit, "checked": {k: report[k] for k in ("since", "merges", "scenarios", "run")}}))
        accept_unless_slower(good, commit, report)
    drop_old(builds, {commit, before, read_commit(builds / "latest.txt", project, builds)})


def as_text(report: dict) -> str:
    lines = [f"# Night run of {(report['commit'] or 'an unknown commit')[:9]}", ""]
    if "failed" in report:
        lines += [f"FAILED: {report['failed']}", ""]
    if "note" in report:
        lines.append(report["note"])
    for name, each in report["scenarios"].items():
        speed = each.get("speed", {})
        told = "failed: " + each["why"].splitlines()[0] if not each["played"] else "plays"
        if "text" in speed:
            told += f"; {speed['text']}" + (" (SLOWER)" if speed["slower"] else "")
        elif "times" in speed:
            told += "".join(f"; {TIMES[key]} frame {time['oldMs']} to {time['newMs']} ms" + (" (SLOWER)" if time["slower"] else "") for key, time in speed["times"].items())
        elif each.get("new"):
            told += "; new, renamed or not timed in the last good package, so its speed was not compared"
        elif speed:
            told += "; speed not compared: " + speed["unfinished"]
        lines.append(f"- {name}: {told}")
    if report["placeholders"]:
        lines += ["", "Placeholders left:", *(f"- {each}" for each in report["placeholders"])]
    if report.get("merges"):
        lines += ["", f"Merged since {(report['since'] or 'the start')[:9]}:", *(f"- {each}" for each in report["merges"])]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--builds", type=Path, default=Path(os.environ.get("GAME_BUILDS") or Path.home() / "GameBuilds"))
    parser.add_argument("--out", type=Path, default=Path("night"))
    parser.add_argument("--package-only", action="store_true", help="package it for Tools/play_latest.ps1, and play nothing")
    for hidden in ("--measure", "--old", "--new"):  # for `compare`
        parser.add_argument(hidden, help=argparse.SUPPRESS)
    args = parser.parse_args()
    project, out = args.project.resolve(), args.out.resolve()
    if args.measure:
        old, new, script = Path(args.old), Path(args.new), unreal.own_script("speed")
        if script:
            result = measure_with(script, old, new, project, args.measure, out)
        else:
            result = measure(old, new, unreal.read_scenario(project, args.measure), args.measure, out)
        (out / f"{args.measure}-speed.json").write_text(json.dumps(result))
        return 0
    report: dict = {"commit": None, "scenarios": {}, "placeholders": []}
    code = 0
    out.mkdir(parents=True, exist_ok=True)
    try:
        # a folder per game, since packages are named by commit and old ones are deleted
        builds = args.builds.resolve() / unreal.project_file(project).stem
        builds.mkdir(parents=True, exist_ok=True)
        if args.package_only:
            make_package(project, builds, unreal.commit_of(project), out / "package.log")
        else:
            look(project, builds, out, report)
    except Exception as error:  # a night without a report would look like a quiet one
        report["failed"] = str(error) if isinstance(error, unreal.Failed) else repr(error)
        print(f"::error::{report['failed'].splitlines()[0]}")
        code = 1
    if args.package_only:
        return code
    (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    (out / "report.md").write_text(as_text(report), encoding="utf-8")
    print(as_text(report))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows gives a redirected one a code page without most of a merge's title
    sys.exit(main())
