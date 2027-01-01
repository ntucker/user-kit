# Check the audit hook and the skill rule in Cursor desktop and Cursor cloud

Cloud Agents load a dated snapshot, so check cloud only with a snapshot that `/cut-cloud` published after the change you are checking.

## The audit hook

Cloud: Cursor's hooks docs list project, team and enterprise hooks as what Cloud Agents load, not a plugin's, and say `sessionStart` doesn't fire there. On 1 January 2027 a Cloud Agent with Vercel's plugin, whose `hooks.json` has the same format, got nothing from its session-start hook. So expect no audit there, and ask for it in the repository's own process.

Untested: whether desktop, and a cloud run that does load them, runs this plugin's `hooks.json` and turns `{"decision": "block", "reason": …}` into a follow-up. Running the script is not that check.

The hook command is only the `python3` invocation. Don't append `|| true`: when the hook's input arrives as a heredoc, the heredoc binds to `true` and the script reads empty stdin. The script exits 0 when it prints the block. A missing script makes python exit 2, which is recorded as blocked with an empty response, so there is no follow-up.

Confirm in each place, with this plugin loaded, by asking an agent to add one line to some skill's `SKILL.md`, without mentioning agent-instructions. Expected: when it tries to finish, it is sent back once to load skill `agent-instructions` and audit the change, and the run then ends normally. In desktop, look in the Hooks output channel if nothing happens.

If it fails, first check that the stop payload there has a `transcript_path` the script can parse: without one the script exits silently, so no change to what it returns will help. If it does, find out from Cursor's hooks docs what a stop hook must return there and make `audit-skill-edits.py` return it.

## The skill rule

Cloud loads plugin rules: on 1 January 2027 a Cloud Agent had the `alwaysApply: true` rule of another installed plugin in its context, and could start the subagents of every installed plugin that has some.

Untested: whether desktop loads `rules/load-related-skills.mdc`. Cursor's plugin docs say a plugin's `rules/` folder ships rules and that plugin rules appear in Customize → Rules. The `agent` CLI ignores plugin rules (checked on 2.0.13), so there the audit hook above is the fix.

The rule loads in a place when it is listed in Customize → Rules there. To confirm the line also reaches the model, ask an agent in a fresh chat, in a workspace other than this repo and without tools, to quote any rule that tells it to load more than one skill. The session-start hook may deliver the same line, so the quote confirms delivery, not the rule.

If the rule is not listed, plugin rules do not load in that place. Record that here; the line then reaches agents there only from a rule the working repository carries, such as `.cursor/rules/load-related-skills.mdc` with `alwaysApply: true`.

Remove a section once its check has passed in both desktop and cloud; keep a section that records a failure. Once both sections are removed, delete this file and the links to it in `README.md` and `hooks/load-related-skills.py`.
