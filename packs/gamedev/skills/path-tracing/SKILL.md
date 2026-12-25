---
name: path-tracing
description: "Light, lay out, and speed up scenes for real-time path tracing, and unlearn rasterization habits that price things wrongly there. Use when a game renders with a real-time path tracer or full ray tracing (Unreal's path tracer with DLSS Ray Reconstruction, RTX path tracing), when placing lights, lamps, emissive surfaces, glass, foliage, or smoke in such a scene, when it is noisy, flickers, shimmers, or drops frames, when an object shows up black, or when choosing between path tracing and Lumen or raster. Engine details are for Unreal 5.9; the lighting and cost principles hold for other engines. Not for offline renders or raster-only games."
---

# Real-time path tracing

One set of rays, about one sample per pixel, produces direct light, bounce light, reflections, and shadows, and a reconstruction pass turns the noise into a picture. So many raster tricks have nothing left to fake, and light that is hard for a ray to find costs stability rather than time.

## Light from sources that exist

Give every light a physical source the player could find: sun, sky, lamp, screen, fire, hot metal. Shape the scene by moving, sizing, and choosing those sources and the surfaces they bounce from. When a place is too dark, use a larger or closer source, a real opening, a brighter surface to bounce from, or exposure.

A light with no source (a fill, a rim light, one that follows the camera) shows itself more than in raster: it appears in reflections, throws its own shadows, and takes rays from the real lights. Whether a project allows one is that project's rule.

To find out what a light does, change one thing at a time at fixed exposure: turn it off, put an occluder in front of it, and look at it in a reflective surface.

## Cheaper tests of the same picture

A cheaper test draws less of the same picture. A second, cheaper renderer tests something the player never sees, and every effect then has to be made and checked twice.

| Draw | Answers | Can't answer |
|---|---|---|
| Nothing | Rules, forces, contacts, scores, anything a log reports | Anything visible. Some engines then load no mesh data, so code that asks a mesh whether it is solid can silently change the result |
| A small picture | Where things are and what they touch | Noise, fine detail, any look, any frame time |
| The player's picture, in motion | The look and its stability | The cause of a fault |
| That picture beside a converged still of the same moment (many samples, more bounces, no upscaling) | The cause: a fault in both comes from the art or the lighting, one only in real time from noise, reconstruction, or a shortcut | Motion, and errors that both renderings share |

In one game (UE 5.9, RTX 5090 class) a 1280 × 540 picture took about a third of the GPU time of the 5120 × 2160 one. A raster view of the same scene cost as much as path tracing.

## What costs what

Before you lay out, light, populate, or optimize a scene, read [What costs what](references/costs.md): what raster habit wrongly avoids (dense static geometry, many shadowed lights, off-camera objects) and wrongly reaches for (cutouts, sprite smoke, small emissive bulbs), and how to build a lamp that counts once.

Read [How UE 5.9's real-time kernel works](references/mechanism-ue5.9.md) when a case isn't in those tables, when one seems wrong for your scene, or when you need the engine symbol or console variable. **It describes the real-time kernel, not the offline reference kernel** that Unreal's documentation usually means by "the path tracer". On another engine version, check the cited symbols first.
