# Game scaffold

The person's games start from these choices. Each holds unless they say otherwise.

Ask with the rest in "Before starting":

- The engine version, and which of the choices below they want otherwise. Unanswered, assume the latest Unreal release and all of them.
- The computer that builds and draws the game: it needs the engine and a strong GPU. Check with `list_devices` that it can be reached, and ask which folder there the project goes in.
- Where sound comes from, and a budget for paid generation. Assume ElevenLabs, without asking which, when its connector is there; still ask for the budget.
- Whether Codex, when that computer or the repository has it, is the second reviewer.
- Which model reviews ideas that workers have on their own. Assume the latest Fable.

If the GPU can't trace paths in real time, say so and propose another renderer before anything is built on it.

The scaffold is a small lit place with a camera, nothing more. `GOALS.md` also states the size and frame rate the game is played at.

## Choices

- **Engine**: Unreal. The core is C++ on a fixed step, the values someone tunes are data assets, and Blueprint only joins assets together.
- **Rules**: what decides the game (movement, scoring, who wins) is a plain C++ module in `Rules/` with no engine types. CMake builds it with its tests on any computer, and Unreal compiles the same files.
- **Picture**: the path tracer is the only renderer. Light comes only from physical sources that belong in the scene, never a fill light. Materials have measured values, and the look is that of the real thing, in HDR.
- **Sound**: made or generated ahead of time and shipped with the game, which never needs a network to play.
- **Files**: One File Per Actor, Git LFS for binary assets (marked `-merge` in `.gitattributes`), and a private repository, which runners on the person's own computer require.
- **Baked files come from scripts**: the level is made by an editor Python script in the repository, so a thread without the engine can change it. The made level is committed too, as the checks and packages use it; after a merge conflict it is made again.
- **Scenarios**: `Scenarios/<name>.json` gives `size`, `minutes`, and `measure` when its speed is watched. Started with `-Scenario=<name> -CaptureDir=<folder>`, the game plays it from a fixed seed at a fixed step, writes pictures (one at least a `.png`) and `result.json` (`ok`, `why` when not, `frameMsP95`), and exits.

## Building it

Without the engine, write the source, the rules module with its tests, the level's script, the first scenario, and one Unreal automation test whose path starts with the project's name (the check fails when it finds none), and run the rules' tests. The uncompiled rest is unproven until the first session on their computer compiles it: say so in the pull request. Then take the game's process files with the others:

```sh
python3 <skill-dir>/scripts/sync_process.py <checkout> --kind game
```

They need `computer run`, from the `factory` plugin on that computer, or the game's own `Tools/checks/guard.py`. They bring the `Game` check and the night run, `Tools/checks/`, `Tools/setup_game_computer.ps1`, `Tools/play_latest.ps1` and [the game process](../kinds/game/.agents/projects/game.md).

## What the new `AGENTS.md` carries

Beyond what every factory's `AGENTS.md` has, it carries the choices above that later work must keep, and these:

- For making and judging the game, use the skills of user-kit's game pack, `user-kit-gamedev:<name>`. A tool of the game's own for a job, such as a launcher for live editors, is named here and comes before the command a skill gives for that job; the skill still says how the job behaves.
- Read the installed engine's own source and headers before using an engine API: it changes with every release.
- What a placeholder may be here, and the budget for paid generation, with who to ask beyond it.
- Never run a normal build of a checkout while its own editor is open.

## What its process files add

In the repository's own copies, since the shared text fits an app:

- `PROJECTS.md`, "This repository": the required checks are `Game` and `Cursor Bugbot`; the PR preview is none; `Tools/checks/` waits for the person besides autoland's paths; the resource computer, second reviewer and idea review have the answers from above. Add the line `- Game work and its review: read [Game process](.agents/projects/game.md).`
- `PROJECTS.md`, "PR descriptions": replace the line on visible UI changes with "A change that can be seen or heard names its scenarios ([Game process](.agents/projects/game.md))."
- `PROJECTS.md`, "Roles and models", and `.agents/projects/setup.md`, steps 4 and 5: the game pack, `user-kit-gamedev`, in place of the web pack.
- `.agents/projects/setup.md`: before "Limited resources", which needs what it installs, add the step "Do Project setup in [Game process](game.md)", and number the steps again.
- `Tools/checks/game.json`: how Unreal must be started for the game's tests.
- `Tools/restore.py`, only when the game needs something that is not in git, such as a licensed plugin: makes it again. Every check runs it in the checkout, after deleting what git does not track. It must not write into the `Binaries`, `Intermediate` or `DerivedDataCache` beside a `.uproject` or `.uplugin` that git tracks: a clean keeps those.
- `Tools/checks/guard.py`, only when that computer already has another guard, a script that makes heavy jobs wait for room: starts the checks' jobs through that guard, as the top of `Tools/checks/unreal.py` describes. Then `AGENTS.md` says how a heavy command and an editor start through that guard, which `.agents/projects/limited-resources.md` relies on, and the "Limited resources" step of `setup.md` loses its check of `computer status`.
- `docs/contributing-with-claude.md`: the same pack in the setup script.

## In the pull request

This pull request gets no `Game` check, because the workflow runs from `main` and is not there yet. No picture yet: say that the first session on their computer compiles it, makes the level and captures the first scenario, once the project is set up.
