---
name: game-testing
description: "Test games so that a pass means something: rules tested without the engine, simulations that replay exactly, scripted scenarios, and the smallest picture that answers the question. Use when writing or fixing tests for gameplay, physics, AI, or a game's visuals, when making a simulation deterministic or a replay match, when a bug can't be reproduced, when deciding how to check a change to a game, when judging screenshots or captures of a game, or when tests pass but the game is broken. Engine details are Unreal's; the methods fit any engine. Not for web or app testing, or for comparing speed (skill \"game-performance\")."
---

# Game testing

Say which kind of check a claim rests on.

| Check | Can show | Can't show |
|---|---|---|
| Rules without the engine | Scoring, movement maths, AI decisions, saves; thousands of cases a second | That the engine calls them, with the right values |
| Engine test without a picture | Loading, spawning, collisions, one system with another | Anything seen or heard |
| Scenario without a picture | A whole match or race ends as it should | A missing mesh, a wrong material, an unreadable screen |
| Scenario with a small picture | Things are there, in place, and visible | Fine detail, the final look |
| Scenario at the player's size | How it looks | Feel, delay, fun |
| A person playing | Feel, fun, fairness, fatigue | That it still works tomorrow |

## Keep the rules out of the engine

Put what decides the game in plain code with no engine types: a state and an input go in, the next state and events come out. Its tests need no editor and run on any computer.

Over many random inputs, also check what must always hold, such as no NaN position, or a loaded save that equals the saved state. Print the seed of any that fails.

## Make it replay exactly

With the same start, inputs, and order, a bug report is a file, and a fix can be proven on the very run that failed.

- Simulate in fixed steps, let drawing interpolate, and record input by step number.
- Give each system its own seeded random source, kept in the state. A cosmetic effect that draws from the game's source changes the game.
- Results must not depend on the order of a hash map, of threads, or of ticking objects.
- Hash the state every so many steps. The first step that differs is where to look.

Floating-point results can differ between compilers, build types, and processors. Replays across those need stored state or integer maths.

## Scenarios

A scenario is a named situation that starts itself at the moment that matters, plays scripted or recorded input at a fixed step, checks its own outcome, and exits.

- It states its result, such as "finished, 3 laps, 0 falls". An exit without a crash proves only that.
- A crash, a hang, and a scenario that never began must each fail, so give it a time limit.
- It checks only what it was told to. In one game a full run without a picture passed while a wall had no collision, because nothing in it touched the wall.
- Label a staged moment (time frozen, a camera the player never has) as staged. It can't show timing.

## The smallest picture that answers the question

Drawing is what makes a scenario slow and keeps the GPU from other work. In one game (UE 5.9, RTX 5090 class) a 14-second flight took about 5 seconds without a picture and a whole race about 80, and several could run side by side. One at 5120 × 2160 filled the GPU.

- "Does it end?" needs no picture. "Is it there?" needs a small one. "Does it look right?" needs the player's size, since noise, thin lines, and upscaling change with resolution.
- For how something moves, use a strip of frames or a clip. A good still can hide a pop, a flicker, or a slide.
- A model gets a shrunken copy of a wide capture. Cut the area in question out at full size, and look at the whole frame separately for composition.
- Look at the picture before calling it a pass. A black frame, a loading screen, and an old file all save without errors.
- Pixel comparison suits still, noise-free views. With path tracing, temporal upscaling, or particles, the same scene differs in every run.

## When a pass is empty

- The run found no tests. Unreal's automation report can say zero failures out of zero.
- The build was old, or came from another checkout. Print the commit from inside the game.
- The test times out quietly, or catches the error it should report. Break the code on purpose once and see it fail.
