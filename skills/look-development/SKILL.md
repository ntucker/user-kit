---
name: look-development
description: "Develop how a game looks. Use when creating or improving anything a player sees in a game (effects, environments, weather, vehicles, creatures, lighting), when choosing a technique for a visual effect, when gathering or judging visual references or concept art, when something looks fake, flat, cartoonish, dirty, or video-gamey, or when deciding whether a look is finished, even if the request is only \"make it look better\". Not for web or app interfaces, or for the values of one surface material (skill \"physical-materials\")."
---

# Look development

Stay inside what physics allows, then show its luckiest, most beautiful version: the magazine cover, not the average day. A stylized project keeps its style and uses the same steps for motion, scale, and light.

## 1. Find references of the same process

Search the project first, its guides and the code that makes its looks. Where it already holds the same process, start from its notes and sources and research only what they leave open: a second mountain range is the same process as the first.

For what is open, before choosing a technique, find professional photos and film of the best-looking real case. The reference must share the **mechanism** with your subject, at a similar speed, scale, and setting. A car in a puddle is the wrong reference for a fast, low aircraft over water: the car touches the surface, the aircraft pushes it with air.

- Collect several, from different photographers and light. One photo teaches its own accident.
- Generated images and concept art suggest ideas and search terms. They are never the standard to match: they carry clean outlines, even spacing, and smooth gradients that real processes don't have.
- Write down what the references show: edges, translucency, sizes and their spread, colour, contrast, speed of change, and the light it throws around it.
- Link references. Copy them into the project only if their licence allows it.
- Show them early to the person who owns the look, to learn whether you mean the same thing.

## 2. Turn them into a model

Explain what they show with physics, which only has to get the trends right, and expose the few quantities that drive the look as inputs. An effect driven by its cause keeps working at other speeds, heights, and sizes; one matched to a single picture has to be redone. Extend an existing effect when the cause is the same. Keep what belongs to one place or object in a description that the model reads, so the next one is a new description, not new code.

## 3. Find the most beautiful conditions

Vary place, season, time of day, weather, and the mix of states, and keep what holds up over the whole range of play. Let states blend along the process that causes them: salt is damp where a pool has just receded, so damp patches follow the low ground. Dirt, damage, and dullness are accents, placed where their cause was.

## 4. Judge it in motion, beside the references

Compare the moving game with the references, with different inputs, views, and characters or vehicles.

| What you see | Usual cause |
|---|---|
| Cartoonish, painted on, flat | A cause is missing: no scattering through the material, no effect on the light around it, no variation in size |
| Hard edge between states | The blend doesn't follow the process |
| Too big, too small, toy-like | Scale: compare with an object of known size at the same distance, then check the smallest detail and the speed of motion |
| Repeats, or too even | One size, one spacing, one random seed |
| Fine alone, wrong in the scene | Exposure, or a brightness that doesn't match the other sources |

Fix the cause, with a reference for that exact case, before tuning more.

## 5. Leave it for the next one

Whoever makes the next place, vehicle, or effect of this kind should not have to repeat your research. In the same change, write in the repository, in the guide beside the code that makes the look:

- The steps to make another.
- What the references and the owner's rejections taught that the code doesn't show and that you didn't know before.
- Each reference, paper, and data source as a link, with what it is good for. Longer research notes go in a file the guide links, with the case that needs them.

Link the guide from where work on a new level, vehicle, or effect starts. Leave out how the work went.

## What a picture can prove

- A still can't show shimmer, popping, lag, or whether an effect distracts at speed.
- A small capture shows where things are, at fewer tokens. It adds noise and loses detail, so it can't settle fidelity. Fine detail needs a crop at full resolution.
- A before-and-after pair needs the same camera, moment, exposure, and settings.
- An agent can say how a capture differs from its reference. Whether a look is exciting is the person's call: show the evidence and say what you are unsure of.

Feedback that shakes, slides, or turns the camera costs control and makes some players ill, so moving the camera is a choice for each game. The scene, interface, sound, and controller can carry the same message.
