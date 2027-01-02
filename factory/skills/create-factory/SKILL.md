---
name: create-factory
description: "Set a repository up as one of the person's factories: their multi-agent project process (PROJECTS.md, autoland, review passes) as files the repository owns, plus the starting scaffold for its kind of project, such as their Expo, Reactive Data Client, and Silk UI app or their Unreal game. Use when the person asks for a new app, game or project like their others (\"another app like this one\", a stock app, a racing game, a backend set up the same way), asks to add PROJECTS.md, autoland, or the project process to a repository, or to update a repository's process to the latest. Not for a prototype, artifact, or script, or for work in a repository that already has the process (following it, changing a rule, or setting up a Claude or Cursor project on it), which its PROJECTS.md covers."
---

# Create a factory

A factory is a repository where agents in a project with a coordinator, in Claude or Cursor, take work from idea to merged. This skill sets one up: what its kind of project starts from, then the person's project process. What the factory makes is built afterwards, never inside the setup.

| Task | Sections |
|---|---|
| A new repository | "Before starting", "The kind of project", "The brand", "The process", "Delivering" |
| The process for a repository that has none of its files | "Before starting" (its two files), "The process", "Delivering" |
| A newer process for a repository that has it | "Updating the process" |

## Before starting

If the request is for an app, read [App scaffold](references/app.md) first, and for a game [Game scaffold](references/game.md): each adds questions. Ask once, with the answer you would assume for each: the name and one-line purpose, the repository (named for the settled name) and its visibility, and the kind of project. For an app or game whose name they have not settled, start "The brand" now. Create the repository only once the name and its visibility are settled, with an empty first commit on `main` so the setup can be a pull request. If it doesn't exist and your session can't create it, ask the person to create it with a first commit on `main` and to give your session access to it.

Every factory has two files, which the process and every later task read. Add whichever is missing:

