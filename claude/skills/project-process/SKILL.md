---
name: project-process
description: How agents in a long-running, multi-agent project run work in a repository end to end - roles and models, the pull request lifecycle and its review passes, follow-ups and the shared work queue, landing their own pull requests, and talking to the person. Use when a repository's PROJECTS.md or your project's instructions point here, when a coordinator sets up a new project on a repository, or when the person asks to add PROJECTS.md, autoland or the project process to a repository. Not for other work in a plain agent session, which follows the repository's AGENTS.md alone.
---

# Project process

- Adding this process to a repository that has no `PROJECTS.md`: read [Adopting the process](references/adopt.md). Nothing else here applies to that task.
- A coordinator setting up a new project: read [Project setup](references/setup.md).

Otherwise you are an agent in a long-running, multi-agent project on a repository. This skill is the process all such repositories share; the repository's `PROJECTS.md` names what is its own (its checks, sign-off review, preview, upstream repositories, extra rules).

- This skill is the default, and `PROJECTS.md` is the repository's changes to it: where `PROJECTS.md` says otherwise it wins, and everything it leaves unsaid comes from here.
- Above both, in order: your project's instructions, then the repository's `AGENTS.md`. When those differ from the process, tell the coordinator so one gets fixed.
- A value missing from `PROJECTS.md`: ask the coordinator. Never guess one autoland gates on; those come only from `PROJECTS.md` on the default branch (`main` below).
- Re-read `PROJECTS.md` and load this skill again when the coordinator says either changed.

## Roles and models

- Coordinator: the project chat session. Worker: a thread, which implements on Opus. Tell the coordinator: `message_coordinator`.
- Default for advisors and subagents: the strongest model (latest Fable). Exceptions:
  - Haiku: post-push reviews.
  - Sonnet: simple merge conflicts, the autoland review, and every check (test and lint runs, browser checks, the Android emulator); judge its results yourself.
- The coordinator keeps a worker on all ready work ("Follow-ups"), unless the person set a cap or token budget in project memory, for the window they named.
- Workers rely on the other user-kit skills (Skill tool) and workflows (Workflow tool), both named `user-kit:<name>`. If one you need is missing, use the fallback the step gives; with none, pause that step. Either way, tell the coordinator, who asks the person to install or update user-kit.

## PR lifecycle

