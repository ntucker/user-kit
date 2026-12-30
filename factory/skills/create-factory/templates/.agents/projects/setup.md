# Project setup

Run once, when a new Claude project starts working on this repository. The coordinator follows these
steps; workers don't. If it can't read this repository, it starts one thread that does them and sends it
what only the coordinator can do, such as saving the project's instructions.

## 1. Learn the project

Ask the person for anything you cannot find in the project's settings:

- Goal, in one line (it becomes the post-push review `goals`).
- Scope: what is in the goal. Other work on the repository becomes a GitHub issue ("Follow-ups").
  Fixes in the upstream repositories `PROJECTS.md` lists are in scope when the repository needs
  them ("Upstream fixes"). Ask the person to attach any of them the project lacks.

Check that the newest check runs on `main` started. When GitHub started none of their jobs, a failed job's
annotation says why. For a payment or a spending limit, ask the person to fix it in
[GitHub billing](https://github.com/settings/billing): until then no required check can pass.

## 2. Point every agent at `PROJECTS.md`

Save this text as the project's instructions, or give it to the person to paste in Project settings, General, "What do you want to work on?", with the repository
`PROJECTS.md` names in place of `{owner}/{repo}` and their goal in place of `{goal}`:

> Every agent working on {owner}/{repo}, at the start of its task: read `PROJECTS.md` from `main`
> (`curl -fsSL https://raw.githubusercontent.com/{owner}/{repo}/main/PROJECTS.md`, or in a checkout
> `git fetch origin main && git show FETCH_HEAD:PROJECTS.md`) and follow it. Agents editing an
> upstream repository also read its `PROJECTS.md`, if it has one, and follow it for that work
> only. This project's instructions win where they differ. Project goal: {goal}.

For a private repository, leave out the `curl` command and the words "or in a checkout": without a sign-in,
that address answers 404.

Do not copy `PROJECTS.md` into instructions or memory: copies go stale.

## 3. Seed project memory

One file per subject, only what `PROJECTS.md` and the repo don't say:

- `project-scope`: the goal and what's in and out of scope.
- Add a fact to project memory in the turn you learn it. Shared process rules go where
  "Keeping the process current" says; history and "why" stay in memory.

## 4. Check the plugins

Workers rely on the factory plugin, the user-kit plugin it depends on ("Roles and models"), and
user-kit's web pack. Confirm they load: the `factory:post-push-review` workflow here, and the `queue`
tool and the `user-kit-web:` skills in a worker you start (neither loads in the project chat). If
`enabledPlugins` in the worker's `~/.claude/settings.json` turns the web pack off, confirm instead that
no `user-kit-web:` skill loads; if one does, a copy under another id is still on, so ask the person to
turn that id off in the setup script too. The repository's `enabledPlugins` has no effect in cloud
workers.

If something is missing, run `claude plugin list` in that worker, look for both copies of each plugin,
and after a fix check again in a new worker, since running ones don't get it:

- `factory@synced`, from the person's claude.ai account. Without it the `queue` tool and skill
  `factory:create-factory` don't load, even with `factory@user-kit` enabled. Give the person the steps
  under "Before you start" in `docs/contributing-with-claude.md`; plugins installed on their computer
  don't count. A synced copy not loaded because the `@user-kit` one takes precedence is fine.
- `factory@user-kit`, from the cloud environment's setup script.

If the setup script's copy is missing, ask the person to add these lines to that script,
without the `user-kit-web` line if that pack is turned off, since installing turns it back on. They
replace any line that adds the user-kit marketplace or installs `user-kit@user-kit` or
`work-queue@user-kit` (installing factory installs user-kit too):

```sh
claude plugin marketplace add ntucker/user-kit
claude plugin install factory@user-kit --scope user
claude plugin install user-kit-web@user-kit --scope user
```

If only the `factory:post-push-review` workflow is missing, go on: `PROJECTS.md` has a fallback for it
("PR lifecycle", step 6).

If `PROJECTS.md` gives a PR preview, the environment's network must also reach that site, which the
autoland review opens.

## 5. Work queue

The `queue` tool reads `work-queue.json` from the current directory unless its `file` option is set,
and options come only from user settings. Ask the person to add this to the cloud environment's
setup script, replacing any block that writes `work-queue@` keys (the key is the plugin id:
`factory@user-kit` from the install above, `factory@synced` when synced from their account):

```sh
mkdir -p ~/.claude && python3 - <<'PY'
import json, os
p = os.path.expanduser('~/.claude/settings.json')
s = json.load(open(p)) if os.path.exists(p) else {}
for plugin in ('factory@user-kit', 'factory@synced'):
    q = s.setdefault('pluginConfigs', {}).setdefault(plugin, {})
    q.setdefault('options', {})['file'] = '/mnt/project-files/work-queue/work-queue.json'
json.dump(s, open(p, 'w'), indent=2)
PY
```

Have a worker create the folder: `mkdir -p /mnt/project-files/work-queue`.

Once a container is built fresh with it, confirm that a worker's `queue` tool description names that
file.

Save any worker cap or budget the person sets to project memory.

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

Skip this until `PROJECTS.md` names a resource computer; when it later names one, do it then. Read
[Limited resources](limited-resources.md), check in a session on that computer that `computer status`
answers there (if not, the README of `factory` in `ntucker/user-kit` says how to set it up, and the person
approves the numbers), and create an hourly scheduled task with this prompt:

> Do "When one stalls" in `.agents/projects/limited-resources.md` on `main` of this project's
> repository. If there was nothing to do, end with no message.
