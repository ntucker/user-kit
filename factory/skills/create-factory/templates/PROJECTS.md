# <Name> projects

Read this only when your instructions tell you to: you are an agent in a long-running, multi-agent
project on this repo. Plain agent sessions follow `AGENTS.md` alone.

- Order when they differ: your project's instructions, then `AGENTS.md`, then this file. Tell the coordinator so one gets fixed.
- Re-read your part when the coordinator says it changed.
- When a `read.py` command below fails: if its fetch failed, retry, or stop and report it. If the fetch worked but you got an error or no output, read the whole file it names (`git show origin/main:<file>`).
- A value missing below: ask the coordinator. Never guess one autoland gates on; those come only from this file on `main`.

## This repository

- Repository: `<owner>/<repo>`, default branch `main`.

- Required checks: <the check name of every job that reports on a pull request's head commit>, `Cursor Bugbot`.

<!-- for: worker -->
- Sign-off review: Staff, posting on the person's account. Its verdict is the most recently edited
  comment that starts with `**Staff Reviewer:**`, not counting those that go on `superseded by` or
  `adversarial`. It approves when it reads `LGTM <head>` or `LGTM+FOLLOW_UP <head>` (`at <head>`
  also counts; `<head>` is 7 or more characters of the head SHA). `reviewing` means wait, and so
  does an `adversarial` comment that reads `CHANGE_THIS_PR`.
<!-- /for -->

- PR preview: <the address of PR `<N>`'s preview, and how to tell it serves the head; or none>.

- Waits for the person, besides the paths [Autoland](.agents/projects/autoland.md) lists: <scripts the deploy workflow runs, and any other path that decides what lands>.

- Device checks: <which changes need a check on a phone because no other check can show them working there; or none>.

- Resource computer: <the computer, as `list_devices` names it, whose limited resources (a GPU, an engine, a license) the work itself needs, and the folder there that its sessions open; or none, until the person names one, and also when a computer is used only for device checks or builds>.

<!-- for: worker -->
- Second reviewer: <an agent, besides Bugbot, the sign-off reviewer and this process's own review steps, that also reviews each PR: how to ask it, and how to recognize its review of a head; or none, until the person names one>.
<!-- /for -->

- Idea review: <the model that reviews a worker's own idea before anyone builds it, as [Idea review](.agents/projects/idea-review.md) says; or none, until the person asks for it>.

## Roles and models

