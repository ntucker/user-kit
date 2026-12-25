#!/usr/bin/env python3
"""The night run: package the default branch if the game changed, play every scenario, compare speed.

    python night.py --project <checkout> --builds <folder that keeps packages>

Each package is `<builds>/<commit>`. `<builds>/good.txt` names the last one that played every scenario
without getting slower, which is what the next night compares with. Writes `report.json` and
`report.md` to --out and exits 0 even when the game got worse: the report says so, and a worker reads
it. Exits 1 only when it could not look.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

import plan
import unreal

ROUNDS = 6  # both builds play each scenario this often, after one warm-up each
SLOWER = 1.03  # a smaller difference is not told apart from noise in this many rounds
KEEP = 5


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


def measure(old: Path, new: Path, scenario: dict, name: str, out: Path) -> dict:
    """Play both builds in turn. The caller holds the whole computer, so nothing else runs meanwhile."""
    times: dict[str, list[float]] = {"old": [], "new": []}
    for i, which in enumerate(order(ROUNDS)):
        game = game_of(old if which == "old" else new)
        result = unreal.play([game], scenario, name, game.parent, out / f"{name}-{i}-{which}", [], kind="picture")
        if "frameMsP95" not in result:
            return {"note": "result.json has no frameMsP95, so its speed was not compared"}
        times[which].append(result["frameMsP95"])
    return verdict(times)


def newest_first(project: Path, since: str | None) -> list[str]:
    span = f"{since}..HEAD" if since else "-20"
    return plan.git(project, "log", "--first-parent", "--format=%h %s", span).splitlines()


def needs_package(project: Path, last: str | None) -> bool:
    if not last:
        return True
    reach = json.loads(plan.REACH.read_text(encoding="utf-8"))
    return bool(plan.affecting(plan.changed(project, last, dots=".."), reach))


def drop_old(builds: Path, keep: set[str]) -> None:
    packages = sorted((p for p in builds.iterdir() if (p / "built.json").is_file()), key=lambda p: p.stat().st_mtime)
    for package in packages[:-KEEP]:
        if package.name not in keep:
            shutil.rmtree(package, ignore_errors=True)


def look(project: Path, builds: Path, out: Path) -> dict:
    commit = unreal.commit_of(project)
    latest, good = builds / "latest.txt", builds / "good.txt"
    last = latest.read_text().strip() if latest.exists() else None
    report: dict = {"commit": commit, "packaged": False, "scenarios": {}}
    report["placeholders"] = subprocess.run([sys.executable, Path(__file__).with_name("placeholders.py")], capture_output=True, text=True).stdout.splitlines()
    if not needs_package(project, last):
        return {**report, "note": f"nothing that could affect the game changed since {last}"}
    uproject = unreal.project_file(project)
    package = builds / commit
    if not (package / "built.json").exists():
        shutil.rmtree(package, ignore_errors=True)
        unreal.package(uproject, unreal.engine_of(uproject), package)
        (package / "built.json").write_text(json.dumps({"commit": commit}))
    latest.write_text(commit)
    report["packaged"] = True
    before = good.read_text().strip() if good.exists() else None
    if before and not (builds / before / "built.json").exists():
        before = None
    report["since"], report["merges"] = before, newest_first(project, before)
    for path in sorted((project / "Scenarios").glob("*.json")):
        name, scenario = path.stem, unreal.read_scenario(project, path.stem)
        try:
            unreal.play([game_of(package)], scenario, name, package, out / name, ["-RenderOffscreen"])
            report["scenarios"][name] = {"played": True}
        except unreal.Failed as error:
            report["scenarios"][name] = {"played": False, "why": str(error)}
            continue
        if before and before != commit and scenario.get("measure"):
            code = subprocess.run([sys.executable, unreal.COMPUTER, "run", "--kind", "measure", "--", sys.executable, __file__, "--measure", name, "--project", project, "--builds", builds, "--out", out, "--old", before, "--new", commit]).returncode
            found = out / f"{name}-speed.json"
            report["scenarios"][name]["speed"] = json.loads(found.read_text()) if not code else {"note": "the comparison did not finish"}
    if all(each["played"] and not each.get("speed", {}).get("slower") for each in report["scenarios"].values()):
        good.write_text(commit)
    drop_old(builds, {commit, good.read_text().strip() if good.exists() else commit})
    return report


def as_text(report: dict) -> str:
    lines = [f"# Night run of {report['commit'][:9]}", ""]
    if "note" in report:
        lines.append(report["note"])
    for name, each in report["scenarios"].items():
        speed = each.get("speed", {})
        told = "did not finish: " + each["why"].splitlines()[0] if not each["played"] else "plays"
        if "ratio" in speed:
            told += f"; frame time {speed['oldMs']} to {speed['newMs']} ms" + (" (SLOWER)" if speed["slower"] else "")
        lines.append(f"- {name}: {told}{'; ' + speed['note'] if 'note' in speed else ''}")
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
    parser.add_argument("--measure", help=argparse.SUPPRESS)
    parser.add_argument("--old", help=argparse.SUPPRESS)
    parser.add_argument("--new", help=argparse.SUPPRESS)
    args = parser.parse_args()
    project, out = args.project.resolve(), args.out.resolve()
    builds = args.builds.resolve()
    for folder in (builds, out):
        folder.mkdir(parents=True, exist_ok=True)
    try:
        if args.measure:
            scenario = unreal.read_scenario(project, args.measure)
            result = measure(builds / args.old, builds / args.new, scenario, args.measure, out)
            (out / f"{args.measure}-speed.json").write_text(json.dumps(result))
            return 0
        report = look(project, builds, out)
    except unreal.Failed as error:
        print(f"::error::{str(error).splitlines()[0]}\n{error}")
        return 1
    (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    (out / "report.md").write_text(as_text(report), encoding="utf-8")
    print(as_text(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
