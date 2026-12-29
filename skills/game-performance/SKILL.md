---
name: game-performance
description: "Make a game fast and prove it. Use when a game or scene runs slowly, stutters, hitches, or misses its frame rate, when setting performance targets, when reading Unreal Insights, stat, or GPU profiler output, when asking whether a change made a game faster or slower or what a feature costs, when benchmark numbers disagree between runs, or when frame generation or upscaling clouds them. Not for lowering the cost of a path-traced scene itself (skill \"path-tracing\") or for web page speed."
---

# Game performance

Where the project has its own tool for profiling or for comparing two builds, measure with it, and judge its numbers by this skill.

## Budget in milliseconds

Give the target as milliseconds per frame, on named hardware, at a named resolution.

- The game thread, the render thread, and the GPU run side by side, and the slowest sets the frame. Time saved in the others changes nothing the player sees.
- Judge the 95th and 99th percentiles and the longest hitches. An average hides them.
- Count rendered and generated frames separately. Response follows the rendered rate.
- A frame that spills out of GPU memory gets many times slower at once, so memory is a budget too.

## Find what the frame waits for

1. Name the slowest of the three. `stat unit` shows game, draw, and GPU times; a CPU that waits for the GPU shows as a long wait, not as work. A frame time that barely moves at a quarter of the pixels isn't limited by pixels.
2. Look inside it. Unreal Insights (`-trace=cpu,gpu,frame,bookmark`) shows both sides on one timeline; `ProfileGPU` splits the GPU's frame into passes. An editor's times aren't the game's, but they can still rank passes.
3. Follow the largest item down to one thing you can change: a pass, a system's tick, an asset.

Below pass times, a tool such as Nsight Graphics' GPU Trace reads the GPU's performance counters. By default NVIDIA's driver refuses them to programs run without elevated rights, so before preparing a capture, try one on any graphics program that already runs: the refusal does not depend on the target. A refusal is a request to make, not a result: ask the person at once to grant access ([NVIDIA's steps](https://developer.nvidia.com/ERR_NVGPUCTRPERM)), say what the counters will show, and go on with what needs none. The setting is theirs, since other programs on the computer may then read the counters too.

For a hitch, look at the one long frame instead. Skill "unreal-project" has Unreal's log lines for shader and pipeline compiles, under "Pipelines and first-use hitches" in its build traps.

## Try ideas on the slow part alone

Reproduce the slow part by itself: the one shader on a fixed view, the one function with recorded input. There an idea takes seconds to try, and a full before-and-after measurement is the dearest way to learn that it does nothing.

- Run the old version twice first. The gap between those runs is what the test can't see.
- Keep the output the same, or say what the picture lost.
- An isolated win can vanish in the frame, where something else is now the slowest.

## Compare two builds fairly

Numbers from two sessions can't be subtracted. In one game (UE 5.9, RTX 5090 class) the same build moved by 1.3% in the median and 11% in the worst case between sessions. With other heavy programs running, the 95th percentile was off by 8.5% and the worst by 53%.

- Measure both builds in one session, on a computer doing nothing else, with the same scene, camera path, input, and seed at a fixed step.
- Play each once uncounted, to fill caches. Then alternate them and swap which goes first each round, so that a computer that warms up slows both.
- Fix the number of rounds and the rule beforehand; adding rounds until the answer looks right makes noise look like a result. In that game, 6 rounds were enough when all agreed on a difference of 1% or more; otherwise 12.
- Drop a round, for both builds, only for a reason you can name without seeing its times.
- Don't claim a difference under 1%. Compare with a kept reference, not with the previous build: ten steps "within noise" can add up to 10%.

State the scene, settings, and hardware with the result. It holds only there.

## Where the numbers mislead

- A frame cap or V-Sync makes every fast build look the same.
- Locked GPU clocks steady a comparison and no longer show what a player gets.
- The first seconds of a CSV or trace hold loading and shader compiles. Mark the part you mean.
- Detailed GPU events and named stats slow the frame. Compare runs that recorded the same things.
- Dynamic resolution hides a slower frame as a softer one. Fix the resolution, or record it with every frame.
