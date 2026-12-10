#!/usr/bin/env python3
"""Copy the project process templates into a repository, or merge their upstream changes into it.

    python3 sync_process.py <repository checkout> [--record | --base <kit commit>]

The repository records the template version it last took in `.agents/projects/template-version`
(the git tree id of the templates folder). With no record, every template file the repository
lacks is copied in. With one, each file gets a three-way merge: the repository's file, the
template at the recorded version, and the template now. What the repository changed stays; a
part both changed is left with conflict markers and reported, and the script exits non-zero
while any marker remains. A template in SECTIONS is one section of the repository's file, the part
under the template's first line (a heading): it is merged there, or added at the end of the file.

--record        write the current template version and change nothing else: for a repository whose
                own process files were brought level with the template by hand.
--base <commit> merge from the templates at that kit commit, when the recorded version is no longer
                in the kit's history.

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
RECORD = ".agents/projects/template-version"
SECTIONS = ("README.md",)
HEADING = re.compile(r" {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*")
FENCE = re.compile(r"[ \t]*(`{3,}|~{3,})")  # any indent: a fence in a list item is indented
HTML_END = {"<!--": "-->", "<pre": "</pre>", "<script": "</script>", "<style": "</style>", "<textarea": "</textarea>"}
# Markdown inside these HTML blocks is text (indented 4 or more, the line is code); a tag name ends at a space or ">".
HTML_BLOCK = re.compile(r" {0,3}(<!--|(?:" + "|".join(t for t in HTML_END if t != "<!--") + r")(?=[\s>]))", re.I)
# CommonMark's other HTML blocks: a line that opens or closes one of these tags starts a block that runs to a blank line.
BLOCK_TAGS = (
    "address article aside base basefont blockquote body caption center col colgroup dd details dialog dir div dl dt"
    " fieldset figcaption figure footer form frame frameset h1 h2 h3 h4 h5 h6 head header hr html iframe legend li link"
    " main menu menuitem nav noframes ol optgroup option p param search section summary table tbody td tfoot th thead"
    " title tr track ul"
).split()
HTML_TO_BLANK = re.compile(r" {0,3}</?(?:" + "|".join(BLOCK_TAGS) + r")(?=[ \t>]|/>|$)", re.I)
INLINE_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
REF_LINK = re.compile(r"\[([^\]]*)\](?:\[([^\]]*)\])?")  # [text][label], [text][] or [text]: a link only if label is defined
LINK_DEF = re.compile(r" {0,3}\[([^\]]+)\]:")  # matched at a line start
BLANK = "\n"  # html_end for a block that a blank line ends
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
            f"Template version {recorded} is not in the history of the {BRANCH} branch of {KIT}. If this repository's "
            "process came from another branch of the kit, update it with the create-factory skill from that branch. "
            f"Otherwise pass --base <the {BRANCH} commit whose templates it last took>, found by the date the record last changed."
        )
    if not git(kit, "ls-tree", "--name-only", recorded, "--", "PROJECTS.md").strip():
        sys.exit(f"Template version {recorded} is not a templates folder: pass --base <the kit commit whose templates this repository last took>.")
    return recorded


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


def normal(text: str) -> str:
    return " ".join(text.split()).casefold()


def heading_key(line: str, defined: frozenset[str] = frozenset()) -> tuple[int, str] | None:
    """A Markdown heading line's level and its text without closing hashes, link targets (a reference
    link's only when its label is in `defined`), emphasis and code marks, spacing or case; None for
    other lines."""
    found = HEADING.fullmatch(line.rstrip("\n"))
    if not found:
        return None
    ref = lambda m: m[1] if normal(m[2] or m[1]) in defined else m[0]
    text = re.sub(r"[*_`]", "", REF_LINK.sub(ref, INLINE_LINK.sub(r"\1", found[2] or "")))
    return len(found[1]), normal(text)


def markdown_lines(lines: list[str]):
    """The index and text of each line outside code fences and HTML blocks."""
    fence, html_end = "", ""
    for i, line in enumerate(lines):
        mark = FENCE.match(line)
        if fence:
            if mark and mark[1][0] == fence[0] and len(mark[1]) >= len(fence) and not line[mark.end():].strip():
                fence = ""
        elif html_end:
            if (not line.strip(" \t\n")) if html_end == BLANK else html_end in line.lower():
                html_end = ""
        elif mark and not (mark[1][0] == "`" and "`" in line[mark.end():]):  # a backtick after the run makes it inline code
            fence = mark[1]
        elif (html := HTML_BLOCK.match(line)) and HTML_END[html[1].lower()] not in line[html.end():].lower():
            html_end = HTML_END[html[1].lower()]
        elif HTML_TO_BLANK.match(line):
            html_end = BLANK
        else:
            yield i, line


def split_section(text: str, heading: str) -> tuple[str, str, str] | None:
    """`text` split around the section under `heading`, which runs to the next heading of its level or
    above outside code fences and HTML blocks, without its trailing blank lines; None when there is no such
    heading."""
    key = heading_key(heading)
    lines = (text if text.endswith("\n") else text + "\n").splitlines(keepends=True)
    defined = frozenset(normal(m[1]) for _, line in markdown_lines(lines) if (m := LINK_DEF.match(line)))
    start, end = None, len(lines)
    for i, line in markdown_lines(lines):
        if start is None and heading_key(line, defined) == key:
            start = i
        elif start is not None and (found := heading_key(line, defined)) and found[0] <= key[0]:
            end = i
            break
    if start is None:
        return None
    while not lines[end - 1].strip():
        end -= 1
    return "".join(lines[:start]), "".join(lines[start:end]), "".join(lines[end:])


def heading_of(name: str, template: str) -> str | None:
    """The heading that finds a SECTIONS template's section: its first line."""
    return template.split("\n", 1)[0] if name in SECTIONS else None


