# user-kit

Personal skills for Cursor, Claude Code, and Codex, plus subagents for Cursor and Claude Code. This repository is the **origin source of truth**. Desktop authoring is the clone at `~/.cursor/plugins/local/user-kit`. `cursor-skills-sync` commits and pushes that checkout here.

This repository is public. Do not put secrets in it.

The sync engine's hooks and `/cut-cloud` stay in the separate `cursor-skills-sync` engine.

## Install

| Where you run it | How to install |
| --- | --- |
| Cursor desktop | [Clone into Cursor's local plugin folder](#cursor-desktop) |
| Cursor cloud (Cloud Agents, Projects, Grok Bot) | [Import the newest dated snapshot](#cursor-cloud) |
| Your own computer, for a Cursor project's agents | [Start a worker on it](#connect-a-computer) |
| Claude Code (terminal, desktop app, or the extension in Cursor or VS Code) | [Add the marketplace and install the plugin](#install-in-claude-code) |
| Claude Code cloud sessions | [Run the same commands in the environment setup script](#claude-code-cloud-sessions) |
| Codex CLI or desktop | [Add the Codex marketplace and install the skills](#install-in-codex) |

To start a new project with it, see [Set up a factory](#set-up-a-factory).

## Install in Codex

Run these commands in Codex's CLI. They install from `main`, so no release is needed:

```sh
codex plugin marketplace add ntucker/user-kit
codex plugin add user-kit@user-kit-codex
```

In the desktop app, add `ntucker/user-kit` as a plugin marketplace, then install
`user-kit` from **User Kit for Codex** in the Plugins Directory. In a new session,
open the skill picker and look for `user-kit:clean-code`.
To test changes from a source checkout instead, add that checkout’s directory
as a local marketplace in a separate Codex profile.

This installs the shared `skills/` as-is. It does not enable hooks or install
agents, rules, workflows, `factory`, or `pr-steward`. Some skills describe
host-specific steps; installing the skill does not add those capabilities to Codex.

These instructions are for Codex, not Cursor. Keep using the local clone in Cursor.

## Install in Cursor

> [!WARNING]
> Do not import `ntucker/user-kit` from the Cursor marketplace or as a GitHub plugin. Cursor pins the commit of the first import, and no update or reinstall moves that pin. The pinned copy then overrides the local clone, so edits stop showing up. [`GOALS.md`](GOALS.md) has the details.

### Cursor desktop

1. Clone the repo into Cursor's local plugin folder. Keep the directory name `user-kit`.

   ```sh
   git clone https://github.com/ntucker/user-kit.git "$HOME/.cursor/plugins/local/user-kit"
   ```

2. Restart Cursor, or run **Developer: Reload Window**.

Cursor reads the plugin from `.cursor-plugin/plugin.json` and loads skills from `skills/`, subagents from `agents/`, and always-applied rules from `rules/` (per Cursor's docs; see [`hooks/cursor-desktop-check.md`](hooks/cursor-desktop-check.md)). It loads them in place, so `git pull` in that folder is the update step.

### Cursor cloud

Cloud Agents, Projects, and Grok Bot cannot see `~/.cursor/plugins/local`. Install the newest dated snapshot repo instead, named `user-kit-YYYY-MM-DD` (or `user-kit-YYYY-MM-DD-HHMM`). `/cut-cloud` in `cursor-skills-sync` publishes a new snapshot. To pick up new commits, install the newer snapshot. Reinstalling an older one does not update it.

### Connect a computer

A Cursor project's agents run in the cloud. They can work on a computer of yours, such as one with a GPU or a game engine, while a worker runs on it ([Cursor's guide](https://docs.grok.com/build/agents-window/cloud-agent/self-hosted/my-machines)):

1. Install the CLI. On Windows it also needs [Git for Windows](https://git-scm.com/download/win).

   ```sh
   curl https://cursor.com/install -fsS | bash         # macOS, Linux and WSL
   irm 'https://cursor.com/install?win32=true' | iex   # Windows PowerShell
   ```

2. Sign in to the account that owns the project: `cursor-agent login`.
3. Put user-kit in that computer's local plugin folder, as in step 1 of [Cursor desktop](#cursor-desktop). The worker loads its skills, subagents and rules from there when an agent starts, so `git pull` there is the update step.
4. Start the worker in the checkout of the project's repository, and leave it running:

   ```sh
   cursor-agent worker start --name "<a name for this computer>"
   ```

   From another folder, add `--worker-dir <checkout>`.

## Install in Claude Code

The repo is a Claude Code plugin marketplace named `user-kit`. Its main plugin is also `user-kit`, and each [skill pack](#skill-packs-choose-skills-per-project) and mod is a separate plugin. Skills show up as `/user-kit:<skill>`, or `/user-kit-web:<skill>` for a skill in the web pack, and subagents as `user-kit:<agent>`.

Install it once per machine. The Claude Code extension in Cursor or VS Code uses the same installation as the `claude` CLI.

### From GitHub

```sh
claude plugin marketplace add ntucker/user-kit
claude plugin install user-kit@user-kit --scope user
claude plugin install user-kit-web@user-kit --scope user
claude plugin install user-kit-gamedev@user-kit --scope user
```

`--scope user` makes it available in every repo. Use `--scope project` to record it in the current repo's `.claude/settings.json` instead.

Inside Claude Code, `/plugin marketplace add ntucker/user-kit`, `/plugin install user-kit@user-kit`, `/plugin install user-kit-web@user-kit` and `/plugin install user-kit-gamedev@user-kit` do the same.

The plugin has no `version`, so updates follow git commits. They are not automatic by default. Pull them with:

```sh
claude plugin marketplace update user-kit
claude plugin update user-kit@user-kit
claude plugin update user-kit-web@user-kit   # each installed pack
```

Updating `user-kit` doesn't install a pack, so a skill that moves into a new pack disappears until you install that pack with `claude plugin install user-kit-<pack>@user-kit --scope user`. To pull updates automatically, turn on **Enable auto-update** for `user-kit` in `/plugin` → **Marketplaces**; it doesn't install new packs either.

### Skill packs: choose skills per project

Skills that only some projects need ship as packs, each its own plugin named `user-kit-<pack>`. For example, `user-kit-web` holds the React, design-system and Reactive Data Client skills, which a game or CLI project doesn't need, and `user-kit-gamedev` holds the game development skills, most of them for Unreal, and a tool that calls a running Unreal editor. `packs.json` lists the packs and their skills.

Install every pack once per machine, beside `user-kit`:

```sh
claude plugin install user-kit-web@user-kit --scope user
claude plugin install user-kit-gamedev@user-kit --scope user
```

A pack is on wherever it is installed. In a project that doesn't need it, keep its skill descriptions out of context by committing this, here for `user-kit-web`, to the project's `.claude/settings.json`:

```json
{
  "enabledPlugins": {
    "user-kit-web@user-kit": false,
    "user-kit-web@synced": false
  }
}
```

The first id is a marketplace install and the second a copy synced from your claude.ai account; when both exist the marketplace copy loads, so list both.

Project settings override your user settings. To turn it off only for yourself, put the same lines in `.claude/settings.local.json` instead. Claude Code reads these files only from the folder a session starts in, so a session started in a subfolder still loads the pack. `claude plugin list`, run in the project, shows whether each pack is enabled there, except in a Claude project's cloud threads.

#### Turn a pack off in a Claude project's cloud threads

Threads in a Claude project ignore the repository's `enabledPlugins` (seen with Claude Code 2.1.357) but follow user settings, which the cloud environment's setup script can write. So keep one environment per kind of project: for example, one for web projects that turns `user-kit-gamedev` off, one for games that turns `user-kit-web` off, and one for CLI projects that turns both off.

Create the environment from the environment menu at [claude.ai/code](https://claude.ai/code). Copy the network access, environment variables and setup script of the one the project uses now, and save any network secrets again. In the script, delete the `claude plugin install` line of each pack you are turning off, then add this at the end, listing those packs:

```sh
mkdir -p ~/.claude && python3 - <<'PY'
import json, os
p = os.path.expanduser('~/.claude/settings.json')
s = json.load(open(p)) if os.path.exists(p) else {}
plugins = s.setdefault('enabledPlugins', {})
for pack in ['user-kit-web']:  # every pack to turn off
    for plugin in {f'{pack}@user-kit', f'{pack}@synced', *plugins}:
        if plugin.startswith(f'{pack}@'):
            plugins[plugin] = False
json.dump(s, open(p, 'w'), indent=2)
PY
```

Select the environment in each project's settings, under Cloud environment. To check, start a new thread and ask which skills it has from each pack you turned off, such as `user-kit-web:` ones; there should be none.

When you sync a new pack from your claude.ai account, it is on in every environment until that environment's script lists it.

#### Turn a pack off in Grok Build

Grok Build's terminal reads Claude Code plugins directly. Turn a pack off for a project in its `.grok/config.toml`:

```toml
[plugins]
disabled = ["user-kit-web"]
```

Cursor, the Grok Build Agents Window and Codex still load every skill as one plugin.

### Factory

The `factory` plugin holds the [factory](#set-up-a-factory) process: skill `create-factory`, the `post-push-review` workflow and the [work queue](factory/work-queue.md). It depends on `user-kit`, so installing it installs that too:

```sh
claude plugin install factory@user-kit --scope user
```

### Moving to the factory plugin

`create-factory` and the `post-push-review` workflow used to ship in `user-kit`, and the work queue in its own `work-queue` plugin. All three now live in `factory`.

Before you merge or release this change, make each cloud setup script write the queue settings under both the old and the new key (below), since the queue reads only the key of the plugin that is installed. Then, on each computer that had them before:

1. Pull the new marketplace, install or update factory, and remove the old `work-queue` plugin, which the marketplace no longer lists:

   ```sh
   git -C ~/.cursor/plugins/local/user-kit pull   # only on a computer that uses the local checkout
   claude plugin marketplace update user-kit
   claude plugin update user-kit@user-kit
   claude plugin install factory@user-kit --scope user
   claude plugin update factory@user-kit         # install does nothing if an older factory is already there
   claude plugin uninstall work-queue@user-kit   # if it is installed
   ```

2. In `~/.claude/settings.json` (Claude Code reads plugin options only from user settings), rename each `pluginConfigs` key `work-queue@<marketplace>` to `factory@<marketplace>`, for example `work-queue@user-kit` to `factory@user-kit`. Under the old key the options are ignored and the queue falls back to `work-queue.json` in the working folder. The queue file itself stays where it is.
3. Check that `claude plugin list` shows `factory@user-kit` and `user-kit@user-kit`, then start a new session or run `/reload-plugins`.

In each cloud environment that runs a factory, add `work-queue@user-kit` beside `factory@user-kit` in the setup script's settings loop, so the queue keeps its shared file before and after the switch. Once the change is merged, change the install line to `claude plugin install factory@user-kit --scope user`, remove any `work-queue@user-kit` install line, and drop the old key from the loop.

Then, in each factory's project chat, send `/factory:create-factory update this repo's process to the latest`. The update points `PROJECTS.md` at `factory:post-push-review` and the weekly check at the new templates path. Ask the coordinator to recreate the weekly scheduled task from step 6 of `.agents/projects/setup.md`, since the old task still names the old path.

In Cursor, `create-factory` is no longer in user-kit after the pull. A Cursor project's agents read it from a clone of this repository ([Set up a factory](#set-up-a-factory)); loading it as a Cursor plugin is planned (issue #44).

### Mods

The marketplace also lists the mods in `mods/`. Install one by name:

```sh
claude plugin install pr-steward@user-kit --scope user
```

### Claude Code cloud sessions

A cloud session starts from a fresh container and cannot see your local checkout. Add these lines to the environment's setup script:

```sh
claude plugin marketplace add ntucker/user-kit
claude plugin install user-kit@user-kit --scope user
claude plugin install user-kit-web@user-kit --scope user   # each pack the project needs; to turn one off, see "Skill packs" above
```

For a factory project, install `factory@user-kit` instead of `user-kit@user-kit`, which brings `user-kit` with it, and keep the `user-kit-web` line if the project uses any of its skills, as a web app or a backend for a Reactive Data Client app does. Otherwise [turn the pack off](#turn-a-pack-off-in-a-claude-projects-cloud-threads); if you only leave out the line, the factory's agents report the pack as missing.

### Suggest it to everyone working in a repo

Commit this to that repo's `.claude/settings.json`. Claude Code then offers to install it when someone trusts the folder.

```json
{
  "extraKnownMarketplaces": {
    "user-kit": {
      "source": { "source": "github", "repo": "ntucker/user-kit" }
    }
  },
  "enabledPlugins": {
    "user-kit@user-kit": true
  }
}
```

### Live from your own checkout (authoring)

A marketplace added from a local path loads the plugin in place, so edits apply on the next session or `/reload-plugins` with no update step. Point it at the Cursor clone so both tools read the same files:

```sh
claude plugin marketplace add ~/.cursor/plugins/local/user-kit
claude plugin install user-kit@user-kit --scope user
```

Use this instead of the GitHub marketplace on the authoring machine, not alongside it, since both are named `user-kit`. For a one-off session, `claude --plugin-dir ~/.cursor/plugins/local/user-kit/claude --plugin-dir ~/.cursor/plugins/local/user-kit/packs/web` also works, with one `--plugin-dir` for each pack. Either way, run the build script below after editing, since Claude Code reads the copies in `claude/`.

## Set up a factory

A factory is a repository where agents in a project with a coordinator, in Claude or Cursor, take work from idea to merged pull request. The `create-factory` skill sets one up: the project process (`PROJECTS.md`, autoland, review passes) and, for an app, the app scaffold.

In Claude, with the [factory plugin installed](#factory), for each new project you:

1. Create a project on claude.ai. Attach the repository if it exists, and the upstream repositories it builds on that you own, such as `reactive/silk` for an app.
2. Send what to build in the project chat, such as `/factory:create-factory a new app for tracking stock trades`, and answer its questions (name, purpose, repository, visibility).
3. Add a Staff reviewer for the repository from [the bot template](https://x.ai/bot/qxiHkZRVsbD_Xo7-Faxxi), merge the setup pull request, and follow the last steps Claude gives you.

Claude does the rest: the repository, its goals, scaffold and process files, the setup pull request, project memory and the weekly process update.

To bring a factory up to the latest process later, send `/factory:create-factory update this repo's process to the latest` in its project chat.

A Cursor project runs a factory from the same files. The plugin installs in Claude only, so a Cursor project's agents read `create-factory` and the review prompts from a clone of this repository, as the factory's `AGENTS.md` tells them. In Cursor, for each new project you:

1. Settle the name first, then create the repository on GitHub with a first commit, since a Cursor agent can't create one. Open a Cursor project on it: Projects, then New Project, with the repository under Workspace.
2. Send what to build in the project chat, such as `Read factory/skills/create-factory/SKILL.md in a fresh clone of ntucker/user-kit and follow it: a new app for tracking stock trades`, and answer its questions.
3. Add the Staff reviewer and merge the setup pull request as in step 3 above, and follow the last steps the agent gives you, in the same project.

To bring a factory up to the latest process later, send `Update this repo's process to the latest with skill create-factory` in its project chat.

This was tried in a Cursor session with a local folder standing in for GitHub: setting up a library, the project setup that follows, and a process update. Not tried yet: a real repository and project with their checks and reviewers, the app and game scaffolds, and a scheduled task kept going past the week that a Cursor schedule lasts. Loading the plugin in Cursor and listing it in a Cursor marketplace are still to do (issue #44).

## Layout

- `skills/<name>/SKILL.md` — personal skills, shared by Cursor and Claude Code
- `agents/<name>.md` — subagents, in Cursor frontmatter
- `claude/` — the Claude Code plugin, generated except for its `.claude-plugin/plugin.json`:
  - `claude/agents/<name>.md` — Claude Code copies of `agents/`. A non-Claude Cursor model is omitted unless the agent names a Claude fallback with `<!-- claude-model: ... -->`
  - `claude/skills/` — a mirror of `skills/`, plus skills generated from agents that opt in, for instructions Claude should follow in its own context (Cursor ignores them)
  - `claude/workflows/` — a mirror of `workflows/`
  - `claude/hooks/` — a mirror of `hooks/`
  - `claude/rules/` — a mirror of `rules/`
- `packs.json` — the optional skill packs and the skills in each
- `packs/<pack>/` — the generated Claude Code plugin `user-kit-<pack>`: its skills (moved out of `claude/skills/`), manifest and README, and its mod if it has one
- `pack-mods/<pack>/` — the Claude Code mod a pack carries, such as the game pack's tool `unreal`, which calls a running Unreal editor's MCP tools: `hooks/`, `tests/` and `types/`, mirrored into the pack. Test it with `claude plugin test packs/<pack>` after the build script
- `hooks/` — plugin hooks in Claude Code's format, which Cursor's `agent` CLI also runs:
  - at session start, tell the model to load every skill a task needs, not only the first (Cursor's `agent` CLI drops the output; Cursor desktop should get the line from `rules/`, untested)
  - when an agent that changed a skill tries to finish without having loaded skill "agent-instructions", have it load that skill and audit the change
- `evals/load-related-skills/` — measures whether Claude still needs the session-start line, and says when to remove it (`python3 evals/load-related-skills/run.py`)
- `rules/` — always-applied Cursor rules
- `workflows/<name>.js` — Claude Code Workflow scripts, run as `user-kit:<name>` (Cursor ignores them; none at the moment)
- `factory/` — the `factory` plugin: `skills/create-factory/`, `workflows/post-push-review.js` and the work queue mod (`hooks/`, `types/`, `tests/`), loaded in place by Claude Code (`factory:<name>`). It has a Cursor manifest too, but loading it as a Cursor plugin is a follow-up (see `GOALS.md` rule 12), so neither Cursor marketplace lists it yet.
- `mods/<name>/` — Claude Code mods, each its own plugin in the Claude marketplace (install `<name>@user-kit`; Cursor ignores them)
  - Mods run only in Claude Code sessions: the terminal, the desktop app's Code tab, IDE extensions and Cowork. In a claude.ai project, threads load them once the plugin is enabled on the account, but the project chat (the coordinator) is not a Claude Code session and never loads them.
  - A cloud session reads mod options from `~/.claude/settings.json` (`pluginConfigs`), so set them in the environment's setup script.
- `.cursor-plugin/` — Cursor manifest and marketplace
- `.claude-plugin/` — Claude Code marketplace
- `public/` — the README, manifest fields, and icon of the public release (see [Release to the marketplaces](#release-to-the-marketplaces))

### Editing skills, subagents, and workflows

Edit `skills/`, `agents/`, `workflows/`, `hooks/`, or `rules/`, then run:

```sh
python3 scripts/build_claude_plugin.py
```

It rebuilds the Claude Code plugin in `claude/` and the packs in `packs/`, and generates Codex invocation metadata from the shared skill flags. Edits in `factory/` need no build step, since Claude Code loads that plugin in place. The script's docstring explains why the plugin lives there. On pull requests CI fails when they are stale. On `main`, where `cursor-skills-sync` pushes without running the script, CI regenerates and commits them.

## Release to the marketplaces

The Claude plugin directory, Cursor Marketplace, and Codex marketplace use the `release` branch, not `main`. That branch holds a generated tree of the plugins named in `LISTED` in `scripts/build_release.py` (`user-kit` and `factory`) and the plugins they depend on, without the skills' eval fixtures, test folders and maintainer notes. `public/README.md` is the user-kit README; every other plugin ships its own. The build fails when a plugin's README leaves out a skill, subagent or workflow it ships. The build also points factory's template updates and install lines at the `release` branch (`TO_RELEASE` in the script), so a factory set up from a listing takes process changes only when you release; factories set up from `main` keep following `main`.

To publish what is on `main`:

1. Run **Release to marketplaces** from the repository's Actions tab, with a version higher than the last one.
2. Ask Cursor to re-index the plugin. The Claude directory picks up the new commit by itself and scans it before it goes live.

To preview the tree locally, run `python3 scripts/build_release.py --out /tmp/user-kit-release --version 0.0.0`.

## License

MIT
