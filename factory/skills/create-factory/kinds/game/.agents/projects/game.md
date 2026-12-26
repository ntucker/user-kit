# Game process

What a game changes in how work is done and proven. For anything on the resource computer, also read
[Limited resources](limited-resources.md).

## Daily work

- Work in one open editor of your own: edit, compile into it, look, repeat. Package only where
  this repository's guides call for one.
- Show the person what you already have on screen. Start nothing only to make a picture for them.
- A stand-in for an asset or effect is an asset of its own, with a text file `<asset>.placeholder.txt`
  beside it that says what it stands for. Queue the finished one, waiting on your PR, and name that
  item in the file. `python Tools/checks/placeholders.py --release` fails while any is left.

## What is checked, and when

- For every commit, the required check `Game` runs on GitHub's own computers. It tests `Rules/`, in a game
  that has that folder. A check of the game's own that needs no engine is a workflow of its own beside it.
- Nothing that a push or a pull request starts runs on the resource computer. The night run compiles `main`
  there and runs every test and scenario ("Every night").
- A skipped test fails the night run, and so does a test that no launch in `Tools/checks/game.json` runs.
  One that needs a picture or the running game runs only when that file names it in a launch that has one.
  Change that file together with the test.
- When an unmergeable file conflicts with `main`, merge `main`, make the file again from its script, and
  push.

`Tools/checks/` and the two workflows decide what counts as passing, so a PR that changes them waits for
the person.

## What lands without the person

- Work the person asked for, its look, sound and feel included, lands by [Autoland](autoland.md). So
  does the finished asset for an approved placeholder.
- A change to look, sound or feel that nobody asked for, and a rendering shortcut that replaces a
  physical effect with an imitation, wait for the person, with captures from before and after.

## Every night

The workflow `Game night run` compiles `main`, runs every test, packages it, plays every scenario, and
compares its speed with the last good package. It starts at night, for a `main` that has no report yet, and
only while nobody uses the resource computer, neither the person nor a session. After a week without a
report it starts anyway, and the person can start it by hand at any time. The scheduled project task reads
its report and the pictures beside it, and queues an item, unless an open one covers it, for:

- each scenario that broke, became slower, or shows a defect. The item names the merges since the last good
  package, and the worker who takes it finds which one did it;
- a run that failed, or a `main` that changed and has had no report for more than a week.

These items repair approved work, so they are follow-ups ([Autoland](autoland.md)). The PR links the night
run or, when there was none, the task's report that names the commit, and the contract is that of the merged work that broke it; for the night
run itself, this section. The comparison stays with the last good package until the speed is back. If the
person accepts the slower speed, a session on the resource computer writes the new commit into `good.txt`,
beside the packages.

`Tools/play_latest.ps1` starts the newest package and shows its commit. What the person says about it in the
project chat becomes a queue item with that commit.

## Project setup

The coordinator does these once, where [Project setup](setup.md) says:

1. Ask the person to allow the resource computer's folder for sessions without a prompt, and to allow
   `*.blob.core.windows.net` in the cloud environment, where GitHub keeps run artifacts.
2. In a worker, confirm that the `user-kit-gamedev:` skills load.
3. In a session on the resource computer, run `Tools/setup_game_computer.ps1` and go through what is
   missing with the person. Then, unless the game has its own guard (`Tools/checks/guard.py`), set up
   the `computer` command and have the person confirm its places. Set up the runners last, once the person is
   signed in to GitHub.
4. Have the worker queue the first level as an item, then start it like any other: make the level from its
   script, and open a PR with it and the first scenario. Then show the person what is on screen, and offer them the
   desktop shortcut (`Tools/play_latest.ps1 -Shortcut`, run from the checkout that stays, not a worktree).
5. Create a daily scheduled task, after the night run, that reads its report as above.
