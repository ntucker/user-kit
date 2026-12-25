#!/usr/bin/env python3
"""Decide what a pull request must show before the check `Game` passes.

    python3 plan.py --repo owner/name --pr 12 --checkout <the PR's checkout, with history>

Run from the default branch's copy, so a pull request can't change what it is judged by. Prints
`name=value` lines for GITHUB_OUTPUT: `engine` (needs the workstation), `game_target` (compile the
game too, not only the editor), `rules` (test the engine-free rules), `scenarios` (a JSON list to
capture), `reused` (scenario to run id, where an earlier capture still holds), and `passed` and
`evidence` (the names of the artifacts to leave, by which a later run finds them). Exits 1 with the
reason when the pull request can't pass as it is. Needs `gh`, signed in through GH_TOKEN.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

REACH = Path(__file__).with_name("reach.json")
LINE = re.compile(r"^[*_]*Scenarios:[*_ \t]*(\S.*?)\s*$", re.M | re.I)
NOT_SAID = re.compile(r"<!--.*?(?:-->|\Z)|^ {0,3}(`{3,}|~{3,}).*?(?:^ {0,3}\1|\Z)", re.M | re.S)  # comments and code
NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
WORKFLOW = "game.yml"
PAGES = 5  # of 100 runs each, to look for earlier results in
CHECKS = Path(__file__).parent
NATIVE = ("Source/*", "Rules/*", "Plugins/*/Source/*", "*.uproject", "*.uplugin", "Tools/*")  # Tools/restore.py can bring a plugin's source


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
    found = LINE.findall(NOT_SAID.sub("", body or ""))
    if len(found) > 1:
        raise Refused("the description has more than one `Scenarios:` line: keep the one that counts")
    if not found:
        raise Refused("the description needs a line of its own `Scenarios: <names that show this change>`, or `Scenarios: none (<why nothing can be seen or heard>)`")
    value = found[0]
    if re.fullmatch(r"none\s*\(.*\w{3,}.*\)[.*_]*", value, re.I):
        return []
    if re.match(r"none\b(?!-)", value, re.I):
        raise Refused("`none` stands alone, with its reason in parentheses: `Scenarios: none (<why nothing can be seen or heard>)`")
    names = [each.strip(" `") for each in value.split(",")]
    for name in names:
        if not NAME.match(name):
            raise Refused(f"`{name}` is not a scenario name: separate names with commas and nothing else")
    return list(dict.fromkeys(names))


def git(checkout: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=checkout, check=True, capture_output=True, encoding="utf-8", errors="replace").stdout


def changed(checkout: Path, since: str) -> list[str]:
    # both names of a renamed file count
    return git(checkout, "diff", "--no-renames", "--name-only", f"{since}..HEAD").splitlines()


def api(path: str) -> list | dict:
    return json.loads(subprocess.run(["gh", "api", path], check=True, capture_output=True, encoding="utf-8", errors="replace").stdout)


def checks_version() -> str:
    """What a run found holds only for the checks it ran, so each version of them looks anew."""
    files = [CHECKS.parents[1] / ".github/workflows" / WORKFLOW, *sorted(p for p in CHECKS.iterdir() if p.is_file())]
    return hashlib.sha256(b"\0".join(each.read_bytes() for each in files)).hexdigest()[:8]


def runs_by_commit(repo: str) -> dict[str, list[int]]:
    """The check's newest runs, by the commit each tested. The workflow puts it in the run's name, since GitHub files
    such a run under a commit of the default branch. It also always takes the workflow from there, so no other
    branch can put a commit in the name of a run listed here."""
    found: dict[str, list[int]] = {}
    for page in range(1, PAGES + 1):
        runs = api(f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?event=pull_request_target&per_page=100&page={page}")["workflow_runs"]
        for run in runs:
            found.setdefault(run["display_title"].removeprefix("Game "), []).append(run["id"])
        if len(runs) < 100:
            break
    return found


def artifacts_of(repo: str, runs: list[int], checks: str) -> dict[str, int]:
    """What these runs left under these checks, by name, with the run that holds each. `passed-editor` or
    `passed-game` means that this target compiled and the tests passed, and `evidence-<scenario>+<scenario>`
    that each of those was captured too."""
    return {
        artifact["name"].removesuffix(f".{checks}"): run
        for run in runs
        for artifact in api(f"repos/{repo}/actions/runs/{run}/artifacts?per_page=100")["artifacts"]
        if not artifact["expired"] and artifact["name"].endswith(f".{checks}")
    }


def earlier_runs(repo: str, checkout: Path, base: str, scenarios: list[str], native: bool, reach: dict, checks: str) -> tuple[dict[str, int], bool]:
    """Runs that captured a scenario at this commit, or at one since which nothing it shows could change;
    and whether one proves that this game compiles and passes its tests."""
    found, open_ones, proven = {}, set(scenarios), False
    proofs = {"passed-game"} if native else {"passed-game", "passed-editor"}
    runs = runs_by_commit(repo)
    for commit in git(checkout, "rev-list", "--first-parent", f"{base}..HEAD").split():
        since = changed(checkout, commit)
        open_ones = {name for name in open_ones if not affecting(since, reach, name)}
        may_prove = not proven and not affecting(since, reach)
        if not open_ones and not may_prove:  # then no older commit counts either
            break
        artifacts = artifacts_of(repo, runs.get(commit, []), checks)
        proven = proven or (may_prove and not proofs.isdisjoint(artifacts))
        for artifact, run in artifacts.items():
            if artifact.startswith("evidence-"):
                found |= {name: run for name in artifact.removeprefix("evidence-").split("+") if name in open_ones}
        open_ones -= found.keys()
    return found, proven


def plan(repo: str, number: int, checkout: Path) -> dict:
    reach = json.loads(REACH.read_text(encoding="utf-8"))
    pull = api(f"repos/{repo}/pulls/{number}")
    head = git(checkout, "rev-parse", "HEAD").strip()
    if pull["head"]["sha"] != head:  # a late or repeated run: the description read here is about another commit
        raise Refused(f"the pull request is now at {pull['head']['sha'][:9]}, so this run for {head[:9]} stops")
    base = git(checkout, "merge-base", f"origin/{pull['base']['ref']}", head).strip()  # stays the same while the branch moves on
    paths = changed(checkout, base)
    result = {"rules": any(matches(p, ("Rules/*",)) for p in paths), "engine": False, "game_target": False, "scenarios": [], "reused": {}, "passed": "", "evidence": ""}
    reaching = affecting(paths, reach)
    if not reaching:
        return result
    names = named_scenarios(pull["body"])
    for name in names:
        if not (checkout / "Scenarios" / f"{name}.json").is_file():
            raise Refused(f"there is no Scenarios/{name}.json")
    native = any(matches(p, NATIVE) for p in reaching)
    checks = checks_version()
    result["reused"], proven = earlier_runs(repo, checkout, base, names, native, reach, checks)
    result["scenarios"] = [name for name in names if name not in result["reused"]]
    result["engine"] = bool(result["scenarios"]) or not proven
    result["game_target"] = result["engine"] and native
    result["passed"] = f"passed-{'game' if native else 'editor'}.{checks}"
    result["evidence"] = f"evidence-{'+'.join(result['scenarios'])}.{checks}"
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
        print(f"{name}={value if isinstance(value, str) else json.dumps(value)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
