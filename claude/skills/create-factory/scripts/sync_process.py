#!/usr/bin/env python3
"""Copy the factory templates into a repository, or merge their upstream changes into it.

    python3 sync_process.py <repository checkout> [--sets <set>,<set>] [--record | --base <kit commit>]

The templates come in sets: the process files in `templates/`, which every repository takes, and
the folders under `sets/` that `--sets` names, such as an app's workflow files. The repository
records the version of each set it took in `.agents/projects/template-version`, one
`<the set's folder> <its git tree id>` line each. A set with no line has every file the repository
lacks copied in. A set with one gets a three-way merge per file: the repository's file, the
template at the recorded version, and the template now. What the repository changed stays; a part
both changed is left with conflict markers and reported, and the script exits non-zero while any
marker remains.

--sets <a>,<b>  also take these sets. Recorded sets are taken without being named. To drop a set,
                delete its line from the record and the files the repository no longer wants.
                A set's folder is its name in every repository's record, so it is never renamed:
                add a new set and retire the old one.
--record        write the current version of each set taken and change nothing else: for a
                repository whose own files were brought level with the template by hand.
--base <commit> merge from the templates at that kit commit, when a recorded version is no longer
                in the kit's history.

Templates come from a fresh clone of the kit, so a recorded version can be found in its history.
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
SKILL = "skills/create-factory"
RECORD = ".agents/projects/template-version"
PROCESS = "templates"  # the set every repository takes; like every set, named by its folder in the skill
SETS = "sets/"  # where the sets a repository chooses are
AFTER_UPDATE = """
Read the whole diff before committing. Text that merged cleanly can still be wrong here: a new
sentence about something this repository has none of, or one that restates a rule the repository
changed. Fix it to fit the repository and name it in the pull request.
In the pull request, list what the update changes in how agents work, one line each. A changed step
in .agents/projects/setup.md is one the project's coordinator has yet to run: name it and tell the
coordinator."""


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def sets_at(kit: Path, commit: str) -> list[str]:
    """The sets a repository may add to the process files, as --sets names them."""
    return [p.removeprefix(f"{SKILL}/{SETS}") for p in git(kit, "ls-tree", "-d", "--name-only", commit, f"{SKILL}/{SETS}").splitlines()]


def tree_id(kit: Path, commit: str, name: str) -> str:
    found = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{commit}:{SKILL}/{name}"], cwd=kit, capture_output=True, text=True)
    return found.stdout.strip()  # empty for a commit without the folder


def files_at(kit: Path, commit: str, name: str) -> dict[str, str]:
    root = f"{SKILL}/{name}"
    names = git(kit, "ls-tree", "-r", "--name-only", commit, "--", root).splitlines()
    return {n.removeprefix(root + "/"): git(kit, "show", f"{commit}:{n}") for n in names}


def commit_with_version(kit: Path, name: str, wanted: str) -> str | None:
    for commit in git(kit, "log", "--format=%H", "--", f"{SKILL}/{name}").splitlines():
        if tree_id(kit, commit, name) == wanted:
            return commit
    return None


def base_files(kit: Path, name: str, version: str, base_arg: str | None) -> dict[str, str]:
    """The set's files at the version the repository recorded, or at the commit the caller named."""
    commit = commit_with_version(kit, name, version) or base_arg
    if commit is None:
        sys.exit(
            f"Version {version} of {name} is not in the history of {KIT}. "
            "Pass --base <the kit commit whose templates this repository last took>, found by the date the record last changed."
        )
    base = files_at(kit, commit, name)
    if not base:
        sys.exit(f"{commit} has no {name}: name a kit commit that has it.")
    return base


def read_record(record: Path) -> dict[str, str]:
    """The version of each set taken. A record from before there were sets is one id, the process files'."""
    if not record.exists():
        return {}
    lines = [line.split() for line in record.read_text().splitlines() if line.strip()]
    if len(lines) == 1 and len(lines[0]) == 1:
        return {PROCESS: lines[0][0]}
    if any(len(line) != 2 for line in lines):
        sys.exit(f"{record} should hold one `<folder> <version>` line per set, such as `sets/app <id>`.")
    return dict(lines)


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


