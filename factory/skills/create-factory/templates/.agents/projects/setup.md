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

## 4. Check the plugins

Workers rely on the factory plugin, the user-kit plugin it depends on ("Roles and models"), and the
skill packs `PROJECTS.md` names. They load from the person's claude.ai account, so nothing installs them
in the cloud environment. Confirm them: the `factory:post-push-review` workflow here, and in a worker you
start (these don't load in the project chat):

- Each named pack's skills, `<pack>:<name>`.
- The `queue` tool. Its description names `/mnt/project-files/work-queue/work-queue.json`.
- No skill of another `user-kit-` pack. If there is one, do step 5.
- No `@user-kit` copy of a plugin in `claude plugin list`. The environment's setup script installs those.
  They load instead of the account's copies and can be days older. Once the account has the plugins, do
  step 5 for them too.

For a plugin with no `@synced` copy in that list, give the person the steps under "Before you start" in
`docs/contributing-with-claude.md`; plugins installed on their computer don't count. Then check again in
a new worker, since running ones don't get it. If only the workflow is missing, go on: `PROJECTS.md` has a fallback for it ("PR lifecycle", step 6).

If `PROJECTS.md` gives a PR preview, the environment's network must also reach that site, which the
autoland review opens.

Save any worker cap or budget the person sets to project memory.

## 5. Turn other packs off

Only when step 4 found another pack or an `@user-kit` copy. A pack on the person's account loads in every
project. Cloud workers ignore the repository's `enabledPlugins`, so the environment's setup script turns
the pack off. The worker makes the change; the person only approves it:

1. Read the script with the `get_environment` tool. Remove its lines that install or configure user-kit's
   plugins and keep the rest. For another pack, add this at the end, with every pack to turn off in `off`:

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

2. Run the result once in the worker, then propose it with `update_environment`. Every project that uses
   the environment gets the change. So if it is the Default one, or the person says that another project on
   it needs the pack, propose a new environment for this project with `create_environment` instead. The
   person then selects it in Project settings, Environment.
3. Do step 4's check again in a new worker.

If the worker has no such tools, give the person the script to paste in Project settings, Environment.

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
