---
name: unreal-project
description: "Conventions and traps for Unreal Engine projects: what belongs in C++, Blueprint, or data assets, naming, repository and LFS setup, and why builds, cooks, packages, and automation tests fail or pass falsely. Use when starting or structuring an Unreal project, deciding where logic or tuning lives, compiling with UnrealBuildTool, packaging with BuildCookRun, running automation tests from the command line, building several checkouts on one computer, or when it works in the editor but not in the packaged game, a cook fails, an asset is missing, or a test run reports success without running. Assumes Unreal 5. Not for operating a running editor (skill \"unreal-live-editor\")."
---

# Unreal projects

Assumes Unreal Engine 5. Facts marked 5.9 were read or measured there; check them on another version.

## Where things live

| Kind | Home | Why |
|---|---|---|
| Rules, simulation, anything tested or run every tick | C++ | Diffs, merges, reviews, and tests as text |
| Tuning and content definitions | Data assets, data tables, curves | Changes without a compile, and one file per thing |
| Composition: which mesh, material, sound, and component go together; one-off level logic | Blueprint on a C++ base | Quick to change where it is visible |
| Rules that need no engine type | A plain C++ module with no Unreal includes | Compiles and tests in seconds on any machine |

A Blueprint, map, or material is a binary file: two edits can't be merged. Keep logic out of them, keep them small, and prefer a script or commandlet that builds an asset over hand edits when it will be rebuilt often; then the script is what merges. Turn on One File Per Actor (external actors) for maps, so placing two actors touches two files.

Fixed-step simulation belongs in your own accumulator or in the physics async tick, not in `Tick(DeltaTime)`. Render state interpolates between steps.

## Naming and units

Follow the project's existing names; otherwise the common prefixes: `BP_`, `WBP_`, `M_`, `MI_`, `MF_`, `T_`, `SM_`, `SK_`, `ABP_`, `NS_`, `DA_`, `DT_`, `L_`. Units are centimetres, kilograms, seconds, and degrees; Z is up, X is forward. Renaming or moving an asset leaves a redirector; fix redirectors up, or the next cook and the next merge find them.

## Repository

Track `.uasset`, `.umap`, and source art with Git LFS. Ignore `Binaries`, `Intermediate`, `Saved`, `DerivedDataCache`, and packaged builds. LFS doesn't prevent two people from editing the same file; locks do, if the remote supports them.

A worktree or CI checkout can hold LFS pointer files instead of content, and the error doesn't say so: `Package is unloadable ... Invalid value for PACKAGE_FILE_TAG`. `git lfs ls-files` marks real content with `*` and a pointer with `-`; `git lfs checkout` fills them from the local store.

## Editor and package differ

An editor run can't show these; a compile of the game target shows the first two, and only a cooked package shows the rest.

- **Windows headers.** Names such as `near`, `far`, `min`, `max`, and `GetObject` are macros in some build configurations.
- **Editor-only code.** Functions, arguments, and modules that exist only `WITH_EDITOR`. Put them in an editor module or behind the guard.
- **Uncooked assets.** An asset loaded only by a path string isn't seen by the cooker. Reference it, register it with the Asset Manager, or list its directory to always cook.
- **Meshes built while the game runs**, and any code that reads mesh data on the CPU, need that data kept in the cooked asset (`Allow CPU Access`).
- **Config and paths.** Loose files under `Content` aren't packaged unless staged; case and working directory differ.
- **First use.** Shaders and pipelines compile on first sight, so the first run on a clean machine stutters where the developer's doesn't.

In one game (UE 5.9) the game target compiled in about a minute and a full package took one and a half to two.

## Building

Read [Build, cook, and automation traps](references/build-traps.md) when a build, cook, package, or command-line test run fails or hangs, when several checkouts or an open editor share one engine install, when looking for a hitch at first use, or when writing a script or CI job that does any of these.
