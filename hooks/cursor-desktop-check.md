# Check the audit hook and the skill rule in Cursor desktop and Cursor cloud

Untested: whether desktop and cloud run this plugin's `hooks.json` and turn `{"decision": "block", "reason": …}` into a follow-up. Running the script is not that check.

The command is only the `python3` invocation. It returns the block for a skill edit on both deliveries. Heredoc, used when stdin transport is off (the default), is what `|| true` broke: the heredoc bound to `true` and the script read empty stdin. Stdin, used when `--command-hook-stdin-transport-enabled` is set, already returned the block with `|| true`. A cloud agent started with that flag uses stdin, not a heredoc. A missing script makes python exit 2. That stop is recorded as blocked and the response is empty, so there is no follow-up. The script exits 0 when it prints the block.

Confirm in each place, with this plugin loaded, by asking an agent to add one line to some skill's `SKILL.md`, without mentioning agent-instructions. Expected: when it tries to finish, it is sent back once to load skill `agent-instructions` and audit the change, and the run then ends normally. In desktop, look in the Hooks output channel if nothing happens. Cloud Agents load a dated snapshot, so this command reaches them only after `/cut-cloud` publishes one that contains it.

If either still fails, first check that the stop payload there has a `transcript_path` the script can parse: without one the script exits silently, so no change to what it returns will help. If it does, find out from Cursor's hooks docs what a stop hook must return there and make `audit-skill-edits.py` return it.

## The skill rule

Untested: whether desktop and cloud load `rules/load-related-skills.mdc`. Cursor's plugin docs say a plugin's `rules/` folder ships rules, and `alwaysApply: true` puts one in every session. The `agent` CLI ignores plugin rules (checked on 2.0.13), so there the audit hook above is the fix.

Confirm in each place that the rule is listed in Customize → Rules, where Cursor's docs say plugin rules appear; that listing is the pass. If it is missing, record here that the plugin rule does not reach that place. Then, in a fresh chat in a workspace other than this repo, ask the agent without using tools to quote any rule that tells it to load more than one skill: quoting the line shows it reaches the model, whether from the rule or the session-start hook. Cloud loads the rule only from a snapshot cut after it was added.

Delete each section once its checks pass in desktop and cloud, and the file, with the links to it in `README.md` and `hooks/load-related-skills.py`, once both have.
