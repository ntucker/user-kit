---
name: path-tracing
description: "Light, lay out, and speed up scenes for real-time path tracing. Use when working on any scene of a game that renders with a real-time path tracer or full ray tracing (Unreal's path tracer with DLSS Ray Reconstruction, RTX path tracing), such as placing lights, emissive surfaces, glass, foliage, or smoke, or when the picture is noisy, flickers, shimmers, drops frames, or shows an object black. Also when choosing between path tracing and Lumen or raster. Not for offline renders or raster-only games."
---

# Real-time path tracing

About one sample per pixel produces all light, reflections, and shadows, and a reconstruction pass turns the noise into a picture. So many raster tricks have nothing left to fake, and light that is hard for a ray to find costs stability rather than time.

## Light from sources that exist

Give every light a physical source the player could find. When a place is too dark, use a larger or closer source, a real opening, a brighter surface to bounce from, or exposure.

A light with no source (a fill, a rim light, one that follows the camera) shows itself more than in raster: it appears in reflections, throws its own shadows, and takes rays from the real lights. Whether a project allows one is that project's rule.

To find out what a light does, change one thing at a time at fixed exposure: turn it off, put an occluder in front of it, and look at it in a reflective surface.

## Find the cause with a converged still

Skill "game-testing" says how small a picture can answer a question. One test belongs to path tracing: the player's picture beside a converged still of the same moment (many samples, more bounces, no upscaling). A fault in both comes from what they share: the art, the lighting, or a shared input such as a coarse stand-in mesh. One only in real time comes from noise, reconstruction, or a shortcut. A still can't show motion.

Don't keep a raster view as the cheaper test. In one game it cost as much, the player never sees it, and every effect then has to be made and checked twice.

## What costs what

Before you lay out, light, populate, or optimize a scene, read [What costs what](references/costs.md): what raster habit wrongly avoids (dense static geometry, many shadowed lights, off-camera objects) and wrongly reaches for (cutouts, sprite smoke, small emissive bulbs), and how to build a lamp that counts once.

Read [How UE 5.9's real-time kernel works](references/mechanism-ue5.9.md) when a case isn't in those tables, when one seems wrong for your scene, or when you need the engine symbol or console variable. **It describes the real-time kernel, not the offline reference kernel** that Unreal's documentation usually means by "the path tracer". On another engine version, check the cited symbols first.

## What the rays wait for

Tracing time is rays × work per ray ÷ the share of the GPU doing useful work. Cutting rays or bounces costs picture; cutting the waiting need not, so look there before the ray count. A GPU profiler that reads the hardware's performance counters shows what a pass waits for, and a remedy that paid off in another game pays here only if it removes that wait. Reordering alone made one studio's first port slower, and trimming per-ray state gained another nothing until reordering was on.

On NVIDIA, Nsight Graphics' GPU Trace is that profiler, from a command line or, in preview, through its MCP server as well as its window. By default the driver refuses it the counters; skill "game-performance" says what to do first. With a trace in hand, read [What a trace shows](references/trace-readings.md): each reading, the wait behind it, and what removed it elsewhere.
