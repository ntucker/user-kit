#!/usr/bin/env python3
"""SessionStart hook: tell the model to load every skill a task needs, not only the first.

Without this line, Claude Code usually loads one skill or none, so a skill that another
one names (skill "agent-instructions" from skill "skills-best-practices") is skipped.
Only Claude Code passes hook output to the model; Cursor's `agent` runs the hook and
drops it. evals/load-related-skills/run.py measures whether the line is still needed.
"""
import json

LINE = (
    "A task can need more than one skill: when a step needs a skill you have not loaded, "
    "including one a loaded skill names, load it before that step."
)

print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": LINE}}))
