# Build, cook, and automation traps

Seen in UE 5.9 on Windows unless noted.

## Compiler

- **One UnrealBuildTool per engine install.** Builds of different projects on one install exclude each other. Pass `-WaitMutex` to queue instead of failing. A second engine install has its own.
- **Live Coding blocks every checkout.** Once any editor has live-compiled, a normal editor build of any project on that install fails with `Unable to build while Live Coding is active`. `-NoHotReloadFromIDE` lets one build through. `bAllowHotReloadFromIDE` set to `false` under `<UEBuildConfiguration>` in the user's `BuildConfiguration.xml` does it for all, including packages, which take no such flag. That is a setting of the whole computer, so it is the owner's choice. With it, nothing stops you from building a checkout whose own editor is open: don't, because the build replaces modules that editor has loaded.
- **`-unattended` skips the check for stale modules**, so an editor runs old binaries without a word: build first. Editors and commandlets can start the build tool at launch, with `-game -unattended` only to query SDKs, which `UE_SKIP_UBT_SDK_SETUP=1` skips.
- **Copying a built folder saves nothing.** Build files hold absolute paths, so a copied worktree rebuilds in full.

## Cook and package

- `RunUAT BuildCookRun` takes the automation tool's own lock as well as the compiler's, so two packages on one install queue even when neither compiles.
- **A full disk looks like a server fault.** The compile succeeds, then the cook fails with `Failed to commit oplog entry ... Insufficient Storage (507)` and exit code 25. The drive that matters is the one with the derived data cache.
- Record the commit, whether the tree was clean, and the command line beside each package, or a later result can't be tied to it.

## Automation tests

- **Success can mean nothing ran.** A filter that matches no test, or a run stopped early, can still end cleanly. Read the `index.json` that `-ReportExportPath=` exports: the count, and the names you expected.
- Tests started through `-ExecCmds` begin a few seconds after the first map loads, too late to see its first frames.
- Check the exit code **and** the log. With the CSV profiler capturing, a clean exit can still return a crash code.

## Headless runs

- With `-NullRHI`, a **packaged** game loads no render data for its meshes. Code that asks a mesh for triangles or Nanite data to decide what is solid can lose collision, and the run still passes. Have the runner fail on any error the game logs.
- `-RenderOffscreen` still needs the GPU, and gives no HDR output.
- Parallel runs collide on shared things: user directory, log, saved games, screenshot folder, and ports. Give each its own `-UserDir=` and `-abslog=`.

## Pipelines and first-use hitches

- A material seen for the first time compiles its pipeline. With ray tracing the object can be flat black until that is done; skill "path-tracing" explains it.
- Not every compile is logged. Besides `Creating RTPSO`, look near a slow frame for `Waited for PSO creation`, `Encountered a new ray tracing PSO`, and `Ray Tracing PSO is not ready yet`.
- **A cold cache is hard to get.** `-clearPSODriverCache` left NVIDIA's pipelines in Windows' `%LOCALAPPDATA%/D3DSCache`, one folder per executable path (one driver, 621.47). Only the first launch of a new package path was truly cold.
- Hiding a finished actor and showing it again re-adds every component in one frame. Moving it into view costs one transform.
- `-csvCaptureFrames=N` records frame times from process start. With ray tracing on in 5.9.0 it also needed `-ini:Engine:[CsvProfiler]:DisabledCategories=RayTracingGeometry` to avoid an assert.
