# Goals

This repo is the origin source of truth for personal skills and subagents, shared by Cursor and Claude Code. Desktop Cursor loads the clone at `~/.cursor/plugins/local/user-kit`. A separate engine, `cursor-skills-sync`, commits and pushes that clone and publishes cloud snapshots. Do not move that machinery, including the sync engine's hooks, into this repo.

These constraints are the contract for anyone editing this tree. A change that violates one breaks this desktop, the cloud snapshots, or the sync engine, even if the files still parse.

## What this repo is

1. **Origin is `https://github.com/ntucker/user-kit`.** Default branch is `main`. The `origin` remote stays that GitHub URL. The repo name and the local directory name stay `user-kit`; the engine treats that name as this plugin. Cloud snapshots are other repos. They never rewrite this one, this repo is never deleted, and this checkout does not rewrite them.
2. **This desktop stays live from the local clone.** Edits here show up in Cursor without a marketplace update, unless a marketplace plugin named `user-kit` is also installed. That copy overrides this directory. Do not copy skills or agents into `~/.cursor/skills`, `~/.cursor/agents`, or the sync engine.
3. **This URL is never a Cursor marketplace install.** A personal GitHub import pins the first-import `gitRef`. Marketplace update, Update/Reinstall, version bumps, cache wipes, and remove-then-re-add of this same URL do not move the enabled pin. The plugin name `user-kit` then overrides `~/.cursor/plugins/local/user-kit` and freezes the desktop.
4. **Cloud freshness is a different git URL.** Grok, Projects, and Cloud Agents cannot see `plugins/local`. They load a dated public snapshot named `user-kit-YYYY-MM-DD`, or `user-kit-YYYY-MM-DD-HHMM` when that day's name is already taken. `/cut-cloud` publishes it and tags that repo `user-kit-snapshot` so the engine can tell snapshots from this repo. A cut with no new origin commit since the newest snapshot publishes nothing. Do not try to refresh cloud by reinstalling this repo.

## Shape the snapshot publisher depends on

5. **Cursor plugin name stays `user-kit`.** `.cursor-plugin/plugin.json` `name`, `.cursor-plugin/marketplace.json` `name`, and `plugins[0].name` are all `user-kit`. The marketplace has exactly one plugin, with `source` `"."`. Extra entries are not renamed, so they would still be named `user-kit` on the snapshot. `/cut-cloud` clones the local checkout at the commit that matches origin and, only on that copy, rewrites those names and the plugin description. An empty `plugins` array makes the cut fail. Both JSON files must stay valid.

## Shape Cursor depends on

6. **Content layout stays `skills/<name>/SKILL.md` and `agents/<name>.md`.** The manifest does not declare other component paths. Do not relocate them under `.claude/`, `.cursor/skills`, or the plugin manifest directory.
7. **Agent files keep Cursor frontmatter.** `name` and `description` identify and route the agent. Removing `model` runs it on the default model. Removing `readonly: true` lets it edit files. Do not strip either to suit another tool.
8. **This tree is public.** No secrets, tokens, or private data.

## Claude Code

9. **The Claude Code plugin is `claude/`, not the repo root.** `.claude-plugin/marketplace.json` points `user-kit` at `./claude`, so no Claude surface sees the Cursor `agents/` beside the Claude copies. Skills are shared as-is: `claude/skills/` mirrors `skills/`, except skills in a pack (rule 10), plus skills generated from agents that opt in (see the build script). `workflows/*.js` load as `user-kit:<name>` workflows, which are Claude-only. `hooks/` holds plugin hooks in Claude Code's format, mirrored to `claude/hooks/`; Cursor's `agent` CLI also runs them from the repo root. `rules/` holds always-applied Cursor rules, mirrored to `claude/rules/` because a hook reads one. Hook commands name the plugin root only as the exact `${CLAUDE_PLUGIN_ROOT}` token, which the harness substitutes; shell syntax such as `${A:-$B}` fails under PowerShell on Windows.
10. **Everything in `claude/` except `.claude-plugin/plugin.json` is generated, and so is `packs/`.** A skill listed in `packs.json` ships to Claude Code only in its pack, the plugin `user-kit-<pack>` in `packs/<pack>/`, which the marketplace must list and which can be turned off per project (README, "Skill packs"). A Claude Code mod that only a pack's projects need ships in that pack too: edit it in `pack-mods/<pack>/`. Skills, agents, and hooks outside a pack must not depend on a pack skill, since the pack may be off. Cursor and Codex read every skill from `skills/`. Edit `agents/`, `skills/`, `workflows/`, `hooks/`, `rules/`, `pack-mods/`, or `packs.json`, then run `python3 scripts/build_claude_plugin.py`. Never hand-edit the copies. CI regenerates them on `main` when a sync pushes source changes without them.
11. **Public installs use the `release` branch.** `scripts/build_release.py` generates it from `main` and `public/`, and the **Release to marketplaces** workflow commits it. Never edit that branch by hand. The listed plugin is named `user-kit` too, so never install it from either marketplace on this desktop (rule 3).
12. **The factory process is its own plugin in `factory/`.** It holds skill `create-factory`, the `post-push-review` workflow and the work queue mod, which only the factory process uses, and depends on `user-kit`; `user-kit` must keep working without it. Claude Code loads `factory/` in place, so nothing there is generated. Its `.cursor-plugin/plugin.json` keeps it shaped as a Cursor plugin, but the process needs claude.ai projects, so a Cursor version is a follow-up (issue #44) and no Cursor marketplace lists `factory` until it exists. Rule 5 still holds: `.cursor-plugin/marketplace.json` on `main` lists only `user-kit`.

## Codex

13. **The Codex marketplace exposes only the shared skills.** `.agents/plugins/marketplace.json` points at the root so Codex reads the same `skills/` directory without a generated copy. The portable `plugin.json` explicitly supplies an empty Codex hook configuration so Codex does not pick up the Cursor and Claude Code hooks in `hooks/hooks.json`. Do not list `factory` or `pr-steward` in the Codex marketplace. The release builder copies the marketplace and stamps the release version into the Codex manifest; keep the source manifest unversioned. For explicit-only skills, edit `disable-model-invocation` in the shared skill frontmatter. The build script owns `agents/openai.yaml` under each shared skill, derives it from that flag, and mirrors it into `claude/` or the skill's pack. Do not edit those generated files.

Adding files for another tool is fine when it does not rename, move, or replace the Cursor manifest, `skills/`, or `agents/`.
