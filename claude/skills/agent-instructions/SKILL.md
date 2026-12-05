---
name: agent-instructions
description: Write, audit, and improve text whose reader is an agent - briefs and prompts handed to another agent, subagent definitions, AGENTS.md or CLAUDE.md, rules, and system prompts - and the principles skills share with them. Use whenever the user asks for a brief or prompt to give a subagent or another agent, or asks where an instruction should live (skill, rule, AGENTS.md or CLAUDE.md, subagent, or hook), even as a quick question answerable in one reply. Also use when the user creates, edits, or reviews a subagent, writes, edits, or slims an instructions file (including GOALS.md, or REVIEW.md for code review) or rule, asks whether a role should be a subagent or a skill, or says an agent keeps ignoring or misreading its instructions, even if the user never says "prompt" or "subagent". Not for prose a person reads (skill "writer") or for skill format, triggering, and evals (skill "skills-best-practices").
---

# Agent instructions

The reader is a reasonably intelligent agent that acts on every sentence and reads your text beside the code and its other loaded instructions. Every extra line costs attention on every run and gets followed where it does not apply. For a skill, use this with skill "skills-best-practices". For a subagent, system prompt, brief, handoff, or rule description, or a harness's file formats, read [By kind](references/kinds.md) first, whether writing, editing, or auditing.

## Every line

Less is more: add only critical words, and consider removing some. Before showing a draft, ask of each line:

- **Known?** What does the agent already know, or work out from the code, its other loaded instructions, or an earlier line? Cut that, unless it is a trap.
- **Owner?** Who reads this, and when does it load? Put it where its subject is owned and point there from the file that reader starts in; don't copy.
- **Drift?** What will stay the same, and what will change? Write the rule that stays true, as the purpose it protects, and leave lists and numbers the code owns to the code; name exactly the one command, tool, or file that works.
- **True?** Does the source say exactly this? Check every name, path, and behavior, again after each cut.
- **Asked?** Is it what the user asked, in their words where valid (say what you corrected), and nothing more: no new mechanism, step, case, or rule the sources did not give you?
- **Dropped?** In text that persists, don't mention an approach the user dropped, or its opposite; a brief or handoff still says what was ruled out.
- **Shared?** In text used across projects or people, name kinds, never one project, one person's machine, or one platform.

Give a reason only where it decides a case the rule does not name, and only one the source gives. Add an example only where an agent following the purpose would decide that case wrongly, marked as an example. Routing text (descriptions, globs) is the exception: triggering depends on its specific phrasings. Fix exact wording only where variation breaks things.

## Writing

1. **Gather first.** Take the purpose and corrections from the conversation, real runs, review comments, and current docs, not general knowledge; ask the user only about real gaps. When reused text has no recorded failures, run the task once with an agent that lacks it: its failures are what the text must fix.
2. **Choose the container** from "Where guidance belongs". For a skill, continue with "Creating" in skill "skills-best-practices".
3. **Draft the shortest text that changes the behavior.** Read [Body patterns](references/patterns.md) when it routes between cases, fixes an output format, shows a style by example, runs gated steps, or keeps an old method.
4. **Run "Every line", then read the draft cold** as in "Auditing". Before checking it by execution, read [Verify](references/verify.md).

Every case should have one reading; with two, the agent follows either. Put the condition before the action. Resolve conflicts while writing, including with files that load beside this one: most are true statements about different cases, so name what decides between them and write one conditioned rule. Use one term per concept, one default with each alternative gated on its case, and only the current method, never one gated on a date. Refer to a skill as skill "name", not by path or slash command. Write in a plain voice: where a rule seems to need capitals or CRITICAL, state when it applies. Put what every run needs first and rare cases last, behind their condition.

## Editing

1. **Find what is wrong first.** Loads for the wrong tasks: the routing text. Wrong action: an ambiguous, missing, or contradicted line. Slow runs: lines that do not apply. Asked only to improve it: audit first.
2. **Keep the old version** as the baseline.
3. **Treat proposed edits and review findings as claims.** Check each against the code and "Every line", and fix the case it points at as in step 4, whatever its diff says. Outside routing text, a finding that asks for more cases, or a list put back, is right only if an agent following the stated purpose would decide one of them wrongly; otherwise say so and change nothing.
4. **Fix the class with the smallest change.** Remove or rewrite before adding, keep what already works, and leave no contradiction. Text grown by patches needs restructuring, not another patch; for a long rule list, suggest the user run skill "conceptual-compression", but not on routing text.
5. **Re-run the case that failed** as in [Verify](references/verify.md), and offer to re-run a few that passed against the baseline.

## Where guidance belongs

| The guidance should apply… | Container |
|---|---|
| On demand, when a task matches | Skill (default) |
| Every turn of every session | Instructions file (AGENTS.md, CLAUDE.md) or always-applied rule |
| With matching files, a few lines | Path-scoped rule |
| With matching files, more than a few lines or with references or scripts | Skill scoped to those paths |
| As a delegated role with its own context | Subagent |
| As a deterministic action on an agent event | Hook |

Give each line the container that loads for the fewest tasks while still loading for every task it applies to, and trace how each such task reaches it. No harness loads README.md on its own: it is for people and may repeat the instructions file, so a command agents need stays in the instructions file. A skill shares the caller's context; a subagent starts fresh and returns only its report, so choose one when a clean context, a different model, or restricted tools is the point. Text is followed most of the time, not every time: a rule that must always hold belongs in code, a hook, or a permission rule.

## Instructions files and rules

Every task reads an always-applied file or rule on every turn, so its bar is the highest: commands to build and test, conventions the code does not show, traps, and pointers to where details live. A file one process reads on each run, such as REVIEW.md, meets the same bar for that process. Give the project's instructions file one standing line: an agent that works out a non-obvious procedure or trap writes it down briefly, in that same task, where its topic lives, linked from the instructions file if nothing else leads there, or in that file if nothing owns it. A generated first draft, such as one from `/init`, mostly needs lines removed. A path-scoped or description-routed rule loads only when it matches; keep its body to what applies whenever it loads.

## Auditing

Read the text as its reader would, cold: routing text, then body, then linked files only where the body leads. Report briefly, most harmful first, only what the text and code support: anything the agent would have to guess (an undefined term, an unstated condition, a "do not" with no alternative), a contradiction within the text or with a file that loads beside it, a rule outside routing text conditioned on today's cases instead of its purpose, a line that fails "Every line" or patches a single case, a mistake its history records that it still leaves open, and whether the routing text brings realistic indirect requests here and keeps near-misses away. Then offer to verify the fixes as in [Verify](references/verify.md).
