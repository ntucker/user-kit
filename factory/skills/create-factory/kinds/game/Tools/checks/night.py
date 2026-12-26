#!/usr/bin/env python3
"""The night run: package the default branch, play every scenario, compare speed.

    python night.py --project <checkout> --builds <folder that keeps the packages of all games>
    python night.py --project <checkout> --builds <the same folder> --package-only
    python night.py --project <checkout> --builds <the same folder> --may-start now|overdue|free
    python night.py --project <checkout> --builds <the same folder> --reported

Each package is `<builds>/<game>/<commit>`. Beside them, `latest.txt` names the newest, and `good.txt`
the last one that played every scenario without getting slower, which the next night compares with.
`--reported` writes the checkout's commit into `reported.txt` there, once GitHub has the night's report:
GitHub deletes a report after some days and then lists none. `--may-start` prints `start=true` or
`start=false` for the workflow, which asks right before the night.
Writes `report.json` and `report.md` to --out, also when it failed. Exits 0 even when the game got
worse: the report says so, and a worker reads it. Exits 1 when it could not look.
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
import unreal

ROUNDS = 6  # both builds play each scenario this often, after one warm-up each
WARM_START = 10  # minutes a build may need before its scenario begins, once it has played before
SLOWER = 1.03  # a smaller difference is not told apart from noise in this many rounds
KEEP = 5
# why the guard did not give a comparison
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


def verdict(times: dict[str, list[float]]) -> dict:
    """Compare the medians of each build's rounds, without the warm-up round."""
    old, new = (statistics.median(times[each][1:]) for each in ("old", "new"))
    return {"oldMs": round(old, 3), "newMs": round(new, 3), "ratio": round(new / old, 4), "slower": new / old >= SLOWER}


def frame_time(result: dict) -> float | None:
    """What a play measured; None when the game wrote nothing that can be compared."""
    found = result.get("frameMsP95")
    # no game draws a frame in a hundredth of a millisecond
    return found if type(found) in (int, float) and 0.01 < found < float("inf") else None


def play_packaged(package: Path, scenario: dict, name: str, out: Path, shown: str, extra: list[str], start_up: float = unreal.START_UP) -> dict:
    """Play it, with what it shows in `out / shown`, and with saved games and settings apart from those of a
    person who plays the same package. Its plays of one scenario share them, so the first can warm up the rest."""
    game, user = game_of(package), out / "user" / f"{package.name[:9]}-{name}"
    return unreal.play([game], scenario, name, game.parent, out / shown, [f"-UserDir={user}", *extra], start_up)


def measure(old: Path, new: Path, scenario: dict, name: str, out: Path) -> dict:
    """Play both builds in turn. The caller holds the whole computer, so nothing else runs meanwhile."""
    times: dict[str, list[float]] = {"old": [], "new": []}
    for i, which in enumerate(order(ROUNDS)):
        package = old if which == "old" else new
        start_up = unreal.START_UP if i < 2 else WARM_START  # the first two warm each build up
        try:
            result = play_packaged(package, scenario, name, out, f"speed/{name}-{i}-{which}", [], start_up)
        except unreal.Failed as error:
            return {"unfinished": f"{package.name[:9]} broke in it: {str(error).splitlines()[0]}"}
        if (took := frame_time(result)) is None:
            return {"unfinished": f"{package.name[:9]} wrote no frameMsP95"}
        times[which].append(took)
    return verdict(times)


def git(project: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=project, check=True, capture_output=True, encoding="utf-8", errors="replace").stdout


def newest_first(project: Path, since: str | None) -> list[str]:
    span = f"{since}..HEAD" if since else "-20"
    return git(project, "log", "--first-parent", "--format=%h %s", span).splitlines()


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
    code = subprocess.run(unreal.guarded("measure", limit, again, "--alone")).returncode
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


def last_compared(packages: list[Path]) -> set[str]:
    """The package checked last, and the one it was compared with, which may be the good one."""
    last = max(packages, key=lambda p: (p / "built.json").stat().st_mtime, default=None)
    return {last.name, checked(last)["since"]} if last else set()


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


def play_and_compare(project: Path, builds: Path, out: Path, path: Path, before: str | None, lost: bool, commit: str) -> dict:
    """What one scenario showed in tonight's package."""
    name, scenario, package = path.stem, unreal.read_scenario(project, path.stem), builds / commit
    try:
        result = play_packaged(package, scenario, name, out, f"scenarios/{name}", ["-RenderOffscreen"])
    except unreal.Failed as error:
        return {"played": False, "why": str(error)}
    if not scenario.get("measure"):
        return {"played": True}
    if frame_time(result) is None:
        return {"played": False, "why": "it has `measure`, but its result.json has no frameMsP95"}
    if lost:
        return {"played": True, "speed": {"unfinished": "good.txt names no package that is still here: write the commit to compare with into it"}}
    if before in (None, commit):
        return {"played": True}
    earlier = git(project, "ls-tree", "--name-only", before, f"Scenarios/{path.name}")
    if not earlier or not json.loads(git(project, "show", f"{before}:Scenarios/{path.name}").lstrip("\ufeff")).get("measure"):
        return {"played": True, "new": True}  # the last good game can't play it, or doesn't time it
    return {"played": True, "speed": compare(project, builds, out, name, scenario["minutes"], before, commit)}


