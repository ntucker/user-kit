#!/usr/bin/env python3
"""Build the public release tree for the Claude, Cursor, and Codex marketplaces.

The marketplaces read the `release` branch, not `main`, so that a listing moves only
when a release is cut, and so that `main` keeps the shape GOALS.md requires. The tree
holds user-kit (at the root for Cursor and Codex, in `claude/` for Claude Code), its packs
(`packs/<pack>/`, Claude Code only), and the Claude plugins in LISTED with their dependencies, laid out as on `main`, minus what users do
not need: the skills' eval fixtures, test folders, and maintainer notes. Only user-kit is
listed for Cursor until the Cursor version of factory exists. `public/` supplies user-kit's
README, its public manifest fields, and the icon (`public/icon.png`, a square PNG of 512 to
2048 px, when there is one).

    python3 scripts/build_release.py --out DIR --version 1.2.0

`.github/workflows/release.yml` runs it and commits the tree to `release`.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
CURSOR_ROOT = ("skills", "agents", "rules", "hooks")  # the Cursor user-kit plugin, at the repository root
CODEX_MANIFEST = "plugin.json"
CODEX_MARKETPLACE = ".agents/plugins/marketplace.json"
LISTED = ("user-kit", "factory")  # the Claude plugins to publish, with every pack (marketplace source under packs/); their dependencies ship with them
MAINTAINER_NOTES = ("hooks/cursor-desktop-check.md",)
# Text in shipped files that points at main, and what the release says instead, so that what
# the release installs, links to and updates from is the release branch. The third field, when set,
# names the one place a rewrite must match, exactly once, or the release would compare template
# versions with main's.
TO_RELEASE = (
    (re.compile(r"claude plugin marketplace add ntucker/user-kit(?![#\w/.-])"), "claude plugin marketplace add ntucker/user-kit#release", None),
    (re.compile(r"ntucker/user-kit/(tree|blob)/main/"), r"ntucker/user-kit/\1/release/", None),
    (re.compile(r"--branch main (https://github\.com/ntucker/user-kit)(?![\w.-])"), r"--branch release \1", "setup.md's weekly version check"),
    # the claude.ai form has no documented way to name a branch, so the release points at its own listing
    (re.compile(r"Select Add, then Add marketplace, then Add from a repository\. Enter `ntucker/user-kit`\. Turn on\s+Sync automatically for it, or your plugins can go out of date\."), "Find the marketplace that lists `factory` by Nathaniel Tucker.", "the contributor guide's account step"),
    (re.compile(r" Until Claude's directory lists it, add `ntucker/user-kit` there as a marketplace first, and turn on Sync automatically for it\."), "", "factory's README, on the account plugins"),
    (re.compile(r'^BRANCH = "main"', re.M), 'BRANCH = "release"', "sync_process.py's clone"),
)
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text())


def shipped() -> dict[str, str]:
    """Claude plugin name -> folder: LISTED and everything they depend on, from main's marketplace."""
    folders = {p["name"]: p["source"].removeprefix("./") for p in read_json(ROOT / ".claude-plugin/marketplace.json")["plugins"]}
    found: dict[str, str] = {}
    todo = [*LISTED, *(name for name, folder in folders.items() if folder.startswith("packs/"))]
    while todo:
        name = todo.pop(0).split("@")[0]
        if name not in found:
            found[name] = folders[name]
            todo += read_json(ROOT / found[name] / ".claude-plugin/plugin.json").get("dependencies", [])
    return found


def excluded(path: str) -> bool:
    parts = path.split("/")
    root = 2 if parts[0] in ("mods", "packs") else 1  # depth of a plugin's own folders
    in_tests = len(parts) > root + 1 and parts[root] == "tests"
    in_skill = "skills" in parts and "evals" in parts[parts.index("skills") + 2 : -1]
    return in_skill or in_tests or path.removeprefix("claude/") in MAINTAINER_NOTES


def tracked(sources: list[str]) -> list[str]:
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--", *sources], cwd=ROOT, capture_output=True, check=True, text=True
    ).stdout
    return sorted(name for name in listing.split("\0") if name and (ROOT / name).is_file())


def manifest(path: str, version: str) -> dict:
    """The manifest at `path` with the release version, and for user-kit the public fields."""
    data = read_json(ROOT / path)
    if data["name"] == "user-kit":
        data.update(read_json(PUBLIC / "plugin.json"))
    data["version"] = version
    return data


def table_first_cells(markdown: str):
    """The first cell of each table row outside code fences, which open and close as in CommonMark."""
    fence = ""  # the open fence's marker
    for line in markdown.split("\n"):
        marker = re.match(r" {0,3}(`{3,}|~{3,})", line)
        if fence:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not line[marker.end() :].strip(" \t"):
                fence = ""
        elif marker and not (marker[1][0] == "`" and "`" in line[marker.end() :]):
            fence = marker[1]
        elif line.startswith("|"):
            yield line.split("|")[1]


