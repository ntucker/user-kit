# Check the audit hook in Cursor desktop and Cursor cloud

Untested: whether Cursor desktop and Cursor cloud agents run this plugin's `hooks.json` (Claude Code's format). Cursor's `agent` CLI does (tested 2026-12-05). Cloud agents install the dated snapshot with `hooks/` in it. The command falls back to `CURSOR_PLUGIN_ROOT`, the only plugin root that Cursor documents. The script prints both `decision`/`reason` (Claude Code) and `followup_message` (Cursor).

To check, in each place with this plugin loaded, ask an agent to add one line to some skill's `SKILL.md`, without mentioning agent-instructions. Expected: when it tries to finish, it is sent back once to load skill `agent-instructions` and audit the change, and the run then ends normally. In desktop, look in the Hooks output channel if nothing happens. In cloud, use a snapshot cut after this fix.

Delete this file once both work.
