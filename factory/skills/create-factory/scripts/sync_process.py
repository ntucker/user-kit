#!/usr/bin/env python3
"""Copy the project process templates into a repository, or merge their upstream changes into it.

    python3 sync_process.py <repository checkout> [--record | --base <kit commit>]

The repository records the template version it last took in `.agents/projects/template-version`
(the git tree id of the templates folder). With no record, every template file the repository
lacks is copied in. With one, each file gets a three-way merge: the repository's file, the
template at the recorded version, and the template now. What the repository changed stays; a
part both changed is left with conflict markers and reported, and the script exits non-zero
while any marker remains.

--record        write the current template version and change nothing else: for a repository whose
                own process files were brought level with the template by hand.
--base <commit> merge from the templates at that kit commit, when the recorded version is no longer
                in the kit's history.

Templates come from a fresh clone of the kit, so the recorded version can be found in its history.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from pathlib import Path

KIT = os.environ.get("USER_KIT_URL", "https://github.com/ntucker/user-kit")
BRANCH = "main"  # the public release build points this at its own branch
TEMPLATES = "factory/skills/create-factory/templates"
FORMER = ("skills/create-factory/templates",)  # where older kit commits keep them
RECORD = ".agents/projects/template-version"
AFTER_UPDATE = """
Read the whole diff before committing. Text that merged cleanly can still be wrong here: a new
sentence about something this repository has none of, or one that restates a rule the repository
changed. Fix it to fit the repository and name it in the pull request.
In the pull request, list what the update changes in how agents work, one line each. A changed step
in .agents/projects/setup.md is one the project's coordinator has yet to run: name it and tell the
coordinator."""


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def templates_tree(kit: Path, commit: str) -> str | None:
    """The tree id of the templates folder at `commit`, under its current or a former path."""
    for folder in (TEMPLATES, *FORMER):
        found = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{commit}:{folder}"], cwd=kit, capture_output=True, text=True)
        if found.stdout.strip():
            return found.stdout.strip()
    return None


def files_of(kit: Path, tree: str) -> dict[str, str]:
    """The templates in a templates-folder tree, by path inside the folder."""
    return {n: git(kit, "show", f"{tree}:{n}") for n in git(kit, "ls-tree", "-r", "--name-only", tree).splitlines()}


def base_tree(kit: Path, recorded: str, base_commit: str | None) -> str:
    """The templates tree to merge from: the one at `base_commit` when given, else the recorded one."""
    if base_commit:
        tree = templates_tree(kit, base_commit)
        if tree is None:
            sys.exit(f"{base_commit} has no {TEMPLATES}: name a kit commit that has the templates.")
        return tree
    if subprocess.run(["git", "cat-file", "-t", recorded], cwd=kit, capture_output=True, text=True).stdout.strip() != "tree":
        sys.exit(
            f"Template version {recorded} is not in the history of {KIT}. "
            "Pass --base <the kit commit whose templates this repository last took>, found by the date the record last changed."
        )
    if not git(kit, "ls-tree", "--name-only", recorded, "--", "PROJECTS.md").strip():
        sys.exit(f"Template version {recorded} is not a templates folder: pass --base <the kit commit whose templates this repository last took>.")
    if recorded not in git(kit, "rev-list", "--objects", BRANCH).split():
        sys.exit(
            f"Template version {recorded} came from another branch of {KIT} than {BRANCH}. To move this "
            f"repository to {BRANCH}, pass --base <the {BRANCH} commit closest to the templates it last took>."
        )
    return recorded


def merge(ours: Path, base: str, theirs: str, tmp: Path) -> bool:
    """Merge the template's change into `ours` in place; False when it left conflict markers.

    Line endings are set aside for the merge, so a CRLF checkout merges line by line; a file that
    was all CRLF is written back as CRLF.
    """
    raw = ours.read_bytes()
    crlf = raw.count(b"\r\n") == raw.count(b"\n") > 0
    for name, data in (("ours", raw.replace(b"\r\n", b"\n")), ("base", base.encode()), ("theirs", theirs.encode())):
        (tmp / name).write_bytes(data)
    done = subprocess.run(
        ["git", "merge-file", "--diff3", "-L", "this repository", "-L", "old template", "-L", "new template",
         str(tmp / "ours"), str(tmp / "base"), str(tmp / "theirs")],
        capture_output=True,
    )
    if done.returncode < 0 or done.returncode > 127:
        sys.exit(f"git merge-file failed on {ours}: {done.stderr.decode()}")
    merged = (tmp / "ours").read_bytes()
    ours.write_bytes(merged.replace(b"\n", b"\r\n") if crlf else merged)
    return done.returncode == 0


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def unresolved(repo: Path, names: Iterable[str]) -> list[str]:
    return [n for n in names if (repo / n).exists() and "<<<<<<< this repository" in (repo / n).read_text()]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("checkout", type=Path)
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--record", action="store_true")
    how.add_argument("--base")
    args = parser.parse_args()
    record_only, base_arg = args.record, args.base
    repo = args.checkout.resolve()
    if not (repo / ".git").exists():
        sys.exit(f"{repo} is not the top of a git checkout.")
    record = repo / RECORD
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        kit = tmp / "kit"
        if subprocess.run(["git", "clone", "--quiet", "--bare", "--branch", BRANCH, KIT, str(kit)]).returncode != 0:
            sys.exit(f"Could not clone {KIT}: this needs git and network access to it.")
        new_id = templates_tree(kit, "HEAD")
        if new_id is None:
            sys.exit(f"{KIT} has no {TEMPLATES} on its {BRANCH} branch.")
        new = files_of(kit, new_id)
        left = unresolved(repo, new)
        if left:
            sys.exit("Resolve the conflict markers first: " + ", ".join(left))

        if record_only:
            pass
        elif not record.exists():
            kept = False
            for name, text in new.items():
                target = repo / name
                if target.exists():
                    kept = True
                    print(f"kept      {name} (already in the repository, not from the template)")
                    continue
                write(target, text)
                print(f"added     {name}")
            if kept:
                sys.exit("No version recorded: bring the kept files level with the template, then rerun with --record.")
        else:
            old_id = record.read_text().strip()
            if old_id == new_id:
                print("Already at the newest template.")
                return
            if git(repo, "status", "--porcelain", "--", *new, RECORD).strip():
                sys.exit("Commit the process files first, so the merge can be reviewed and undone.")
            base = files_of(kit, base_tree(kit, old_id, base_arg))
            for name, text in new.items():
                target = repo / name
                if name not in base:
                    if not target.exists():
                        write(target, text)
                        print(f"added     {name} (fill in this repository's values)")
                    else:
                        print(f"kept      {name} (new in the template, already here: rewrite it as the template with this repository's values and rules)")
                elif not target.exists():
                    print(f"skipped   {name} (the repository removed it)")
                elif base[name] == text:
                    continue
                elif merge(target, base[name], text, tmp):
                    print(f"merged    {name}")
                else:
                    print(f"CONFLICT  {name} (take the template's new wording with this repository's values; where the two disagree on a rule, keep the repository's rule and name the place in the pull request)")
            for name in base.keys() - new.keys():
                print(f"removed upstream: {name} (carry this repository's values to the file that replaced it, then delete it unless the repository still uses it)")
            print(AFTER_UPDATE)
        write(record, new_id + "\n")
        if unresolved(repo, new):
            sys.exit(1)


if __name__ == "__main__":
    main()
