---
name: physical-materials
description: "Physically based materials for games: plausible base colour, roughness, metal and normal values, coatings and layers, wear where use would cause it, fine scratches, and one material identity that drives picture, sound, and physics together. Use when authoring, reviewing, or debugging a surface, texture set, shader, or material instance, when something looks like plastic, chalk, or a video-game asset, when adding wear, dirt, wetness, or scratches, or when footsteps, impacts, friction, or breakage should match what a surface is made of. Node and setting names are Unreal's; the values and method apply to any PBR engine."
---

# Physical materials

## One identity, three consumers

Give each surface one identity (steel plate, wet concrete, glass) plus a current state (wet, hot, worn), and let rendering, sound, and physics each read their own parameters from it. A data asset or table row can link the visual material, the physical material, and the sound set.

- Keep the parameters independent. Shader roughness doesn't tell you friction, and metallic doesn't tell you hardness.
- At a contact, resolve **both** materials at the actual point of impact, including the region of a mesh with several materials, and carry their state at that moment into the simulation and the audio event.
- A change of state reaches all three. A wet steel plate gets a visible film, a different sound under a sliding boot, and less grip, and keeps its mass.
- Give a missing mapping a safe fallback that is loud in development, or gaps ship silently.

To check a pairing: repeat one action with the same object, speed, and angle on two surfaces. Compare a lit capture, the recorded contact sound, and a measured outcome such as stopping distance, and log which pair and state were resolved. That shows the mapping works; whether the result feels right still needs a person.

## Values that hold up under any light

Base colour is what the surface is, without baked light, shadow, or occlusion. Baked light looks right in one scene and wrong in all the others. Start from measured values for the real substance and depart from them on purpose.

| | Linear value |
|---|---|
| Darkest common dielectrics (charcoal, fresh asphalt, black paint) | base colour about 0.02 to 0.05 |
| Brightest (fresh snow, clean white paint) | base colour about 0.8 to 0.9 |
| Most dielectrics | reflectance at normal incidence about 0.04 (Unreal `Specular` 0.5); water about 0.02 |
| Iron, aluminium, copper, gold | base colour is the reflectance: about (0.56, 0.57, 0.58), (0.91, 0.92, 0.92), (0.95, 0.64, 0.54), (1.0, 0.77, 0.34) |

- Metallic is 0 or 1 per substance. In-between belongs to a texel that covers both, at an edge.
- Paint, rust, dirt, and oxide on metal are dielectric. Bare metal shows only where they are gone.
- Roughness carries most of the character: variation in it is what reads as handled, cleaned, rained on. One constant value reads as plastic.
- Normals and height need a real scale. Know the depth in millimetres, or every surface looks embossed.
- Layers are physical: a clear coat has its own roughness over the paint's; dust sits on top of both and gathers where nothing wipes it.
- Under a path tracer a surface also lights its neighbours, so a base colour that is too bright washes out the room and lengthens every path.

A neutral grey ball and a mirror ball in the same light show whether a fault is in the material or in the lighting. Move the light or the camera: much of a material only shows in how its highlight travels, so one still can't confirm it.

## Wear follows use

For anything a player can come close to, including brief passes and replays, work out how use would have changed it. Follow the full cycle of the motion. Where parts roll, slide, twist, or clamp, look at both the moving part and the surface it meets: the clearance, the direction, the real contact patch. A roller polishes a narrow track, a latch leaves a short arc, a hand dulls the paint beside the handle.

- Untouched areas stay clean. Even wear over everything, or on every edge, reads as a filter.
- Age, material, and environment set the kind: aluminium scuffs, steel rusts, rubber glazes, paint chips to primer and then to metal.
- Several instances of one model may not all make that contact. Check before applying the marks to all.
- A clean finish can be the right answer.

The closest view a player gets, under the real lighting, shows whether the detail holds up; normal speed shows whether it still reads; separated parts show what a joint hides. Detail that shows in none of them is wasted work.

## Fine scratches and machining lines

They are smaller than a pixel most of the time, so the normal map averages to flat with distance and the highlight turns to glitter or vanishes. Read [Fine scratches](references/fine-scratches.md) when adding scratches, brushed metal, or tool marks to a hard surface, or when a detailed normal map shimmers or goes smooth with distance.
