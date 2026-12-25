---
name: unreal-project
description: "Conventions and traps for Unreal Engine projects: what belongs in C++, Blueprint, or data assets, naming, repository and LFS setup, and why builds, cooks, packages, and automation tests fail or pass falsely. Use when starting or structuring an Unreal project, deciding where logic or tuning lives, compiling with UnrealBuildTool, packaging with BuildCookRun, running automation tests from the command line, building several checkouts on one computer, or when it works in the editor but not in the packaged game, a cook fails, an asset is missing, or a test run reports success without running. Assumes Unreal 5. Not for operating a running editor (skill \"unreal-live-editor\")."
---

# Unreal projects

Assumes Unreal Engine 5. Facts marked 5.9 were read or measured there; check them on another version.

## Where things live

| Kind | Home |
|---|---|
| Rules that need no engine type | A plain C++ module with no Unreal includes, which compiles and tests in seconds on any machine |
| Simulation, anything tested or run every tick | C++ |
| Tuning and content definitions | Data assets, data tables, curves: one file per thing, changed without a compile |
| Which mesh, material, sound, and component go together; one-off level logic | Blueprint on a C++ base |

Two edits of a Blueprint, map, or material can't be merged. Keep logic out of them and keep them small. When an asset will be rebuilt often, build it with a script or commandlet, and the script is what merges. Turn on One File Per Actor for maps.

Fixed-step simulation belongs in your own accumulator or in the physics async tick, not in `Tick(DeltaTime)`. Render state interpolates between steps.

Follow the project's names, else the common prefixes (`BP_`, `M_`, `MI_`, `SM_`, `DA_`). Fix up the redirector that a rename or move leaves, or the next cook and the next merge find it.

## Repository

Track `.uasset`, `.umap`, and source art with Git LFS. It doesn't prevent two people from editing one file; locks do, if the remote supports them.

A worktree or CI checkout can hold LFS pointer files instead of content, and the error doesn't say so: `Package is unloadable ... Invalid value for PACKAGE_FILE_TAG`. `git lfs ls-files` marks real content with `*` and a pointer with `-`; `git lfs checkout` fills them from the local store.

## Editor and package differ

An editor run shows none of these. A compile of the game target shows the first two, and only a cooked package the rest. In one game (UE 5.9) the first took about a minute and the second one and a half to two.

- **Windows headers.** `near`, `far`, `min`, `max`, and `GetObject` are macros in some build configurations.
- **Editor-only code.** Functions, arguments, and modules that exist only `WITH_EDITOR`.
- **Uncooked assets.** The cooker doesn't see an asset loaded only by a path string. Reference it, register it with the Asset Manager, or list its directory to always cook.
- **Meshes built while the game runs**, and code that reads mesh data on the CPU, need that data kept in the cooked asset (`Allow CPU Access`).
- **Loose files** under `Content` aren't packaged unless staged.
- **First use.** Shaders and pipelines compile on first sight, so the first run on a clean machine stutters where the developer's doesn't.

## Building

Read [Build, cook, and automation traps](references/build-traps.md) when a build, cook, package, or command-line test run fails or hangs, when several checkouts or an open editor share one engine install, when looking for a hitch at first use, or when writing a script or CI job that does any of these.