- `GOALS.md`: the purpose the person gave and who it is for. Which changes need a check on a device is process, so it goes in `PROJECTS.md`. The product is theirs, so features, principles and taglines come from them.
- `AGENTS.md`: a Cursor project's agents start from this file alone, so it opens with how an agent prints its part of the process:

  ````markdown
  In a project with a coordinator, in Claude or Cursor, start with this command. Your role is `coordinator` (the project chat) or `worker` (a thread it started, or a session that a thread started on a computer), and your tool is `claude` or `cursor`. A subagent, such as a reviewer, skips this and follows its brief.

  ```sh
  git fetch -q origin +main:refs/remotes/origin/main && git show origin/main:.agents/projects/read.py | python3 - <role> <tool>
  ```

  It prints your part of the process, `PROJECTS.md`. On Windows, use `python`. If the fetch fails, retry, or stop and report it: an older copy may hold old rules. If the fetch works but you get an error or no output, read the whole file (`git show origin/main:PROJECTS.md`). Otherwise open it only to edit it, and then read all of it. Read the files it sends you to from `origin/main` too, not from your checkout.
  ````

  Next it points to `GOALS.md`, then carries the choices later work must keep, how to run the checks, and these two paragraphs:

  ```text
  Work reaches `main` only as a pull request. Without a coordinator, branch from a freshly fetched `origin/main`, open the pull request and leave the merge to the owner.

  A skill or subagent named here that your session doesn't list is in the public repository `ntucker/user-kit`. Clone its `main` afresh into a scratch folder (`git clone -q --depth 1 https://github.com/ntucker/user-kit`) and read `skills/<name>/SKILL.md`, `factory/skills/<name>/SKILL.md` or `agents/<name>.md` there.
  ```

## The kind of project

- An app (web, phone): build the scaffold [App scaffold](references/app.md) describes.
- A game: build the scaffold [Game scaffold](references/game.md) describes.
- Anything else (a backend, a library): the stack is the person's to name. Give it format, lint, typecheck and tests, run in CI.

## The brand

For an app or a game, or when the person asks, the name, theme and logo are settled with the person in one brainstorming thread. The name comes first, because the identifiers take it and never change ([App scaffold](references/app.md)); the theme and logo follow while the setup runs. A name they gave is settled unless they called it a working name.

1. Start the thread on the strongest model (the latest Fable, else Opus) at low effort: in a project by the coordinator (ask it unless you are it), elsewhere by the person in a new session, with the brief in your reply. Its brief stands alone and gives:
   - the purpose, the platforms, what the person settled (it stays unless they reopen it), and a look they described as the direction;
   - where to send an approved name: this session's thread, or outside a project the person, who brings it back;
   - the model and effort it should be on; its first message names what it is running and, if that differs, asks the person to switch;
   - the work: act only on a choice the person approves in their own words. If the name is not settled, offer a few names and send the approved one before anything else. Then offer a few distinct sets of theme (light and dark each a place in the concept) and logo, drawn so the person sees them; for an approved set, watch the setup's pull request until it merges, then replace the placeholders in one pull request, following `AGENTS.md` from a freshly fetched `origin/main` of the new repository.
2. Once the name is settled, set up with placeholders for the theme and logo, swappable in one place as [App scaffold](references/app.md) describes: a neutral grey theme in light and dark and a monogram logo. Send the thread the setup's pull request once it is open.

## The process

The repository owns its copy of the process: agents there read only the repository's files, and the person changes any rule by editing them. In a checkout of the repository, on the setup's branch:

```sh
python3 <skill-dir>/scripts/sync_process.py <checkout>
```

It adds `PROJECTS.md`, `.agents/projects/`, `docs/plans/README.md`, `docs/contributing-with-claude.md` and the README's "Contributing with Claude" section, and records the template version in `.agents/projects/template-version`. For a game, add `--kind game`. Don't copy or compare the templates by hand. Then:

1. In `PROJECTS.md`, fill in the title, the "This repository" list and the upstream list. In `docs/contributing-with-claude.md`, fill in `<owner>/<repo>` and the upstream repositories, dropping that clause when there are none. The required checks are the jobs that report on a pull request's head commit, by the names the workflows give them. Where the repository has none of something (a PR preview, an upstream repository), write "none": the steps that use a value say what happens without it. Leave the other angle-bracket words (`<head>`, `<N>`, `<tool>`) and every `{word}` in the other files; the agent doing the work later fills those.
2. A PR preview comes from whatever hosts the repository's site. Its line gives the address for a PR and the signal that the preview serves the head (a bot comment or a deployment that names the commit), since autoland waits on that signal. Add the preview deploy if the repository has a site and lacks it.
3. The README says how to build and run the project locally as CI does.

If the script says it `kept` a file or section, the repository already had process files of its own, and it recorded no version. Ask the person whether to bring them level with the template; if yes, rewrite each kept one as the template with the repository's values and rules, then run the script again as it says.

## Delivering

The setup is one pull request, the repository's first when it is new, for the person to merge. In your reply, say what you assumed, and:

- Say the sign-off defaults to their Staff reviewer and ask whether they want a different one. For a different one, rewrite the "Sign-off review" value: who posts it and what its approval of a head commit looks like.
- Ask how thorough reviews should be: simplify and clean-code again on what each later push changed (the default), or once per PR to spend fewer tokens. For once per PR, edit that step in `PROJECTS.md`.
- List the steps only they can do. On the repository: give access to the GitHub App of the tool their project runs in (Claude's or Cursor's), allow squash merging, and add Cursor Bugbot and a Staff reviewer for it, from the bot template whose link you give them (https://x.ai/bot/qxiHkZRVsbD_Xo7-Faxxi); without these every PR waits for their merge. Then, once the pull request is merged, send the "Set up this project" message from the repository's `docs/contributing-with-claude.md` in the chat of the project made for this repository, or if none was, in a new one that they make as that file says.

The setup's pull request is all this skill delivers, plus, for a brand, its thread: link it, and say the theme and logo are placeholders until they approve a set there. Nothing of the product is started before it merges and the project is set up, because only then are the process and its skills in place. For a new repository, end the reply with:

- The product is specified in full (a written spec, or an existing product to recreate; a name and a purpose are not one): what the project builds first, the design direction it will follow, and anything in the spec this setup cannot carry.
- Otherwise: the questions whose answers would let the first plan be written, about what it should do for whom and its design direction, not how to build it.

## Updating the process

On a branch, with the process files committed, run `python3 <skill-dir>/scripts/sync_process.py <checkout>`. It merges what changed in the templates since the recorded version into the repository's files, leaves what the repository changed, and prints what to do with each file it touched and with the result. When a README section's steps moved to a file it now links, such as `docs/contributing-with-claude.md`, move the repository's own lines from those steps into that file, and fill in that file's values. Make `AGENTS.md` carry the text that "Before starting" gives for it, as it reads there and in that order: add what is missing, and replace an older wording. The result is one pull request for the person to merge.
