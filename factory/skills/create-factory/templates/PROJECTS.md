# <Name> projects

Read this only when your instructions tell you to: you are an agent in a long-running, multi-agent
project on this repo. Plain agent sessions follow `AGENTS.md` alone.

- Order when they differ: your project's instructions, then `AGENTS.md`, then this file. Tell the coordinator so one gets fixed.
- Re-read this file when the coordinator says it changed.
- A value missing below: ask the coordinator. Never guess one autoland gates on; those come only from this file on `main`.

## This repository

- Repository: `<owner>/<repo>`, default branch `main`.

- Required checks: <the check name of every job that reports on a pull request's head commit>, `Cursor Bugbot`.

- Sign-off review: Staff, posting on the person's account. Its verdict is the most recently edited
  comment that starts with `**Staff Reviewer:**`, not counting those that go on `superseded by` or
  `adversarial`. It approves when it reads `LGTM <head>` or `LGTM+FOLLOW_UP <head>` (`at <head>`
  also counts; `<head>` is 7 or more characters of the head SHA). `reviewing` means wait, and so
  does an `adversarial` comment that reads `CHANGE_THIS_PR`.

- Skill packs: <the user-kit skill packs this repository's work uses: `user-kit-web` for web apps, `user-kit-gamedev` for games; or none>.

- Websites: <the websites that work in the cloud needs to reach, as exact host names such as `api.example.com`, or a wildcard only where the names vary, each with what it is for, leaving out package registries and GitHub; or none>. When the work starts to need another, add it here in that PR, even if your environment already reaches it. If the network blocks one, do [Project setup](.agents/projects/setup.md), step 4.

- PR preview: <the address of PR `<N>`'s preview, and how to tell it serves the head; or none>.

- Waits for the person, besides the paths [Autoland](.agents/projects/autoland.md) lists: <scripts the deploy workflow runs, and any other path that decides what lands>.

- Device checks: <which changes need a check on a phone because no other check can show them working there; or none>.

- Resource computer: <the computer, as `list_devices` names it, whose limited resources (a GPU, an engine, a license) the work itself needs, and the folder there that its sessions open; or none, until the person names one, and also when a computer is used only for device checks or builds>.

- Second reviewer: <an agent, besides Bugbot, the sign-off reviewer and this process's own review steps, that also reviews each PR: how to ask it, and how to recognize its review of a head; or none, until the person names one>.

- Idea review: <the model that reviews a worker's own idea before anyone builds it, as [Idea review](.agents/projects/idea-review.md) says; or none, until the person asks for it>.

## Roles and models

