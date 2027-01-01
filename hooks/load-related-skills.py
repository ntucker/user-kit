#!/usr/bin/env python3
"""SessionStart hook: tell the model to load every skill a task needs, not only the first.

Without this line, Claude Code usually loads one skill or none, so a skill that another
one names (skill "agent-instructions" from skill "skills-best-practices") is skipped.
Only Claude Code passes hook output to the model; Cursor's `agent` runs the hook and
drops it. Cloud Agents and Cursor desktop should get the line from the rule this hook reads
(untested with this plugin; see cursor-desktop-check.md). evals/load-related-skills/run.py measures whether the line is
still needed.
"""
import json
from pathlib import Path

RULE = Path(__file__).resolve().parent.parent / "rules" / "load-related-skills.mdc"
LINE = RULE.read_text(encoding="utf-8").split("\n---\n", 1)[1].strip()

print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": LINE}}))
