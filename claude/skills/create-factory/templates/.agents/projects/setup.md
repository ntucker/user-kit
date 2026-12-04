# Project setup

Run once, when a new Claude project starts working on this repository. The coordinator follows these
steps; workers don't.

## 1. Learn the project

Ask the person for anything you cannot find in the project's settings:

- Goal, in one line (it becomes the post-push review `goals`).
- Scope: what is in the goal. Other work on the repository becomes a GitHub issue ("Follow-ups").
  Fixes in the upstream repositories `PROJECTS.md` lists are in scope when the repository needs
  them ("Upstream fixes"). Ask the person to attach any of them the project lacks.

## 2. Point every agent at `PROJECTS.md`

Give the person this text to paste in Project settings, Instructions, with the repository
`PROJECTS.md` names in place of `{owner}/{repo}` and their goal in place of `{goal}`:

> Every agent working on {owner}/{repo}, at the start of its task: read `PROJECTS.md` from `main`
> (`curl -fsSL https://raw.githubusercontent.com/{owner}/{repo}/main/PROJECTS.md`, or in a checkout
> `git fetch origin main && git show FETCH_HEAD:PROJECTS.md`) and follow it. Agents editing an
> upstream repository also read its `PROJECTS.md`, if it has one, and follow it for that work
> only. This project's instructions win where they differ. Project goal: {goal}.

Do not copy `PROJECTS.md` into instructions or memory: copies go stale.

## 3. Seed project memory

One file per subject, only what `PROJECTS.md` and the repo don't say:

- `project-scope`: the goal and what's in and out of scope.
- Add a fact to project memory in the turn you learn it. Shared process rules go where
  "Keeping the process current" says; history and "why" stay in memory.

## 4. Check user-kit

Workers rely on user-kit's skills and workflows ("Roles and models") and its `work-queue` mod.
Confirm they load, for example the `post-push-review` workflow. If they don't, ask the person to add
these lines to the cloud environment's setup script:

```sh
claude plugin marketplace add ntucker/user-kit
claude plugin install user-kit@user-kit --scope user
claude plugin install work-queue@user-kit --scope user
```

If `PROJECTS.md` gives a PR preview, the environment's network must also reach that site, which the
autoland review opens.

## 5. Work queue

The `queue` tool reads `work-queue.json` from the current directory unless its `file` option is set,
and options come only from user settings. Ask the person to add this to the cloud environment's
setup script (the key is the plugin id: `work-queue@user-kit` from the install above,
`work-queue@synced` when synced from their account):

```sh
mkdir -p ~/.claude && python3 - <<'PY'
import json, os
p = os.path.expanduser('~/.claude/settings.json')
s = json.load(open(p)) if os.path.exists(p) else {}
for plugin in ('work-queue@user-kit', 'work-queue@synced'):
    q = s.setdefault('pluginConfigs', {}).setdefault(plugin, {})
    q.setdefault('options', {})['file'] = '/mnt/project-files/work-queue/work-queue.json'
json.dump(s, open(p, 'w'), indent=2)
PY
```

Save any worker cap or budget the person sets to project memory.

## 6. Template updates

These process files came from a template that keeps improving. Create a weekly scheduled task with
this prompt, replacing any earlier template-update task:

> Compare `.agents/projects/template-version` on `main` of this project's repository with
> `gh api 'repos/ntucker/user-kit/git/trees/main:skills/create-factory?recursive=1' --jq '.tree[] | "\(.path) \(.sha)"'`.
> If every line of the file is in that output, or an open PR or queue item already carries the
> update, end with no message. Otherwise start a worker to update the process with skill
> "create-factory".
