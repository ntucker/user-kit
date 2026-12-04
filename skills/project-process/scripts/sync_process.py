#!/usr/bin/env python3
"""Copy the project-process templates into a repository, or merge their upstream changes into it.

    python3 sync_process.py <repository checkout>

The repository records the template version it last took in `.agents/projects/template-version`
(the git tree id of the templates folder). With no record, every template file the repository
lacks is copied in. With one, each file gets a three-way merge: the repository's file, the
template at the recorded version, and the template now. What the repository changed stays; a
part both changed is left with conflict markers and reported.

Templates come from a fresh clone of the kit, so the recorded version can be found in its history.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

KIT = os.environ.get("USER_KIT_URL", "https://github.com/ntucker/user-kit")
TEMPLATES = "skills/project-process/templates"
RECORD = ".agents/projects/template-version"


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def tree_id(kit: Path, commit: str) -> str:
    return git(kit, "rev-parse", f"{commit}:{TEMPLATES}").strip()


def files_at(kit: Path, commit: str) -> dict[str, str]:
    names = git(kit, "ls-tree", "-r", "--name-only", commit, "--", TEMPLATES).splitlines()
    return {n[len(TEMPLATES) + 1 :]: git(kit, "show", f"{commit}:{n}") for n in names}


def commit_with_tree(kit: Path, wanted: str) -> str | None:
    for commit in git(kit, "log", "--format=%H", "--", TEMPLATES).splitlines():
        if tree_id(kit, commit) == wanted:
            return commit
    return None


def merge(ours: Path, base: str, theirs: str, tmp: Path) -> bool:
    """Merge the template's change into `ours` in place; False when it left conflict markers."""
    (tmp / "base").write_text(base)
    (tmp / "theirs").write_text(theirs)
    done = subprocess.run(
        ["git", "merge-file", "-L", "this repository", "-L", "old template", "-L", "new template",
         str(ours), str(tmp / "base"), str(tmp / "theirs")],
        capture_output=True,
    )
    if done.returncode < 0 or done.returncode > 127:
        sys.exit(f"git merge-file failed on {ours}: {done.stderr.decode()}")
    return done.returncode == 0


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    repo = Path(sys.argv[1]).resolve()
    record = repo / RECORD
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        kit = tmp / "kit"
        if subprocess.run(["git", "clone", "--quiet", KIT, str(kit)]).returncode != 0:
            sys.exit(f"Could not clone {KIT}: this needs git and network access to it.")
        new = files_at(kit, "HEAD")
        new_id = tree_id(kit, "HEAD")

        if not record.exists():
            for name, text in new.items():
                target = repo / name
                if target.exists():
                    print(f"kept      {name} (already in the repository, not from the template)")
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text)
                print(f"added     {name}")
        else:
            old_id = record.read_text().strip()
            if old_id == new_id:
                print("Already at the newest template.")
                return
            base_commit = commit_with_tree(kit, old_id)
            if base_commit is None:
                sys.exit(f"Template version {old_id} is not in the history of {KIT}.")
            base = files_at(kit, base_commit)
            for name, text in new.items():
                target = repo / name
                if name not in base:
                    if not target.exists():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text(text)
                        print(f"added     {name}")
                elif not target.exists():
                    print(f"skipped   {name} (the repository removed it)")
                elif base[name] == text:
                    continue
                elif merge(target, base[name], text, tmp):
                    print(f"merged    {name}")
                else:
                    print(f"CONFLICT  {name} (resolve the markers)")
            for name in base.keys() - new.keys():
                print(f"removed upstream: {name} (delete it here unless the repository still uses it)")
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(new_id + "\n")


if __name__ == "__main__":
    main()
