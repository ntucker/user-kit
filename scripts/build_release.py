#!/usr/bin/env python3
"""Build the public release tree that the Claude and Cursor marketplaces list.

The marketplaces read the `release` branch, not `main`, so that a listing moves only
when a release is cut, and so that `main` keeps the shape GOALS.md requires. The tree
holds the Cursor plugin at its root and the Claude Code plugin in `claude/`, like `main`,
minus what only works for the author: skill `create-factory`, the skills' eval fixtures,
and maintainer notes. `public/` supplies the README, the public manifest fields, and the
icon (`public/icon.png`, a square PNG of 512 to 2048 px, when there is one).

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
SOURCES = ("skills", "agents", "rules", "hooks", "workflows", "claude")
PRIVATE_SKILLS = ("create-factory",)
MAINTAINER_NOTES = ("hooks/cursor-desktop-check.md",)
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


def excluded(path: str) -> bool:
    rel = path.removeprefix("claude/")
    parts = rel.split("/")
    return (
        (parts[0] == "skills" and len(parts) > 2 and (parts[1] in PRIVATE_SKILLS or "evals" in parts[2:-1]))
        or rel in MAINTAINER_NOTES
        or path == "claude/.claude-plugin/plugin.json"
    )


def tracked() -> list[str]:
    listing = subprocess.run(
        ["git", "ls-files", "-z", "--", *SOURCES], cwd=ROOT, capture_output=True, check=True, text=True
    ).stdout
    return sorted(name for name in listing.split("\0") if name and (ROOT / name).is_file())


def manifest(path: str, version: str) -> dict:
    data = json.loads((ROOT / path).read_text())
    data.update(json.loads((PUBLIC / "plugin.json").read_text()))
    data["version"] = version
    return data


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

    for path in (".cursor-plugin/marketplace.json", ".claude-plugin/marketplace.json"):
        market = json.loads((ROOT / path).read_text())
        market["plugins"] = [p for p in market["plugins"] if p["name"] == "user-kit"]
        market["plugins"][0]["description"] = cursor["description"]
        market["metadata"] = {"description": cursor["description"]}
        write_json(out / path, market)

    leftovers = [
        str(path.relative_to(out))
        for path in out.rglob("*")
        if path.is_file() and any(name.encode() in path.read_bytes() for name in PRIVATE_SKILLS)
    ]
    if leftovers:
        sys.exit(f"these release files still name a left-out skill: {leftovers}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
