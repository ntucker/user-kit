#!/usr/bin/env python3
"""Copy the project process templates into a repository, or merge their upstream changes into it.

    python3 sync_process.py <repository checkout> [--kind <kind>] [--record [<kit commit>] | --base <kit commit>]

The repository records the template version it last took in `.agents/projects/template-version`
(the git tree id of the templates folder). With no record, every template file the repository
lacks is copied in. With one, each file gets a three-way merge: the repository's file, the
template at the recorded version, and the template now. What the repository changed stays; a
part both changed is left with conflict markers and reported, and the script exits non-zero
while any marker remains. A template in SECTIONS is one section of the repository's file, from a
line equal to the template's first line through one equal to its last (marker lines). An update
finds it by the current template's marker lines, else by those of the recorded one, and merges it
there; a section found by neither is added at the end of the file, unless its marker lines are
unchanged (then the repository removed it).

--kind <kind>   also take the files only that kind of project has (`kinds/<kind>/`, such as `game`). They
                are recorded in `template-version-<kind>` beside the other record, and every later run
                updates both sets.
--record        write the current template version where none is recorded, and change nothing else: for
                a repository whose own process files were brought level with the template by hand. With a
                kit commit, the version there: the one they were compared with.
--base <commit> merge from the templates at that kit commit, for each set whose recorded version is no
                longer in the kit's history.

Templates come from a fresh clone of the kit, so the recorded version can be found in its history.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from pathlib import Path

KIT = os.environ.get("USER_KIT_URL", "https://github.com/ntucker/user-kit")
BRANCH = "main"  # the public release build points this at its own branch
TEMPLATES = "factory/skills/create-factory/templates"
FORMER = ("skills/create-factory/templates",)  # where older kit commits keep them
KINDS = "factory/skills/create-factory/kinds"
RECORD = ".agents/projects/template-version"
KIND = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SECTIONS = ("README.md",)
UNMARKED = "If the file already had this section without the marker lines, move its values and added lines into the new copy and delete the old one."
REMARKED = "Its last line changed: if this repository had added lines to the section after the old last line, move them inside the closing marker."
# a value the repository fills in: a list item whose value, to the end of its line, starts with an angle-bracket span
VALUE = re.compile(r"^- [^:\n]+: (`?<.*)$", re.M)
AFTER_UPDATE = """
Read the whole diff before committing. Text that merged cleanly can still be wrong here: a new
sentence about something this repository has none of, or one that restates a rule the repository
changed. Fix it to fit the repository and name it in the pull request.
In the pull request, list what the update changes in how agents work, one line each. A changed step
in .agents/projects/setup.md is one the project's coordinator has yet to run: name it and tell the
coordinator."""


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


class TemplateSet:
    """Templates that share one record: the ones every factory has, or those of one kind of project."""

    def __init__(self, kind: str | None = None):
        self.folders = (f"{KINDS}/{kind}",) if kind else (TEMPLATES, *FORMER)
        self.record = f"{RECORD}-{kind}" if kind else RECORD
        self.always = f".agents/projects/{kind}.md" if kind else "PROJECTS.md"  # a file every version has

    def tree(self, kit: Path, commit: str) -> str | None:
        """The tree id of its folder at `commit`, under its current or a former path."""
        for folder in self.folders:
            found = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{commit}:{folder}"], cwd=kit, capture_output=True, text=True)
            if found.stdout.strip():
                return found.stdout.strip()
        return None


def sets_of(repo: Path, kind: str | None) -> list[TemplateSet]:
    """The sets this repository takes: the shared one, and each kind it has a record of or now asks for."""
    recorded = {path.name.removeprefix("template-version-") for path in (repo / RECORD).parent.glob("template-version-*")}
    kinds = {name for name in recorded if KIND.fullmatch(name)}
    return [TemplateSet(), *map(TemplateSet, sorted(kinds | ({kind} if kind else set())))]


def files_of(kit: Path, tree: str) -> dict[str, str]:
    """The templates in a templates-folder tree, by path inside the folder."""
    return {n: git(kit, "show", f"{tree}:{n}") for n in git(kit, "ls-tree", "-r", "--name-only", tree).splitlines()}


def base_tree(kit: Path, templates: TemplateSet, recorded: str, base_commit: str | None) -> str:
    """The templates tree to merge from: the recorded one, or when the kit has none such, the one at `base_commit`."""
    kind = subprocess.run(["git", "cat-file", "-t", recorded], cwd=kit, capture_output=True, text=True).stdout.strip()
    if kind == "tree" and git(kit, "ls-tree", "--name-only", recorded, "--", templates.always).strip():
        return recorded
    if base_commit:
        tree = templates.tree(kit, base_commit)
        if tree is None:
            sys.exit(f"{base_commit} has no {templates.folders[0]}: name a kit commit that has the templates.")
        return tree
    sys.exit(
        f"{templates.record} names version {recorded}, which is no version of {templates.folders[0]} on the {BRANCH} branch of "
        f"{KIT}. If this repository's process came from another branch of the kit, update it with the create-factory skill from "
        f"that branch. Otherwise pass --base <the {BRANCH} commit whose templates it last took>, found by the date the record last changed."
    )


def merge_text(ours: str, base: str, theirs: str, tmp: Path) -> tuple[str, bool]:
    """The template's change merged into `ours`, and False when that left conflict markers."""
    for name, text in (("ours", ours), ("base", base), ("theirs", theirs)):
        write(tmp / name, text)
    done = subprocess.run(
        ["git", "merge-file", "--diff3", "-L", "this repository", "-L", "old template", "-L", "new template",
         str(tmp / "ours"), str(tmp / "base"), str(tmp / "theirs")],
        capture_output=True,
    )
    if done.returncode < 0 or done.returncode > 127:
        sys.exit(f"git merge-file failed: {done.stderr.decode()}")
    return (tmp / "ours").read_bytes().decode(), done.returncode == 0


