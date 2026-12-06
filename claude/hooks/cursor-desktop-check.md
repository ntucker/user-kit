# Check the audit hook in Cursor desktop and Cursor cloud

Cursor desktop and cloud feed a stop hook's payload by appending a heredoc to the command. `python3 … || true` bound that heredoc to `true`, so the script read empty stdin, raised, and `|| true` hid it. The command is now only the `python3` invocation. A non-zero exit still does not block: Cursor and Claude Code block on exit code 2, and the script exits 0.

Confirm in each place, with this plugin loaded, by asking an agent to add one line to some skill's `SKILL.md`, without mentioning agent-instructions. Expected: when it tries to finish, it is sent back once to load skill `agent-instructions` and audit the change, and the run then ends normally. In desktop, look in the Hooks output channel if nothing happens. Cloud Agents load a dated snapshot, so this command reaches them only after `/cut-cloud` publishes one that contains it.

If either still fails, first check that the stop payload there has a `transcript_path` the script can parse: without one the script exits silently, so no change to what it returns will help. If it does, find out from Cursor's hooks docs what a stop hook must return there and make `audit-skill-edits.py` return it. Delete this file once both have sent the agent back.
