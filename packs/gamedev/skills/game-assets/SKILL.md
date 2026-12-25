---
name: game-assets
description: "Get models, textures, and animations into a game. Use when finding, buying, generating, modeling, or importing art for a game, when choosing between those, when scripting Blender for one, when setting up Nanite for a game that traces rays, when judging an AI-generated model, or when an asset's licence or origin matters. Not for a surface's material values (skill \"physical-materials\") or audio (skill \"game-audio\")."
---

# Game assets

The closest view a player gets decides how much detail an asset needs. Look at each new asset in the game's own light, beside something of known size: a script can check import settings, not whether it looks right.

Judge an AI-generated mesh by its wireframe and its back, not its render. Rebuilding over its shape is often faster than repairing it.

## Record where it came from

When an asset enters the project, record its creator, source address, licence and version at that date, changes, and a hash of the original. For a generated one, add the service, model, prompt, job id, and plan. Keep the untouched original outside what ships.

Only a licence for the exact file counts: a marketplace page can offer something its seller doesn't own. Look for limits on use with AI tools too.

## Build by script

Where a script can make the model, commit the script and its inputs, so that a change to the model is reviewed and merged as text; the exported file is their product. Fix its random seeds.

## Nanite and rays

Rays don't see Nanite detail by default. Reflections, ray-traced shadows, and path tracing use the **fallback mesh**, so a coarse one gives a mirror image with corners and shadows that miss. For anything a ray sees up close, set the fallback's error or triangle share yourself and look at it in the fallback view.
