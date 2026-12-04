---
name: create-factory
description: Sets a repository up as one of the person's factories - their multi-agent project process (PROJECTS.md, autoland, review passes) as files the repository owns, so agents in a Claude project take work there from idea to merged - and then what its kind of project starts from, such as their app scaffold (Expo with a static web export and Android, Reactive Data Client, a themed Silk UI). Use when the person asks for a new app or project like their others ("another app like this one", a stock app, a backend set up like chess), asks to add PROJECTS.md, autoland or the project process to a repository, or asks to update a repository's process to the latest. Not for a prototype, artifact or script, or for work in a repository that has the process (following it, changing one of its rules, or setting up a Claude project on it), which its own PROJECTS.md covers.
---

# Create a factory

A factory is a repository where agents in a Claude project take work from idea to merged. This skill sets one up: what its kind of project starts from, then the person's project process. What the factory makes is built afterwards, in pull requests that follow the repository's own `AGENTS.md` and `PROJECTS.md`, never inside the setup.

| Task | Sections |
|---|---|
| A new repository | "Before starting", "The kind of project", "The process", "Delivering" |
| The process for a repository that has none of its files | "Before starting" (its two files), "The process", "Delivering" |
| A newer process for a repository that has it | "Updating the process" |

## Before starting

If the request is for an app, read [App scaffold](references/app.md) first: it adds questions. Ask once, with the answer you would assume for each: the name and one-line purpose, the repository and its visibility, and the kind of project. Create the repository only once they have named it and its visibility, with an empty first commit on `main` so the setup can be a pull request.

Every factory has two files, which the process and every later task read. Add whichever is missing:

- `GOALS.md`: the purpose the person gave, who it is for, and which changes need a check on a device, if any. The product is theirs, so features, principles and taglines come from them.
- `AGENTS.md`: opens by pointing to `GOALS.md`, then carries the choices later work must keep and how to run the checks.

## The kind of project

- An app (web, phone): build the scaffold [App scaffold](references/app.md) describes.
- Anything else (a backend, a library): the stack is the person's to name. Give it format, lint, typecheck and tests, run in CI.

## The process

The repository owns its copy of the process: agents there read only the repository's files, and the person changes any rule by editing them. The templates in this skill are where those files start, and where shared improvements arrive from. In a checkout of the repository, on the setup's branch:

```sh
python3 <skill-dir>/scripts/sync_process.py <checkout>
```

It needs `git` and network access to `github.com/ntucker/user-kit`. It adds `PROJECTS.md`, `.agents/projects/` and `docs/plans/README.md`, and records the template version in `.agents/projects/template-version`. Don't copy or compare the templates by hand. Then:

1. In `PROJECTS.md`, fill in the title, the "This repository" list and the upstream list. The required checks are the jobs that run on a pull request, by the names the workflows give them. Where the repository has none of something (a PR preview, an upstream repository), write "none": the steps that use a value say what happens without it. Leave the other angle-bracket words (`<head>`, `<N>`) and every `{word}` in the other files; the agent doing the work later fills those.
2. A PR preview comes from whatever hosts the repository's site. Its line gives the address for a PR and the signal that the preview serves the head (a bot comment or a deployment that names the commit), since autoland waits on that signal. Add the preview deploy if the repository has a site and lacks it.
3. Add the README section below.

If the script says it `kept` a file, the repository already had process files of its own, and it recorded no version. Ask the person whether to bring those files level with the template; if yes, rewrite each kept file as the template with the repository's values and rules, then run the script again with `--record`.

The README says how to build and run the project locally as CI does, and:

````markdown
## Contributing with Claude

To work on this repo through a Claude project on claude.ai:

1. Create a project and attach `<owner>/<repo>` (or your fork) and <its upstream repositories>.
2. Install [user-kit](https://github.com/ntucker/user-kit#install-in-claude-code).
3. Send this in the project chat, then paste the text the coordinator replies with into the project's instructions:

   ```text
   Set up this project: read .agents/projects/setup.md from main in <owner>/<repo> and follow it.
   ```
````

## Delivering

The setup is one pull request, the repository's first when it is new, for the person to merge. In your reply, say what you assumed, and:

- Say the sign-off defaults to their Staff reviewer and ask whether they want a different one. For a different one, rewrite the "Sign-off review" value: who posts it and what its approval of a head commit looks like.
- Ask how thorough reviews should be: simplify and clean-code after every push (the default), or once per PR to spend fewer tokens. For once per PR, edit that step in `PROJECTS.md`.
- List the steps only they can do. On the repository: give Claude's GitHub App access, allow squash merging, and add Cursor Bugbot and a Staff reviewer for it, from the bot template whose link you give them (https://x.ai/bot/qxiHkZRVsbD_Xo7-Faxxi); without these every PR waits for their merge. Then, once the pull request is merged, send the setup line from the README in their project chat.

The setup's pull request is all this skill delivers. Nothing of the product is started before it merges and the project is set up, because only then are the process and its skills in place. For a new repository, end the reply with:

- The product is specified in full (a written spec, or an existing product to recreate; a name and a purpose are not one): what the project builds first once it is set up, and anything in the spec this setup cannot carry.
- Otherwise: the questions whose answers would let the first plan be written, about what it should do for whom, not how to build it.

## Updating the process

On a branch, with the process files committed, run `python3 <skill-dir>/scripts/sync_process.py <checkout>`. It merges what changed in the templates since the recorded version into the repository's files, leaves what the repository changed, and prints one line per file it touched. The result is one pull request for the person to merge.

- `CONFLICT`: the repository and the template changed the same lines, and the script exits non-zero until the markers are gone. Take the template's new wording with the repository's values in it. Where the two disagree on a rule, keep the repository's rule and name the place in the pull request.
- `added`: a new template file. Fill it in as in "The process".
- `kept`: a new template file the repository already had under that name. Rewrite it as the template with the repository's values and rules.
- `removed upstream`: the template dropped or renamed the file. Carry the repository's values to the file that replaced it, then delete it unless the repository still uses it.
- Read the whole diff before committing. Text that merged cleanly can still be wrong here: a new sentence about something this repository has none of, or one that restates a rule the repository changed. Fix it to fit the repository and name it in the pull request.
- In the pull request, list what the update changes in how agents work, one line each. A changed step in `.agents/projects/setup.md` is one the project's coordinator has yet to run: name it and tell the coordinator.

If the script says the recorded version is not in the kit's history (the kit rewrote it), find the kit commit whose templates the repository last took, by the date the record last changed, and pass `--base <commit>`.
