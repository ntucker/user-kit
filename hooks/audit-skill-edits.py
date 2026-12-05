#!/usr/bin/env python3
"""Stop hook: when a session changed a skills/<name>/SKILL.md without loading skill
agent-instructions, keep the agent going once to check the change with it.
Claude Code and the agent (Cursor/Grok) CLI both send session_id and transcript_path."""
import glob
import json
import os
import re
import shlex
import sys
import tempfile

EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "write", "search_replace", "StrReplace"}
SKILL_FILE = re.compile(r"(^|/)skills/[^/\s]+/SKILL\.md$")
SKILL_PATH = re.compile(r"""(^|[\s'"=/(])skills/[^/\s'"]+/SKILL\.md(?=$|[\s'"),;])""")
# Commands that only read the files they name; anything else that names a skill file counts
# as an edit, since a missed audit costs more than an extra one.
READERS = {"cat", "head", "tail", "less", "grep", "rg", "wc", "diff", "ls", "stat", "echo", "printf"}
OPERATOR = set("();<>|&")  # shlex's punctuation_chars: a run of these is one token
GIT_READS = {"diff", "show", "log", "status", "blame", "ls-files"}


def shell_writes_skill(command):
    return any(line_writes_skill(line) for line in command.splitlines())


def line_writes_skill(command):
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:  # unbalanced quotes, e.g. a heredoc or multi-line string
        return bool(SKILL_PATH.search(command))
    segment = []
    for token in tokens + [";"]:
        if not set(token) <= OPERATOR or "<" in token or ">" in token:  # word or redirect
            segment.append(token)
            continue
        named = [i for i, word in enumerate(segment) if SKILL_PATH.search(word)]
        words = [w for w in segment if "=" not in w or w.startswith("-")]
        if any(i and set(segment[i - 1]) <= OPERATOR and ">" in segment[i - 1] for i in named):
            return True
        if named and words and not (
                words[0] in READERS
                or (words[0] == "sed" and not any(re.match(r"-[a-zA-Z]*i|--in-place", w) for w in words))
                or (words[0] == "git" and len(words) > 1 and words[1] in GIT_READS)):
            return True
        segment = []
    return False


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
    elif isinstance(args.get("command"), str) and shell_writes_skill(args["command"]):
        edited = True  # any shell tool: Bash, or another harness's name for it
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
