# By kind

Read the section for the text you are writing; instructions files and rules are in the skill body. For file formats, fields, and locations, use the harness's own authoring tools: in Cursor, skill "create-subagent", skill "create-rule", and skill "create-hook"; in Claude Code, its documentation on subagents and memory (CLAUDE.md), and skill "update-config" for hooks.

## Routing text

Whatever decides when text is loaded or delegated to (a description, a rule's globs) is routing text. Write a description as a skill description is written: the capability, then when to use it in the user's terms, including indirect cases, and the boundary with competing agents or skills in one clause. Routing text is the exception to stating purposes over cases: triggering depends on its specific phrasings.

## Subagent definitions and system prompts

- The caller reads the description when deciding to delegate. Beyond what the subagent does and when, it tells the caller that the subagent cannot see the conversation and which brief to send, whether it edits files, and whether to wait for it or run it in the background. State its model and effort when cost should shape that choice.
- The body, like any system prompt, is all a fresh context knows. In order: the role and what it produces; its inputs, naming the brief's fields, treated as evidence rather than ground truth; how far it may explore beyond what it is given; what it may change; its rules; and an output contract the caller can act on, with a length cap and no preamble.
- Set the model and write access explicitly in the harness's fields; omitted, they fall back to the default model and full write access.

## Briefs and prompts for another agent

The recipient knows only what you send, beyond its own definition and the instructions files its harness loads: the goal, what you have ruled out, the files or sources to read, the constraints, the scope it may change, and the output you want back.

- For an independent judgment, send the evidence, not your conclusion or the answer you expect; a brief that carries your view gets your view back. Include a tentative pick only when the recipient's definition asks for one and tells it to discount it.
- Report a failed attempt as what was tried, the error, and why it failed, not the draft that failed, so the recipient does not inherit its approach.
- A handoff passes on unfinished work, so it also carries the user's intent; what is verified and how; next steps and open decisions; and the state of each pull request, separating exploratory work from what the user decided. When there is more than one pull request, also tell the user as you deliver it.
