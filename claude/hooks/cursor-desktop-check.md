# Check the audit hook in Cursor desktop and Cursor cloud

Untested: whether Cursor desktop and Cursor cloud agents run this plugin's `hooks.json` (Claude Code's format). Cursor's `agent` CLI does (tested 2026-12-05). Cloud agents install the dated snapshot, `hooks/` included. Cursor's [third-party hooks docs](https://cursor.com/docs/reference/third-party-hooks) say a Stop hook's `{"decision": "block", "reason": …}` becomes a follow-up message. Keep the command's exact `${CLAUDE_PLUGIN_ROOT}` token: the harness substitutes that token, while shell syntax such as `${A:-$B}` fails under PowerShell on Windows.

To check, in each place with this plugin loaded, ask an agent to add one line to some skill's `SKILL.md`, without mentioning agent-instructions. Expected: when it tries to finish, it is sent back once to load skill `agent-instructions` and audit the change, and the run then ends normally. In desktop, look in the Hooks output channel if nothing happens.

Delete this file once both work. If one does not, find out from Cursor's hooks docs what a stop hook must return there, make `audit-skill-edits.py` return that too, and delete this file once it works.
