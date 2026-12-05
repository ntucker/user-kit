# Body patterns

Reusable shapes for instructions an agent follows: skill bodies, subagent prompts, rules, and briefs. Pick the one that matches how the task fails without guidance; most texts use two or three.

In any shape: name the exact tool, command, file, or field when only that one works, and describe the kind when a line covers a kind; refer to a skill as skill "name". Put what every run needs first and rare cases last, behind their condition.

## Decision table (routing)

Condition → action, branches mutually exclusive, default first, each leaf pointing at the step or reference that handles it:

```markdown
| Situation | Do |
|---|---|
| Creating new content | Follow "Creation" below |
| Editing existing content | Follow "Editing" below; read [Edit rules](references/editing.md) first |
```

When the factors are checked one after another, a tree in that order, one question per step. It shows which fact to establish next, which smaller models work out less reliably from a table with one row per full path, and it takes about half the space:

```markdown
- What kind of check failed?
  - by default → Ask the user
  - lint → Run the autofix command
  - test: What caused it?
    - by default → Ask the user
    - flaky → Rerun once
    - regression: Who owns the failing area?
      - by default → Report to the owner
      - this PR's author → Fix the code
```

## Template (output format)

Agents pattern-match structures better than they follow prose descriptions of format. Inline when short; in a separate file (a skill's `assets/`) when long or only sometimes needed.

```markdown
Use this structure, adapting sections to the analysis:
# [Title]
## Summary        — one paragraph
## Findings       — bullets with supporting data
## Recommendations — numbered, actionable
```

## Examples (input → output)

When quality depends on seeing the target, show two or three short real pairs that differ in what should vary, rather than describing the style; the agent copies an example's specifics.

```markdown
Input: Added user authentication with JWT tokens
Output: feat(auth): implement JWT-based authentication
```

## Checklist (gated sequence)

When steps have dependencies or validation gates, an explicit list keeps the agent from skipping.

```markdown
- [ ] Analyze the form: `python3 <skill-dir>/scripts/analyze.py in.pdf > fields.json`
- [ ] Map fields in `values.json`
- [ ] Validate: `python3 <skill-dir>/scripts/validate.py fields.json values.json`
- [ ] Fill and verify output
```

## Validation loop

Do the work, run a validator (script or reference checklist), fix, repeat until it passes. For batch or destructive operations, validate a structured plan against a source of truth before executing it.

## Deprecated information

Current method first; legacy collapsed so it costs nothing unless needed:

```markdown
## Old patterns
<details><summary>Legacy v1 API</summary>…</details>
```
