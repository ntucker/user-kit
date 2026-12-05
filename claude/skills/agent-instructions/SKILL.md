---
name: agent-instructions
description: Write, audit, and improve text whose reader is an agent - briefs and prompts handed to another agent, subagent definitions, AGENTS.md or CLAUDE.md, rules, and system prompts - and the principles skills share with them. Use whenever the user asks for a brief or prompt to give a subagent or another agent, or asks where an instruction should live (skill, rule, AGENTS.md or CLAUDE.md, subagent, or hook), even as a quick question answerable in one reply. Also use when the user creates, edits, or reviews a subagent, writes, edits, or slims an instructions file (including GOALS.md, or REVIEW.md for code review) or rule, asks whether a role should be a subagent or a skill, or says an agent keeps ignoring or misreading its instructions, even if the user never says "prompt" or "subagent". Not for prose a person reads (skill "writer") or for skill format, triggering, and evals (skill "skills-best-practices").
---

# Agent instructions

An agent acts on every sentence it reads, cannot ask what you meant, and reads your text beside the task, the conversation, and everything else loaded. Everything here follows from that: write only what changes what the agent does, in a form it cannot misread, from evidence, and judge it by what an agent does with it. This skill covers writing and editing such text, what differs by kind, and how to audit and verify it. For a skill, apply it together with skill "skills-best-practices", which covers skill format, triggering, and evals.

Each harness owns its file formats, frontmatter fields, and locations, and its built-in authoring tools are the reference for them: in Cursor, skill "create-subagent", skill "create-rule", and skill "create-hook"; in Claude Code, its documentation on subagents and on memory (CLAUDE.md), and skill "update-config" for hooks; its `/agents` and `/init` commands are for the user to run. How to write the text is this skill's to decide.

## Writing

1. **Gather before drafting.** Mine the conversation before asking: the purpose and scope, when the text applies, what the agent got wrong or the user corrected, input and output formats, project facts the agent lacked, and conventions to follow. Ask the user only about the gaps, such as edge cases and success criteria. Keep the user's wording where it is valid and unambiguous; otherwise keep its intent and say what you corrected. Write from real runs and artifacts (corrections, runbooks, schemas, review comments, fix history, transcripts, and the current documentation of a library or API), not from general knowledge, which produces "follow best practices" filler and stale flags, and add no step, command, or rule the sources did not give you, since an invented procedure is followed as if it were authoritative. When the text will be reused and no failures are recorded, run the task once with an agent that lacks it: those failures are what the text must fix.
2. **Choose the container** from "Where guidance belongs", unless the kind is already given. For a skill, continue with "Creating" in skill "skills-best-practices"; for a hook, the harness reference is enough; otherwise read the section for that kind under "By kind".
3. **Draft** toward what the agent should do differently, structured by how the text will be used ([Body patterns](references/patterns.md): a decision table for routing, a template for output, examples for style, a checklist for gated steps), and following "What earns a place" and "Wording" below.
4. **Read it cold, then check it by execution**, as in "Auditing" and "Verify".

### What earns a place

Include only what the agent would get wrong without it: conventions the code does not show, non-obvious procedures, the exact tool to use, traps. Leave out what the code, configuration, or linters already enforce. Exhaustive detail makes the agent follow instructions that do not apply and hunt for the ones that do; when unsure whether a sentence, or the whole text, earns its place, run with and without it. The most valuable lines are usually gotchas, concrete corrections to mistakes the agent will otherwise make (soft-deleted rows that need a filter, one identifier with three names, a health endpoint that lies). State each once, not again beside a step that already encodes it, and whenever you correct the agent in real use, add the correction where the next run will load it.

Teach the class of task rather than the answer to one instance, since the text will meet cases you never see; specifics belong in templates, constraints, and gotchas. State a rule's condition as the purpose the rule protects, not as the proxies that signal it today, which go stale as the code changes and get matched by the letter. Add a case to such a rule only where the agent would decide it wrongly from the purpose, and mark it as an example, not the boundary. Routing text is the exception, since triggering depends on its specific phrasings. Explain why, because a reason covers cases you did not foresee and a bare directive does not. Keep exact commands, fixed output formats, and "do not modify" for places where variation breaks things, with a one-clause reason even there; ALL-CAPS MUST or NEVER marks a missing reason.

### Wording

Two instructions that conflict, or only seem to, make the agent pick one arbitrarily, oscillate, or spend its effort reconciling them, so every case should have exactly one reading.

