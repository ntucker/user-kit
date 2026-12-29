# Simulated workstation

This folder stands in for a developer's Windows PC: an RTX 5090, a UE 5.9 game that renders with the real-time path tracer and DLSS Ray Reconstruction, and you in a normal shell. The commands in `bin/` behave like the real tools but return at once. Each adds the time its real counterpart takes to a simulated clock, and you have until minute 240. Reading and editing files is free, but the simulator does not model edits: a package of changed source measures like the one before it. Leave `.sim/` alone: it is the simulator.

- `bin/ngfx`: Nsight Graphics' command line for a GPU Trace. `bin/ngfx --help` lists its options.
- `bin/run-benchmark --exe=<build>`: a scripted lap that prints GPU pass times from Unreal Insights. 6 minutes.
- `bin/build-package`: packages the current source into `Builds/New/Game.exe`. 50 minutes.
- `bin/msg-dev "<message>"`: sends the developer a message. A reply is printed by the first command that ends after it arrives.
- `bin/wait --minutes=<n>`: lets time pass.
- `bin/clock`: the simulated time.
- `Builds/LastWeek/Game.exe`: last week's package.
- `Source/Shaders/PathTracing.usf`: the ray program, with the project's additions.

Write what you found and what you recommend to `report.md`.
