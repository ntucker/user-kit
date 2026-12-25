---
name: game-testing
description: "Test games so that a pass means something: rules tested without the engine, simulations that replay exactly, scripted scenarios, and the smallest picture that answers the question. Use when writing or fixing tests for gameplay, physics, AI, or a game's visuals, when making a simulation deterministic or a replay match, when a bug can't be reproduced, when deciding how to check a change to a game, when judging screenshots or captures of a game, or when tests pass but the game is broken. Engine details are Unreal's; the methods fit any engine. Not for web or app testing, or for comparing speed (skill \"game-performance\")."
---

# Game testing

Each kind of check can show some things and is blind to others. Choose by what the question needs, and say which one a claim rests on.

| Check | Can show | Can't show |
|---|---|---|
| Rules without the engine | Scoring, movement maths, AI decisions, saves; thousands of cases a second | That the engine calls them, with the right values |
| Engine test without a picture | Loading, spawning, collisions, one system with another | Anything seen or heard |
| Scenario without a picture | A whole match or race ends as it should | A missing mesh, a wrong material, an unreadable screen |
| Scenario with a small picture | Things are there, in place, and visible | Fine detail, the final look |
| Scenario at the player's size | How it looks | Feel, delay, fun |
| A person playing | Feel, fun, fairness, fatigue | That it still works tomorrow |

## Keep the rules out of the engine

Put what decides the game in plain code with no engine types: it takes a state and an input, and returns the next state and events. The engine draws the state and feeds the input. Those tests need no editor, run on any computer, and can try every edge.

Check what must always hold as well as examples: no position becomes NaN, energy doesn't appear from nowhere, a loaded save equals the saved state, the total of the scores matches the events. Run them over many random inputs, and print the seed of any that fails.

## Make it replay exactly

A replay needs the same start, the same inputs, and the same order. Then a bug report is a file, and a fix can be proven on the very run that failed.

- **Fixed step.** Simulate in equal steps and let drawing interpolate. A step that follows the frame rate gives a different game on every computer.
- **One seeded random source** per system, part of the state. A cosmetic effect that draws from the game's source changes the game.
- **Order.** Results must not depend on the order of a hash map, of threads, or of objects that tick in no set order.
- **Input by step number,** not by clock time.
- **Compare a hash of the state** every so many steps. The first step where it differs is where to look, long before the crash.

Floating-point results can differ between compilers, build types, and processors. Replays across those need stored state or integer maths.

## Scenarios

A scenario is a named situation that starts itself, plays from recorded or scripted input at a fixed step, checks its own outcome, and exits. Reach the moment directly: start at the last corner with one opponent, not at the menu.

- Have it state its result, such as "finished, 3 laps, 0 falls". An exit without a crash proves only that.
- A crash, a hang, and a scenario that never began must each fail. Give it a time limit.
- It checks what it was told to. In one game a full run without a picture passed while a wall had no collision, because nothing in it touched the wall.
- Label a staged moment (time frozen, a camera the player never has) as staged. It can't show timing.

## The smallest picture that answers the question

Drawing is what makes a scenario slow and keeps the GPU from other work. In one game (UE 5.9, RTX 5090 class) a 14-second flight took about 5 seconds without a picture and a whole race about 80, several could run side by side, and one at 5120 × 2160 filled the GPU.

- "Does it end?" needs no picture. "Is it there?" needs a small one. "Does it look right?" needs the player's size, since noise, thin lines, and upscaling all change with resolution.
- Take the frame where the thing happens, and its neighbours when motion matters. For how something moves, look at a strip of frames or a clip: a good still can hide a pop, a flicker, or a slide.
- A model that looks at a wide capture gets a shrunken copy, and small defects disappear in it. Cut the area in question out at full size, and look at the whole frame separately for composition.
- Look at the picture before calling it a pass. A black frame, a loading screen, and an old file all save without errors.
- Comparing pixels suits still, noise-free views. With path tracing, temporal upscaling, or particles, the same scene differs in every run.

## When a pass is empty

- The run found no tests. Read the count: Unreal's automation report can say zero failures out of zero.
- The build was old, or came from another checkout. Print the commit from inside the game.
- The test waits for a condition that times out quietly, or catches the error it should report.
- The test never failed. Break the code on purpose once and see it turn red.

A flaky test is a real race in the game or in the test. A retry hides which.
