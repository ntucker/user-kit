# Project setup

Run once, when a new project starts working on this repository. The coordinator follows these
steps; workers don't. Skip a step marked "Claude project only" in a Cursor project.

## 1. Learn the project

Ask the person for anything you cannot find in the project's settings:

- Goal, in one line (it becomes the post-push review `goals`).
- Scope: what is in the goal. Other work on the repository becomes a GitHub issue ("Follow-ups").
  Fixes in the upstream repositories `PROJECTS.md` lists are in scope when the repository needs
  them ("Upstream fixes", in the worker's part). Ask the person to attach any of them the project lacks.
- If `PROJECTS.md` gives a PR preview: whether the cloud environment's network reaches that site, which
  the autoland review opens. If not, ask them to allow it.

## 2. Point every agent at `PROJECTS.md` (Claude project only)

Give the person this text to paste in Project settings, General, "What do you want to work on?", with the repository
`PROJECTS.md` names in place of `{owner}/{repo}` and their goal in place of `{goal}`:

> The project chat and each thread it starts, before working on {owner}/{repo}: print your part of its
> process and follow it. Your role is `coordinator` (the project chat) or `worker` (a thread). In a checkout, run
> `git fetch -q origin +main:refs/remotes/origin/main && git show origin/main:.agents/projects/read.py | python3 - <role> claude`
> (`python` on Windows). If the fetch fails, retry, or stop and report it. If it works but you get an error or no
> output, read all of `git show origin/main:PROJECTS.md`. Without a checkout, read the whole process:
> `curl -fsSL https://raw.githubusercontent.com/{owner}/{repo}/main/PROJECTS.md`. Agents editing an
> upstream repository also read its `PROJECTS.md`, if it has one, and follow it for that work
> only. This project's instructions win where they differ. Project goal: {goal}.

Do not copy `PROJECTS.md` into instructions or memory: copies go stale.

## 3. Seed project memory

"Roles and models" in `PROJECTS.md` says where project memory is in a Cursor project. One file per
subject, only what `PROJECTS.md` and the repo don't say:

- `project-scope`: the goal and what's in and out of scope.
- Any worker cap or budget the person sets.
- Add a fact to project memory in the turn you learn it. Shared process rules go where
  "Keeping the process current" says; history and "why" stay in memory.

## 4. Check the plugins (Claude project only)

Workers rely on the factory plugin, the user-kit plugin it depends on ("Roles and models"), and
user-kit's web pack. Confirm they load: the `factory:post-push-review` workflow here, and the `queue`
tool and the `user-kit-web:` skills in a worker you start (neither loads in the project chat). If
`enabledPlugins` in the worker's `~/.claude/settings.json` turns the web pack off, confirm instead that
no `user-kit-web:` skill loads; if one does, a copy under another id is still on, so ask the person to
turn that id off in the setup script too. The repository's `enabledPlugins` has no effect in cloud
workers.

If something is missing, ask the person to add these lines to the cloud environment's setup script,
without the `user-kit-web` line if that pack is turned off, since installing turns it back on. They
replace any line that adds the user-kit marketplace or installs `user-kit@user-kit` or
`work-queue@user-kit` (installing factory installs user-kit too):

```sh
claude plugin marketplace add ntucker/user-kit
claude plugin install factory@user-kit --scope user
claude plugin install user-kit-web@user-kit --scope user
```

## 5. Work queue (Claude project only)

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

Once a container is built fresh with it, confirm that a worker's `queue` tool description names that
file.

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

In a Cursor project, a schedule ends a week after it is made, even if it ran. So there, run this task
twice a week, and begin the prompt of every scheduled task with "First remove this schedule and make
it again, with the same timing and this whole prompt."

## 7. Limited resources

Skip this until `PROJECTS.md` names a resource computer; when it later names one, do it then. Read
[Limited resources](limited-resources.md), check in a session on that computer that `computer status`
answers there (if not, the README of `factory` in `ntucker/user-kit` says how to set it up, and the person
approves the numbers), and create an hourly scheduled task with this prompt, which in a Cursor project
begins as "Template updates" says:

> Do "When one stalls" in `.agents/projects/limited-resources.md` on `main` of this project's
> repository. If there was nothing to do, end with no message.
