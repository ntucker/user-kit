---
name: path-tracing
description: "Light, lay out, and speed up scenes for real-time path tracing, and unlearn rasterization habits that price things wrongly there. Use when a game renders with a real-time path tracer or full ray tracing (Unreal's path tracer with DLSS Ray Reconstruction, RTX path tracing), when placing lights, lamps, emissive surfaces, glass, foliage, or smoke in such a scene, when it is noisy, flickers, shimmers, or drops frames, when an object shows up black, or when choosing between path tracing and Lumen or raster. Engine details are for Unreal 5.9; the lighting and cost principles hold for other engines. Not for offline renders or raster-only games."
---

# Real-time path tracing

One set of rays produces direct light, bounce light, reflections, and shadows, usually from about one sample per pixel, and a reconstruction pass turns the noise into a picture. Two things follow. Many raster tricks have nothing left to fake. And light that is hard for a ray to find costs stability rather than time.

## Light from sources that exist

Give every light a physical source the player could find: sun, sky, lamp, screen, fire, hot metal. Shape the scene by moving, sizing, and choosing those sources and the surfaces they bounce from. The tracer then gets shadows, reflections, and bounce right together.

A light with no source (a fill, a rim light, one that follows the camera) shows itself here more than in raster: it appears in reflections, throws its own shadows, and takes rays from the real lights. Whether a project allows one at all is a rule of that project.

When a place is too dark, the physical fixes are a larger or closer source, a real opening, a brighter surface for light to bounce from, or exposure.

To find out whether a light does what you think, change one thing at a time at fixed exposure: turn the source off, put an occluder in front of it, and look at it in a reflective surface from off camera.

## Cheaper tests of the same picture

A cheaper test draws less of the same picture. A second, cheaper renderer tests something the player never sees, and every effect then has to be made and checked twice.

| Draw | Answers | Can't answer |
|---|---|---|
| Nothing | Rules, forces, contacts, scores, anything a log reports | Anything visible. Some engines don't load mesh data without a GPU, so code that asks a mesh whether it is solid can silently change the result |
| A small picture | Where things are and what they touch | Noise, fine detail, any look, any frame time |
| The player's picture, in motion | The look and its stability | The cause of a fault |
| The player's picture beside a converged still of the same moment (many samples, more bounces, no upscaling) | The cause: a fault in both comes from the art or the lighting, a fault only in the real-time one comes from noise, reconstruction, or a shortcut | How it looks in motion |

In one game (UE 5.9, RTX 5090 class) a 1280 × 540 picture took about a third of the GPU time of the 5120 × 2160 one, and drawing nothing took no GPU at all. A raster view of the same scene cost as much as path tracing.

The converged still is the best this renderer can do, not the truth: anything approximated in both shares its error.

## Before you lay out, light, populate, or optimize

Read [What costs what](references/costs.md). It lists what raster habit wrongly avoids (dense static geometry, many shadowed lights, off-camera objects) and wrongly reaches for (cutouts, sprite smoke, small emissive bulbs), how to build a lamp that counts once, and what cost grows with.

Read [How UE 5.9's real-time kernel works](references/mechanism-ue5.9.md) when a case isn't in the cost tables, when a table seems wrong for your scene, or when you need the engine symbol or console variable. **It describes the real-time kernel, not the offline reference kernel** that Unreal's documentation usually means by "the path tracer"; the two differ in light sampling, caustics, volumes, subsurface, and decals. On another engine version, check the cited symbols first.