def copy_new(repo: Path, new: dict[str, str]) -> bool:
    """Add the set's files the repository lacks; False when it already had one, which is then not the template's."""
    level = True
    for name, text in new.items():
        if (repo / name).exists():
            level = False
            print(f"kept      {name} (already in the repository, not from the template)")
        else:
            write(repo / name, text)
            print(f"added     {name}")
    return level


def merge_set(repo: Path, base: dict[str, str], new: dict[str, str], fill_in: bool, tmp: Path) -> None:
    for name, text in new.items():
        target = repo / name
        if name not in base:
            if not target.exists():
                write(target, text)
                print(f"added     {name}" + (" (fill in this repository's values)" if fill_in else ""))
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--sets", type=lambda value: value.split(","), action="extend", default=[])
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--record", action="store_true")
    how.add_argument("--base")
    args = parser.parse_args()
    repo = args.checkout.resolve()
    if not (repo / ".git").exists():
        sys.exit(f"{repo} is not the top of a git checkout.")
    record = repo / RECORD
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        kit = tmp / "kit"
        if subprocess.run(["git", "clone", "--quiet", "--bare", KIT, str(kit)]).returncode != 0:
            sys.exit(f"Could not clone {KIT}: this needs git and network access to it.")
        if not tree_id(kit, "HEAD", PROCESS):
            sys.exit(f"{KIT} has no {SKILL}/{PROCESS} on its default branch.")
        if args.base and subprocess.run(["git", "cat-file", "-e", f"{args.base}^{{commit}}"], cwd=kit, capture_output=True).returncode != 0:
            sys.exit(f"{args.base} is not a commit of {KIT}.")
        choices = sets_at(kit, "HEAD")
        unknown = [name for name in args.sets if name not in choices]
        if unknown:
            sys.exit(f"No such set: {', '.join(unknown)}. --sets takes these, comma-separated: {', '.join(choices)}.")
        available = [PROCESS, *(SETS + name for name in choices)]
        versions = read_record(record)
        for name in versions.keys() - set(available):
            print(f"set gone  {name} (renamed or removed upstream: its files stay; take the set that replaced it with --sets, then delete this line from {RECORD})")
        taking = [name for name in dict.fromkeys([PROCESS, *versions, *(SETS + name for name in args.sets)]) if name in available]
        new = {name: files_at(kit, "HEAD", name) for name in taking}
        every_file = [file for files in new.values() for file in files]
        left = unresolved(repo, every_file)
        if left:
            sys.exit("Resolve the conflict markers first: " + ", ".join(left))

        ids = {name: tree_id(kit, "HEAD", name) for name in taking}
        behind = [] if args.record else [name for name in taking if versions.get(name, ids[name]) != ids[name]]
        if behind and git(repo, "status", "--porcelain", "--", *every_file, RECORD).strip():
            sys.exit("Commit the template files first, so the merge can be reviewed and undone.")
        bases = {name: base_files(kit, name, versions[name], args.base) for name in behind}

        kept = []
        for name in taking:
            if name in behind:
                merge_set(repo, bases[name], new[name], name == PROCESS, tmp)
            elif name not in versions and not args.record:
                if not copy_new(repo, new[name]):
                    kept.append(name)
                    continue
            versions[name] = ids[name]
        before = record.read_text() if record.exists() else ""
        after = "".join(f"{name} {version}\n" for name, version in versions.items())
        if versions:
            write(record, after)
        if behind:
            print(AFTER_UPDATE)
        elif before == after and not kept:
            print("Already at the newest template.")
        if kept:
            asked = ",".join(name.removeprefix(SETS) for name in kept if name != PROCESS)
            again = "--record" + (f" --sets {asked}" if asked else "")
            sys.exit(f"The kept files are not the template's, so their set's version is not recorded. Bring them level with the template, then rerun with {again}.")
        if unresolved(repo, every_file):
            sys.exit(1)


if __name__ == "__main__":
    main()
