---
name: create-factory
description: Sets a repository up as one of the person's factories - their multi-agent project process (PROJECTS.md, autoland, review passes) as files the repository owns, so agents in a Claude project take work there from idea to merged - and then what its kind of project starts from, such as their app scaffold (Expo with a static web export and Android, Reactive Data Client, a themed Silk UI). Use when the person asks for a new app or project like their others ("another app like this one", a stock app, a backend set up like chess), asks to add PROJECTS.md, autoland or the project process to a repository, or asks to update a repository's process to the latest. Not for a prototype, artifact or script, or for following the process while working in a repository, which its own PROJECTS.md covers.
---

# Create a factory

A factory is a repository where agents in a Claude project take work from idea to merged. This skill sets one up: the person's project process, then what its kind of project starts from. What the factory makes is built afterwards, in later pull requests that follow the repository's own `AGENTS.md` and `PROJECTS.md`, never inside the setup.

| Task | Sections |
|---|---|
| A new repository | "Before starting", "The process", "The kind of project", "Delivering" |
| The process for a repository that has none | "Before starting" (its two files), "The process", "Delivering" |
| A newer process for a repository that has it | "Updating the process" |

## Before starting

Ask once, with the answer you would assume for each: the name and one-line purpose, the repository and its visibility, and the kind of project. Create the repository only once they have named it and its visibility.

Every factory has two files, which the process and every later task read. Add whichever is missing:

- `GOALS.md`: the purpose the person gave, who it is for, and which changes need a check on a device. The product is theirs, so features, principles and taglines come from them.
- `AGENTS.md`: opens by pointing to `GOALS.md`, then carries the choices later work must keep and how to run the checks.

## The process

The repository owns its copy of the process: agents there read only the repository's files, and the person changes any rule by editing them. The templates in this skill are where those files start, and where shared improvements arrive from. In a checkout, on a branch from the default branch:

```sh
python3 <skill-dir>/scripts/sync_process.py <checkout>
```

It needs `git` and network access to `github.com/ntucker/user-kit`. It adds `PROJECTS.md`, `.agents/projects/` and `docs/plans/README.md`, and records the template version. Don't copy or compare the templates by hand. Then:

1. Fill in what is the repository's: the title, the "This repository" list and the upstream list in `PROJECTS.md`, and `<owner>/<repo>` wherever it appears. Other angle-bracket words (`<head>`, `<N>`, `<goal>`) are for the agent doing the work later; leave them.
2. Where the repository has no such thing (no web preview, no Android, no upstream repository), delete the line or file, and rewrite a step that depends on it to how a change there is checked instead.
3. A web preview needs a deploy workflow whose `github-actions[bot]` comment on a PR names the commit the preview shows. Add it if missing.
4. Add the README section below.

In your reply:

- Say the sign-off defaults to their Staff reviewer and ask whether they want a different one. For a different one, rewrite the "Sign-off review" line: who posts it and what its approval of a head commit looks like.
- Ask how thorough reviews should be: simplify and clean-code after every push (the default), or once per PR to spend fewer tokens. For once per PR, edit that step in `PROJECTS.md`.
- List the steps only they can do. On the repository: give Claude's GitHub App access, allow squash merging, and add Cursor Bugbot and a Staff reviewer for it ([bot template](https://x.ai/bot/qxiHkZRVsbD_Xo7-Faxxi)); without these every PR waits for their merge. Then, once the pull request is merged, send the setup line from the README in their project chat.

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

## The kind of project

- An app (web, phone): read [App scaffold](references/app.md) and build it in the same pull request.
- Anything else (a backend, a library): the stack is the person's to name. Give it format, lint, typecheck and tests, run in CI.

## Delivering

The setup is one pull request, the repository's first when it is new, for the person to merge: what you assumed, and the steps only they can do.

What follows depends on what they gave. With the product specified in full, building it is the next work, in pull requests after this one. Otherwise end the reply with the questions whose answers would let the first plan be written: what it should do for whom, not how to build it.

## Updating the process

Run the same script on a branch. It merges what changed in the templates since the recorded version into the repository's files and prints one line per file; what the repository changed stays as it is. The result is one pull request for the person to merge.

- `CONFLICT`: the repository and the template changed the same lines. Resolve the markers, keeping the repository's choice where the two disagree on a rule, and name each such place in the pull request.
- A new value to fill in: fill it from the repository.
- In the pull request, list what the update changes in how agents work, one line each.
- A changed step in `.agents/projects/setup.md` is one the project's coordinator has yet to run: name it in the pull request and tell the coordinator.

A repository whose process files predate this skill has no recorded version: ask the person before running the script there, since it would only add the files the repository lacks.
