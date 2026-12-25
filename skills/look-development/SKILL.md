---
name: look-development
description: "Develop how a game looks, from real references to a verdict in motion: effects, environments, weather, vehicles, creatures, lighting moods. Use when creating or improving anything a player sees in a game, when choosing a technique for a visual effect, when gathering or judging visual references or concept art, when something looks fake, flat, cartoonish, dirty, or video-gamey, or when deciding whether a look is finished, even if the request is only \"make it look better\". Not for web or app interfaces, and not for values of one surface material (skill \"physical-materials\")."
---

# Look development

Stay inside what physics allows, then show its luckiest, most beautiful version: the magazine cover, not the average day. A project whose art direction is stylized keeps its style and uses the same steps for motion, scale, and light.

## 1. Find references of the same process

Look for professional photos and film of the best-looking real case before choosing a technique. The reference must share the **mechanism** with your subject, at a similar speed, scale, and setting. A car in a puddle is the wrong reference for a fast, low aircraft over water: the car touches the surface, the aircraft pushes it with air.

- Collect several, from different photographers and light. One photo teaches its own accident.
- Generated images and concept art suggest ideas, shapes, and search terms. They are never the standard to match: they carry clean outlines, even spacing, and smooth gradients that real processes don't have.
- Write down what the references show: edges, translucency, sizes and their spread, colour, contrast, how fast it changes, what it does to the light around it.
- Link references; don't copy them into the project unless their licence allows it.
- Show them to the person who owns the look. Wait for an answer only if they contradict the request.

## 2. Turn them into a model

Explain what the references show with physics, then use that to fill in what they don't: other speeds, heights, wetness, sizes. Work out which few quantities drive the look and expose those as inputs. The physics only has to get the trends right.

An effect driven by its cause keeps working when the game changes. One matched to a single picture has to be redone for each new case. Extend an existing effect when the cause is the same; a different cause needs its own look.

## 3. Find the most beautiful conditions

Vary place, season, time of day, weather, and the mix of states. Keep the ones that hold up over the whole range of play, not just one frame. Let states blend along the process that causes them: salt is damp where a pool has just receded, so damp patches follow the low ground. A hard line between two states reads as two textures. Dirt, damage, and dullness are accents, placed where their cause was.

## 4. Judge it in motion, beside the references

Compare the moving game with the photos and film at the player's size, over the range of inputs, from every view that shows it, including on other characters and vehicles.

| What you see | Usual cause |
|---|---|
| Cartoonish, painted on, flat | A cause is missing: no scattering through the material, no effect on the light around it, no variation in size |
| Hard edge between states | The blend doesn't follow the process |
| Too big, too small, toy-like | Scale. Compare with an object of known size at the same distance from the camera, then check the size of the smallest detail and the speed of motion |
| Repeats, or too even | One size, one spacing, one random seed |
| Fine alone, wrong in the scene | Exposure, or a brightness that doesn't match the other sources |

These mean something physical is wrong. Go back to the cause, and find a reference for that exact case, before tuning more.

## What a picture can prove

- A still shows shape, colour, and material. It can't show shimmer, popping, lag, or whether an effect distracts at speed.
- A small capture shows where things are. It adds noise and loses fine detail the player would see, so it can't settle a look. A model also pays fewer tokens for it, so it suits every other question.
- A model that reads a picture shrinks a wide frame first. To judge fine detail, crop that region at full resolution.
- A before-and-after pair proves something only with the same camera, moment, exposure, and settings.
- An agent can say that two images differ and how a capture differs from its reference. Whether a look is exciting is the person's call; show them the evidence and say what you are unsure of.

## Feedback the player must read

A look also carries information. Feedback that shakes, slides, or turns the camera costs control and makes some players ill. The scene, the interface, sound, and the controller can carry the same message, so whether the camera moves is a choice for each game.
