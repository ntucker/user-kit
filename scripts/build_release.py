#!/usr/bin/env python3
"""Build the public release tree that the Claude and Cursor marketplaces list.

The marketplaces read the `release` branch, not `main`, so that a listing moves only
when a release is cut, and so that `main` keeps the shape GOALS.md requires. The tree
holds the user-kit plugin (for Cursor at its root, for Claude Code in `claude/`), the factory
plugin in `factory/` and the work-queue mod it depends on, like `main`, minus what users do
not need: the skills' eval fixtures, the mods' tests, the other mods, and maintainer notes.
Only user-kit is listed for Cursor until the Cursor version of factory exists. `public/` supplies the README, the public manifest fields, and the icon
(`public/icon.png`, a square PNG of 512 to 2048 px, when there is one).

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
SOURCES = ("skills", "agents", "rules", "hooks", "workflows", "claude", "factory", "mods/work-queue")
MAINTAINER_NOTES = ("hooks/cursor-desktop-check.md",)
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


# Plugins the Claude marketplace lists: name -> folder. Their manifests get the release
# version, except a mod's, which keeps its own.
CLAUDE_PLUGINS = {"user-kit": "claude", "factory": "factory", "work-queue": "mods/work-queue"}
REWRITTEN = ("claude/.claude-plugin/plugin.json", "factory/.claude-plugin/plugin.json", "factory/.cursor-plugin/plugin.json")


def excluded(path: str) -> bool:
    parts = path.split("/")
    in_skill = "skills" in parts and "evals" in parts[parts.index("skills") + 2 : -1]
    return (
        in_skill
        or (parts[0] == "mods" and "tests" in parts[2:-1])
        or path.removeprefix("claude/") in MAINTAINER_NOTES
        or path in REWRITTEN
    )


def tracked() -> list[str]:
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--", *SOURCES], cwd=ROOT, capture_output=True, check=True, text=True
    ).stdout
    return sorted(name for name in listing.split("\0") if name and (ROOT / name).is_file())


def manifest(path: str, version: str, public: bool = True) -> dict:
    data = json.loads((ROOT / path).read_text())
    if public:
        data.update(json.loads((PUBLIC / "plugin.json").read_text()))
    data["version"] = version
    return data


def check_readme(readme: Path, names: set[str]) -> None:
    """Fail unless the first cell of some table row in `readme` names each part."""
    listed = {
        name
        for line in readme.read_text().splitlines()
        if line.startswith("|")
        for name in re.findall(r"`([^`]+)`", line.split("|")[1])
    }
    if missing := sorted(names - listed):
        sys.exit(f"{readme.relative_to(ROOT)} does not list these shipped parts: {missing}")


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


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

    for name in tracked():
        if not excluded(name):
            target = out / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, target)

    for plugin in (out, out / "claude"):
        shutil.copy2(PUBLIC / "README.md", plugin / "README.md")
    for plugin in (out, *(out / folder for folder in CLAUDE_PLUGINS.values())):
        shutil.copy2(ROOT / "LICENSE", plugin / "LICENSE")

    cursor = manifest(".cursor-plugin/plugin.json", args.version)
    claude = manifest("claude/.claude-plugin/plugin.json", args.version)
    if (icon := PUBLIC / "icon.png").exists():
        for target in (out / "assets/logo.png", out / "claude/.claude-plugin/icon.png"):
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(icon, target)
        cursor["logo"] = "assets/logo.png"
    write_json(out / ".cursor-plugin/plugin.json", cursor)
    write_json(out / "claude/.claude-plugin/plugin.json", claude)
    for path in ("factory/.claude-plugin/plugin.json", "factory/.cursor-plugin/plugin.json"):
        write_json(out / path, manifest(path, args.version, public=False))

    def entry(name: str, folder: str) -> dict:
        data = json.loads((out / folder / ".claude-plugin/plugin.json").read_text())
        return {"name": name, "source": f"./{folder}", "description": data["description"]}

    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
    market["plugins"] = [entry(name, folder) for name, folder in CLAUDE_PLUGINS.items()]
    market["metadata"] = {"description": "Skills and subagents for coding agents (user-kit), and the factory process plugin."}
    write_json(out / ".claude-plugin/marketplace.json", market)
    market = json.loads((ROOT / ".cursor-plugin/marketplace.json").read_text())
    market["plugins"] = [{**market["plugins"][0], "description": cursor["description"]}]
    market["metadata"] = {"description": cursor["description"]}
    write_json(out / ".cursor-plugin/marketplace.json", market)

    check_readme(PUBLIC / "README.md", {d.name for d in (out / "claude/skills").iterdir()} | {f.stem for f in (out / "agents").glob("*.md")})
    check_readme(ROOT / "factory/README.md", {d.name for d in (out / "factory/skills").iterdir()} | {f.stem for f in (out / "factory/workflows").glob("*.js")})
    return 0


if __name__ == "__main__":
    sys.exit(main())
