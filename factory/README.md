# factory

Turn a GitHub repository into a factory: a repository where agents in a claude.ai project take each task from idea to merged pull request. For example, you ask the project for a feature. A worker thread opens a pull request, runs review passes after every push, answers the reviewers, and merges the pull request once every required check and the sign-off review pass.

Installing factory also installs the [user-kit](https://github.com/ntucker/user-kit) skills and subagents, which the process uses. Install the skill pack for each kind of factory you have too: `user-kit-web` for apps (React and Reactive Data Client), `user-kit-gamedev` for games.

## What's included

| Part | What it does |
| --- | --- |
| `create-factory` skill | Sets a repository up as a factory in one pull request: `PROJECTS.md`, the autoland rules, the project setup steps, and for a new app an Expo, Reactive Data Client, and Silk UI scaffold. Later, it brings the repository's process up to the newest template. |
| `queue` tool and `/queue` | The [work queue](work-queue.md) agents hand work on: one JSON file shared by every session, a pane grouped by what each item waits on, a status line count, and a tool Claude uses to add, start and finish items. |
| `computer` command | [Shares one computer](computer.md) among many agent sessions: who has the GPU, which compile runs next, and whether an editor still fits in memory. Nothing runs until you set it up on that computer. |
| `post-push-review` workflow | After each push, reviews the pushed diff with parallel Haiku subagents for goals, repository rules, engineering, adversarial cases, reuse, and React data flow. It reports problems, not fixes. |

## Requirements

- A Claude project on claude.ai. The process uses the project's coordinator, threads, shared files, and scheduled tasks, so it does not run in a plain Claude Code session or in Cursor yet.
- On the repository: Claude's GitHub App, squash merging, Cursor Bugbot, and a sign-off reviewer. The setup pull request names each step.

## Install

```sh
/plugin install factory@claude-community
```

Then install `user-kit-web`, `user-kit-gamedev` or both from the marketplace that lists factory.

A Claude project's threads run in the cloud, so they also need the plugins on your claude.ai account, not only on your computer. At [claude.ai/customize](https://claude.ai/customize), open the Plugins tab and install factory, user-kit and the same packs from the marketplace that lists factory. Each project turns off the packs it doesn't use when Claude sets it up. Until Claude's directory lists it, add `ntucker/user-kit` there as a marketplace first, and turn on Sync automatically for it. Without user-kit, Claude Code turns factory off without a message, and `claude plugin list` shows why.

## Examples

- "/factory:create-factory a new app for tracking stock trades"
- "Add the project process to this repository so a Claude project can run it."
- "Bring this repository's process up to the latest template."

## Support

Report problems and ask questions in [GitHub issues](https://github.com/ntucker/user-kit/issues).

## License

MIT
