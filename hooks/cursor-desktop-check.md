# Check the audit hook in Cursor desktop

Untested: whether Cursor desktop runs this plugin's `hooks.json` (Claude Code's format) and acts on the Stop hook's `{"decision": "block", "reason": …}`. Cursor's `agent` CLI does both (tested 2026-12-05).

To check, in Cursor desktop with this plugin loaded, ask an agent to add one line to some skill's `SKILL.md`, without mentioning agent-instructions. Expected: when it tries to finish, it is sent back once to load skill `agent-instructions` and audit the change, and the run then ends normally.

If that happens, delete this file. If not, find out from Cursor's hooks docs what a stop hook must return there, make `audit-skill-edits.py` return that too, and delete this file once it works.
