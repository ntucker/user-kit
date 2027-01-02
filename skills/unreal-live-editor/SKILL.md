---
name: unreal-live-editor
description: "Open, connect to, live-compile into, and close your own running Unreal editor from the command line, on Windows. Use when changing an Unreal project or looking at the result, when starting an editor without a window, when Unreal's MCP server is unreachable or answers for the wrong project, when several editors or checkouts share a computer, when choosing between a live compile and a normal build, or when an editor hangs or won't close."
---

# Your own live Unreal editor

Assumes Unreal 5.9 on Windows with the `ModelContextProtocol` and toolset plugins enabled in the project. If the project or the computer has its own launcher for live editors, which knows what else runs there, open, compile into, and close the editor with it, and call the editor the way the project says: `live_editor.py` sees only an editor that it opened. This page then says how the editor behaves, not what that launcher does for you. Unless the launcher says that it saves, run `unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)` in the editor before a compile, a game, or a close.

Work inside an open editor costs seconds; a package for every look costs minutes. Measured in one game (RTX 5090 class):

| Step | Time |
|---|---|
| Editor ready to answer calls | 28 to 50 s |
| Make a material, level, or Blueprint; capture the viewport | 0.1 to 1.4 s |
| Start playing in the editor | 3 s |
| Live compile, one `.cpp` | 7 to 12 s |
| Live compile, a header, reflected property included | 21 to 27 s |
| Full package | 97 s or more, plus the launch |

## Open

1. If this checkout's editor is not open yet, build its editor target. An unattended editor loads stale modules without a warning.
2. Inside the checkout, run `python3 <skill-dir>/scripts/live_editor.py start`, which returns once the editor answers. Unreal's own Python works too: `Engine/Binaries/ThirdParty/Python3/Win64/python.exe`.
   - `--view none` for code and data, or a size such as `1280x540` (the default), which shows shapes and where things are. To judge fidelity, see "Play at the player's size".
   - `--item <project>/<number>` when the editor serves a work item, so that it closes with the item.
   - After `--`, flags the project needs.
3. Work through `call` and `python` of the same script. `call` alone lists the toolsets, and with a toolset's name describes it. From `python`, only a last expression comes back; what the code prints goes to the editor's log.

`call` returns text only. To see a capture:

- With the game pack's tool `unreal`, call the editor at the URL that `address` prints: it returns the picture as an image. The script can't see all the calls that another MCP client makes, so the editor then counts as in use for 60 minutes (`keep` extends that), and nothing saves before a game starts: save first.
- Without that tool, capture from `python` and write the picture to a file, as "Play at the player's size" says, then read the file.

`--help` lists the rest.

Each checkout's editor has an address of its own; the default port, 8000, may be another project's. Never drive an editor someone else opened, and never run a normal build of a checkout while its own editor is open.

## Play at the player's size

The size given to `--view` is the editor's, not the game's. Started at 5120 × 2160, one game drew 1271 × 732 in the editor's viewport, where `StartPIE` plays by default. In a window of its own it drew the full size, less the title bar:

1. Set `new_window_width` and `new_window_height` of `LevelEditorPlaySettings`.
2. Call `StartPIE` with `playMode` `PlayMode_InEditorFloating`.

`CaptureGameViewport` returns at most 1024 pixels on the long edge unless `maxResolution` asks for more, up to 4096. An answer of the game pack's tool `unreal` carries 4 MiB, which is about 3 MB of picture. One race frame was 8 MB as PNG at 4096, and 2.5 MB at 2048. To keep a picture that is too large, capture inside `execute_python` with `await call_tool(...)` and write its `image['data']`, decoded from base64, to a file. A window larger than the screen is untested.

The editor can draw HDR without a window. Skill "hdr-and-display" says how to turn it on and keep its values.

## What it holds

Measured in the same game, once open.

| Picture | Commit memory | GPU memory |
|---|---|---|
| None | about 2.4 GB | none |
| 1280 × 540, game playing | about 15 GB | 4 to 5 GB |

At that size the GPU was about 40% busy without a frame cap, 16% at 30 frames a second, and 6% at 10, so GPU memory limits how many small editors fit side by side. With `--view none`, a material can be made but not compiled, and nothing can be captured: the editor answers that it has no renderer.

On a small test project, an editor with no picture peaked at 2.8 GB. The first live compile in a fresh checkout took another 10 GB for a moment.

A computer that several agents share may have the factory plugin's `computer` command, set up in `~/.factory-computer`. The script then opens the editor through it, once there is memory. It reserves 4 GB for an editor with no picture, and the computer's own setting for one with a picture. Once you have measured your editor's peak, give that with `--memory-mib` and `--gpu-mib`.

## Compile into it

`live_editor.py compile` saves, then compiles and reports the compiler's output. If something can't be saved, it compiles nothing and names it. Starting a game through `call` does the same.

- The first one turns Live Coding on. From then until the editor closes, a normal editor build of another checkout on that engine install needs a flag, or a setting of the computer that also covers packages. Skill "unreal-project" has both.
- It suits function bodies, and headers in most cases. Constructors, default values of objects that already exist, new modules, and build-rule changes need a restart. New source files are untested here.
- The change lives only in the running editor. Build normally after closing it, or the next editor opens with the old code and no warning.
- Unreal warns that a package can fail if an asset was saved with a type changed this way. A normal build and a reload of the asset settle it.
- It is evidence about the editor. A compile of the game target is separate.

## When it stops answering

A command that gets no answer in time says so and returns, after some minutes, or after more than half an hour for `compile`. The answer is then lost, so work that keeps the editor silent for five minutes should write its result to a file.

- **Hung** (five minutes with no answer, almost no processor use, and no new log line): the editor is ended for you and its log kept. Start a new one. If the same command hangs it twice, the command is the problem.
- **Silent but working**, such as a long shader build: read the log, then wait or end it with `stop --lose-unsaved`. After 30 minutes with no answer and no new log line it is ended, unless `keep` asks for longer.

## Close

`live_editor.py stop` saves and closes. Do it when you stop needing the editor: an idle one holds its memory all day. If something can't be saved, it stays open and names it.

With the `computer` command, another job that needs the memory can close an unused editor: no command and no log line that shows work in the last five minutes, and nothing unsaved, compiling, or playing. A playing game counts as use for 30 minutes after your last command; `keep <minutes>` holds it longer, and `status` says what keeps it open. When the item given with `--item` is over, the editor closes soon, even while a command works or something can't be saved, and the next `start` says when not everything was saved.
