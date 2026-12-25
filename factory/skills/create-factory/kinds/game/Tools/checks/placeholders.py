#!/usr/bin/env python3
"""List the placeholders still in the game, and with --release fail while there are any.

A placeholder is an asset or effect that stands in for a finished one. The text file
`<asset>.placeholder.txt` beside it marks it, and says what it stands for and which queue item
finishes it.
"""

import sys
from pathlib import Path


def lines(project: Path) -> list[str]:
    """One line for each placeholder: its file, and what it stands for."""
    found = sorted(p for p in project.rglob("*.placeholder.txt") if not {"Intermediate", "Saved", "DerivedDataCache"} & set(p.parts))
    return [f"{p.relative_to(project).as_posix()}: {p.read_text(encoding='utf-8').strip()}" for p in found]


if __name__ == "__main__":
    left = lines(Path(__file__).resolve().parents[2])
    print("\n".join(left))
    sys.exit(bool(left) and "--release" in sys.argv[1:])
