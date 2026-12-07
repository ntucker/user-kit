# user-kit

Skills and subagents for Claude Code and Cursor that help a coding agent design, review, and write. For example, before the agent changes a public API, the advisor workflow has it consult a design advisor subagent and get a decision with the test cases that prove it. After the change, a quality reviewer checks the diff.

## What's included

### Skills

| Skill | Use it to |
| --- | --- |
| `advisor-workflow` | Implement a risky or design-bearing change with advisor subagents |
| `clean-code` | Write, refactor, and review code so its next change is cheap and safe |
| `writer` (Claude Code only) | Write documentation, READMEs, PR descriptions, and other prose a person reads |
| `agent-instructions` | Write and audit text an agent reads: prompts, subagents, `AGENTS.md`, `CLAUDE.md`, rules |
| `skills-best-practices` | Write, audit, and evaluate Agent Skills |
| `conceptual-compression` | Compress verbose rules or notes into fewer general statements. Run it by name only. |
| `plan-human-first` | Plan a change by first deciding what a person must always or never see. Run it by name only. |
| `agent-friendly-design-systems` | Design component library APIs that agents use correctly |
| `react-19-2`, `react-19-3` | Use the React 19.2 and 19.3 APIs that replace older patterns |
| `create-factory` | Set up a repository for a Claude project where agents take work from idea to merged pull request: `PROJECTS.md`, autoland, review passes, and for an app, an Expo, Reactive Data Client, and Silk UI scaffold |
| `rest-api-design-dataclient` | Design REST responses that Reactive Data Client can cache and update without refetching |

### Subagents

| Subagent | What it does | Model |
| --- | --- | --- |
| `design-advisor` | Decides API, schema, and data-flow questions | Claude Opus 5.5 |
| `frontend-design-advisor` | Decides layout, styling, and motion, and can build the visual layer | Claude Opus 5.5 |
| `principal-advisor` | Advises on the highest-stakes architecture and correctness decisions | Claude Fable 5.2 |
| `quality-reviewer` | Reviews a finished diff for lifecycle gaps, duplication, and dead code | Claude Opus 5.5 |
| `writer` (Cursor only) | Writes prose a person reads | Gemini 4 Argon |

The advisors read files but do not edit them, except `frontend-design-advisor`. Each subagent runs on the model in the table, so a consult costs that model's usage.

### Hooks

The plugin adds two hooks:

- At session start, it tells the agent to load every skill a task needs, not only the first one. Cursor gets the same sentence as an always-applied rule.
- When the agent tries to finish a session in which it changed a `skills/<name>/SKILL.md` file without loading `agent-instructions`, the hook asks it once to load that skill and check the change.

Both hooks run locally with Python 3 and send nothing over the network. The second hook reads the session's transcript and the timestamps of skill files the session named, and leaves an empty marker file in the system temp folder so that it asks only once.

Claude Code also gets the `post-push-review` workflow, which reviews a pushed diff with parallel Haiku subagents.

## Install

### Claude Code

```sh
/plugin install user-kit@claude-community
```

Skills appear as `/user-kit:<skill>` and subagents as `user-kit:<subagent>`.

### Cursor

Install **user-kit** from the Cursor Marketplace.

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