- Coordinator: the project chat session. Worker: a thread, which implements on Opus.
- Default for advisors and subagents: the strongest model (latest Fable). Exceptions:
  - The cheapest model (Haiku, where it is offered): post-push reviews.
  - Sonnet: simple merge conflicts, the autoland review, and every check (test and lint runs, browser checks, device checks); judge what its results mean for the change. For a browser or device check, send Sonnet the change (the PR's head and description), not steps: it picks the steps to try, decides whether each passed, and reports each with what it saw; report its verdicts unchanged. A device check's Sonnet is a session on a computer that reaches the device, since a subagent can't reach the device.
- Brainstorming with the person (a name, a look): its own thread, on the strongest model at low effort unless the person says otherwise. Nothing goes into code until the person approves a choice in their own words; then the same thread implements it.
<!-- for: coordinator -->
- Start each worker's brief with the command that prints its part, the tool filled in: `git fetch -q origin +main:refs/remotes/origin/main && git show origin/main:.agents/projects/read.py | python3 - worker <tool>`. Add what to do when it fails, as the top of this file says.
- The coordinator keeps a worker on all ready work ("Follow-ups"), unless the person set a cap or token budget in project memory, for the window they named.
<!-- /for -->
- Project memory keeps the project's goal and scope in its file `project-scope`. In a Cursor project, its files are in the project's store, at the path your session gives for that store (`/cursor/stores/self` in the cloud).
- Workers rely on the skills, subagents and workflows of the factory and user-kit plugins, and of user-kit's web pack. `AGENTS.md` says where to read one that your session doesn't list.
<!-- for: claude -->
- In a Claude project, a skill, subagent or workflow that your session doesn't list means that its plugin is off, which Claude Code doesn't say. So at the start of every session, coordinator included, confirm that the factory and user-kit skills are listed, and in a worker the web pack's too unless its `~/.claude/settings.json` turns it off. If one is missing, run `claude plugin list` for the reason and tell the person in your first reply, naming the fix: [Project setup](.agents/projects/setup.md), step 4.
<!-- /for -->

<!-- for: worker -->
## PR lifecycle

Every push restarts CI, step 6 and, once the PR is ready, Bugbot and the sign-off review, so push each finished round of changes together, not each fix.

1. Branch from a freshly fetched `origin/main`. Stack a PR on another only when it needs that PR's unmerged code; then rebase your own branches (`--force-with-lease`) and say "merge #N first". Rebasing applies only to your own stacked branches; update any other PR from its base with a merge commit, because force-pushing a shared branch drops others' commits.
2. Never push throwaway branches (workers cannot delete remote branches).
3. Open the PR as a draft and subscribe right away to its checks, reviews and comments, so that they reach you as messages; don't poll. Mark it ready for review once step 7 and the step 6 of its last push are done, so Bugbot (which skips drafts) and the sign-off reviewer review the code you mean to land.
4. Address every Bugbot comment and every comment from the sign-off reviewer ("This repository"). If a second reviewer is named there, ask it for a review when you mark the PR ready, and address its comments too. Verify each claim against the code first; push back on the PR when it is wrong. Reply on each Bugbot thread with the fix or the answer, then resolve it.
5. Keep the PR mergeable, but act only on a real conflict with its base. Simple conflicts (lockfiles, adjacent edits, generated files): hand to a Sonnet subagent with branch, base and how to validate. Logic conflicts: resolve yourself.
6. After every push, confirm the remote branch's head is your local `HEAD`, then run the workflow `factory:post-push-review` with the arguments `{ range: "<sha before push>..<head sha>", goals: "<project goal>", repo: "<checkout path>" }`. If your session can't run this workflow, read `factory/workflows/post-push-review.js` in user-kit and do what it does: in parallel, give each prompt in its `REVIEWERS`, with those values filled in, to a subagent on your own machine, which returns its findings to you in the form of `FINDINGS_SCHEMA`. Verify each finding against the code before acting on it: these reviewers are often wrong, so a finding is a lead, not a request. Do not launch them while the person is actively writing in your thread: subagents can pick up the message and reply in your name.
7. Once the change is verified correct, run these passes in order. Verify each pass's findings and push its fixes as one round (each push reruns step 6) before calling the PR done.
   - Skill "simplify", which comes with Claude Code (without it, apply what user-kit's subagent `quality-reviewer` finds), then skill "clean-code". After every later push, run both again on what that push changed.
   - If the PR adds enough code or branching that a simpler architecture may exist (for example roughly 1k+ changed lines by its diff stat, scripts and data not counted, or review fixes that piled up guards, flags or branches): alongside the previous pass's step 6 (or alone if it pushed nothing), have a Fable subagent load skill "clean-code" and look for architectural simplifications, weighing what will likely stay the same and what might change (over time and space). Run it again only when the pushes since its last run pass that bar on their own.
   - If text written for agents changed (any file or string an agent reads as instructions, not prose for people such as the root README): audit those changes with skill "agent-instructions".
8. Land your own PR (squash-merge) as Autoland says. When every earlier step is done, print your part of it: `git fetch -q origin +main:refs/remotes/origin/main && git show origin/main:.agents/projects/read.py | python3 - worker .agents/projects/autoland.md`. If your own instructions let you merge only on the person's word, say once that every gate holds, with the head SHA, and merge that head when they say so, after checking the gates again. A worker's PR ends when it merges, not when it is handed over.

## PR descriptions

- A description states what landing the PR does. Measure what the PR aims to change or is likely to harm. Name each number's commit; an older one is fine while it likely still holds.
- Visible UI changes include screenshots of it built and served locally as the repository's README describes. Add light and dark versions only when the change looks different between the two (colors, theme tokens, images).
- PRs the "Device checks" value covers are checked on a device and say what was checked. Other PRs say they did not need it.
<!-- /for -->

## Follow-ups

Never leave a review finding, a nearby bug or a cleanup dangling, and decide yourself. Fix it in the PR by default, at its cause rather than with a special case for the reported input; always fix there anything the PR made worse. Reject it only with a stated reason. Hand it on only when it is blocked (it needs another unmerged PR, or a goal-changing choice, secret or access only the person can give), in a different area than the PR's goal, or a redesign from an edge-case bug (below).

Handed-on work goes to exactly one place:

- Project work (see project memory `project-scope`; includes upstream fixes the repository needs, whichever repo's rules you follow): a work queue item. If unsure, queue it with a decision wait.
- Work on the repository outside the project: an issue on it, after searching for a duplicate. Without a tool that writes issues, give the person the draft.
- Work for another repo that this one doesn't need, or any other write outside this repo and your PR: a queue item holding the draft and waiting on the person's decision.

The queue is one list that the whole project shares:

<!-- for: claude -->
- In a Claude project, it is the file `/mnt/project-files/work-queue/work-queue.json`. Workers change it, only through the `queue` tool; the coordinator, which lacks that tool, reads the file. If the tool's description names a bare `work-queue.json`, it would use a private file: `ln -sfn` the shared file into each directory you call it from, and tell the coordinator ([Project setup](.agents/projects/setup.md), step 5).
<!-- /for -->
<!-- for: cursor -->
- In a Cursor project, it is the project's tracked tasks. Only the coordinator changes them, so a worker sends it each new item and each change to one, and it records them at once. What a task has no field for goes in its text. The coordinator refuses what the `queue` tool would: marking an item `running` while another thread runs it, and a file that another open item holds.
<!-- /for -->

In either kind of project:

- Add: a self-contained brief, its source (the review comment's URL, else the PR), waits (a PR to merge, an item to end, an event's date, a decision) and priority. Name each item (number and title) in your reply. Once a plan is approved, its author queues one item per unbuilt piece.
<!-- for: coordinator -->
- Take: the coordinator starts every ready item (`queued`, and each wait cleared; removing an event or a decision clears its wait), in the queue's `order` where it has one, then priority, then age, naming the item in the brief. With none ready, it starts one worker at a time on the repository's oldest open issue no item links; its brief says to queue it first.
<!-- /for -->
- Work: read your item. If it is already `running` in another thread, stop and tell the coordinator; otherwise mark it `running` with your thread and check that its premise still holds.
- End: mark it `done` with the PR once that merges, or `dropped` with a reason, closing a stale item's issue as not planned. The PR names the item and repeats its source, and says `Closes #N` only for a GitHub issue it ends; autoland checks both.

An item with `needs` works with something limited: a resource computer, or a file whose edits can't be merged. Before you add, start or work on one, read [Limited resources](.agents/projects/limited-resources.md).

<!-- for: worker -->
When a bug comes from an edge case, ask whether a weak abstraction allows it. If it may, have a Fable subagent load skill "clean-code" and look for a simpler design with stronger invariants that rules out that class of bug. Queue a good idea as a `high` item; its brief starts with a subagent's adversarial review of the plan. Where an [idea review](.agents/projects/idea-review.md) is named and the idea adds behavior nobody asked for, that review takes this one's place.
<!-- /for -->

## Talking to the person

- Decision asks: context, options, and a recommendation, on a decision card in an open thread. Never resolve a thread that still has open work without asking them.
- Status: check live PR state; list only open PRs.
- A blocked action: name exactly what blocked it (session safety check, connector sign-in, tool setting, GitHub app access, network policy) and the one fix. Never just "permission denied".
- Explanations: about 50% ASD-STE100 (short sentences, one fact each, active voice); keep repo terms.

<!-- for: worker -->
## Upstream fixes

When a bug or missing feature belongs in a dependency the person owns, fix it there rather than working around it: follow that repository's `AGENTS.md`, and its `PROJECTS.md` if it has one, for that work only. The list below says how to test the fix before it is released, and which form of the dependency must not merge; for that one, wait for the release. Link the upstream PR from the PR here, and say "merge <upstream PR> first" when this one depends on it.

- `<owner>/<dependency>`: <how to build it into this repo to test a fix before release, and whether a PR in that form must not merge>.
<!-- /for -->

## Person's machine

Work needing the person's computer (local tools, device builds and checks): read [Person's machine](.agents/projects/person-machine.md).

## Keeping the process current

- When the person sets or corrects a process rule (PRs, reviews, models, reporting, follow-ups), save it to project memory now and tell the coordinator.
- When a rule here is wrong or out of date, tell the coordinator the same way.
<!-- for: coordinator -->
- The coordinator batches these into one small `docs:` PR to these files for the person to review, then deletes the memories it replaced. A rule every repository would want also goes to the template these files came from (skill "create-factory" in `ntucker/user-kit`; a queue item holding the draft when the project can't write there), so other projects get it.
- Rules with at most a one-clause reason; history stays in memory. Text that only one role or tool needs goes between marks, as `.agents/projects/read.py` says; unmarked text reaches everyone. A section only some tasks need moves to `.agents/projects/<topic>.md`, with a one-line pointer here saying when to read it.
<!-- /for -->
