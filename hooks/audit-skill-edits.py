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
from datetime import datetime

EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "write", "search_replace", "StrReplace"}
SKILL_FILE = re.compile(r"(^|/)skills/[^/\s]+/SKILL\.md$")
_WORD = r"""[^\s'"`=<>|;&()]"""
# A skill path as a whole word: notskills/x/SKILL.md is not one.
SHELL_SKILL_PATH = re.compile(rf"(?<!{_WORD})(?:{_WORD}*/)?skills/[^/\s'\"`]+/SKILL\.md")


CD_TARGET = re.compile(r"""(?:^|[;&|(\s])(?:cd|pushd)\s+(['"]?)([^\s'";&|)]+)\1""")


def changed_since(paths, bases, since):
    """Whether any skill file a shell command named changed after `since` (epoch seconds),
    looking for each relative path under every base: the session's cwd and each cd target.
    Timestamps show what any write did, which no parse of shell syntax can. A file found under
    no base (moved, deleted, or out of reach) counts as changed."""
    for path in paths:
        times = []
        for base in bases:
            full = os.path.join(base, os.path.expanduser(path))
            # ctime: cp -p, mv and tar keep an old mtime. lstat: a new symlink to an old file.
            for stat in (os.stat, os.lstat):
                try:
                    result = stat(full)
                    times += [result.st_mtime, result.st_ctime]
                except OSError:
                    pass
        if since is None or not times or max(times) >= since:
            return True
    return False


def started(transcript):
    """When the session began, from the transcript's first timestamp, in epoch seconds."""
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for line in f:
                stamp = re.search(r'"timestamp":\s*"([^"]+)"', line)
                try:
                    return datetime.fromisoformat(stamp.group(1).replace("Z", "+00:00")).timestamp()
                except (AttributeError, ValueError):
                    continue  # no timestamp on this line, or not an ISO one
    except (OSError, TypeError):
        pass
    return None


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
edited = loaded = False
named = set()
cwd = data.get("cwd") or (data.get("workspace_roots") or [None])[0] or os.getcwd()
bases = {cwd}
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
    elif isinstance(args.get("command"), str):  # any shell tool: Bash, or another harness's name for it
        named.update(SHELL_SKILL_PATH.findall(args["command"]))
        bases.update(os.path.join(cwd, os.path.expanduser(target))
                     for _, target in CD_TARGET.findall(args["command"]))
if named and not edited and not loaded:
    edited = changed_since(named, bases, started(data.get("transcript_path")))
if not edited or loaded:
    sys.exit(0)
marker = os.path.join(tempfile.gettempdir(), "agent-instructions-audit-" + str(session))
if session:
    if os.path.exists(marker):
        sys.exit(0)  # asked once this session
    open(marker, "w").close()
reason = (
    'This session changed a skill without loading skill "agent-instructions". Unless the user '
    'ruled that out, load it, check the change against its "Every line", read the skill cold as '
    'in its "Auditing", fix what you find, then give your final reply again.')
# followup_message is Cursor's native field; Claude Code reads decision and reason.
print(json.dumps({"decision": "block", "reason": reason, "followup_message": reason}))
