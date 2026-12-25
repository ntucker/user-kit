#!/usr/bin/env python3
"""Decide what a pull request must show before the check `Game` passes.

    python3 plan.py --repo owner/name --pr 12 --checkout <the PR's checkout, with history>

Run from the default branch's copy, so a pull request can't change what it is judged by. Prints
`name=value` lines for GITHUB_OUTPUT: `engine` (needs the workstation), `game_target` (compile the
game too, not only the editor), `rules` (test the engine-free rules), `scenarios` (a JSON list to
capture) and `reused` (scenario to run id, where an earlier capture still holds). Exits 1 with the
reason when the pull request can't pass as it is. Needs `gh`, signed in through GH_TOKEN.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

REACH = Path(__file__).with_name("reach.json")
LINE = re.compile(r"^[^\w\n]*Scenarios:[*_ \t]*(\S.*?)\s*$", re.M | re.I)
NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
NATIVE = ("Source/*", "Plugins/*/Source/*", "*.uproject", "*.uplugin")


class Refused(Exception):
    """The pull request can't pass as it is; the message says what to change."""


def matches(path: str, patterns) -> bool:
    return any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns)


def affecting(paths: list[str], reach: dict, scenario: str | None = None) -> list[str]:
    """The paths that could change the game, or one scenario. Only a path listed as harmless is."""
    harmless = [*reach["nothing"], *(reach["scenarios"].get(scenario, []) if scenario else [])]
    return [path for path in paths if not matches(path, harmless)]


def named_scenarios(body: str) -> list[str]:
    """The description's `Scenarios:` line: names, or `none` with a reason."""
    found = LINE.search(body or "")
    if not found:
        raise Refused("the description needs a line `Scenarios: <names that show this change>`, or `Scenarios: none (<why nothing can be seen or heard>)`")
    value = found[1].strip()
    if re.match(r"none\b", value, re.I):
        if not re.search(r"\w{3,}", value[4:]):
            raise Refused("`Scenarios: none` needs its reason in parentheses")
        return []
    names = [each.strip(" `") for each in value.split(",")]
    for name in names:
        if not NAME.match(name):
            raise Refused(f"`{name}` is not a scenario name: separate names with commas and nothing else")
    return list(dict.fromkeys(names))


def clash(number: int, files: set[str], others: dict[int, set[str]]) -> tuple[int, list[str]] | None:
    """The lowest-numbered other pull request before this one that changes one of its unmergeable files."""
    for other in sorted(others):
        if other < number and (shared := sorted(files & others[other])):
            return other, shared
    return None


def git(checkout: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=checkout, check=True, capture_output=True, text=True).stdout


def changed(checkout: Path, since: str, to: str = "HEAD", dots: str = "...") -> list[str]:
    # both names of a renamed file count
    return git(checkout, "diff", "--no-renames", "--name-only", f"{since}{dots}{to}").splitlines()


def unmergeable(checkout: Path, paths: list[str]) -> set[str]:
    """Those .gitattributes marks `-merge`, or keeps in Git LFS."""
    if not paths:
        return set()
    listing = subprocess.run(["git", "check-attr", "-z", "--stdin", "merge", "filter"], cwd=checkout, input="\0".join(paths) + "\0", check=True, capture_output=True, text=True).stdout.split("\0")
    rows = zip(listing[0::3], listing[1::3], listing[2::3])
    return {path for path, name, value in rows if (name, value) in (("merge", "unset"), ("filter", "lfs"))}


def api(path: str) -> list | dict:
    return json.loads(subprocess.run(["gh", "api", path], check=True, capture_output=True, text=True).stdout)


def pages(path: str) -> list:
    found, page = [], 1
    while True:
        batch = api(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        found += batch
        if len(batch) < 100:
            return found
        page += 1


def other_files(repo: str, number: int) -> dict[int, set[str]]:
    """What each earlier open pull request changes. A draft counts: its bake is already made."""
    others = {}
    for pull in pages(f"repos/{repo}/pulls?state=open"):
        if pull["number"] < number:
            files = pages(f"repos/{repo}/pulls/{pull['number']}/files")
            others[pull["number"]] = {f["filename"] for f in files} | {f["previous_filename"] for f in files if "previous_filename" in f}
    return others


def captures_at(repo: str, commit: str) -> dict[str, int]:
    """Scenarios captured at `commit`, with the run that holds each. The workflow names the artifact
    `evidence-<scenario>+<scenario>` and uploads it only when every one of them passed."""
    found = {}
    for run in api(f"repos/{repo}/actions/runs?head_sha={commit}&event=pull_request&per_page=100")["workflow_runs"]:
        for artifact in api(f"repos/{repo}/actions/runs/{run['id']}/artifacts?per_page=100")["artifacts"]:
            if artifact["name"].startswith("evidence-") and not artifact["expired"]:
                found.update(dict.fromkeys(artifact["name"].removeprefix("evidence-").split("+"), run["id"]))
    return found


def earlier_captures(repo: str, checkout: Path, base: str, scenarios: list[str], reach: dict) -> dict[str, int]:
    """Runs that captured a scenario at this commit, or at one since which nothing it shows could change."""
    found, open_ones = {}, set(scenarios)
    for commit in git(checkout, "rev-list", "--first-parent", f"{base}..HEAD").split():
        since = changed(checkout, commit, dots="..")
        open_ones = {name for name in open_ones if not affecting(since, reach, name)}
        if not open_ones:  # then no older commit counts either
            break
        held = {name: run for name, run in captures_at(repo, commit).items() if name in open_ones}
        found |= held
        open_ones -= held.keys()
    return found


def plan(repo: str, number: int, checkout: Path) -> dict:
    reach = json.loads(REACH.read_text(encoding="utf-8"))
    pull = api(f"repos/{repo}/pulls/{number}")
    base = f"origin/{pull['base']['ref']}"
    paths = changed(checkout, base)
    blocked = clash(number, unmergeable(checkout, paths), other_files(repo, number))
    if blocked:
        raise Refused(f"#{blocked[0]} also changes {', '.join(blocked[1])}, which can't be merged. Once #{blocked[0]} has merged or closed, merge {pull['base']['ref']}, make the files again from their script, and push")
    result = {"rules": any(matches(p, ("Rules/*",)) for p in paths), "engine": False, "game_target": False, "scenarios": [], "reused": {}}
    if not affecting(paths, reach):
        return result
    result["engine"] = True
    result["game_target"] = any(matches(p, NATIVE) for p in paths)
    names = named_scenarios(pull["body"])
    for name in names:
        if not (checkout / "Scenarios" / f"{name}.json").is_file():
            raise Refused(f"there is no Scenarios/{name}.json")
    result["reused"] = earlier_captures(repo, checkout, base, names, reach)
    result["scenarios"] = [name for name in names if name not in result["reused"]]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--checkout", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = plan(args.repo, args.pr, args.checkout.resolve())
    except Refused as error:
        print(f"::error::{error}", file=sys.stderr)
        return 1
    for name, value in result.items():
        print(f"{name}={json.dumps(value)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