def read(path: Path) -> tuple[str, bool]:
    """The file's text with LF line endings, and whether it was all CRLF, so it can be written back so."""
    raw = path.read_bytes()
    return raw.replace(b"\r\n", b"\n").decode(), raw.count(b"\r\n") == raw.count(b"\n") > 0


def write(path: Path, text: str, crlf: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode())


def split_section(text: str, bounds: tuple[str, str]) -> tuple[str, str, str] | None:
    """`text` split around its lines from one equal to `bounds[0]` through the next equal to `bounds[1]`,
    surrounding spaces aside; None without them."""
    lines = (text if text.endswith("\n") else text + "\n").splitlines(keepends=True)
    stripped = [line.strip() for line in lines]
    first, last = bounds
    try:
        start = stripped.index(first)
        end = stripped.index(last, start + 1) + 1
    except ValueError:
        return None
    return "".join(lines[:start]), "".join(lines[start:end]), "".join(lines[end:])


def bounds_of(name: str, template: str) -> tuple[str, str] | None:
    """The marker lines that find a SECTIONS template's section: its first and last lines."""
    if name not in SECTIONS:
        return None
    lines = template.strip().split("\n")
    return lines[0].strip(), lines[-1].strip()


def label(name: str) -> str:
    return f"{name} section" if name in SECTIONS else name


class Target:
    """What a template is merged into: its file in the repository, or for a template in SECTIONS its
    section of that file, found by the first of `bounds` (marker lines) that matches."""

    def __init__(self, repo: Path, name: str, *bounds: tuple[str, str] | None):
        self.path = repo / name
        self.label = label(name)
        self.file, self.crlf = read(self.path) if self.path.exists() else (None, False)
        self.parts, self.found_by = None, None
        for each in bounds if self.file is not None else ():
            self.parts = ("", self.file, "") if each is None else split_section(self.file, each)
            if self.parts:
                self.found_by = each
                break
        # found by older marker lines whose last line the template replaced: lines after it are now outside
        self.last_moved = self.found_by is not None and self.found_by[1] != bounds[0][1]

    @property
    def exists(self) -> bool:
        return self.parts is not None

    @property
    def appended(self) -> bool:
        """Whether the file was there without the section, so `add` appends to it."""
        return self.file is not None and not self.exists

    def add(self, text: str) -> None:
        """Write the template where the repository has none: the file, or the section at its end."""
        write(self.path, text if self.file is None else self.file.rstrip("\n") + "\n\n" + text, self.crlf)

    def merge(self, base: str, theirs: str, tmp: Path) -> bool:
        before, ours, after = self.parts
        merged, clean = merge_text(ours, base, theirs, tmp)
        write(self.path, before + merged + after, self.crlf)
        return clean


def unresolved(repo: Path, names: Iterable[str]) -> list[str]:
    return [n for n in names if (repo / n).exists() and "<<<<<<< this repository" in (repo / n).read_text()]


def add_all(repo: Path, new: dict[str, str]) -> bool:
    """Copy in every template the repository lacks; False when it already had one of its own."""
    kept = False
    for name, text in new.items():
        target = Target(repo, name, bounds_of(name, text))
        if target.exists:
            kept = True
            print(f"kept      {target.label} (already in the repository, not from the template)")
            continue
        unmarked = f" ({UNMARKED})" if target.appended else ""
        target.add(text)
        print(f"added     {target.label}{unmarked}")
    return not kept


