---
name: physical-materials
description: "Make game surfaces look and behave like what they are made of. Use when authoring, reviewing, or debugging a surface, texture set, shader, or material instance for a game, when choosing base colour, roughness, metal, or normal values, when something looks like plastic, chalk, or a video-game asset, when adding wear, dirt, wetness, coatings, or scratches, or when footsteps, impacts, friction, or breakage should match a surface. Not for the look of a whole effect or scene (skill \"look-development\")."
---

# Physical materials

## One identity, three consumers

Give each surface one identity (steel plate, concrete, glass) and a current state (wet, hot, worn), and let rendering, sound, and physics each read their own parameters from it, for example through a data asset that links the visual material, the physical material, and the sound set.

- Keep the parameters independent. Shader roughness doesn't tell you friction, and metallic doesn't tell you hardness.
- At a contact, resolve **both** materials at the point of impact, and pass their state at that moment to the simulation and the audio event.
- A change of state reaches all three. A wet steel plate gets a visible film, a different sound under a sliding boot, and less grip, and keeps its mass.
- Give a missing mapping a safe fallback that is loud in development, or gaps ship silently.

## Values that hold up under any light

Start from measured values for the real substance and depart from them on purpose. Variation in roughness is what reads as handled, cleaned, rained on; one constant value reads as plastic. Under a path tracer a base colour that is too bright washes out the room and lengthens every path.

Judge it with the light or the camera moving: a still can't show how the highlight travels.

## Wear follows use

For anything a player can come close to, including brief passes and replays, work out how use would have changed it, over the full cycle of the motion. Look at both the moving part and the surface it meets. A roller polishes a narrow track, a latch leaves a short arc, a hand dulls the paint beside the handle.

- Untouched areas stay clean, and a clean finish can be the right answer. Even wear over everything, or on every edge, reads as a filter.
- Several instances of one model may not all make that contact. Check before applying the marks to all.

The closest view a player gets, under the real lighting, shows whether the detail holds up; normal speed shows whether it still reads. Detail that shows in neither is wasted.

## Fine scratches and machining lines

Smaller than a pixel, they average to flat in the normal map, and the highlight glitters or vanishes. A good first choice is a texture with slope variance: signed tangent-space slopes in R and G, the change in roughness in B, squared slope length in A, all linear and averaged through the mip chain. The shader then widens the roughness by the variance that the averaging hid: decoded A minus the squared length of the filtered slope, and never below zero. In a comparison of six methods on metal panels (one game, UE 5.9), it had the lowest error against held-out views, at about the same GPU time as the other leading ones. Tiny moving highlights stayed difficult for all of them. Check that the steepest cuts don't clip the encoding, and that the cooked texture keeps its alpha.
