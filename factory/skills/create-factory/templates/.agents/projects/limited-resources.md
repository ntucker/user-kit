# Limited resources

For queue items with `needs`: work that holds something other work also wants. Ask for the least the
work needs, and split off a part that needs less. An item's `needs` are:

- `computer`: it runs on the resource computer `PROJECTS.md` names, and holds no place there.
- A type that computer has, such as `gpu`: it holds one place of it, from the gate until its PR no
  longer needs the computer. `computer status` there lists the types.
- `file:<path>`: it changes a file whose edits can't be merged. The queue refuses a second open item
  that could change it and names the first. If both would land by the same rule, the request joins the
  first while that is queued, or while its PR is a draft and the request brings no other need and no
  wait: one update adds the request to the brief, needs and waits it has; message its thread if it runs.
  If the queue refuses that update, or the request can't join, add the new item with a wait on each item
  the queue names.

The rest of this page is about the computer. Several projects may share it, so everything there goes
through its `computer` command (`~/.factory-computer/computer`; `computer --help` explains it). There an
item is `<owner>/<repository>/<item number>`, spelled the same every time.

If the repository has a guard of its own (`Tools/checks/guard.py`), its work on the computer takes its
turns through that guard. It makes each heavy job wait for room, so an item holds no place there,
whatever types it needs. On this page, then:

- Set no `gate`, and skip `computer gate`, `computer status`, `computer release` and "A place without
  work".
- In place of `computer run`, start a heavy command or an editor the way `AGENTS.md` says, which takes
  that guard.
- In place of waiting until `computer status` shows no job of the item, wait until nothing started from
  the item's worktree still runs or waits for room.

## Starting one

While a running item's `gate` is `waiting`, the coordinator starts no other item that shares a type
with it. The next one starts when that thread says its gate passed.

## Working on one

The item's thread leads: it keeps the goal, the decisions and the reviews, and decides for each part of
the work whether it needs the computer. What doesn't, it does itself. What does goes to one session there:
the thread itself, if it runs there, or else a session that it starts with `start_remote_control` in the
folder `PROJECTS.md` gives. Calling it again sends that session more.

Send a whole part with the result to reach, not single commands. The session writes it, builds, tests and
measures it, and later makes the fixes to it, since only it knows what was tried. So send it each review
comment on its part word for word, with what you decided and why.

No PR events reach a thread on the computer. Once its PR is open it tells the coordinator, who has
the PR watched from the cloud and passes on its reviews and checks.

1. Mark the item `running`, with `gate: waiting` if it needs a type, then start the session. It has no
   queue, project memory or PR events, so give it the item's name there, its types, the brief, the
   branch, and to follow this file and `AGENTS.md`.
2. If the item needs a type, set `gate: waiting`, also when it asks again later. The session runs
   `computer gate <item> --needs <types>` as one background command and ends its turn; the command's end
   wakes it. When it reports that it passed, set `gate: passed` and say so in one line in the thread,
   which wakes the coordinator.
3. The session works in a worktree of its own, on the item's branch, or on a new one from a freshly
   fetched `origin/main`. It runs each heavy command (a compile, a package, an engine, an editor, a
   measurement) with `computer run --kind <kind> --item <item> -- <command>`, an editor through its own
   launcher. It pushes what it makes, with the editor's work saved, and reports the branch's commit
   before (at first, the one it branched from) and after each push. The thread fetches the branch and
   reviews that range in a checkout of the second commit.
4. While the PR waits for reviews or the person, the session clears the computer, but stays and keeps its
   worktree:
   1. Until `computer status` shows no job of the item, save and close its editor, also one that opens
      meanwhile, and let its other jobs end. If an editor can't save, ask the person. One that waits
      behind nothing of the item needs no wait: the release cancels it.
   2. Push what is left. After a merge, that goes to a new branch and is reported as new work.
   3. Run `computer release <item>`.

   For a fix that needs the computer, it goes on from step 2.
5. Once the PR merges or closes, the session clears the computer once more and only then removes the
   worktree, which a running or queued job still needs. Then end it with `stop_remote_control`.

A session that was away goes on from step 2, where `computer gate` returns at once if the place is still
its own. If it is gone for good, start again at step 1, and add the PR and its open comments to the brief.

If the computer can't be reached, tell the person which one and keep the item waiting. Never move its
work to a machine that can't show the result.

## When one stalls

An hourly scheduled task ([Project setup](setup.md)) looks for two things.

**A running item whose thread ended, or has been silent for an hour without saying what it waits for.**
The coordinator asks that thread to go on. If it can't, a new thread takes the item over, in this order,
because two sessions in one worktree overwrite each other:

1. Set the item's thread to itself, which keeps the old one from starting again at step 1.
2. Have the earlier session ended: by the earlier thread with `stop_remote_control`, or else by the
   person, in the app.
3. Start at step 1 above, from the item's branch and PR. A place still held passes to the new session; for
   an item without a type it runs `computer gate <item> --needs computer`, so that what is open counts as its own.
4. Before it commits anything, that session does step 1 of clearing the computer, but waits for every
   job, and reviews what the earlier one left in the worktree.

**A place without work**, looked for when an item that needs a type ended, or for an hour has waited at
the gate or only for the person. A session on the computer reports `computer status`, for the task to
compare with the queue. If an item is done, dropped or waiting for the person and still holds a place,
the session releases it, unless a job of it runs or is queued by then. An item
that the queue shows at the gate and the computer doesn't goes to its thread, which asks again.
