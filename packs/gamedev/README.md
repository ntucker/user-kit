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
| `game-assets` | Get models, textures, and other art into a game in good order: choosing between scanned, bought, hand-made, scripted, and AI-generated assets, licences and provenance, Blender by script, import settings, and checks. Use when finding, generating, building, or importing meshes, textures, HDRIs, or animations for a game, when an asset arrives at the wrong size, rotation, or pivot, looks faceted, too dark, or broken up close, when working with Nanite, LODs, or collision, when judging an AI-generated model, or when recording where an asset came from. Import names are Unreal's; the rest fits any engine. Not for a surface's material values (skill \"physical-materials\") or audio (skill \"game-audio\"). |
| `game-audio` | Make a game's sound, from source to mix: recording, generating, or synthesizing sources, layers that follow the simulation, loops, positioning and spatial cues, music, loudness, and proof of rights. Use when adding or improving sound effects, engines, ambience, impacts, voices, or music in a game, when sounds feel thin, repetitive, synthetic, or muddy, when a loop clicks, when players can't tell where a threat is, when generating audio with ElevenLabs or another service for a game, or when setting loudness and mixing. Names Unreal's tools; the craft fits any engine. Not for podcasts, video voice-over, or web app sounds. |
| `game-performance` | Make a game fast and prove it: frame budgets, finding what a frame waits for, trying ideas cheaply on the slow part alone, and comparing two builds fairly. Use when a game or scene runs slowly, stutters, hitches, or misses its frame rate, when setting performance targets, when reading Unreal Insights, stat, or GPU profiler output, when measuring whether a change made it faster or slower, when benchmark numbers disagree between runs, or when frame generation or upscaling clouds the numbers. Tool names are Unreal's; the method fits any engine. Not for lowering the cost of a path-traced scene itself (skill \"path-tracing\") or for web page speed. |
| `game-testing` | Test games so that a pass means something: rules tested without the engine, simulations that replay exactly, scripted scenarios, and the smallest picture that answers the question. Use when writing or fixing tests for gameplay, physics, AI, or a game's visuals, when making a simulation deterministic or a replay match, when a bug can't be reproduced, when deciding how to check a change to a game, when judging screenshots or captures of a game, or when tests pass but the game is broken. Engine details are Unreal's; the methods fit any engine. Not for web or app testing, or for comparing speed (skill \"game-performance\"). |
| `hdr-and-display` | Get a game's picture onto the player's screen correctly: HDR output and calibration, UI in HDR, ultrawide and other aspect ratios, variable refresh, frame pacing, and what a screenshot can't show. Use when adding or fixing HDR in a game, when HDR looks washed out, dim, too bright, or the same as SDR, when setting paper white or peak brightness, when judging brightness or color from a capture, when a game stretches, crops, or loses UI on 21:9 or 32:9, or for tearing, stutter, V-Sync, G-SYNC, FreeSync, or Reflex settings. Details are for Unreal 5.9 on Windows; the principles fit any engine. Not for HDR photos or video, or for screens in web apps. |
| `look-development` | Develop how a game looks, from real references to a verdict in motion: effects, environments, weather, vehicles, creatures, lighting moods. Use when creating or improving anything a player sees in a game, when choosing a technique for a visual effect, when gathering or judging visual references or concept art, when something looks fake, flat, cartoonish, dirty, or video-gamey, or when deciding whether a look is finished, even if the request is only \"make it look better\". Not for web or app interfaces, and not for values of one surface material (skill \"physical-materials\"). |
| `path-tracing` | Light, lay out, and speed up scenes for real-time path tracing, and unlearn rasterization habits that price things wrongly there. Use when a game renders with a real-time path tracer or full ray tracing (Unreal's path tracer with DLSS Ray Reconstruction, RTX path tracing), when placing lights, lamps, emissive surfaces, glass, foliage, or smoke in such a scene, when it is noisy, flickers, shimmers, or drops frames, when an object shows up black, or when choosing between path tracing and Lumen or raster. Engine details are for Unreal 5.9; the lighting and cost principles hold for other engines. Not for offline renders or raster-only games. |
| `physical-materials` | Physically based materials for games: plausible base colour, roughness, metal and normal values, coatings and layers, wear where use would cause it, fine scratches, and one material identity that drives picture, sound, and physics together. Use when authoring, reviewing, or debugging a surface, texture set, shader, or material instance, when something looks like plastic, chalk, or a video-game asset, when adding wear, dirt, wetness, or scratches, or when footsteps, impacts, friction, or breakage should match what a surface is made of. Node and setting names are Unreal's; the values and method apply to any PBR engine. |
| `unreal-live-editor` | Open, connect to, live-compile into, and close your own Unreal editor from the command line, one per checkout and beside other people's editors. Use when an agent needs a running Unreal editor to work in, when starting an editor without a window, when Unreal's MCP server is unreachable or answers for the wrong project, when several editors or checkouts share a computer, when choosing between a live compile and a normal build, or when an editor hangs or won't close. Covers getting a connected editor; for work inside it (actors, Blueprints, materials) follow Epic's Unreal skills or the editor's own tool descriptions. Assumes Unreal 5.9 on Windows. |
| `unreal-project` | Conventions and traps for Unreal Engine projects: what belongs in C++, Blueprint, or data assets, naming, repository and LFS setup, and why builds, cooks, packages, and automation tests fail or pass falsely. Use when starting or structuring an Unreal project, deciding where logic or tuning lives, compiling with UnrealBuildTool, packaging with BuildCookRun, running automation tests from the command line, building several checkouts on one computer, or when it works in the editor but not in the packaged game, a cook fails, an asset is missing, or a test run reports success without running. Assumes Unreal 5. Not for operating a running editor (skill \"unreal-live-editor\"). |
