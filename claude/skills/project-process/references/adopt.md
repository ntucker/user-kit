# Adopting the process

A repository adopts the process with one pull request, which the person merges by hand: no agent lands a change to these files. Fill each `<placeholder>` from the repository itself.

## `PROJECTS.md`

It holds only what is the repository's own. Leave out a section that has nothing to say.

````markdown
# <App> projects

Read this only when your instructions tell you to: you are an agent in a long-running, multi-agent
project that works on this repo. Plain agent sessions in this repo follow `AGENTS.md` alone.

Load skill "project-process" from user-kit (`user-kit:project-process`) and follow it. A session
that can't load skills (the project chat) reads it from
`https://raw.githubusercontent.com/ntucker/user-kit/main/skills/project-process/SKILL.md`, with its
`references/` beside it. A worker without the skill stops and tells the coordinator, who asks the
person to [install user-kit](https://github.com/ntucker/user-kit#install-in-claude-code). This file
names what that process leaves to the repository.

- Repository: `<owner>/<repo>`, default branch `main`.
- Required checks: <the check name of every job in the CI and deploy workflows>, `Cursor Bugbot`.
- Sign-off review: <who posts it, and what its approval of a head commit looks like>.
- PR preview: `<site URL>/pr-preview/pr-<N>/`.
- Waits for the person: <scripts the deploy workflow runs, and any other path that decides what lands>.

## Upstream fixes

- `<owner>/<dependency>`: <how to build it into this repo to test a fix before release, and whether
  a PR in that form must not merge>.

## Rules of this repository

<Process rules only this repository needs. Delete the section when there are none.>
````

## What the process expects of the repository

Add what is missing in the same pull request:

- `docs/plans/README.md`:

  ```markdown
  # Approved plans

  A plan in this folder is approved: the person approves a plan by merging it here. Each piece of
  work a plan breaks down into has a heading such as `### Piece K: <title>`. Piece ids are letters,
  digits and dashes.

  A PR that builds a piece says so in a `Plan piece: <plan>/<piece>` line (`<plan>` is a file name
  here without `.md`), and explains any difference from the plan in a `Plan deviations:` line. The
  piece is its approval to autoland.
  ```

- `GOALS.md`: what the app is for, who uses it, and which changes need an Android check.
- A README section that says how to build and serve the app locally as the deploy does, and where the latest Android build of `main` is.
- A deploy workflow whose `github-actions[bot]` comment on a pull request names the commit its preview shows.
- A README section "Contributing with Claude":

  ````markdown
  ## Contributing with Claude

  To work on this repo through a Claude project on claude.ai:

  1. Create a project and attach `<owner>/<repo>` (or your fork) and <its upstream repositories>.
  2. Install [user-kit](https://github.com/ntucker/user-kit#install-in-claude-code).
  3. Send this in the project chat, then paste the text the coordinator replies with into the project's instructions:

     ```text
     Set up this project: load skill "project-process" from user-kit and follow its project setup for <owner>/<repo>.
     ```

  4. For Android checks, link your computer to the project.
  ````

Ask the person how a sign-off review is recognized on this repository: who posts it, and what it says when it approves a head commit (for example, a reviewer bot whose comment reads `LGTM <head sha>`). Write their answer on the "Sign-off review" line. Until they name one, the line says `none yet`, and every PR waits for their merge. Setting up that reviewer and Cursor Bugbot on the repository are steps only they can do: list both. After they merge the pull request, tell them to send the line from step 3 in their project chat.
