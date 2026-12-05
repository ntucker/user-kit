#!/usr/bin/env python3
"""Stop hook: when a session changed a skills/<name>/SKILL.md without loading skill
agent-instructions, keep the agent going once to check the change with it.
Claude Code and the agent (Cursor/Grok) CLI both send session_id and transcript_path."""
import glob
import json
import os
import re
import sys
import tempfile

EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "write", "search_replace", "StrReplace"}
SKILL_FILE = re.compile(r"(^|/)skills/[^/\s]+/SKILL\.md$")
_SKILL_ARG = r"""['"]?[^\s'"|;&]*skills/[^/\s'"]+/SKILL\.md(?=[\s'"|;&)]|$)"""
# A shell command whose write target is a skill file: a redirect or tee into it, or sed -i on it.
SHELL_WRITE = re.compile(r">>?\s*" + _SKILL_ARG + r"|\btee\b(\s+-\S+)*\s+" + _SKILL_ARG
                         + r"|\bsed\s[^|;&]*-i[^|;&]*\s" + _SKILL_ARG)


def slash(path):
    return str(path or "").replace("\\", "/")


def entries(transcript):
    """(name, input) for each tool call and ("text", content) for each plain-text
    message, in the session and its subagents."""
    files = [transcript] + glob.glob(os.path.splitext(str(transcript))[0] + "/subagents/*.jsonl")
    for path in files:
        try:
            f = open(path, encoding="utf-8", errors="replace")
        except (OSError, TypeError):
            continue
        with f:
            for line in f:
                try:
                    content = (json.loads(line).get("message") or {}).get("content")
                except (ValueError, AttributeError):
                    continue
                if isinstance(content, str):
                    yield "text", content
                for block in content if isinstance(content, list) else []:
                    if isinstance(block, dict) and block.get("type") == "tool_use":
                        yield block.get("name"), block.get("input") or {}


data = json.load(sys.stdin)
if data.get("stop_hook_active"):
    sys.exit(0)
edited = loaded = False
for name, args in entries(data.get("transcript_path")):
    if name == "text":
        loaded = loaded or "agent-instructions</command-name>" in args
        continue
    path = slash(args.get("file_path") or args.get("path"))
    if name == "Skill" and str(args.get("skill", "")).endswith("agent-instructions"):
        loaded = True
    elif name == "Read" and path.endswith("agent-instructions/SKILL.md"):
        loaded = True
    elif name in EDIT_TOOLS and SKILL_FILE.search(path):
        edited = True
    elif isinstance(args.get("command"), str) and SHELL_WRITE.search(args["command"]):
        edited = True  # any shell tool: Bash, or another harness's name for it
if not edited or loaded:
    sys.exit(0)
marker = os.path.join(tempfile.gettempdir(), "agent-instructions-audit-" + str(data.get("session_id")))
if data.get("session_id"):
    if os.path.exists(marker):
        sys.exit(0)  # asked once this session
    open(marker, "w").close()
print(json.dumps({"decision": "block", "reason": (
    'This session changed a skill without loading skill "agent-instructions". Unless the user '
    'ruled that out, load it, check the change against its "Every line", read the skill cold as '
    'in its "Auditing", fix what you find, then give your final reply again.')}))
