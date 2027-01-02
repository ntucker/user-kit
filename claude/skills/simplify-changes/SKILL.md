---
name: simplify-changes
description: Simplify a finished change without altering what it does. Read-only reviewers check the diff in parallel for missed reuse, needless complexity and wasted work, and the findings that hold are fixed. Use when the user asks to simplify, clean up or tidy what was just written, a diff, a commit, a branch or a pull request, or when a process step names this pass. Not for finding bugs (a code review), and not for writing or restructuring code that is not a finished change (skill "clean-code").
---

# Simplify changes

A pass over a change that already works. Reviewers in fresh contexts find what can be reused, removed or done with less work, and you fix what holds. The pass changes no behavior and looks for no bugs.

## Scope

The change is the first of these that exists:

1. What the request, or the process step that sent you here, names: paths, commits, a pull request.
2. Uncommitted work: `git diff HEAD`, and each untracked file that `git status --short --untracked-files=all` lists, read whole.
3. The branch's commits since it left its base (`git diff <base>...HEAD`).

Edit only the change's own code, tests that pin its behavior, and code that a fix must touch to reuse it.

## Review

Start three subagents at once, on your own machine so that they read your checkout. Give each the commands and paths that show the scope, its lens below, and any concern the request named. Tell each to change nothing, to write no file anywhere, and to reply with the file and line, the problem and the fix for every finding. A session that can't start subagents takes the lenses itself, one at a time.

- **Reuse.** Search the whole repository, the standard library and the installed dependencies for what already does something the change wrote anew, and name it with its path. Report knowledge that the change states twice.
- **Quality.** Review as "Reviewing" in skill "clean-code" says. Give the reviewer that skill's path.
- **Efficiency.** Report work the change does more often or earlier than it needs to:
  - a value computed, parsed or fetched again when it could be kept
  - one call per item where one call takes them all
  - independent waits that run one after another
  - polling where an event or a timer exists
  - a whole file or table read for a part of it
  - on a path that runs often: a blocking call, or logging or allocation in every iteration
  - memory that only grows

## Fix

A finding is a lead, because reviewers are often wrong: check each against the code before you act on it. Fix what holds as "Refactoring" in skill "clean-code" says, editing only what "Scope" allows and keeping the results, errors and side effects that callers get. Leave a finding whose fix would change those, or would restructure more than the change itself. Then run the checks that verified the change, and report the scope you took, what you fixed, and what you left with the reason.
