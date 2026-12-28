# create-factory evals

- `evals.json`, `specifications`: the person's own decisions, each with the case or check that holds it. Keep every one held when the skill or a case changes.
- `evals.json`: ten cases, the wrapper each prompt gets, how the two arms differ, and what is judged in every case that sets a repository up (2 to 8 and 10). Cases 1 to 6 and 10 are apps (6 gives a full spec, 10 chooses iOS), 7 is a backend, 8 adds the process to a repository that has none, 9 updates one from a newer template.
- `files/setup-run.sh`, `files/gh-shim.sh`: one workspace per run, with stand-ins for GitHub and for user-kit, so creating a repository is harmless and logged and the update case has a template change to merge.
- `files/grade.py`: one mechanical check per choice the skill states. `--kind other` checks only the process and the two files every factory has. Its checks are patterns fitted to how runs have written things, so read the evidence beside a FAIL before counting it.
- `trigger_queries.json`: 30 requests labeled with whether the skill should load.

Run as skill "skills-best-practices" describes ([Output-quality evals], [Trigger accuracy]). `status` in `evals.json` says which cases have run.