def label(name: str, heading: str | None) -> str:
    return f"{name} section {heading.lstrip('# ')!r}" if heading else name


class Target:
    """What a template is merged into: its file in the repository, or for a template in SECTIONS its
    section of that file."""

    def __init__(self, repo: Path, name: str, heading: str | None):
        self.path = repo / name
        self.label = label(name, heading)
        self.file, self.crlf = read(self.path) if self.path.exists() else (None, False)
        if self.file is None:
            self.parts = None
        elif heading is None:
            self.parts = ("", self.file, "")
        else:
            self.parts = split_section(self.file, heading)

    @property
    def exists(self) -> bool:
        return self.parts is not None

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
        if subprocess.run(["git", "clone", "--quiet", "--bare", "--no-local", "--single-branch", "--branch", BRANCH, KIT, str(kit)]).returncode != 0:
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
                target = Target(repo, name, heading_of(name, text))
                if target.exists:
                    kept = True
                    print(f"kept      {target.label} (already in the repository, not from the template)")
                    continue
                target.add(text)
                print(f"added     {target.label}")
            if kept:
                sys.exit("No version recorded: bring what was kept level with the template, then rerun with --record.")
        else:
            old_id = record.read_text().strip()
            if old_id == new_id:
                print("Already at the newest template.")
                return
            if git(repo, "status", "--porcelain", "--", *new, RECORD).strip():
                sys.exit("Commit the process files first, so the merge can be reviewed and undone.")
            base = files_of(kit, base_tree(kit, old_id, base_arg))
            for name, text in new.items():
                # the repository's section still carries the heading of the template it took
                target = Target(repo, name, heading_of(name, base.get(name, text)))
                if name not in base:
                    if not target.exists:
                        target.add(text)
                        print(f"added     {target.label} (fill in this repository's values)")
                    else:
                        print(f"kept      {target.label} (new in the template, already here: rewrite it as the template with this repository's values, rules and added lines)")
                elif not target.exists:
                    print(f"skipped   {target.label} (the repository removed or renamed it)")
                elif base[name] == text:
                    continue
                elif target.merge(base[name], text, tmp):
                    print(f"merged    {target.label}")
                else:
                    print(f"CONFLICT  {target.label} (take the template's new wording with this repository's values; where the two disagree on a rule, keep the repository's rule and name the place in the pull request)")
            for name in base.keys() - new.keys():
                print(f"removed upstream: {label(name, heading_of(name, base[name]))} (carry this repository's values to the file that replaced it, then delete it unless the repository still uses it)")
            print(AFTER_UPDATE)
        write(record, new_id + "\n")
        if unresolved(repo, new):
            sys.exit(1)


if __name__ == "__main__":
    main()
