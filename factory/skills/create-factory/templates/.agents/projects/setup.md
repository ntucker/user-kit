# Project setup

Run once, when a new Claude project starts working on this repository. The coordinator follows these
steps; workers don't. If the coordinator can't read this repository, a thread it starts does the steps and
sends it what only the coordinator can do.

## 1. Learn the project

Ask the person for anything you cannot find in the project's settings:

- Goal, in one line (it becomes the post-push review `goals`).
- Scope: what is in the goal. Other work on the repository becomes a GitHub issue ("Follow-ups").
  Fixes in the upstream repositories `PROJECTS.md` lists are in scope when the repository needs
  them ("Upstream fixes"). Ask the person to attach any of them the project lacks.

If work will run on the person's computer, ask them to keep the Claude desktop app open there, with "Keep
computer awake for Claude Code" set to "While Remote Control is on" (Settings, Claude Code).

## 2. Point every agent at `PROJECTS.md`

Save this text as the project's instructions, or have the person paste it in Project settings, General,
Project instructions. `{owner}/{repo}` is the repository `PROJECTS.md` names, and `{goal}` the goal from
step 1:

> Every agent working on {owner}/{repo}, at the start of its task: read `PROJECTS.md` from `main`
> (`curl -fsSL https://raw.githubusercontent.com/{owner}/{repo}/main/PROJECTS.md`, or in a checkout
> `git fetch origin main && git show FETCH_HEAD:PROJECTS.md`) and follow it. Agents editing an
> upstream repository also read its `PROJECTS.md`, if it has one, and follow it for that work
> only. This project's instructions win where they differ. Project goal: {goal}.

For a private repository, leave out the `curl` command and "or in a checkout": that address answers 404.

Do not copy `PROJECTS.md` into instructions or memory: copies go stale.

## 3. Seed project memory

One file per subject, only what `PROJECTS.md` and the repo don't say:

- `project-scope`: the goal and what's in and out of scope.
- Any worker cap or token budget the person sets.
- Add a fact to project memory in the turn you learn it. Shared process rules go where
  "Keeping the process current" says; history and "why" stay in memory.

## 4. Check the cloud environment

Start a worker to check, since the project chat doesn't load all of this:

- `claude plugin list` shows `factory`, `user-kit` and each skill pack `PROJECTS.md` names as `@synced` and
  loaded. Those copies come from the person's claude.ai account.
- It shows no other `user-kit-` pack loaded, and no `@user-kit` copy: the environment's setup script installs
  those, and they replace the account's copies and go out of date.
- The `queue` tool's description names `/mnt/project-files/work-queue/work-queue.json`.
- The network reaches every website `PROJECTS.md` on `main` names, and the PR preview's site if there is one.
  An error page from the site itself counts as reached. A wildcard counts if the environment lists it or allows
  every website: see `get_environment`, or ask the person.

Two problems are the person's to fix, at claude.ai/customize/plugins. Then check in a new worker:

- A plugin has no `@synced` copy: they add it as "Before you start" in
  `docs/contributing-with-claude.md` says.
- The `queue` tool names another file, though factory has no `@user-kit` copy and the worker's settings don't
  name that file: the `@synced` copy is probably out of date. They select Check for updates for the
  marketplace, and turn on Sync automatically.

For anything else, or if the queue file is still wrong after the update, do step 5.

## 5. Fix the cloud environment

Only when step 4 or `PROJECTS.md` sends you here. If you are a worker, make the change yourself. The
coordinator starts a worker for it, and attaches the person's message that asked for the setup or the work,
because the environment tools are only for what the person asked.

1. Ask the person whether another project uses this environment, since it gets the change too. Make a new
   environment instead if one needs a different set of packs or must not reach the added websites, or if this
   is the Default environment.
2. Collect the blocked websites, one that only your PR lists included. A new environment also needs all of
   step 4's, and whatever else this project uses of the current one: websites, variables, network secrets.
3. For a plugin or queue problem, or a new environment, also change the setup script that `get_environment`
   shows, once every plugin the project needs has its `@synced` copy. Then run it once in the worker.
   - Remove what installs user-kit's plugins, sets the queue's `file`, or turns off a pack `PROJECTS.md` names.
   - Move the queue's other options to `factory@synced`.
   - Add the block below at the end, with every other `user-kit-` pack on the person's account in `off`. The
     repository's own `enabledPlugins` has no effect in cloud workers.
   - Keep everything else.
4. Propose it all at once with `update_environment` or `create_environment`, and say what each website is for.
   In Project settings, Environment, the person selects a new environment and adds what you can't: a
   wildcard, a secret, a variable whose value you don't know. Without the tools, give the person the finished
   change to make there.
5. Once the person has done their part, do step 4's check again in a new worker, with every website from 2
   too.

```sh
mkdir -p ~/.claude && python3 - <<'PY'
import json, os
off = ['<pack>']
p = os.path.expanduser('~/.claude/settings.json')
s = json.load(open(p)) if os.path.exists(p) else {}
for pack in off:
    for copy in ('user-kit', 'synced'):
        s.setdefault('enabledPlugins', {})[f'{pack}@{copy}'] = False
json.dump(s, open(p, 'w'), indent=2)
PY
```

## 6. Template updates

These process files came from a template that keeps improving. Create a weekly scheduled task with
this prompt:

> Clone the template of this repository's process files:
> `git clone -q --depth 1 --filter=blob:none --no-checkout --branch main https://github.com/ntucker/user-kit <a new scratch folder>`.
> For each `.agents/projects/template-version*` on `main` of this project's repository, compare its
> content with `git -C <that folder> rev-parse HEAD:factory/skills/create-factory/<set>`, where `<set>`
> is `templates` for `template-version` and `kinds/<kind>` for `template-version-<kind>`. If all are
> equal, or an open PR or queue item already carries the update, end with no message. Otherwise
> start a worker to update the process with skill "create-factory".

## 7. Limited resources

Skip this until `PROJECTS.md` names a resource computer; when it later names one, do it then. Ask what
step 1 asks about the Claude app, unless you have for this computer. Read
[Limited resources](limited-resources.md), check in a session on that computer that `computer status`
answers there (if not, the README of `factory` in `ntucker/user-kit` says how to set it up, and the person
approves the numbers), and, unless there is one, create an hourly scheduled task with this prompt:

> Do "When one stalls" in `.agents/projects/limited-resources.md` on `main` of this project's
> repository. If there was nothing to do, end with no message.
