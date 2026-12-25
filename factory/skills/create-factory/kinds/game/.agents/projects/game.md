# Game process

What a game changes in how work is done and proven. For anything on the resource computer, also read
[Limited resources](limited-resources.md).

## Daily work

- Work in one open editor of your own: edit, compile into it, look, repeat. A PR never needs a
  package.
- Show the person what you already have on screen. Start nothing only to make a picture for them.
- Judge a look in motion, at the size `GOALS.md` says the game is played. Answer any other question with
  the cheapest run that can, often one that draws nothing.
- A stand-in for an asset or effect is an asset of its own, with a text file `<asset>.placeholder.txt`
  beside it that says what it stands for. Queue the finished one, waiting on your PR, and name that
  item in the file. `python Tools/checks/placeholders.py --release` fails while any is left.

## What a PR shows

The required check `Game` compiles the PR on the resource computer, tests it, and captures the scenarios
that its description names:

    Scenarios: start-line, night-flight

Name each scenario that shows the change, and add one (`Scenarios/<name>.json`) when none does. When
nothing could be seen or heard, write `Scenarios: none (<reason>)`.
The check reads the line again whenever the description changes.

- Close your editor before you push: the check needs the memory.
- The pictures are in the run's `evidence-…` artifact, or in the earlier run that the `plan` job lists
  under `reused`. The last reviewer judges them, and `result.json` beside them, against the contract. A
  picture can't show motion, sound or feel, and the check plays without sound. The evidence for those is
  the PR's account of the worker's own play: the commit, the scenario or steps, and what they saw, heard or
  measured. It holds as long as a capture would; without it, such a change is blocked.
- An earlier capture stays valid while nothing that could affect its scenario changed.
  `Tools/checks/reach.json` lists what can't affect one. Add a path only when you can say why.
- A skipped test fails the check, unless `Tools/checks/skips.json` on `main` gives its full path and
  why it may be skipped.
- When an unmergeable file conflicts with `main`, merge `main`, make the file again from its script, and
  push.

`Tools/checks/` and `.github/workflows/game.yml` decide what counts as passing. The check uses the copies
on `main`, so a change to them is proven only after it lands, and a PR with one waits for the person.
The PR's own code still runs on that computer and makes the evidence, so reviewers refuse code that acts
differently when it is checked.

## What lands without the person

- Work the person asked for, its look, sound and feel included, lands by [Autoland](autoland.md). So
  does the finished asset for an approved placeholder.
- A change to look, sound or feel that nobody asked for, and a rendering shortcut that replaces a
  physical effect with an imitation, wait for the person, with captures from before and after.

## Every night

The workflow `Game night run` packages `main`, plays every scenario, and compares its speed with the last
good package. The scheduled project task reads its report and the pictures beside it, and has a worker queue
an item, unless an open one covers it, for:

- each scenario that broke, became slower, or shows a defect. The item names the merges since the last good
  package, and the worker who takes it finds which one did it;
- a scenario whose speed was not compared two nights in a row;
- a run that failed, or no report for the newest commit on `main`. If it failed because `good.txt` names no
  package that is still there, the repair is to write in it the commit of a package to compare with. If no
  package is left, delete `good.txt`, and the next night starts over. Either needs the person's yes.

These items repair approved work, so they are follow-ups ([Autoland](autoland.md)). The PR links the night
run or, when there was none, the task's report that names the commit. Its contract is that of the merged
work that broke it or, for the night run itself, this section.

Each night compares with the last good package until the speed is back. If the person accepts the slower
speed, a session on the resource computer writes the new commit into `good.txt`, beside the packages.

`Tools/play_latest.ps1` starts the newest package and shows its commit. What the person says about it in the
project chat becomes a queue item with that commit.

## Project setup

The coordinator does these once, where [Project setup](setup.md) says:

1. Ask the person to allow the resource computer's folder for sessions without a prompt, and to allow
   `*.blob.core.windows.net` in the cloud environment, where GitHub keeps run artifacts.
2. Start a worker for steps 2 to 6. It confirms that the `user-kit-gamedev:` skills load, or that none does
   if the game turned that pack off.
3. The worker starts a session on the resource computer, which:
   - clones the repository into the folder `PROJECTS.md` names. This is the checkout that stays;
   - confirms that the `factory` plugin loads there, and the same pack;
   - runs `Tools/setup_game_computer.ps1` and goes through what is missing with the person;
   - sets up the `computer` command and has the person confirm its places.

   If a build needs a file that Git ignores, such as an installed plugin, name it in `Tools/checks/keep.txt`
   and have that merged before step 4.
4. Once the person is signed in to GitHub on that computer, set up the runners there
   (`Tools/setup_game_computer.ps1 -Runner`). When one is online, set the repository variable `GAME_CHECK` to
   `on`. Until then, `Game` fails every PR that needs the computer. If `keep.txt` names more than caches,
   each runner's first job fails, because its checkout is new: put the files into that checkout and run
   the job again.
5. Queue the first scenario as an item and start it like any other. It shows a small level made from its
   script or, for a game that already exists, what is there now. The game must play a scenario as the
   docstring of `Tools/checks/unreal.py` says, and have an automation test whose path starts with the
   project's name. When `Game` has passed on the PR's head and its evidence holds a picture, show the person
   the picture and leave the merge to them, because this PR is the first proof that the check works.
6. After that merge, start `Game night run` by hand and read its report. When every scenario played, set the
   repository variable `GAME_NIGHT` to `on`, so that it runs every night. Offer the person the desktop shortcut:
   `Tools/play_latest.ps1 -Shortcut`, run from the checkout that stays, not a worktree.
7. Create a daily scheduled task, after the night run, that reads its report as "Every night" says. In the first
   report after a later merge, each scenario with `measure` must have a speed comparison. If one has none, queue
   an item, because that run is the first proof that comparing works on this computer.
