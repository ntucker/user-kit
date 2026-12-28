## Engine

`src/engine/host.ts` creates the engine host. The host starts the worker, sends `uci`, waits for `uciok`, then sends `isready`. Each search posts `go depth N` and reads `bestmove`. The watchdog in `src/engine/watchdog.ts` restarts a hung engine after 8 seconds; `restarts.ts` caps restarts at 3. Do not add a timeout of your own around a search: the watchdog already restarts hangs, and a second timer races it and leaves two engines running.
