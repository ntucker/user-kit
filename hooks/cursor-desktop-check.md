# Check the audit hook in Cursor desktop and Cursor cloud

The audit hook runs from two places:

- **Plugin:** `hooks/hooks.json` uses Claude Code's format. Claude Code and Cursor's `agent` CLI run it (tested 2026-12-05). The command falls back to `CURSOR_PLUGIN_ROOT`, the only plugin root that Cursor documents.
- **Project:** `.cursor/hooks.json` uses Cursor's native format and runs from the repo root. It covers Cursor cloud agents, which load hooks from the repo they run in when the run starts, but do not load this plugin. It only applies while the agent is working in this repo.

The script prints both `decision`/`reason` (Claude Code) and `followup_message` (Cursor). Its marker file means it asks once per session, even when both sources run.

Untested:

- **Desktop:** whether Cursor desktop loads the plugin's Claude-format `hooks.json`.
- **Cloud:** whether a cloud agent runs `.cursor/hooks.json` and passes a `transcript_path` the script can parse. Without one, the hook does nothing.

To check, in each place, ask an agent to add one line to some skill's `SKILL.md`, without mentioning agent-instructions. Expected: when it tries to finish, it is sent back once to load skill `agent-instructions` and audit the change, and the run then ends normally. In desktop, look in the Hooks output channel if nothing happens. In cloud, run the check from a new agent, because hooks are read when a run starts.

Delete this file once both work.
