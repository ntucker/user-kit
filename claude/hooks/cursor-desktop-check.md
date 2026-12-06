# Check the audit hook in Cursor desktop and Cursor cloud

Untested: whether Cursor desktop and Cursor cloud agents (the snapshot ships `hooks/`) run this plugin's `hooks.json` (Claude Code's format) and act on the Stop hook's `{"decision": "block", "reason": …}`, which Cursor's [third-party hooks docs](https://cursor.com/docs/reference/third-party-hooks) say becomes a follow-up message. Cursor's `agent` CLI does both (tested 2026-12-05).

To check, in each place with this plugin loaded, ask an agent to add one line to some skill's `SKILL.md`, without mentioning agent-instructions. Expected: when it tries to finish, it is sent back once to load skill `agent-instructions` and audit the change, and the run then ends normally. In desktop, look in the Hooks output channel if nothing happens.

If either fails, first check that the stop payload there has a `transcript_path` the script can parse: without one the script exits silently, so no change to what it returns will help. If it does, find out from Cursor's hooks docs what a stop hook must return there and make `audit-skill-edits.py` return it. Delete this file once both work.
