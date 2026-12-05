#!/usr/bin/env python3
"""PreToolUse hook: deny the first SKILL.md write in a session until skill
agent-instructions is loaded. Claude Code and the agent (Cursor/Grok) CLI both
send tool_input.file_path, session_id and transcript_path."""
import json
import os
import sys
import tempfile

data = json.load(sys.stdin)
parts = ((data.get("tool_input") or {}).get("file_path") or "").replace("\\", "/").split("/")
if parts[-1:] != ["SKILL.md"] or parts[-3:-2] != ["skills"] or not data.get("session_id"):
    sys.exit(0)  # only skills/<name>/SKILL.md, not eval outputs or fixtures


def loaded(transcript):
    """An earlier Skill call (Claude Code) or Read of its SKILL.md (agent CLI) loaded agent-instructions."""
    try:
        f = open(transcript, encoding="utf-8", errors="replace")
    except (OSError, TypeError):
        return False
    with f:
        for line in f:
            try:
                content = (json.loads(line).get("message") or {}).get("content")
            except (ValueError, AttributeError):
                continue
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                args = block.get("input") or {}
                if block.get("name") == "Skill" and str(args.get("skill", "")).endswith("agent-instructions"):
                    return True
                read = str(args.get("file_path") or args.get("path") or "").replace("\\", "/")
                if block.get("name") == "Read" and read.endswith("agent-instructions/SKILL.md"):
                    return True
    return False


if loaded(data.get("transcript_path")):
    sys.exit(0)
marker = os.path.join(tempfile.gettempdir(), "agent-instructions-asked-" + str(data["session_id"]))
if os.path.exists(marker):
    sys.exit(0)  # asked once this session; never block twice
open(marker, "w").close()
print(json.dumps({"hookSpecificOutput": {
    "hookEventName": "PreToolUse",
    "permissionDecision": "deny",
    "permissionDecisionReason": 'Load skill "agent-instructions" before writing a skill, then retry this edit.',
}}))