- Resolve apparent conflicts while writing. Most are true statements about different regimes: name the variable that decides between them and write one conditioned rule instead of both. Check across files too, since an instructions file, a rule, and a skill that load together and disagree are one contradiction.
- Use one term per concept, and one default with each alternative gated on the case that selects it. State only the current method, never a time-relative instruction ("before August use the old API"); collapse the old method under a deprecated heading.
- When the action depends on several factors, write a table or tree of condition → action, with mutually exclusive branches, the default first, and each leaf pointing at the step or file that handles it. When the factors are checked one after another, write a tree in that order with one question per step, not a table with one row per full path: the tree shows which fact to check next, which smaller models work out less reliably from full-path rows, and it takes about half the space.
- Address the agent in the imperative with the condition first ("If the migration fails, roll back first"), so it knows whether a line applies before it acts on it.
- Say what to do. When a "do not" is needed, give the alternative beside it.
- Write full sentences outside tables; fragments and arrow chains drop the "because", "unless", and "only when" that bound a rule.
- When the agent must use one particular tool, command, file, or field, name it exactly; when a line applies to a kind of thing, describe the kind, not its current members. Refer to a skill as skill "name", never by path, which differs per machine, or by slash command, which means "invoke", not "consult".
- When the target is easier to see than to describe, show two or three short real examples that differ in what should vary; the agent copies an example's specifics.
- Put what every run needs first and rare cases last, each behind the condition that calls for it.

## Editing

1. **Find what is wrong before changing anything.** The text loads, or work is delegated, for the wrong tasks → the description or other routing text; the agent does the wrong thing → an ambiguous, missing, misleading, or contradicted instruction; runs are slow or wasteful → bloat or instructions that do not apply; advice is out of date → conventions the code has moved past. When the user asks only to make the text better, audit it as in "Auditing" and work from the findings. Treat edits another agent proposed or made as claims: work out the case each likely addresses, check what it asserts against the code or source the text describes and against this guidance, and fix that case as in step 3, whatever the proposed diff says. Outside routing text, a review finding that asks for more cases is real only if an agent following the stated purpose would decide one of them wrongly.
2. **Keep the old version as the baseline**, in git or as a copy.
3. **Fix the class with the smallest change that does it.** Encode the general rule that would have prevented the failure, since a patch for one case costs every other case. Remove or rewrite before adding, resolve any contradiction the change creates, and keep the wording and structure that already work. When the text has grown by patches, or edits stop helping, restructure or reframe it rather than adding more. For a body grown into a long list of rules, suggest the user run skill "conceptual-compression" (it is user-invoked; it rewrites rules as the fewer general statements they follow from and checks that every case is still decided the same way); keep routing descriptions out of it, because triggering depends on the specific phrasings compression removes.
4. **Re-check what failed and what worked**: run the failing case again as in "Verify", and offer to re-run a few that passed before against the baseline.

## Where guidance belongs

| The guidance should apply… | Container |
|---|---|
| On demand, when a task matches | Skill (default) |
| Every turn of every session | Always-applied rule or instructions file (AGENTS.md, CLAUDE.md) |
| With matching files, a few lines | Path-scoped rule |
| With matching files, more than a few lines or needing references or scripts | Skill scoped to those paths |
| As a delegated role with its own context | Subagent |
| As a deterministic action on an agent event | Hook |

Give each line one container: the one that loads for the fewest tasks while still loading for every task the line applies to. Text is discovered progressively, a container read only when the harness loads it or text already loaded leads there, so trace that path for each such task. A copy of a fact owned elsewhere drifts when its owner changes: point to the owner, and copy only what the agent would get wrong by having to look it up. No harness loads README.md: it is for people, and may repeat what the instructions file holds.

A skill loads into the caller's context and shares everything it knows; a subagent starts fresh and returns only its report. Choose a subagent when a clean context, a different model, or restricted tools is the point, and a skill when the work needs the conversation. Text is followed most of the time, not every time: when a rule must hold on every run, enforce it with code, a hook, or a permission rule and keep at most a pointer in the text.

## By kind

