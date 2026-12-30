# Project setup

Run once, when a new Claude project starts working on this repository. The coordinator follows these
steps; workers don't. The exception is a thread that a coordinator without access to this repository starts
for them: it does the steps, and sends the coordinator what only it can do, such as saving the project's
instructions.

## 1. Learn the project

Ask the person for anything you cannot find in the project's settings:

- Goal, in one line (it becomes the post-push review `goals`).
- Scope: what is in the goal. Other work on the repository becomes a GitHub issue ("Follow-ups").
  Fixes in the upstream repositories `PROJECTS.md` lists are in scope when the repository needs
  them ("Upstream fixes"). Ask the person to attach any of them the project lacks.

## 2. Point every agent at `PROJECTS.md`

Save this text as the project's instructions, or give it to the person to paste in Project settings, General, Project instructions, with the repository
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

## 4. Check the plugins and the network

Workers rely on the factory plugin, the user-kit plugin it depends on ("Roles and models"), and the
skill packs `PROJECTS.md` names. They load from the person's claude.ai account, so nothing installs them
in the cloud environment. Confirm them: the `factory:post-push-review` workflow here, and in a worker you
start (these don't load in the project chat):

- Each named pack's skills, `<pack>:<name>`. If `claude plugin list` shows the pack as disabled, the
  environment's setup script turns it off: do step 5.
- The `queue` tool. Its description names `/mnt/project-files/work-queue/work-queue.json`. If it names
  another file, the environment's setup script sets that one: do step 5.
- No skill of another `user-kit-` pack. If there is one, do step 5.
- No `@user-kit` copy of a plugin in `claude plugin list`. The environment's setup script installs those.
  They load instead of the account's copies and can be days older: do step 5.

For a plugin with no `@synced` copy in that list, give the person the steps under "Before you start" in
`docs/contributing-with-claude.md`; plugins installed on their computer don't count. Then check again in
a new worker, since running ones don't get it. If only the workflow is missing, go on: `PROJECTS.md` has a
fallback for it ("PR lifecycle", step 6).

The environment's network must also reach every host under "Websites" in `PROJECTS.md` on `main`, and the site
of the PR preview if there is one, which the autoland review opens. Request each host in the worker. An error
page from the site itself still means that the network reaches it. A wildcard counts as reached if the
environment lists it or allows every website. `get_environment` shows that; without that tool, the person
looks in Project settings, Environment, and their answer counts. For any that isn't reached, do step 5.

Save any worker cap or budget the person sets to project memory.

## 5. Fix the cloud environment

Only when step 4 or `PROJECTS.md` sends you here. Change the script only once `claude plugin list` shows a
`@synced` copy of every plugin the project needs. A pack on the person's account loads in every project. Cloud
workers ignore the repository's `enabledPlugins`, so the environment's setup script turns the pack off. The
worker makes the change; the person only approves it:

1. Ask the person whether another project uses this environment, since it gets the change too. If one
   needs a different set of packs or shouldn't reach the websites you would add, or this is the Default
   environment, make a new environment for this project instead.
2. For a plugin or queue problem, or a new environment, read the script with the `get_environment` tool and
   write the new one. It keeps everything else, and:
   - It installs none of user-kit's plugins.
   - It doesn't set the queue's `file`. The queue's other options are under `factory@synced`, since options
     apply only to the copy that loads.
   - No line in it turns off a pack that `PROJECTS.md` names.
   - It turns off every other `user-kit-` pack on the person's account, with the block below at the end
     and those packs in `off`.
3. Run a changed script once in the worker. Tell the person which blocked websites you add and what each is
   for. Then propose it all at once with `update_environment`, or for a new environment, which needs every
   website from step 4, with `create_environment`. The person selects a new one in Project settings,
   Environment. Both tools take exact host names only, so ask the person to add a wildcard there.
4. When the person has done their part, do step 4's check again in a new worker, with every
   website that you or the person added.

If the worker has no such tools, the person makes the same change in Project settings, Environment: give
them the script and the websites.

The block for the end of the script:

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

Skip this until `PROJECTS.md` names a resource computer; when it later names one, do it then. Read
[Limited resources](limited-resources.md), check in a session on that computer that `computer status`
answers there (if not, the README of `factory` in `ntucker/user-kit` says how to set it up, and the person
approves the numbers), and create an hourly scheduled task with this prompt:

> Do "When one stalls" in `.agents/projects/limited-resources.md` on `main` of this project's
> repository. If there was nothing to do, end with no message.
