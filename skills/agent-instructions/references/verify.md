# Verify

Rereading cannot show what an agent does with the text, so run it on realistic tasks in fresh contexts, with and without the text or against the previous version, and compare the results with what you meant. One fresh agent on one task is the default check and needs no permission; it catches gross failures but cannot separate a small change from run-to-run variance. Measured comparisons (several cases, baselines, repeated runs, saved eval files) cost real time and tokens, so offer them and run them only when the user opts in. Show the user the results before revising on your own judgment.

| Kind | How to verify |
|---|---|
| Skill | Use the trigger and output evals in skill "skills-best-practices" |
| Subagent | Give it a realistic brief and check that its reply follows the output contract. Then run tasks in a fresh session where it is available, and check that the caller delegates when it should and that the brief it sends is enough; skill trigger evals do not measure delegation |
| System prompt | Run it on realistic inputs and check its replies against its rules and output contract |
| Instructions file or rule | Run a few ordinary tasks (for a file one process reads, that process's runs) in fresh sessions and read the transcripts for instructions followed, ignored, or misapplied |
| Brief or prompt | Send it to a fresh agent; anything it asks about or guesses at is missing from the brief. A one-off brief is checked by the reply to the real send |

For a measured comparison, use the output-eval method in skill "skills-best-practices" with the text under test in place of the skill, on the model that will read the text: a subagent body on the model its definition sets, a system prompt on the model its deployment uses, and text read by whatever model the user runs (skills, instructions files, rules, delegation decisions, briefs to an unpinned agent) per the eval-model rule in skill "skills-best-practices".