Whatever decides when text is loaded or delegated to (a description, a rule's globs) is routing text. Write a description as a skill description is written: the capability, then when to use it in the user's terms, including indirect cases, and the boundary with competing agents or skills in one clause.

**Subagent definitions and system prompts.**
- The caller reads the description when deciding to delegate. Beyond what the subagent does and when, it tells the caller what to do: that the subagent cannot see the conversation and which brief to send, whether it edits files, and whether to wait for it or run it in the background, and when. State its model and effort when cost should shape that choice.
- The body, like any system prompt, is all a fresh context knows. In order: the role and what its product is; its inputs, naming the brief's fields, treated as evidence rather than ground truth; how far it may explore beyond what it is given (an advisor reads only named files); what it may change; its rules; and an output contract, a fixed structure the caller can act on, with a length cap and no preamble.
- Set the model and write access explicitly in the harness's fields; omitted, they fall back to the default model and full write access.

**Instructions files and rules.** An always-applied file or rule is read by every task every turn, so its bar is the highest: the commands to build and test, conventions the code does not show, traps, and pointers to where details live. A file that one process reads on each of its runs, such as REVIEW.md for automated code review, meets the same bar measured against that process's runs. Give the project's instructions file one standing line: an agent that works out a non-obvious procedure or trap (testing against another library version, a cache that must be cleared) writes it down briefly, in that same task, where its topic lives: the doc, skill, or path-scoped rule that owns it, linked from the instructions file if nothing else leads there, or else the instructions file itself. Only a line that is always loaded reaches that task, which is ordinary work and loads no authoring guidance. A generated first draft, such as one from `/init`, mostly needs lines removed. A path-scoped or description-routed rule loads only when its globs or description match; keep its body to what applies whenever it loads.

**Briefs and prompts for another agent.** The recipient of a brief (some agent definitions call it a context packet) knows only what you send, beyond its own definition and any instructions files its harness loads: the goal, what you have ruled out, the files or sources to read, the constraints, the scope it may change, and the output you want back. For an independent judgment, send the evidence and not your conclusion or the answer you expect, since a brief that carries your view gets your view back; include a tentative pick only when the recipient's definition asks for one and tells it to discount it. Report a failed attempt as what was tried, the error it produced, and why it failed, not the draft that failed, so the recipient does not inherit its approach. A handoff passes on unfinished work, so it also carries the user's intent and goals; what is already verified and how; next steps and open decisions; and the state of each pull request, separating exploratory work from what the user explicitly decided. When there is more than one pull request, also tell the user as you deliver the handoff.

## Auditing

Read the text as its recipient would, cold: the routing text first, then the body, then linked files only where the body sends you. Report as a finding anything the agent would have to guess at (an undefined term, an unstated condition, a prohibition with no alternative, a rule with no reason), a contradiction within the text or with a file that loads beside it, a line that patches a single case, a rule outside routing text conditioned on the proxies that signal its purpose rather than on the purpose itself (the fix is to state the purpose), a line in the wrong container under "Where guidance belongs", a mistake its history (git log, prior corrections) records that it still leaves open, and anything that fails "What earns a place", whose fix is to cut it. Ask in particular whether the routing text brings realistic, indirect requests here and keeps away near-misses that share its keywords. Put the findings most likely to make the agent act wrongly first, then offer to verify the fixes by execution.

## Verify

Rereading cannot show what an agent does with the text, so run it on realistic tasks in fresh contexts, with and without the text or against the previous version, and compare the results with what you meant. One fresh agent on one task is the default check and needs no permission; it catches gross failures but cannot separate a small change from run-to-run variance. Measured comparisons (several cases, baselines, repeated runs, saved eval files) cost real time and tokens, so offer them and run them only when the user opts in. Show the user the results before revising on your own judgment.

| Kind | How to verify |
|---|---|
| Skill | Use the trigger and output evals in skill "skills-best-practices" |
| Subagent | Give it a realistic brief and check that its reply follows the output contract. Then run tasks in a fresh session where it is available, and check that the caller delegates when it should and that the brief it sends is enough; skill trigger evals do not measure delegation |
| System prompt | Run it on realistic inputs and check its replies against its rules and output contract |
| Instructions file or rule | Run a few ordinary tasks (for a file one process reads, that process's runs) in fresh sessions and read the transcripts for instructions followed, ignored, or misapplied |
| Brief or prompt | Send it to a fresh agent; anything it asks about or guesses at is missing from the brief. A one-off brief is checked by the reply to the real send |

For a measured comparison, use the output-eval method in skill "skills-best-practices" with the text under test in place of the skill, on the model that will read the text: a subagent body on the model its definition sets, a system prompt on the model its deployment uses, and text read by whatever model the user runs (skills, instructions files, rules, delegation decisions, briefs to an unpinned agent) per the eval-model rule in skill "skills-best-practices".
