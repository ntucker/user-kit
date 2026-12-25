# Limited resources

For queue items with `needs`: work that holds something other work also wants.

- `file:<path>`: a file whose edits can't be merged. The queue refuses two open items that could
  change it at once and names the other one. If both would land by the same rule, the request
  joins that item while it is queued, or while its PR is a draft and the request brings no other need
  and nothing to wait for: one update adds the request to that item's
  brief, and what it needs and waits on to what the item already has; message the item's thread if it runs. If the
  queue refuses that update, or the request can't join, the new item keeps all its needs and waits on
  each item the queue names. The rest of this page is not about files.
- `computer`: the work runs on the resource computer `PROJECTS.md` names, and holds no place there.
- A type that computer has, such as `gpu`: the work holds one place of it from the gate until its PR
  no longer needs the computer. `computer status` there lists the types.

Ask for the least the work needs, and split work where a part needs less. Work that needs none of
these stays an ordinary item.

Several projects may share the computer, so everything there goes through its `computer` command
(`~/.factory-computer/computer`; `computer --help` explains it). There an item is
`<owner>/<repository>/<item number>`, such as `acme/my-game/41`, spelled the same every time.

## Starting one

The coordinator starts at most one item per type that has yet to pass the gate: while a running
item's `gate` is `waiting`, no other item that shares a type with it starts. The next one starts when
that thread says its gate passed.

## Working on one

The thread stays in the cloud and keeps everything that needs the project: the queue, the PR, the
reviews, decisions and landing. The hands-on work is done by one session on the computer, started with
`start_remote_control` in the folder `PROJECTS.md` gives. Calling it again sends that session its next
instructions.

1. Mark the item `running`, with `gate: waiting` if it needs a type, then start the session. It has no
   queue, project memory or PR events, so its instructions carry what it needs: the item's name there,
   its types, the brief, the branch, and to follow this file and `AGENTS.md`.
2. If the item needs a type, the session runs `computer gate <item> --needs <types>` as one background
   command and ends its turn; the command's end wakes it. When it reports that it passed, set
   `gate: passed` and say so in one line in the thread, which wakes the coordinator. A session that takes
   over an item without a type runs it with `--needs computer`, so that what is open counts as its own.
3. The session works in a worktree of its own, on the item's branch: the existing one when the item
   has one, else a new one from a freshly fetched `origin/main`. It runs each heavy command (a compile,
   a package, an engine, an editor, a measurement) with
   `computer run --kind <kind> --item <item> -- <command>` (an editor through its own launcher, which also
   says how to close it), commits and pushes what it makes, and reports the branch's commit before and
   after each push, or the commit it branched from before the first. An open editor saves before the last
   push, since the PR lands without what comes later. For the review after a push, the thread
   fetches the branch and passes those two commits as the range, in a checkout of the second.
4. Once the PR merges, closes, or waits only for the person, have the session close its editor, and any that opens while it waits (ask the person if one can't save), let its
   other jobs in `computer status` end (all but an editor that still waits, which the release cancels), push what is left (after a merge to a new branch, and report it as new work),
   run `computer release <item>` and only then remove its worktree, which a running or queued job still
   needs. Then end it with `stop_remote_control`. Later work on the item starts again at step 1, as does a session that was away: `computer gate` returns at once
   if the place is still its own.

If the computer can't be reached, tell the person which one and keep the item waiting. Never move its
work to a machine that can't show the result.

## When one stalls

An hourly scheduled task ([Project setup](setup.md)) looks for a running item whose thread ended or has
been silent for an hour without saying what it waits for. The coordinator first asks that thread to go
on. If it can't, a new thread takes the item over. It first sets the item's thread to itself, which keeps
the old one from starting again at step 1. It starts nothing until the earlier session on the computer
has ended, as two sessions in one worktree overwrite each other: the earlier thread ends it with
`stop_remote_control`, or else the person does, in the app. Then it works on from the item's branch and PR and starts at step 1, so the place, if still held, passes
to its session. That session closes the item's editor, and any that opens while it waits, which
saves the changes into the worktree; it asks the person if they can't be saved. It waits for the item's running and queued
jobs. Only then does it review what the earlier one left in the worktree before it commits any of it.

The same task compares the queue with `computer status`, read by a session on the computer, when an item
that needs a type ended, or for an hour has waited at the gate or only for the person. If such an item
is done, dropped or waiting for the person, still holds a place and has no job running or queued, that session
releases it. One that the queue shows at the gate and the computer
doesn't goes to its thread, which asks again.
