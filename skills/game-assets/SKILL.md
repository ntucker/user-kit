---
name: game-assets
description: "Get models, textures, and other art into a game in good order: choosing between scanned, bought, hand-made, scripted, and AI-generated assets, licences and provenance, Blender by script, import settings, and checks. Use when finding, generating, building, or importing meshes, textures, HDRIs, or animations for a game, when an asset arrives at the wrong size, rotation, or pivot, looks faceted, too dark, or broken up close, when working with Nanite, LODs, or collision, when judging an AI-generated model, or when recording where an asset came from. Import names are Unreal's; the rest fits any engine. Not for a surface's material values (skill \"physical-materials\") or audio (skill \"game-audio\")."
---

# Game assets

## Choose the source

| Source | Suits | Watch for |
|---|---|---|
| Scans | Rock, ground, plants, worn objects | Light baked into the colour; everyone knows the popular ones |
| Bought or free packs | Breadth, animation sets | A different style and scale per pack; the licence |
| Scripted geometry | Architecture, machines, repeated parts | A clean look that needs wear and variation |
| Hand-made | The hero object the game is remembered for | Time |
| AI-generated meshes | Concepts, background shapes, a base to rebuild | Dense shapeless topology, melted details, fused parts, no real back side |
| AI-generated textures | Variation, decals, a starting point | Baked shading, seams, invented lettering or marks that read as a logo |

The closest view a player gets decides how much detail an asset needs.

Judge a generated mesh by its wireframe and its back before the render: are moving parts separate, and are straight edges straight? Rebuilding over its shape is often faster than repairing it.

## Record where it came from

When an asset enters the project, record its creator, source address, licence and version at that date, changes, and a hash of the original. For a generated one, add the service, model, prompt, job id, and plan. Keep the untouched original outside what ships.

Only a licence for the exact file counts, and "free" isn't one: a marketplace page can offer something its seller doesn't own. Look for commercial use, credit, redistribution, and limits on use with AI tools.

## Build by script

A model made by a script is reviewed, merged, and changed as text. `blender --background --factory-startup --python make.py -- <arguments>` runs Blender without a window and without one person's add-ons.

- Work in metres at true size, and apply all transforms before export.
- Fix every random seed, so that making it twice gives the same file.
- Prefer mesh data to operators, which depend on selection and context that differ without a window.
- Commit the script and its inputs. The exported file is their product.

## Check what arrives

View it beside a 100 cm cube and a person-sized figure, as several instances at different angles, in the game's light. Common faults:

- **Pivot** not where the object turns or stands.
- **Normals**: faceted curves, dark triangles, or black seams, from lost smoothing, flipped faces, or another tool's tangents. Bumps that look like dents need the normal map's green channel flipped.
- **Collision** that closes a doorway or is missing. Walk into it.
- **Colour space**: only colour maps are sRGB, not normal, roughness, metal, or mask maps. A script can check this and other settings across all assets. Whether an asset looks right, it can't.

## Nanite and rays

Rays don't see Nanite detail by default. Reflections, ray-traced shadows, and path tracing use the **fallback mesh**, so a coarse one gives a mirror image with corners and shadows that miss. For anything a ray sees up close, set the fallback's error or triangle share yourself and look at it in the fallback view.
