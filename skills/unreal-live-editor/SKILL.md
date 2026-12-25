---
name: unreal-live-editor
description: "Open, connect to, live-compile into, and close your own running Unreal editor from the command line, on Windows. Use when an agent needs a running Unreal editor to work in, when starting one without a window, when Unreal's MCP server is unreachable or answers for the wrong project, when several editors or checkouts share a computer, when choosing between a live compile and a normal build, or when an editor hangs or won't close. Not for the work inside a connected editor (actors, Blueprints, materials), which Epic's Unreal skills or the editor's own tool descriptions cover."
---

# Your own live Unreal editor

Assumes Unreal 5.9 on Windows with the `ModelContextProtocol` and toolset plugins enabled in the project. If the project or the computer has its own launcher for live editors, use that: it also knows what else is running there.

Work inside an open editor instead of packaging for every look. In one game (RTX 5090 class) the editor answered after 28 to 50 seconds, a live compile took 7 to 12 for one `.cpp` and 21 to 27 for a header, and a package 97 or more, plus its launch.

`python3 <skill-dir>/scripts/live_editor.py`, run inside the checkout, does all of it; `--help` lists the commands. Unreal's own Python works too: `Engine/Binaries/ThirdParty/Python3/Win64/python.exe`.

## Open

Build this checkout's editor target first: an unattended editor loads stale modules without a warning. Then `start` returns once the editor answers.

- Use `--view none` for code and data. Creating a new material failed with it.
- Give `--item <project>/<number>` when the editor serves a work item, so that it closes with the item. That can cut off a running command or lose what can't be saved, so `stop` it before you end the item.
- An MCP client can call the editor at what `address` prints. The script can't see all such calls, so the editor then counts as in use for 60 minutes; `keep` extends that.

Never drive an editor someone else opened (the default port, 8000, may be another project's), and never build a checkout while its own editor is open.

## What it holds

Measured in the same game, once open.

| Picture | Commit memory | GPU memory |
|---|---|---|
| None | about 2.4 GB | none |
| 1280 × 540, game playing | about 15 GB | 4 to 5 GB |

At that size the GPU was about 40% busy without a frame cap, 16% at 30 frames a second, and 6% at 10.

On a small test project, an editor with no picture peaked at 2.8 GB. The first live compile in a fresh checkout took another 10 GB for a moment.

On a computer with the factory plugin's `computer` command, the script reserves 4 GB for an editor with no picture, and the computer's own setting for one with a picture. Once you have measured your editor's peak, give that with `--memory-mib` and `--gpu-mib`.

## Compile into it

`compile` saves first, because a live compile can crash the editor.

- The first one turns Live Coding on. From then until the editor closes, no other checkout on that engine install can build its editor or a package, unless the computer is set up to allow it. Skill "unreal-project" has the setting.
- Constructors, default values of objects that already exist, new modules, and build-rule changes need a restart. New source files are untested here.
- The change lives only in the running editor. Build normally after closing it, or the next editor opens with the old code and no warning.
- Unreal warns that a package can fail if an asset was saved with a type changed this way. A normal build and a reload of the asset settle it.

## When it stops answering

An editor that hangs is ended for you: five minutes with no answer, almost no processor use, and no new log line. If the same command hangs it twice, the command is the problem. One that is silent but working, such as in a long shader build, is ended after 30 minutes with no answer and no new log line, unless `keep` asks for longer.

A command that gets no answer in time returns, and its answer is lost, so work that keeps the editor silent for five minutes should write its result to a file.

## Close

`stop` it when you stop needing it: an idle one holds its memory all day. With the `computer` command, another job that needs the memory can close an editor that did nothing for five minutes and has nothing unsaved or compiling. A playing game counts as use for 30 minutes after your last command; `keep <minutes>` holds the editor longer.