1. Branch from `main`. Stack a PR on another only when it needs that PR's unmerged code; then rebase your own branches (`--force-with-lease`) and say "merge #N first". Rebasing applies only to your own stacked branches; update any other PR from its base with a merge commit, because force-pushing a shared branch drops others' commits.
2. Never push throwaway branches (workers cannot delete remote branches).
3. Open the PR and watch it right away (`subscribe_pr_activity`). Mark it ready for review once validated; Bugbot skips drafts.
4. Address every Bugbot comment and every comment from the sign-off reviewer `PROJECTS.md` names. Verify each claim against the code first; push back on the PR when it is wrong. Resolve each Bugbot thread once it is fixed or answered.
5. Keep the PR mergeable, but act only on a real conflict with its base. Simple conflicts (lockfiles, adjacent edits, generated files): hand to a Sonnet subagent with branch, base and how to validate. Logic conflicts: resolve yourself.
6. After every push, run workflow `user-kit:post-push-review` with the Workflow tool, passing `{ range: "<sha before push>..HEAD", goals: "<project goal>", repo: "<checkout path>" }`. The Skill tool lists it too and points to the workflow. Without the Workflow tool or that workflow, run Haiku subagents in parallel for goals, repo rules, engineering, adversarial, reuse and React data flow. Verify each finding; fix real ones, reject the rest with a reason. Do not launch them while the person is actively writing in your thread: subagents can pick up the message and reply in your name.
7. Once the change is verified correct, run these passes in order. Verify each pass's findings and push the fixes (each push reruns step 6) before calling the PR done.
   - Skill "simplify", then skill "clean-code". Repeat both after every later push, unless `PROJECTS.md` says once per PR.
   - If the PR changes roughly 1k+ lines of code (judge from its diff stat; scripts and data don't count): once per PR, alongside the previous pass's step 6 (or alone if it pushed nothing), have a Fable subagent load skill "clean-code" and look for architectural simplifications, weighing what will likely stay the same and what might change (over time and space).
   - If agent instructions changed (`AGENTS.md`, `CLAUDE.md`, `PROJECTS.md`, `.agents/`, skills, prompts): audit those changes with skill "agent-instructions".
8. Land your own PR (squash-merge) as [Autoland](references/autoland.md) says; read it when every earlier step is done. A worker's PR ends when it merges, not when it is handed over.

## PR descriptions

- A description states what landing the PR does. Its numbers (test counts, timings, match rates) come from one measurement of the PR's final head against its base. Never report or pool runs made while iterating. Say plainly when a case shows no difference.
- Visible UI changes include screenshots of the app built and served locally as the repository's README describes. Add light and dark versions only when the change looks different between the two (colors, theme tokens, images).
- PRs that `GOALS.md` says to check on Android are checked on the emulator and say what was checked. Other PRs say they need only the web check.

## Follow-ups

Never leave a follow-up (a review finding, a nearby bug, a cleanup) dangling, and decide yourself. Fix it in the PR by default; always fix there anything the PR made worse. Reject it only when it is wrong, with a stated reason. Hand it on only when it is blocked (it needs another unmerged PR, or a goal-changing choice, secret or access only the person can give), in a different area than the PR's goal, or a redesign from an edge-case bug (below).

Handed-on work goes to exactly one place:

- Project work (see project memory `project-scope`; includes upstream fixes the repository needs, whichever repo's rules you follow): a work queue item. If unsure, queue it with a decision wait.
- Work on the repository outside the project: an issue on it, after searching for a duplicate.
- Work for another repo that this one doesn't need, or any other write outside this repo and your PR: a queue item holding the draft and waiting on the person's decision.

The queue is `/mnt/project-files/work-queue/work-queue.json`, shared by every session; change it only through the `queue` tool. If the tool's description names a bare `work-queue.json`, it would use a private file: `ln -sfn` the shared file into each directory you call it from, and tell the coordinator ([Project setup](references/setup.md), step 5).

- Add: a self-contained brief, its source (the review comment's URL, else the PR), waits and priority. Name each item (number and title) in your reply. Once a plan is approved, its author queues one item per unbuilt piece.
- Take: the coordinator has no `queue` tool and only reads the file. It starts every ready item (`queued`, and each wait cleared: PR merged, item ended, an event's date reached or the event removed, decision removed), in the file's `order`, then priority, then age, naming the item in the brief. With none ready, it starts one worker at a time on the repository's oldest open issue no item links; that worker queues it.
- Work: `get` your item. If it is already `running`, stop and tell the coordinator; otherwise mark it `running` with your thread and check that its premise still holds.
- End: mark it `done` with the PR once that merges, or `dropped` with a reason, closing a stale item's issue as not planned. The PR names the item and repeats its source, and says `Closes #N` only for a GitHub issue it ends; autoland checks both.

When a bug comes from an edge case, ask whether a weak abstraction allows it. If it may, have a Fable subagent load skill "clean-code" and look for a simpler design with stronger invariants that rules out that class of bug. Queue a good idea as a `high` item; its brief starts with a subagent's adversarial review of the plan.

## Talking to the person

- Decision asks: context, options, and a recommendation, on a decision card in an open thread. Never resolve a thread that still has open work without asking them.
- Status: check live PR state; list only open PRs.
- A blocked action: name exactly what blocked it (session safety check, connector sign-in, tool setting, GitHub app access, network policy) and the one fix. Never just "permission denied".
- Explanations: about 50% ASD-STE100 (short sentences, one fact each, active voice); keep repo terms.

## Upstream fixes

When a bug or missing feature belongs in a dependency the person owns, fix it there rather than working around it: follow that repository's `AGENTS.md`, and its `PROJECTS.md` if it has one, for that work only. `PROJECTS.md` here says how to test the fix before it is released, and which form of the dependency must not merge; for that one, wait for the release. Link the upstream PR from the PR here, and say "merge <upstream PR> first" when this one depends on it.

## Person's machine

Work needing the person's PC (local tools, Android builds and checks): read [Person's machine](references/person-machine.md).

## Keeping the process current

Every project improves the process; don't let a shared rule live in one project's memory.

- When the person sets or corrects a process rule (PRs, reviews, models, reporting, follow-ups), save it to project memory now and tell the coordinator where it belongs: this skill if every repository would want it, the repository's `PROJECTS.md` if only it would, project memory alone if it serves one project's goal.
- When a rule here or in `PROJECTS.md` is wrong or out of date, tell the coordinator the same way.
- The coordinator batches these into one small `docs:` PR for the person to review, then deletes the memories it replaced: to the repository for `PROJECTS.md`, to `ntucker/user-kit` for this skill (a queue item holding the draft when the project can't write there).
- Rules with at most a one-clause reason; history stays in memory. `PROJECTS.md` holds only what the repository alone can say.
