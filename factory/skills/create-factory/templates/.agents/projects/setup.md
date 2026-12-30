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
skill packs `PROJECTS.md` names. Confirm they load: the `factory:post-push-review` workflow here, and the
`queue` tool and each named pack's skills (`<pack>:<name>`) in a worker you start (neither loads in the
project chat). Confirm there too that no other `user-kit-` pack's skills load: a pack on the person's
account is on in every project until the environment's setup script turns it off (step 5). The
repository's `enabledPlugins` has no effect in cloud workers.

The setup script applies to every project that uses the environment. Before you change it here or in
step 5, ask the person whether another project on it needs other packs. If one does, have them first give
this project an environment of its own, in Project settings, Environment.

If something is missing, run `claude plugin list` in that worker, look for both copies of each plugin,
and after a fix check again in a new worker, since running ones don't get it:

- The `@synced` copy, from the person's claude.ai account. If the `queue` tool or skill
  `factory:create-factory` is missing, look for this copy of `factory` first, whether or not
  `factory@user-kit` is enabled. If a plugin has no such copy, give the person the steps under
  "Before you start" in `docs/contributing-with-claude.md`; plugins installed on their computer
  don't count. A synced copy not loaded because the `@user-kit` one takes precedence is fine.
- The `@user-kit` copy, from the cloud environment's setup script.

If an `@user-kit` copy is missing, ask the person to add these lines to that script, with one last line
for each pack `PROJECTS.md` names. They replace any line that adds the user-kit marketplace or installs
`user-kit@user-kit`, `work-queue@user-kit` or another pack (installing factory installs user-kit too):

```sh
claude plugin marketplace add ntucker/user-kit
claude plugin install factory@user-kit --scope user
claude plugin install {pack}@user-kit --scope user
```

If only the `factory:post-push-review` workflow is missing, go on: `PROJECTS.md` has a fallback for it
("PR lifecycle", step 6).

If `PROJECTS.md` gives a PR preview, the environment's network must also reach that site, which the
autoland review opens.

## 5. Work queue and other packs

The `queue` tool reads `work-queue.json` from the current directory unless its `file` option is set,
and options come only from user settings. A pack is turned off there too. Ask the person to add this to
the cloud environment's setup script, after the lines from step 4. It replaces only older lines that
set the queue's `file` (also under a `work-queue@` key) or turn a `user-kit-` pack on or off; keep every
other setting the script writes. The queue's key is the plugin id: `factory@user-kit` from the install
above, `factory@synced` when synced from their account. In `off`, list every `user-kit-` pack of the
marketplace that `PROJECTS.md` doesn't name, whether or not the person has it now; a worker finds them in
`~/.claude/plugins/marketplaces/user-kit/.claude-plugin/marketplace.json`:

```sh
mkdir -p ~/.claude && python3 - <<'PY'
import json, os
off = []  # such as 'user-kit-web'
p = os.path.expanduser('~/.claude/settings.json')
s = json.load(open(p)) if os.path.exists(p) else {}
for plugin in ('factory@user-kit', 'factory@synced'):
    q = s.setdefault('pluginConfigs', {}).setdefault(plugin, {})
    q.setdefault('options', {})['file'] = '/mnt/project-files/work-queue/work-queue.json'
for pack in off:
    for copy in ('user-kit', 'synced'):
        s.setdefault('enabledPlugins', {})[f'{pack}@{copy}'] = False
json.dump(s, open(p, 'w'), indent=2)
PY
```

Have a worker create the folder: `mkdir -p /mnt/project-files/work-queue`.

Once a container is built fresh with it, confirm that a worker's `queue` tool description names that
file and that no skill of a pack in `off` loads.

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
