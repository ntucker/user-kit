# Limited resources

For queue items with `needs`: work that holds something other work also wants. The computer is the one
`PROJECTS.md` names as the resource computer. Several projects may share it, so everything there goes
through its `computer` command (`~/.factory-computer/computer`; `computer --help` explains it).

## What an item needs

- `computer`: the work runs there and holds no place.
- A type that computer has, such as `gpu`: the work holds one place of it from the gate until its PR
  no longer needs the computer. `computer status` lists the types.
- `file:<path>`: a file whose edits can't be merged. The queue refuses two open items that could
  change it at once and names the other one. If that item's PR is still a draft and both would land
  by the same rule, add the request to it. Otherwise make the new item wait on it.

Ask for the least the work needs, and split work where a part needs less. Work that needs none of
these stays an ordinary item.

## Starting one

The coordinator starts at most one item per type that has yet to pass the gate: while a running
item's `gate` is `waiting`, no other item that shares a type with it starts. The next one starts when
that thread says its gate passed.

An hourly scheduled task looks for running items whose thread ended or fell silent without a
result, and has each one resumed or handed to a new thread.

## Working on one

The thread stays in the cloud and keeps everything that needs the project: the queue, the PR, the
reviews, decisions and landing. The hands-on work is done by one session on the computer, started with
`start_remote_control` in the folder `PROJECTS.md` gives. Calling it again sends that session its next
instructions.

1. Mark the item `running` with `gate: waiting`, then start the session. It has no queue, project
   memory or PR events, so its instructions carry what it needs: the item as `<project>/<number>`,
   its `needs`, the brief, the branch, and to follow this file and `AGENTS.md`.
2. The session runs `computer gate <item> --needs <types>` as one background command and ends its
   turn; the command's end wakes it. With only `computer` or files to hold, it goes straight on.
3. When it reports that it passed, set `gate: passed` and say so in one line in the thread, which
   wakes the coordinator.
4. After the gate, the session fetches and starts its branch from `origin/main` in a worktree of its
   own. It runs each heavy command (a compile, a package, an engine, an editor, a measurement) with
   `computer run --kind <kind> --item <item> -- <command>`, and commits and pushes what it makes.
5. Once the PR merges, closes, or waits only for the person, have the session run
   `computer release <item>`, then end it with `stop_remote_control`. Later work on the item starts
   at the gate again, as does a session that was away: `computer gate` returns at once if the place is
   still its own.

If the computer can't be reached, tell the person which one and keep the item waiting. Never move its
work to a machine that can't show the result.