def merge_all(repo: Path, base: dict[str, str], new: dict[str, str], tmp: Path) -> None:
    """Merge what changed between two versions of the templates into the repository's files."""
    for name, text in new.items():
        now = bounds_of(name, text)
        took = bounds_of(name, base[name]) if name in base else now  # the markers the repository took
        target = Target(repo, name, now, took)
        if name not in base or (not target.exists and took != now):  # new, or never marked by the old lines
            if not target.exists:
                unmarked = f" {UNMARKED}" if target.appended else ""
                target.add(text)
                print(f"added     {target.label} (fill in this repository's values.{unmarked})")
            else:
                print(f"kept      {target.label} (new in the template, already here: rewrite it as the template with this repository's values, rules and added lines)")
        elif not target.exists:
            print(f"skipped   {target.label} (the repository removed or renamed it" + (", or changed a marker line" if name in SECTIONS else "") + ")")
        elif base[name] == text:
            continue
        elif target.merge(base[name], text, tmp):
            print(f"merged    {target.label}" + (f" ({REMARKED})" if target.last_moved else ""))
        else:
            print(f"CONFLICT  {target.label} (take the template's new wording with this repository's values; where the two disagree on a rule, keep the repository's rule and name the place in the pull request" + (f". {REMARKED}" if target.last_moved else "") + ")")
        if name in base and target.exists and base[name] != text:
            after = read(target.path)[0]
            for value in sorted(set(VALUE.findall(text)) - set(VALUE.findall(base[name]))):
                if value in after:
                    print(f"fill      {target.label}: {value} (move it from any file that states it now, or write none where the value allows it; where this file already states it, delete the new line)")
    for name in base.keys() - new.keys():
        print(f"removed upstream: {label(name)} (carry this repository's values to the file that replaced it, then delete it unless the repository still uses it)")


def record_missing(repo: Path, latest: list[tuple[TemplateSet, str, dict[str, str]]]) -> None:
    """Write the current version of each set that has none recorded."""
    missing = [(templates, new_id) for templates, new_id, _ in latest if not (repo / templates.record).exists()]
    for templates, _ in missing:
        if not (repo / templates.always).exists():
            sys.exit(f"Not recorded: this repository has no {templates.always}, so it never took these templates. Run without --record first.")
    for templates, new_id in missing:
        write(repo / templates.record, new_id + "\n")
        print(f"recorded  {templates.record}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--kind")
    how = parser.add_mutually_exclusive_group()
    how.add_argument("--record", nargs="?", const="HEAD")
    how.add_argument("--base")
    args = parser.parse_args()
    repo = args.checkout.resolve()
    if args.kind is not None and not KIND.fullmatch(args.kind):
        parser.error(f"--kind {args.kind}: a kind is a folder name in lower case, such as game")
    if not (repo / ".git").exists():
        sys.exit(f"{repo} is not the top of a git checkout.")
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        kit = tmp / "kit"
        if subprocess.run(["git", "clone", "--quiet", "--bare", "--no-local", "--single-branch", "--branch", BRANCH, KIT, str(kit)]).returncode != 0:
            sys.exit(f"Could not clone {KIT}: this needs git and network access to it.")
        latest = []
        for templates in sets_of(repo, args.kind):
            new_id = templates.tree(kit, args.record or "HEAD")
            if new_id is None:
                sys.exit(f"{KIT} has no {templates.folders[0]} at {args.record or BRANCH}.")
            latest.append((templates, new_id, files_of(kit, new_id)))
        names = [name for _, _, new in latest for name in new]
        left = unresolved(repo, names)
        if left:
            sys.exit("Resolve the conflict markers first: " + ", ".join(left))
        if args.record:
            return record_missing(repo, latest)

        recorded = {t.record: (repo / t.record).read_text().strip() for t, _, _ in latest if (repo / t.record).exists()}
        due = [(t, new_id, new) for t, new_id, new in latest if recorded.get(t.record) != new_id]
        behind = [t for t, _, _ in due if t.record in recorded]
        if behind and git(repo, "status", "--porcelain", "--", *names, *recorded).strip():
            sys.exit("Commit the process files first, so the merge can be reviewed and undone.")

        # every base is found before anything is written, so a run that can't finish changes nothing
        bases = {t.record: files_of(kit, base_tree(kit, t, recorded[t.record], args.base)) for t in behind}
        kept = []
        for templates, new_id, new in due:
            if templates.record in bases:
                merge_all(repo, bases[templates.record], new, tmp)
            elif not add_all(repo, new):
                kept.append(templates)
                continue
            write(repo / templates.record, new_id + "\n")
        if not due:
            print("Already at the newest template.")
        if behind:
            print(AFTER_UPDATE)
        if kept:
            again = f"--record {git(kit, 'rev-parse', '--short', 'HEAD').strip()}" + (f" --kind {args.kind}" if args.kind else "")
            sys.exit(f"Not recorded ({', '.join(t.record for t in kept)}): bring what was kept level with the template, then rerun with {again}.")
        if unresolved(repo, names):
            sys.exit(1)


if __name__ == "__main__":
    main()
