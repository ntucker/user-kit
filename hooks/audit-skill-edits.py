#!/usr/bin/env python3
"""Stop hook: when a session changed a skills/<name>/SKILL.md without loading skill
agent-instructions, keep the agent going once to check the change with it.
Claude Code and the agent (Cursor/Grok) CLI both send session_id and transcript_path."""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "write", "search_replace", "StrReplace"}
SKILL_FILE = re.compile(r"(^|/)skills/[^/\s]+/SKILL\.md$")
SHELL_NAMES_SKILL = re.compile(r"skills/[^/\s'\"`]+/SKILL\.md")


def git_changed_skill(cwd, since):
    """Whether git in cwd shows a skills/<name>/SKILL.md changed, uncommitted or committed
    since `since`. Asked only when a shell command named one: parsing every way a shell can
    write a file is a losing game, while git sees the result."""
    def git(*args):
        return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True,
                              timeout=10, check=True).stdout
    try:
        changed = [line[3:] for line in git("status", "--porcelain", "-uall").splitlines()]
        changed += git("log", "--since=" + since, "--name-only", "--format=").splitlines()
    except (OSError, subprocess.SubprocessError):
        return True  # no git to ask: count the named skill as changed
    return any(SKILL_FILE.search(slash(path.strip('"'))) for path in changed)


def started(transcript):
    """When the session began, from the transcript's first timestamp."""
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for line in f:
                stamp = re.search(r'"timestamp":\s*"([^"]+)"', line)
                if stamp:
                    return stamp.group(1)
    except (OSError, TypeError):
        pass
    return "12 hours ago"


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
# Cursor sends status, loop_count and conversation_id in place of Claude Code's fields.
if data.get("stop_hook_active") or data.get("loop_count") or data.get("status") in ("aborted", "error"):
    sys.exit(0)
session = data.get("session_id") or data.get("conversation_id")
edited = loaded = named = False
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
    elif isinstance(args.get("command"), str) and SHELL_NAMES_SKILL.search(args["command"]):
        named = True  # any shell tool: Bash, or another harness's name for it
if named and not edited and not loaded:
    edited = git_changed_skill(data.get("cwd") or os.getcwd(), started(data.get("transcript_path")))
if not edited or loaded:
    sys.exit(0)
marker = os.path.join(tempfile.gettempdir(), "agent-instructions-audit-" + str(session))
if session:
    if os.path.exists(marker):
        sys.exit(0)  # asked once this session
    open(marker, "w").close()
print(json.dumps({"decision": "block", "reason": (
    'This session changed a skill without loading skill "agent-instructions". Unless the user '
    'ruled that out, load it, check the change against its "Every line", read the skill cold as '
    'in its "Auditing", fix what you find, then give your final reply again.')}))
