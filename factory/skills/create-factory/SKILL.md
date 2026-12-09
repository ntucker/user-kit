---
name: create-factory
description: "Set a repository up as one of the person's factories: their multi-agent project process (PROJECTS.md, autoland, review passes) as files the repository owns, plus the starting scaffold for its kind of project, such as their Expo, Reactive Data Client, and Silk UI app. Use when the person asks for a new app or project like their others (\"another app like this one\", a stock app, a backend set up the same way), asks to add PROJECTS.md, autoland, or the project process to a repository, or to update a repository's process to the latest. Not for a prototype, artifact, or script, or for work in a repository that already has the process (following it, changing a rule, or setting up a Claude project on it), which its PROJECTS.md covers."
---

# Create a factory

A factory is a repository where agents in a Claude project take work from idea to merged. This skill sets one up: what its kind of project starts from, then the person's project process. What the factory makes is built afterwards, never inside the setup.

| Task | Sections |
|---|---|
| A new repository | "Before starting", "The kind of project", "The brand", "The process", "Delivering" |
| The process for a repository that has none of its files | "Before starting" (its two files), "The process", "Delivering" |
| A newer process for a repository that has it | "Updating the process" |

## Before starting

If the request is for an app, read [App scaffold](references/app.md) first: it adds questions. Ask once, with the answer you would assume for each: the name (for an app a working name will do, since "The brand" settles it) and one-line purpose, the repository and its visibility, and the kind of project. Create the repository only once they have named it and its visibility, with an empty first commit on `main` so the setup can be a pull request.

Every factory has two files, which the process and every later task read. Add whichever is missing:

- `GOALS.md`: the purpose the person gave, who it is for, and which changes need a check on a device, if any. The product is theirs, so features, principles and taglines come from them.
- `AGENTS.md`: opens by pointing to `GOALS.md`, then carries the choices later work must keep and how to run the checks.

## The kind of project

- An app (web, phone): build the scaffold [App scaffold](references/app.md) describes.
- Anything else (a backend, a library): the stack is the person's to name. Give it format, lint, typecheck and tests, run in CI.

## The brand

An app's name, theme and logo are brainstormed with the person in a thread of their own, so the setup never waits on them. Do this for an app, and for anything else only when the person asks.

1. Build the setup with placeholders. What the person settled stays (a name they gave, a look they described is direction, not a theme). The rest is a placeholder made to be swapped in one place, as [App scaffold](references/app.md) describes: the working name is the repository's name, the theme a neutral grey in light and dark, the logo a monogram.
2. Ask for a separate thread for the brainstorm. In a Claude project, ask the coordinator (`message_coordinator`), or start it yourself if you are the coordinator; elsewhere, give the person the brief to start a new session with. The thread runs on the strongest model (the latest Fable; Opus where Fable is not offered) at low effort, because brainstorming wants range more than depth. Where only the person can change a session's model or effort, the thread asks them to in its first message, in one line.

The brief stands alone, since the thread sees nothing of this session:

- The purpose, the platforms, and what the person gave. What they gave is settled unless they reopen it.
- The repository, the setup's pull request, and where the placeholders live.
- The work: brainstorm with the person. Offer a few distinct directions, each a name, a theme (colors and fonts, light and dark each a place in the concept) and a logo, with the logo drawn and the colors shown so they can see them. Check each proposed name for an existing product of that name in the same field. Develop what they react to. Nothing goes into the code until the person approves the whole set in their own words ("LGTM", "ship it").
- After approval: replace the placeholders in one pull request, from `main` once the setup's pull request has merged, or stacked on its branch with "merge #N first" until then, following the repository's `PROJECTS.md`. If the chosen name differs from the repository's, ask the person whether to rename the repository; don't rename it otherwise.

## The process

The repository owns its copy of the process: agents there read only the repository's files, and the person changes any rule by editing them. In a checkout of the repository, on the setup's branch:

```sh
python3 <skill-dir>/scripts/sync_process.py <checkout>
```

It adds `PROJECTS.md`, `.agents/projects/` and `docs/plans/README.md`, and records the template version in `.agents/projects/template-version`. Don't copy or compare the templates by hand. Then:

1. In `PROJECTS.md`, fill in the title, the "This repository" list and the upstream list. The required checks are the jobs that run on a pull request, by the names the workflows give them. Where the repository has none of something (a PR preview, an upstream repository), write "none": the steps that use a value say what happens without it. Leave the other angle-bracket words (`<head>`, `<N>`) and every `{word}` in the other files; the agent doing the work later fills those.
2. A PR preview comes from whatever hosts the repository's site. Its line gives the address for a PR and the signal that the preview serves the head (a bot comment or a deployment that names the commit), since autoland waits on that signal. Add the preview deploy if the repository has a site and lacks it.
3. Add the README section below.

If the script says it `kept` a file, the repository already had process files of its own, and it recorded no version. Ask the person whether to bring those files level with the template; if yes, rewrite each kept file as the template with the repository's values and rules, then run the script again with `--record`.

The README says how to build and run the project locally as CI does, and:

````markdown
## Contributing with Claude

To work on this repo through a Claude project on claude.ai:

1. Create a project and attach `<owner>/<repo>` (or your fork) and <its upstream repositories>.
2. Install the [factory plugin](https://github.com/ntucker/user-kit/tree/main/factory).
3. Send this in the project chat, then paste the text the coordinator replies with into the project's instructions:

   ```text
   Set up this project: read .agents/projects/setup.md from main in <owner>/<repo> and follow it.
   ```
````

## Delivering

The setup is one pull request, the repository's first when it is new, for the person to merge. In your reply, say what you assumed, and:

- Say the sign-off defaults to their Staff reviewer and ask whether they want a different one. For a different one, rewrite the "Sign-off review" value: who posts it and what its approval of a head commit looks like.
- Ask how thorough reviews should be: simplify and clean-code again on what each later push changed (the default), or once per PR to spend fewer tokens. For once per PR, edit that step in `PROJECTS.md`.
- List the steps only they can do. On the repository: give Claude's GitHub App access, allow squash merging, and add Cursor Bugbot and a Staff reviewer for it, from the bot template whose link you give them (https://x.ai/bot/qxiHkZRVsbD_Xo7-Faxxi); without these every PR waits for their merge. Then, once the pull request is merged, send the setup line from the README in their project chat.

The setup's pull request, and for an app the brand thread, are all this skill delivers. Say that the setup uses placeholders until the person approves a brand in that thread, and link the thread when you can. Nothing of the product is started before it merges and the project is set up, because only then are the process and its skills in place. For a new repository, end the reply with:

- The product is specified in full (a written spec, or an existing product to recreate; a name and a purpose are not one): what the project builds first, the design direction it will follow, and anything in the spec this setup cannot carry.
- Otherwise: the questions whose answers would let the first plan be written, about what it should do for whom and its design direction, not how to build it.

## Updating the process

On a branch, with the process files committed, run `python3 <skill-dir>/scripts/sync_process.py <checkout>`. It merges what changed in the templates since the recorded version into the repository's files, leaves what the repository changed, and prints what to do with each file it touched and with the result. It leaves the README alone: bring its "Contributing with Claude" steps level with the sample under "The process", keeping the repository's names and the lines it added. The result is one pull request for the person to merge.
