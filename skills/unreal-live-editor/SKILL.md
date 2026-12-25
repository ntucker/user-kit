---
name: unreal-live-editor
description: "Open, connect to, live-compile into, and close your own Unreal editor from the command line, one per checkout and beside other people's editors. Use when an agent needs a running Unreal editor to work in, when starting an editor without a window, when Unreal's MCP server is unreachable or answers for the wrong project, when several editors or checkouts share a computer, when choosing between a live compile and a normal build, or when an editor hangs or won't close. Covers getting a connected editor; for work inside it (actors, Blueprints, materials) follow Epic's Unreal skills or the editor's own tool descriptions. Assumes Unreal 5.9 on Windows."
---

# Your own live Unreal editor

Assumes Unreal 5.9 on Windows with the `ModelContextProtocol` and toolset plugins enabled in the project. If the project or the computer has its own launcher for live editors, use that: it also knows what else is running there.

**Why keep one open.** Work inside an open editor costs seconds. A package for every look costs minutes. Measured in one game (UE 5.9, RTX 5090 class):

| Step | Time |
|---|---|
| Editor ready to answer calls | 28 to 50 s |
| Make a material, level, or Blueprint; capture the viewport | 0.1 to 1.4 s |
| Start playing in the editor | 3 s |
| Live compile, one `.cpp` | 7 to 12 s |
| Live compile, a header, reflected property included | 21 to 27 s |
| Full package | 97 s or more, plus the launch |

## Open

1. Build this checkout's editor target. An unattended editor loads stale modules without a warning.
2. Inside the checkout, run `python3 <skill-dir>/scripts/live_editor.py start`. Unreal's own Python works too: `Engine/Binaries/ThirdParty/Python3/Win64/python.exe`.
   - `--view none` for code and data, or a size such as `1280x540` (the default), which shows where things are. A larger picture takes more memory. Whether a hidden editor draws a picture larger than the screen is not confirmed, so check the size of the first capture.
   - `--item <project>/<number>` when the editor serves a work item, so that it closes with the item.
   - After `--`, flags the project needs.
3. It returns once the editor answers a real call, usually within a minute. Work through `call` and `python` of the same script: `call` alone lists the toolsets, and with a toolset's name describes it. An MCP client can call the editor itself at what `address` prints. The script can't see such calls, so the editor then counts as in use for 60 minutes, and `keep` extends that.

`--help` lists the rest.

It opens at an address of its own for each checkout, the same every time, because the default port, 8000, may be another project's editor. It is hidden and draws to no window, so it can't take the mouse from someone at the computer.

## What it holds

Measured in the same game. `--memory-mib` and `--gpu-mib` tell the shared `computer` command what yours takes.

| Picture | Commit memory | GPU memory |
|---|---|---|
| None | about 2.4 GB | none |
| 1280 × 540, game playing | about 15 GB | 4 to 5 GB |

At that size the GPU was 41% busy without a cap, 16% at 30 frames a second, and 6% at 10. So GPU memory limits how many small editors fit side by side. With `-NullRHI`, creating a new material failed and the editor didn't close when asked: use it for code and data only.

Never drive an editor someone else opened, and never build a checkout while its own editor is open.

## Compile into it

`live_editor.py compile` saves, because a live compile can crash the editor, then compiles and reports the compiler's output. If something can't be saved, it compiles nothing and names it. Starting a game through `call` does the same.

- The first one turns Live Coding on. From then until the editor closes, normal builds of **every** checkout on that engine install are refused unless the computer is set up to allow them. Skill "unreal-project" has the setting.
- It suits function bodies, and headers in most cases. Constructors, default values of objects that already exist, new modules, and build-rule changes need a restart. New source files are untested here.
- Unreal warns that a package can fail if an asset was saved with a type changed this way. A normal build and a reload of the asset settle it.
- The change lives only in the running editor. Build normally after closing it, or the next editor opens with the old code and no warning.
- What live-compiled code shows is the editor's behaviour. A game-target compile is separate evidence.

## When it stops answering

Silence can be a long shader build, a modal dialog, or a hang. The script's hidden process asks for a sign of life every minute. While none comes, it also looks at the processor use of the editor and its helpers, and at the log:

- Nothing moved for five minutes in a row: it is hung. The process keeps the log, ends the editor, and your command says so. Start a new one.
- Something still moves after five silent minutes: your command returns and says so, and what to do is yours to decide. Read the log first. After 30 minutes with no answer and no new log line it is ended, unless `keep` asks for longer.

If the same command hangs it twice, the command is the problem. Your command stops waiting after five minutes, and an answer that comes later is lost, so work that takes longer should write its result to a file.

## Close

`live_editor.py stop` saves and closes. Do it when you stop needing the editor: an idle one holds its memory all day. If something can't be saved, it stays open and names it.

On a computer with the shared `computer` command, another job that needs the memory can close your editor, but only one that nobody uses: no command at work or in the last five minutes, nothing unsaved, no compile or shader build, no game playing, and no new log line that shows work. `status` says what keeps it open. A playing game counts for 30 minutes after your last command. `live_editor.py keep <minutes>` holds it longer, for a long watch. When the item given with `--item` is over, the editor saves and closes even while a command works.
