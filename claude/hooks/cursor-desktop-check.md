# Check the audit hook in Cursor desktop

Untested: whether Cursor desktop loads this plugin's `hooks.json` (Claude Code's format) from `hooks/`. Cursor's `agent` CLI does (tested 2026-12-05). Cursor's [third-party hooks docs](https://cursor.com/docs/reference/third-party-hooks) say a Stop hook's `{"decision": "block", "reason": …}` becomes a follow-up message. The command falls back to `CURSOR_PLUGIN_ROOT`, the only plugin root that Cursor documents.

To check, in Cursor desktop with this plugin loaded, ask an agent to add one line to some skill's `SKILL.md`, without mentioning agent-instructions. Expected: when it tries to finish, it is sent back once to load skill `agent-instructions` and audit the change, and the run then ends normally. If nothing happens, look in the Hooks output channel.

If that happens, delete this file. If the hook never runs, also ship it in Cursor's format (`"version": 1`, lowercase `stop`, `command` returning `followup_message`), and delete this file once it works.
