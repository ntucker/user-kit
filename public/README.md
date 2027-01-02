# user-kit

Skills for Claude Code, Cursor, and Codex that help a coding agent design, review, and write. Claude Code and Cursor also get subagents. For example, before the agent changes a public API, the advisor workflow has it consult a design advisor subagent and get a decision with the test cases that prove it. After the change, a quality reviewer checks the diff.

## What's included

### Skills

| Skill | Use it to |
| --- | --- |
| `advisor-workflow` | Implement a risky or design-bearing change with advisor subagents |
| `clean-code` | Write, refactor, and review code so its next change is cheap and safe |
| `simplify-changes` | Simplify a finished change: parallel reviewers look for missed reuse, needless complexity, and wasted work |
| `writer` (Claude Code only) | Write documentation, READMEs, PR descriptions, and other prose a person reads |
| `agent-instructions` | Write and audit text an agent reads: prompts, subagents, `AGENTS.md`, `CLAUDE.md`, rules |
| `skills-best-practices` | Write, audit, and evaluate Agent Skills |
| `conceptual-compression` | Compress verbose rules or notes into fewer general statements. Run it by name only. |
| `plan-human-first` | Plan a change by first deciding what a person must always or never see. Run it by name only. |
| `agent-friendly-design-systems` (pack `user-kit-web`) | Design component library APIs that agents use correctly |
| `react-19-2`, `react-19-3` (pack `user-kit-web`) | Use the React 19.2 and 19.3 APIs that replace older patterns |
| `rest-api-design-dataclient` (pack `user-kit-web`) | Design REST responses that Reactive Data Client can cache and update without refetching |
| `unreal-project`, `unreal-live-editor` (pack `user-kit-gamedev`) | Set up and build an Unreal project, and work in a live editor from the command line |
| `look-development`, `physical-materials`, `path-tracing` (pack `user-kit-gamedev`) | Develop a game's look with believable materials and light |
| `hdr-and-display`, `game-performance` (pack `user-kit-gamedev`) | Get the picture onto the screen correctly and in time |
| `game-assets`, `game-audio`, `game-testing` (pack `user-kit-gamedev`) | Bring in assets and sound, and check that a game plays and looks right |

In Claude Code, the skills marked with a pack ship in a separate plugin, such as `user-kit-web`. Install it beside `user-kit`. To keep it out of a project that doesn't need it, add `"enabledPlugins": { "user-kit-web@<marketplace>": false }` to that project's `.claude/settings.json`, where `<marketplace>` is the marketplace you installed from, such as `claude-community`. Add `"user-kit-web@synced": false` too if the pack is also synced from your claude.ai account. Cloud threads in a Claude project ignore these settings; [turn it off in the environment's setup script](https://github.com/ntucker/user-kit#turn-a-pack-off-in-a-claude-projects-cloud-threads) instead. Cursor and Codex include every skill in `user-kit`.

### Subagents

| Subagent | What it does | Model |
| --- | --- | --- |
| `design-advisor` | Decides API, schema, and data-flow questions | Claude Opus 5.6 |
| `frontend-design-advisor` | Decides layout, styling, and motion, and can build the visual layer | `gpt-6.3-astra` (xhigh) in Cursor; `claude-opus-5-6` (high) in Claude Code |
| `principal-advisor` | Advises on the highest-stakes architecture and correctness decisions | Claude Fable 5.2 |
| `quality-reviewer` | Reviews a finished diff for lifecycle gaps, duplication, and dead code | Claude Opus 5.6 |
| `writer` | Writes prose a person reads | Claude Opus 5.6 |

The advisors read files but do not edit them, except `frontend-design-advisor`. Each subagent runs on the model in the table, so a consult costs that model's usage.

### Hooks (Claude Code and Cursor)

The plugin adds two hooks:

- At session start, it tells the agent to load every skill a task needs, not only the first one. Cursor gets the same sentence as an always-applied rule.
- When the agent tries to finish a session in which it changed a `skills/<name>/SKILL.md` file without loading `agent-instructions`, the hook asks it once to load that skill and check the change.

Both hooks run locally with Python 3 and send nothing over the network. The second hook reads the session's transcript and the timestamps of skill files the session named, and leaves an empty marker file in the system temp folder so that it asks only once.

## Factory

To run a repository as a factory, where agents in a claude.ai project take each task from idea to merged pull request, install the separate [factory](https://github.com/ntucker/user-kit/tree/main/factory) plugin. It depends on user-kit, which works on its own.

## Install

### Claude Code

```sh
/plugin install user-kit@claude-community
```

Then install `user-kit-web` and `user-kit-gamedev` from the marketplace that lists user-kit, for the skills marked with those packs. Skills appear as `/user-kit:<skill>`, or with the pack's name for a pack skill, such as `/user-kit-gamedev:<skill>`, and subagents as `user-kit:<subagent>`.

### Cursor

Install **user-kit** from the Cursor Marketplace.

### Codex

```sh
codex plugin marketplace add ntucker/user-kit --ref release
codex plugin add user-kit@user-kit-codex
```

Codex gets the shared skills only. It does not install hooks, agents,
`factory`, or `pr-steward`. Some skills refer to capabilities specific to
Claude Code or Cursor that this install does not add to Codex.

## Examples

Try prompts like these after you install it:

- "Add a `cursor` parameter to the `listOrders` endpoint. Check the design with an advisor before you write it."
- "Review my last commit for clean code problems and fix what you find."
- "Turn my notes in `deploy-notes.md` into a skill that the agent loads when I ask to deploy."
- "/user-kit:conceptual-compression `docs/style-guide.md`"

## Support

Report problems and ask questions in [GitHub issues](https://github.com/ntucker/user-kit/issues).

## License

MIT