def accept_unless_slower(good: Path, commit: str, report: dict) -> None:
    if not any(each.get("speed", {}).get("slower") for each in report["scenarios"].values()):
        good.write_text(commit)


def look(project: Path, builds: Path, out: Path, report: dict) -> None:
    """Fill `report` step by step, so that what was found before a failure is in it."""
    commit = report["commit"] = unreal.commit_of(project)
    report["placeholders"] = placeholders.lines(project)
    good, package = builds / "good.txt", builds / commit
    make_package(project, builds, commit, out / "package.log")
    before = read_commit(good, project, builds)
    seen = checked(package)
    # It was slower, which stays true until it is fixed or accepted. Not when it was compared with another
    # package. Without a last good package the verdict stays: playing this one alone would make a slower one
    # the good one. The good package itself plays again: its night was started again, so its report and
    # pictures may never have been kept.
    if seen and before != commit and before in (None, seen["since"]):
        report["note"] = "nothing has merged since the last run, which played and compared everything"
        report.update(seen)
        if before:  # a pass against a package since replaced says nothing about the one that is lost
            accept_unless_slower(good, commit, report)  # the branch may have gone back to it
        return
    # nothing to compare with is right only for the first package ever checked
    earlier = [] if before else [p.parent for p in builds.glob("*/built.json") if checked(p.parent)]
    lost = before is None and bool(earlier or good.exists())
    report["since"], report["merges"] = before, newest_first(project, before)
    for path in sorted((project / "Scenarios").glob("*.json")):
        report["scenarios"][path.stem] = play_and_compare(project, builds, out, path, before, lost, commit)
    if not report["scenarios"]:
        raise unreal.Failed("Scenarios/ is empty, so nothing was played")
    found = report["scenarios"].values()
    speeds = [each.get("speed", {}) for each in found]
    if all(each["played"] for each in found) and not any("unfinished" in speed for speed in speeds):
        (package / "built.json").write_text(json.dumps({"commit": commit, "checked": {k: report[k] for k in ("since", "merges", "scenarios")}}))
        accept_unless_slower(good, commit, report)
    # until good.txt names one, the last checked package stays, or this would look like a first night
    drop_old(builds, {*last_compared(earlier), commit, before, read_commit(builds / "latest.txt", project, builds)})


def as_text(report: dict) -> str:
    lines = [f"# Night run of {(report['commit'] or 'an unknown commit')[:9]}", ""]
    if "failed" in report:
        lines += [f"FAILED: {report['failed']}", ""]
    if "note" in report:
        lines.append(report["note"])
    for name, each in report["scenarios"].items():
        speed = each.get("speed", {})
        told = "failed: " + each["why"].splitlines()[0] if not each["played"] else "plays"
        if "ratio" in speed:
            told += f"; frame time {speed['oldMs']} to {speed['newMs']} ms" + (" (SLOWER)" if speed["slower"] else "")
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


def builds_of(project: Path, builds: Path) -> Path:
    """A folder per game, since packages are named by commit and old ones are deleted."""
    folder = builds.resolve() / unreal.project_file(project).stem
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def reported(project: Path, builds: Path) -> Path:
    """Names the commit of the last night whose report GitHub has."""
    return builds_of(project, builds) / "reported.txt"


def may_start(when: str, project: Path, builds: Path) -> bool:
    """`now`: the person started it. Any other night is for a commit without a report: `overdue` when there
    was none for a week, so it no longer waits, and `free` only while nobody uses the computer."""
    if when == "now":
        return True
    noted = reported(project, builds)
    has_report = noted.is_file() and noted.read_text() == unreal.commit_of(project)
    return not has_report and (when == "overdue" or unreal.idle())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--builds", type=Path, default=Path(os.environ.get("GAME_BUILDS") or Path.home() / "GameBuilds"))
    parser.add_argument("--out", type=Path, default=Path("night"))
    parser.add_argument("--package-only", action="store_true", help="package it for Tools/play_latest.ps1, and play nothing")
    parser.add_argument("--may-start", choices=("now", "overdue", "free"), help="print whether the night may start")
    parser.add_argument("--reported", action="store_true", help="GitHub has the report of this commit's night")
    for hidden in ("--measure", "--old", "--new"):  # for `compare`
        parser.add_argument(hidden, help=argparse.SUPPRESS)
    args = parser.parse_args()
    project, out = args.project.resolve(), args.out.resolve()
    if args.measure:
        result = measure(Path(args.old), Path(args.new), unreal.read_scenario(project, args.measure), args.measure, out)
        (out / f"{args.measure}-speed.json").write_text(json.dumps(result))
        return 0
    if args.may_start:
        print(f"start={json.dumps(may_start(args.may_start, project, args.builds))}")
        return 0
    if args.reported:
        reported(project, args.builds).write_text(unreal.commit_of(project))
        return 0
    report: dict = {"commit": None, "scenarios": {}, "placeholders": []}
    code = 0
    out.mkdir(parents=True, exist_ok=True)
    try:
        builds = builds_of(project, args.builds)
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
