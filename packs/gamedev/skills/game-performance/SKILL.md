---
name: game-performance
description: "Make a game fast and prove it. Use when a game or scene runs slowly, stutters, hitches, or misses its frame rate, when setting performance targets, when asking whether a change made a game faster or slower or what a feature costs, when benchmark numbers disagree between runs, or when frame generation or upscaling clouds them. Not for lowering the cost of a path-traced scene itself (skill \"path-tracing\") or for web page speed."
---

# Game performance

Give the target as milliseconds per frame, on named hardware, at a named resolution. Judge the slow frames as well as the usual one, and count rendered and generated frames separately: response follows the rendered rate.

For a hitch, skill "unreal-project" has Unreal's log lines for shader and pipeline compiles, under "Pipelines and first-use hitches" in its build traps.

## Try ideas on the slow part alone

Reproduce the slow part by itself: the one shader on a fixed view, the one function with recorded input. There an idea takes seconds to try, and a full before-and-after measurement is the dearest way to learn that it does nothing.

- Run the old version twice first. The gap between those runs is what the test can't see.
- Keep the output the same, or say what the picture lost.
- An isolated win can vanish in the frame, where something else is now the slowest.

## Compare two builds fairly

Numbers from two sessions can't be subtracted. In one game (UE 5.9, RTX 5090 class) the same build moved by 1.3% in the median and 11% in the worst case between sessions. With other heavy programs running, the 95th percentile was off by 8.5% and the worst by 53%.

- Measure both builds in one session, on a computer doing nothing else, with the same scene, camera path, input, and seed at a fixed step.
- Play each once uncounted, to fill caches. Then alternate them and swap which goes first each round, so that a computer that warms up slows both.
- Fix the number of rounds and the rule beforehand. In that game, 6 rounds were enough when all agreed on a difference of 1% or more; otherwise 12.
- Drop a round, for both builds, only for a reason you can name without seeing its times.
- Don't claim a difference under 1%. Compare with a kept reference, not with the previous build: ten steps "within noise" can add up to 10%.

State the scene, settings, and hardware with the result. It holds only there.
