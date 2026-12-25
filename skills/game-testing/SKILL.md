---
name: game-testing
description: "Test a game so that a pass means something. Use when writing or fixing tests for gameplay, physics, AI, or a game's visuals, when making a simulation deterministic or a replay match, when a game bug can't be reproduced, when deciding how to check a change to a game, when judging screenshots or captures of one, or when tests pass but the game is broken. Not for web or app testing, or for comparing speed (skill \"game-performance\")."
---

# Game testing

Say which kind of check a claim rests on. Rules tested without the engine don't show that the engine calls them, a run without a picture shows nothing seen or heard, and only a person playing can judge feel, fun, and fairness.

## Keep the rules out of the engine

Put what decides the game in plain code with no engine types: a state and an input go in, the next state and events come out. Its tests need no editor and run on any computer.

Make it replay exactly: a bug report is then a file, and a fix can be proven on the very run that failed. A cosmetic effect that draws from the game's random source changes the game, so give it its own. Hash the state every so many steps; the first step that differs is where to look.

## Scenarios

A scenario is a named situation that starts itself at the moment that matters, plays scripted or recorded input at a fixed step, checks its own outcome, and exits. A crash, a hang, and a scenario that never began must each fail.

- It checks only what it was told to. In one game a full run without a picture passed while a wall had no collision, because nothing in it touched the wall.
- Label a staged moment (time frozen, a camera the player never has) as staged. It can't show timing.

## The smallest picture that answers the question

Drawing is what makes a scenario slow and keeps the GPU from other work. In one game (UE 5.9, RTX 5090 class) a 14-second flight took about 5 seconds without a picture and a whole race about 80, and several could run side by side. One at 5120 × 2160 filled the GPU.

- "Does it end?" needs no picture. "Is it there?" needs a small one. "Does it look right?" needs the player's size, since noise, thin lines, and upscaling change with resolution.
- How something moves needs a strip of frames or a clip.
- You get a shrunken copy of a wide capture. Cut the area in question out at full size, and look at the whole frame separately for composition.
- With path tracing, temporal upscaling, or particles, the same scene differs in every run, so don't compare pixels.

## When a pass is empty

- The run found no tests. Unreal's automation report can say zero failures out of zero.
- In some engines, a packaged game run without a picture skips the data that draws a mesh. Code that uses it to tell whether something is solid can then change the result without an error.
- The picture was never looked at. A black frame, a loading screen, and an old file all save without errors.
- The build was old, or came from another checkout. Print the commit from inside the game.
- The test can't fail. Break the code on purpose once and see it fail.
