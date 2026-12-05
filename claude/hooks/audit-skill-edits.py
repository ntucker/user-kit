#!/usr/bin/env python3
"""Stop hook: when a session changed a skills/<name>/SKILL.md without loading skill
agent-instructions, keep the agent going once to audit the change with it.
Claude Code and the agent (Cursor/Grok) CLI both send session_id and transcript_path."""
import json
import sys

EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "write", "search_replace"}


def is_skill(path):
    parts = str(path or "").replace("\\", "/").split("/")
    return parts[-1:] == ["SKILL.md"] and parts[-3:-2] == ["skills"]


def tool_uses(transcript):
    try:
        f = open(transcript, encoding="utf-8", errors="replace")
    except (OSError, TypeError):
        return
    with f:
        for line in f:
            try:
                content = (json.loads(line).get("message") or {}).get("content")
            except (ValueError, AttributeError):
                continue
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    yield block.get("name"), block.get("input") or {}


data = json.load(sys.stdin)
if data.get("stop_hook_active"):
    sys.exit(0)  # already continuing because of a stop hook; never loop
edited = loaded = False
for name, args in tool_uses(data.get("transcript_path")):
    path = args.get("file_path") or args.get("path")
    if name == "Skill" and str(args.get("skill", "")).endswith("agent-instructions"):
        loaded = True
    elif name == "Read" and str(path or "").replace("\\", "/").endswith("agent-instructions/SKILL.md"):
        loaded = True
    elif name in EDIT_TOOLS and is_skill(path):
        edited = True
if edited and not loaded:
    print(json.dumps({"decision": "block", "reason": (
        'You changed a skill. Before finishing, load skill "agent-instructions", '
        "audit your change as it says, and fix what the audit finds.")}))