def check_readme(out: Path, folder: str) -> None:
    """Fail unless the first cell of some table row in the plugin's README names each of its parts."""
    plugin = out / folder
    parts = {d.name for d in (plugin / "skills").glob("*") if d.is_dir()} | {f.stem for f in (plugin / "agents").glob("*.md")} | {f.stem for f in (plugin / "workflows").glob("*.js")}
    readme = plugin / "README.md"
    text = readme.read_text() if readme.exists() else ""  # read_text turns CRLF and CR into LF
    listed = {name for cell in table_first_cells(text) for name in re.findall(r"`([^`]+)`", cell)}
    if missing := sorted(parts - listed):
        sys.exit(f"The README of {folder or 'the Cursor plugin'} does not list these shipped parts: {missing}")


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def copy_tree(out: Path, plugins: dict[str, str], folders: list[str]) -> None:
    """Copy what ships from main, then each plugin's README and LICENSE."""
    for name in tracked([*CURSOR_ROOT, *plugins.values()]):
        if not excluded(name):
            target = out / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, target)
    for folder in ("", plugins["user-kit"]):
        shutil.copy2(PUBLIC / "README.md", out / folder / "README.md")
    for folder in folders:
        shutil.copy2(ROOT / "LICENSE", out / folder / "LICENSE")


def point_at_release(out: Path) -> None:
    """Rewrite TO_RELEASE in every shipped text file; fail unless each rewrite that names its place matched once."""
    found = {place: 0 for _, _, place in TO_RELEASE if place}
    for path in [*out.rglob("*.md"), *out.rglob("*.py"), *out.rglob("*.sh")]:
        text = original = path.read_text()
        for main, release, place in TO_RELEASE:
            text, count = main.subn(release, text)
            if place:
                found[place] += count
        if text != original:
            path.write_text(text)
    for place, count in found.items():
        if count != 1:
            sys.exit(f"Found {count} matches to point at the release branch where {place} should hold one")


def write_manifests(out: Path, plugins: dict[str, str], folders: list[str], version: str) -> None:
    """Give every plugin the release version, so a changed plugin reaches existing installs, and
    user-kit its icon."""
    manifests = {
        path: manifest(path, version)
        for folder in folders
        for kind in (".claude-plugin", ".cursor-plugin")
        if (ROOT / (path := Path(folder, kind, "plugin.json").as_posix())).exists()
    }
    # The Codex description is skills-only; the public Cursor/Claude copy mentions subagents.
    manifests[CODEX_MANIFEST] = {**read_json(ROOT / CODEX_MANIFEST), "version": version}
    cursor = manifests[".cursor-plugin/plugin.json"]
    if (icon := PUBLIC / "icon.png").exists():
        for target in (out / "assets/logo.png", out / plugins["user-kit"] / ".claude-plugin/icon.png"):
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(icon, target)
        cursor["logo"] = "assets/logo.png"
    else:
        print("warning: no public/icon.png, so the listings get no icon (the Claude directory takes it only at first submission)", file=sys.stderr)
    for path, data in manifests.items():
        write_json(out / path, data)


def write_marketplaces(out: Path, plugins: dict[str, str]) -> None:
    """The Claude marketplace lists every shipped plugin; Cursor and Codex each list user-kit."""
    market = read_json(ROOT / ".claude-plugin/marketplace.json")
    market["plugins"] = [
        {"name": name, "source": f"./{folder}", "description": read_json(out / folder / ".claude-plugin/plugin.json")["description"]}
        for name, folder in plugins.items()
    ]
    write_json(out / ".claude-plugin/marketplace.json", market)
    description = read_json(out / ".cursor-plugin/plugin.json")["description"]
    market = read_json(ROOT / ".cursor-plugin/marketplace.json")
    market["plugins"] = [{**market["plugins"][0], "description": description}]
    market["metadata"] = {"description": description}
    write_json(out / ".cursor-plugin/marketplace.json", market)
    write_json(out / CODEX_MARKETPLACE, read_json(ROOT / CODEX_MARKETPLACE))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    if not VERSION.fullmatch(args.version):
        sys.exit(f"--version {args.version!r} is not MAJOR.MINOR.PATCH")
    if subprocess.run([sys.executable, str(ROOT / "scripts/build_claude_plugin.py"), "--check"], cwd=ROOT).returncode:
        sys.exit("claude/ is out of date: run scripts/build_claude_plugin.py first")
    out: Path = args.out
    if out.exists() and any(out.iterdir()):
        sys.exit(f"{out} is not empty")

    plugins = shipped()
    folders = ["", *plugins.values()]  # "" is the Cursor user-kit plugin at the root
    copy_tree(out, plugins, folders)
    point_at_release(out)
    write_manifests(out, plugins, folders, args.version)
    write_marketplaces(out, plugins)
    for folder in folders:
        check_readme(out, folder)
    return 0


if __name__ == "__main__":
    sys.exit(main())
