#!/usr/bin/env python3
"""List the placeholders still in the game, and with --release fail while there are any.

A placeholder is an asset or effect that stands in for a finished one. The text file
`<asset>.placeholder.txt` beside it marks it, and says what it stands for and which queue item
finishes it.
"""

import sys
from pathlib import Path


def placeholders(project: Path) -> list[Path]:
    return sorted(p for p in project.rglob("*.placeholder.txt") if not {"Intermediate", "Saved", "DerivedDataCache"} & set(p.parts))


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    left = placeholders(root)
    for path in left:
        print(f"{path.relative_to(root).as_posix()}: {path.read_text(encoding='utf-8').strip()}")
    sys.exit(bool(left) and "--release" in sys.argv[1:])
