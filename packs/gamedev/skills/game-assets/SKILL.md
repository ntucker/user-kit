---
name: game-assets
description: "Get models, textures, and other art into a game in good order: choosing between scanned, bought, hand-made, scripted, and AI-generated assets, licences and provenance, Blender by script, import settings, and checks. Use when finding, generating, building, or importing meshes, textures, HDRIs, or animations for a game, when an asset arrives at the wrong size, rotation, or pivot, looks faceted, too dark, or broken up close, when working with Nanite, LODs, or collision, when judging an AI-generated model, or when recording where an asset came from. Import names are Unreal's; the rest fits any engine. Not for a surface's material values (skill \"physical-materials\") or audio (skill \"game-audio\")."
---

# Game assets

## Choose the source

| Source | Good for | Watch for |
|---|---|---|
| Scans | Rock, ground, plants, worn objects: detail nobody would model | Light baked into the colour; everyone knows the popular ones |
| Bought or free packs | Breadth, animation sets | A different style and scale per pack; the licence |
| Scripted geometry | Architecture, machines, repeated parts, anything that must fit a rule | A clean look that needs wear and variation |
| Hand-made | The hero object the game is remembered for | Time |
| AI-generated meshes | Concepts, background shapes, a base to rebuild | Dense shapeless topology, melted details, fused parts, no real back side |
| AI-generated textures | Variation, decals, a starting point | Baked shading, seams, invented lettering and marks that read as someone's logo or signature |

Spend detail where the camera goes. The closest view a player gets decides what an asset needs.

## Record where it came from

Write it down when the asset enters the project, because later nobody can: creator, source address, licence and version at that date, what was changed, and a hash of the original. For a generated one, add the service, model, prompt, job id, and the plan it was made under. Keep the untouched original outside what ships.

- "Free" isn't a licence. Look for commercial use, required credit, redistribution, and limits on use with AI tools.
- Only a licence for the exact file counts. A marketplace page can offer something its seller doesn't own.

## Build by script

A model that a script makes can be reviewed as text, changed in one place, and made again. Blender runs without a window: `blender --background --factory-startup --python make.py -- <arguments>`. Factory settings keep one person's add-ons and preferences out of the result.

- Work in metres at true size, and apply all transforms before export.
- Fix every random seed. Making it twice must give the same file.
- Work on mesh data where you can. Operators depend on what is selected and active, which differs without a window.
- Keep the script and its inputs in the repository, and treat the exported file as its product.

## Check what arrives

Unreal works in centimetres with Z up. Put the asset beside a 100 cm cube and a person-sized figure, then look at:

- **Size, rotation, pivot.** The pivot belongs where the object turns or stands: a hinge, a wheel's centre, the foot of a tree.
- **Normals.** Faceted curves, dark triangles, and black seams come from lost smoothing, flipped faces, or tangents made by another tool.
- **UVs.** Stretching, overlap where something is baked, and texel density that matches its neighbours.
- **Collision.** Imported or automatic collision can close a doorway or be missing. View it, then walk into it.
- **Materials.** Colour maps are sRGB; normal, roughness, metal, and mask maps are not. The green channel of a normal map may need flipping: bumps look like dents.
- **Several instances** at different angles in the game's light. A fault that hides in one pose shows in the next.

A list of settings can be checked by script across all assets, which finds the one texture out of 500 with the wrong colour space. Whether it looks right can't.

## Nanite, LODs, and rays

- Nanite draws very dense meshes well. It suits solid shapes; thin, see-through, and strongly deforming ones cost more or need testing in your version.
- Rays don't see the Nanite detail by default. Reflections, shadows, and path tracing use the **fallback mesh**, so a coarse one gives a mirror image with corners and shadows that miss. Set its error or triangle share yourself for anything a ray will see up close, and look at it in the fallback view.
- Without Nanite, LODs must change where the eye doesn't catch it. Watch while moving slowly toward the object.
- Triangle count is seldom the first cost. Materials per mesh, unique textures, overlapping transparency, and many separate objects often come before it.

## Generated meshes

Judge the wireframe and the back before the pretty render. Ask whether parts that should move are separate, whether edges that should be straight are, and whether it still makes sense at the closest view. Rebuilding on top of a generated shape is often faster than repairing it.

## In the repository

Binary assets don't merge: two people who edit one file lose one person's work. Keep one asset in one file and the binaries in Git LFS, and make by script whatever a script can. For Unreal's maps, see skill "unreal-project".
