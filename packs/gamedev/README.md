<!-- Generated from packs.json by scripts/build_claude_plugin.py. Do not edit. -->
# user-kit-gamedev

Game development skills for user-kit: Unreal projects and live editors, look, physical materials and path tracing, HDR, performance, assets, audio, and testing.

Part of [user-kit](https://github.com/ntucker/user-kit). Install it once per machine:

```sh
claude plugin marketplace add ntucker/user-kit
claude plugin install user-kit-gamedev@user-kit --scope user
```

It is on wherever it is installed. A project that doesn't need it turns it off in its own settings.

Claude Code, in the project's `.claude/settings.json`:

```json
{
  "enabledPlugins": { "user-kit-gamedev@user-kit": false }
}
```

Add `"user-kit-gamedev@synced": false` too if the pack is also synced from your claude.ai account. Cloud threads in a Claude project ignore these settings; [turn it off in the environment's setup script](https://github.com/ntucker/user-kit#turn-a-pack-off-in-a-claude-projects-cloud-threads) instead.

Grok Build terminal, in the project's `.grok/config.toml`:

```toml
[plugins]
disabled = ["user-kit-gamedev"]
```

| Skill | Description |
| --- | --- |
| `game-assets` | Get models, textures, and animations into a game. Use when finding, buying, generating, modeling, or importing art for a game, when choosing between those, when scripting Blender for one, when an asset arrives at the wrong size, rotation, or pivot, or looks faceted, too dark, or broken up close, when setting up Nanite or collision, when judging an AI-generated model, or when an asset's licence or origin matters. Not for a surface's material values (skill \"physical-materials\") or audio (skill \"game-audio\"). |
| `game-audio` | Make a game's sound. Use when adding, generating, or improving sound effects, engines, ambience, impacts, voices, or music in a game, when sounds feel thin, repetitive, synthetic, or muddy, when a loop clicks, when players can't tell where a sound comes from, when setting loudness or mixing, when a sound's rights matter, or when an action, hit, or place in a game feels weak or lifeless to the player, even if the user never mentions sound. Not for changing damage or other rules, podcasts, video voice-over, or web app sounds. |
| `game-performance` | Make a game fast and prove it. Use when a game or scene runs slowly, stutters, hitches, or misses its frame rate, when setting performance targets, when reading Unreal Insights, stat, or GPU profiler output, when asking whether a change made a game faster or slower or what a feature costs, when benchmark numbers disagree between runs, or when frame generation or upscaling clouds them. Not for lowering the cost of a path-traced scene itself (skill \"path-tracing\") or for web page speed. |
| `game-testing` | Test a game so that a pass means something. Use when writing or fixing tests for gameplay, physics, AI, or a game's visuals, when making a simulation deterministic or a replay match, when a game bug can't be reproduced, when deciding how to check a change to a game, when judging screenshots or captures of one, or when tests pass but the game is broken. Not for web or app testing, or for comparing speed (skill \"game-performance\"). |
| `hdr-and-display` | Get a game's picture onto the player's screen correctly. Use when adding or fixing HDR in a game, when it looks washed out, dim, too bright, or the same as SDR, when setting paper white or peak brightness, when judging brightness or color from a screenshot or capture, when a game stretches, crops, or loses UI on 21:9 or 32:9, or for tearing, uneven frame pacing, V-Sync, G-SYNC, FreeSync, or Reflex settings. Not for HDR photos or video, or for screens in web apps. |
| `look-development` | Develop how a game looks. Use when creating or improving anything a player sees in a game (effects, environments, weather, vehicles, creatures, lighting), when choosing a technique for a visual effect, when gathering or judging visual references or concept art, when something looks fake, flat, cartoonish, dirty, or video-gamey, or when deciding whether a look is finished, even if the request is only \"make it look better\". Not for web or app interfaces, or for the values of one surface material (skill \"physical-materials\"). |
| `path-tracing` | Light, lay out, and speed up scenes for real-time path tracing. Use when working on any scene of a game that renders with a real-time path tracer or full ray tracing (Unreal's path tracer with DLSS Ray Reconstruction, RTX path tracing), such as placing lights, emissive surfaces, glass, foliage, or smoke, or when the picture is noisy, flickers, shimmers, drops frames, or shows an object black. Also when choosing between path tracing and Lumen or raster. Not for offline renders or raster-only games. |
| `physical-materials` | Make game surfaces look and behave like what they are made of. Use when authoring, reviewing, or debugging a surface, texture set, shader, or material instance for a game, when choosing base colour, roughness, metal, or normal values, when something looks like plastic, chalk, or a video-game asset, when adding wear, dirt, wetness, coatings, or scratches, or when footsteps, impacts, friction, or breakage should match a surface. Not for the look of a whole effect or scene (skill \"look-development\"). |
| `unreal-live-editor` | Open, connect to, live-compile into, and close your own running Unreal editor from the command line, on Windows. Use when an agent needs a running Unreal editor to work in, when starting one without a window, when Unreal's MCP server is unreachable or answers for the wrong project, when several editors or checkouts share a computer, when choosing between a live compile and a normal build, or when an editor hangs or won't close. Not for the work inside a connected editor (actors, Blueprints, materials), which Epic's Unreal skills or the editor's own tool descriptions cover. |
| `unreal-project` | Structure, build, package, and test Unreal Engine projects. Use when starting or structuring one, setting up its repository or LFS, deciding whether logic or tuning lives in C++, Blueprint, or data assets, naming assets, compiling with UnrealBuildTool, packaging with BuildCookRun, running automation tests from the command line, or building several checkouts on one computer, or when it works in the editor but not in the packaged game, a build or cook fails, an asset is missing, or a test run reports success without running. Not for operating a running editor (skill \"unreal-live-editor\"). |