- Coordinator: the project chat session. Worker: a thread, which implements on Opus. Tell the coordinator: `message_coordinator`.
- Default for advisors and subagents: the strongest model (latest Fable). Exceptions:
  - Haiku: post-push reviews.
  - Sonnet: simple merge conflicts, the autoland review, and every check (test and lint runs, browser checks, device checks); judge what its results mean for the change. For a browser or device check, send Sonnet the change (the PR's head and description), not steps: it picks the steps to try, decides whether each passed, and reports each with what it saw; report its verdicts unchanged. A device check's Sonnet is a Remote Control session (`start_remote_control` with `model: "sonnet"`), since a subagent can't reach the device.
- Brainstorming with the person (a name, a look): its own thread, on the strongest model at low effort unless the person says otherwise. Nothing goes into code until the person approves a choice in their own words; then the same thread implements it.
- The coordinator keeps a worker on all ready work ("Follow-ups"), unless the person set a cap or token budget in project memory, for the window they named.
- Workers rely on the skills (Skill tool) and workflows (Workflow tool) of the factory and user-kit plugins, named `factory:<name>` and `user-kit:<name>`, and of the skill packs that "This repository" names, `<pack>:<name>`. Claude Code disables a plugin whose dependency is missing without saying so in the session, so at the start of every session, coordinator included, confirm the factory and user-kit skills are listed, and in a worker the packs' too. If one is missing, run `claude plugin list` for the reason and tell the person in your first reply, naming the fix: [Project setup](.agents/projects/setup.md), step 4. Then use the fallback the step gives, or pause that step when there is none.

## PR lifecycle

Every push restarts CI, step 6 and, once the PR is ready, Bugbot and the sign-off review, so push each finished round of changes together, not each fix.

1. Branch from a freshly fetched `origin/main`. Stack a PR on another only when it needs that PR's unmerged code; then rebase your own branches (`--force-with-lease`) and say "merge #N first". Rebasing applies only to your own stacked branches; update any other PR from its base with a merge commit, because force-pushing a shared branch drops others' commits.
2. Never push throwaway branches (workers cannot delete remote branches).
3. Open the PR as a draft and watch it right away (`subscribe_pr_activity`). Mark it ready for review once step 7 and the step 6 of its last push are done, so Bugbot (which skips drafts) and the sign-off reviewer review the code you mean to land.
4. Address every Bugbot comment and every comment from the sign-off reviewer ("This repository"). If a second reviewer is named there, ask it for a review when you mark the PR ready, and address its comments too. Verify each claim against the code first; push back on the PR when it is wrong. Reply on each Bugbot thread with the fix or the answer, then resolve it.
5. Keep the PR mergeable, but act only on a real conflict with its base. Simple conflicts (lockfiles, adjacent edits, generated files): hand to a Sonnet subagent with branch, base and how to validate. Logic conflicts: resolve yourself.
6. After every push, confirm the remote branch's head is your local `HEAD`, then run workflow `factory:post-push-review` with the Workflow tool, passing `{ range: "<sha before push>..HEAD", goals: "<project goal>", repo: "<checkout path>" }`. The Skill tool lists it too and points to the workflow. Without the Workflow tool or that workflow, run Haiku subagents in parallel to report problems, not fixes, in the code changes (not text written for agents; step 7 covers it) for goals, repo rules, engineering, adversarial, reuse and, where the repository has React, React data flow. Verify each finding against the code before acting on it: these reviewers are often wrong, so a finding is a lead, not a request. Do not launch them while the person is actively writing in your thread: subagents can pick up the message and reply in your name.
7. Once the change is verified correct, run these passes in order. Verify each pass's findings and push its fixes as one round (each push reruns step 6) before calling the PR done.
   - Skill "simplify", then skill "clean-code". After every later push, run both again on what that push changed.
   - If the PR adds enough code or branching that a simpler architecture may exist (for example roughly 1k+ changed lines by its diff stat, scripts and data not counted, or review fixes that piled up guards, flags or branches): alongside the previous pass's step 6 (or alone if it pushed nothing), have a Fable subagent load skill "clean-code" and look for architectural simplifications, weighing what will likely stay the same and what might change (over time and space). Run it again only when the pushes since its last run pass that bar on their own.
   - If text written for agents changed (any file or string an agent reads as instructions, not prose for people such as the root README): audit those changes with skill "agent-instructions".
8. Land your own PR (squash-merge) as [Autoland](.agents/projects/autoland.md) says; read it when every earlier step is done. A worker's PR ends when it merges, not when it is handed over.

## PR descriptions

- A description states what landing the PR does. Its numbers (test counts, timings, match rates) come from one measurement of the PR's final head against its base. Never report or pool runs made while iterating. Say plainly when a case shows no difference.
- Visible UI changes include screenshots of it built and served locally as the repository's README describes. Add light and dark versions only when the change looks different between the two (colors, theme tokens, images).
- PRs the "Device checks" value covers are checked on a device and say what was checked. Other PRs say they did not need it.

## Follow-ups

Never leave a review finding, a nearby bug or a cleanup dangling, and decide yourself. Fix it in the PR by default, at its cause rather than with a special case for the reported input; always fix there anything the PR made worse. Reject it only with a stated reason. Hand it on only when it is blocked (it needs another unmerged PR, or a goal-changing choice, secret or access only the person can give), in a different area than the PR's goal, or a redesign from an edge-case bug (below).

Handed-on work goes to exactly one place:

- Project work (see project memory `project-scope`; includes upstream fixes the repository needs, whichever repo's rules you follow): a work queue item. If unsure, queue it with a decision wait.
- Work on the repository outside the project: an issue on it, after searching for a duplicate.
- Work for another repo that this one doesn't need, or any other write outside this repo and your PR: a queue item holding the draft and waiting on the person's decision.

The queue is `/mnt/project-files/work-queue/work-queue.json`, shared by every session; change it only through the `queue` tool. If the tool's description names another file, don't use it: in a cloud thread, tell the coordinator ([Project setup](.agents/projects/setup.md), step 4); a session on the person's computer reports what the queue needs to its thread.

- Add: a self-contained brief, its source (the review comment's URL, else the PR), waits and priority. Name each item (number and title) in your reply. Once a plan is approved, its author queues one item per unbuilt piece.
- Take: the coordinator has no `queue` tool and only reads the file. It starts every ready item (`queued`, and each wait cleared: PR merged, item ended, an event's date reached or the event removed, decision removed), in the file's `order`, then priority, then age, naming the item in the brief. With none ready, it starts one worker at a time on the repository's oldest open issue no item links; that worker queues it.
- Work: `get` your item. If it is already `running` in another thread, stop and tell the coordinator; otherwise mark it `running` with your thread and check that its premise still holds.
- End: mark it `done` with the PR once that merges, or `dropped` with a reason, closing a stale item's issue as not planned. The PR names the item and repeats its source, and says `Closes #N` only for a GitHub issue it ends; autoland checks both.

An item with `needs` works with something limited: a resource computer, or a file whose edits can't be merged. Before you add, start or work on one, read [Limited resources](.agents/projects/limited-resources.md).

When a bug comes from an edge case, ask whether a weak abstraction allows it. If it may, have a Fable subagent load skill "clean-code" and look for a simpler design with stronger invariants that rules out that class of bug. Queue a good idea as a `high` item; its brief starts with a subagent's adversarial review of the plan. Where an [idea review](.agents/projects/idea-review.md) is named and the idea adds behavior nobody asked for, that review takes this one's place.

## Talking to the person

- Decision asks: context, options, and a recommendation, on a decision card in an open thread. Never resolve a thread that still has open work without asking them.
- Status: check live PR state; list only open PRs.
- A blocked action: name exactly what blocked it (session safety check, connector sign-in, tool setting, GitHub app access, network policy) and the one fix. Never just "permission denied".
- Explanations: about 50% ASD-STE100 (short sentences, one fact each, active voice); keep repo terms.

## Upstream fixes

When a bug or missing feature belongs in a dependency the person owns, fix it there rather than working around it: follow that repository's `AGENTS.md`, and its `PROJECTS.md` if it has one, for that work only. The list below says how to test the fix before it is released, and which form of the dependency must not merge; for that one, wait for the release. Link the upstream PR from the PR here, and say "merge <upstream PR> first" when this one depends on it.

- `<owner>/<dependency>`: <how to build it into this repo to test a fix before release, and whether a PR in that form must not merge>.

## Person's machine

Work needing the person's computer (local tools, device builds and checks): read [Person's machine](.agents/projects/person-machine.md).

## Keeping the process current

- When the person sets or corrects a process rule (PRs, reviews, models, reporting, follow-ups), save it to project memory now and tell the coordinator.
- When a rule here is wrong or out of date, tell the coordinator the same way.
- The coordinator batches these into one small `docs:` PR to these files for the person to review, then deletes the memories it replaced. A rule every repository would want also goes to the template these files came from (skill "create-factory" in `ntucker/user-kit`; a queue item holding the draft when the project can't write there), so other projects get it.
- Rules with at most a one-clause reason; history stays in memory. Keep this file to what every task needs: a section only some tasks need moves to `.agents/projects/<topic>.md`, with a one-line pointer here saying when to read it.
