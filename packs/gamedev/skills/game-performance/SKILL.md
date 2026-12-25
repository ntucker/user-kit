---
name: game-performance
description: "Make a game fast and prove it: frame budgets, finding what a frame waits for, trying ideas cheaply on the slow part alone, and comparing two builds fairly. Use when a game or scene runs slowly, stutters, hitches, or misses its frame rate, when setting performance targets, when reading Unreal Insights, stat, or GPU profiler output, when measuring whether a change made it faster or slower, when benchmark numbers disagree between runs, or when frame generation or upscaling clouds the numbers. Tool names are Unreal's; the method fits any engine. Not for lowering the cost of a path-traced scene itself (skill \"path-tracing\") or for web page speed."
---

# Game performance

## Budget in milliseconds

A target such as 120 frames a second is a budget of 8.3 ms for every frame, on named hardware, at a named resolution. Milliseconds add up and frame rates don't: an effect of 1 ms costs 13 frames a second at 120 and 3 at 60.

- The CPU's game thread, its render thread, and the GPU run side by side, and the slowest sets the frame. Saving time in the other two changes nothing the player sees.
- Judge the slow frames. The 95th and 99th percentiles and the longest hitches are what a player feels; an average hides them.
- Count rendered and generated frames separately. Frame generation raises the shown rate and adds delay to input, so response follows the rendered rate.
- Memory is a budget too. A frame that spills out of GPU memory gets many times slower at once, not gradually.

## Find what the frame waits for

1. Say which of the three is the slowest. `stat unit` shows game, draw, and GPU times. A CPU that waits for the GPU shows as a long wait, not as work. For a quick check, render at a quarter of the pixels: a frame time that barely moves isn't limited by pixels.
2. Look inside that one. Unreal Insights (`-trace=cpu,gpu,frame,bookmark`) shows both sides on one timeline; `ProfileGPU` or `stat gpu` splits the GPU's frame into passes.
3. Follow the largest item down until it names something you can change: one pass, one system's tick, one asset.

A hitch is a different question from a slow frame. Look at the one long frame for a shader or pipeline compile, a synchronous load, garbage collection, or many objects made at once. For Unreal's log lines and cold caches, read "Pipelines and first-use hitches" in skill "unreal-project", under its build traps.

An editor adds costs of its own and drops others, so its times aren't the game's. They can still rank passes.

## Try ideas on the slow part alone

A full before-and-after measurement is the most expensive way to learn that an idea does nothing. First reproduce the slow part by itself: the one shader on a fixed view, the one function in a loop with recorded input. There an idea takes seconds to try.

- Run the old version twice before believing any difference. The gap between those two runs is what the test can't see.
- Keep the output the same, or say what changed. A faster picture that lost something is a trade, not a gain.
- An isolated win can vanish in the frame, where something else is now the slowest. Only the whole game shows what a player gets.

## Compare two builds fairly

The same build measures differently from one session to the next. In one game (UE 5.9, RTX 5090 class) the median moved by 1.3% and the worst case by 11%, with nothing changed. With other heavy programs running, the 95th percentile was off by 8.5% and the worst by 53%. So numbers from two sessions can't be subtracted, however careful each session was.

- Measure both builds in one session, on a computer doing nothing else, with the same scene, camera path, input, and random seed at a fixed step.
- Alternate them, and swap which goes first each round. A computer that warms up then slows both equally.
- Play each once before counting, so that caches and shaders are ready.
- Decide the number of rounds and the rule beforehand. In that game, 6 rounds were enough when all agreed on a difference of 1% or more; otherwise 12. Adding rounds until the answer looks right makes noise look like a result.
- Throw a round out for a reason you can name without seeing its times: another program ran, or the hardware throttled. Then drop both builds' halves of it.
- A difference under 1% isn't worth claiming from frame times. Compare each new build with a kept reference, not with the previous one: ten steps of "within noise" can add up to 10%.

A result holds for the scene, settings, and hardware it was measured on. Say which.

## Where the numbers mislead

- A frame cap, V-Sync, or a variable-refresh limit makes every fast build look the same.
- Uncapped GPU clocks drift with temperature and power. Locking clocks steadies a comparison and no longer shows what a player gets.
- A CSV or trace of the first seconds holds loading and shader compiles. Mark the start and end of the part you mean.
- Measuring costs time: detailed GPU events and named stats slow the frame. Compare runs that recorded the same things.
- Dynamic resolution hides a slower frame as a softer one. Fix the resolution, or record it with every frame.
