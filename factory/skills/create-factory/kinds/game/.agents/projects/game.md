# Game process

What a game changes in how work is done and proven. The rest is `PROJECTS.md`, and
[Limited resources](limited-resources.md) for anything on the resource computer.

## Daily work

- Work in one open editor of your own: edit, compile into it, look, repeat. A PR never needs a
  package.
- Show the person what you already have on screen. Start nothing only to make a picture for them.
- Judge a look in motion, at the size `GOALS.md` says the game is played. Any other question gets the
  cheapest run that answers it, often one that draws nothing.
- A stand-in for an asset or effect is an asset of its own, with a text file `<asset>.placeholder.txt`
  beside it that says what it stands for. Queue the finished one, waiting on your PR, and name that
  item in the file. `python Tools/checks/placeholders.py --release` fails while any is left.
- An unmergeable file that a script makes is never merged: merge the script, then make the file again.

## What a PR shows

The required check `Game` compiles the PR on the resource computer, tests it, and captures the scenarios
that its description names:

    Scenarios: start-line, night-flight

Name each scenario that shows the change, and add one (`Scenarios/<name>.json`) when none does. When
nothing could be seen or heard, write `Scenarios: none (<reason>)`. After changing only that line,
re-run the check.

- Close your editor before you push: the check needs the memory.
- The pictures are in the run's `evidence-…` artifact, or in the earlier run that the `plan` job lists
  under `reused`. The last reviewer judges those files, and `result.json` beside them, against the contract. A picture
  can't show motion, sound or feel: the PR says how the worker checked those.
- An earlier capture stays valid while nothing that could affect its scenario changed.
  `Tools/checks/reach.json` lists what can't affect one. Add a path only when you can say why.
- Of two open PRs that change one unmergeable file, the lower number may land. The other one's check
  fails until it has merged `main` and made the file again. So just before landing, when any PR has merged since the
  check ran, re-run it.

`Tools/checks/` decides what counts as passing. The check uses the copy on `main`, and a PR that
changes that folder waits for the person.

## What lands without the person

- Work the person asked for, its look, sound and feel included, lands by [Autoland](autoland.md). So
  does the finished asset for an approved placeholder.
- A change to look, sound or feel that nobody asked for, and a rendering shortcut that replaces a
  physical effect with an imitation, wait for the person, with captures from before and after.

## Every night

The workflow `Game night run` packages `main` if the game changed, plays every scenario, and compares
its speed with the last good package. The scheduled project task reads its report. It queues one item for
each scenario that broke, became slower, or shows a defect, naming the merges since the last good
package; the worker who takes it finds which merge did it. These items land as follow-ups.

`Tools/play_latest.ps1` starts the newest package and shows its commit. What the person says about it in the
project chat becomes a queue item with that commit.

## Project setup

The coordinator does these once, after [Project setup](setup.md):

1. Ask the person to allow the resource computer's folder for sessions without a prompt, and to allow
   `*.blob.core.windows.net` in the cloud environment, where GitHub keeps run artifacts.
2. In a worker, confirm that the `user-kit-gamedev:` skills load, as setup.md does for the web pack, which a
   game can turn off.
3. In a session on the resource computer, run `Tools/setup_game_computer.ps1`, go through what is missing with
   the person, then set up the `computer` command and have the person confirm its places. Set up the
   runners last, once they are signed in to GitHub.
4. Have that session make the level from its script, capture the first scenario, and open the PR with both.
   Then show the person the picture, and offer them the desktop shortcut (`Tools/play_latest.ps1 -Shortcut`).
5. Create scheduled tasks: hourly, the check for silent threads that [Limited resources](limited-resources.md)
   describes; daily, after the night run, reading its report as above.
6. The weekly template task (setup.md, step 6) also compares `.agents/projects/template-version-game` with
   `HEAD:factory/skills/create-factory/kinds/game`.
