# Adopting the process

One pull request, which the person merges by hand, adds the three files below. Fill each `<placeholder>` from the repository.

The process also relies on `GOALS.md` (what the app is for, who uses it, which changes need an Android check) and on a deploy workflow whose `github-actions[bot]` comment on a PR names the commit its preview shows. Add either if missing.

In your reply:

- Say the sign-off defaults to their Staff reviewer and ask whether they want a different one. For a different one, the "Sign-off review" line says who posts it and what its approval of a head commit looks like.
- Ask how thorough reviews should be: simplify and clean-code after every push (the default), or once per PR to spend fewer tokens. For once per PR, say so under "Rules of this repository".
- List the steps only they can do. On the repository: give Claude's GitHub App access, allow squash merging, and add Cursor Bugbot and a Staff reviewer for it ([bot template](https://x.ai/bot/qxiHkZRVsbD_Xo7-Faxxi)); without these every PR waits for their merge. Then, once this pull request is merged, send the setup line from the README in their project chat.

## `PROJECTS.md`

Only what is the repository's own. Delete a section with nothing to say.

````markdown
# <App> projects

Read this only when your instructions tell you to: you are an agent in a long-running, multi-agent
project on this repo. Plain agent sessions follow `AGENTS.md` alone.

Follow skill "project-process" from user-kit (`user-kit:project-process`), with the values below.
The project chat, which can't load skills, reads it from
`https://raw.githubusercontent.com/ntucker/user-kit/main/skills/project-process/SKILL.md` and the
`references/` beside it. A worker without the skill stops and tells the coordinator, who asks the
person to [install user-kit](https://github.com/ntucker/user-kit#install-in-claude-code).

- Repository: `<owner>/<repo>`, default branch `main`.
- Required checks: <the check name of every job in the CI and deploy workflows>, `Cursor Bugbot`.
- Sign-off review: Staff, posting on the person's account. Its verdict is the most recently edited
  comment that starts with `**Staff Reviewer:**`, not counting those that go on `superseded by` or
  `adversarial`. It approves when it reads `LGTM <head>` or `LGTM+FOLLOW_UP <head>` (`at <head>`
  also counts; `<head>` is 7 or more characters of the head SHA). `reviewing` means wait, and so
  does an `adversarial` comment that reads `CHANGE_THIS_PR`.
- PR preview: `<site URL>/pr-preview/pr-<N>/`.
- Waits for the person: <scripts the deploy workflow runs, and any other path that decides what lands>.

## Upstream fixes

- `<owner>/<dependency>`: <how to build it into this repo to test a fix before release, and whether
  a PR in that form must not merge>.

## Rules of this repository

<Where this repository does a step differently from the skill, say which step and what it does
instead; add rules only it needs. Leave out what it does the default way, so it keeps getting the
skill's updates.>
````

## `docs/plans/README.md`

```markdown
# Approved plans

A plan in this folder is approved: the person approves a plan by merging it here. Each piece of
work a plan breaks down into has a heading such as `### Piece K: <title>`. Piece ids are letters,
digits and dashes.

A PR that builds a piece says so in a `Plan piece: <plan>/<piece>` line (`<plan>` is a file name
here without `.md`), and explains any difference from the plan in a `Plan deviations:` line. The
piece is its approval to autoland.
```

## README

It says how to build and serve the app locally as the deploy does, where the latest Android build of `main` is, and:

````markdown
## Contributing with Claude

To work on this repo through a Claude project on claude.ai:

1. Create a project and attach `<owner>/<repo>` (or your fork) and <its upstream repositories>.
2. Install [user-kit](https://github.com/ntucker/user-kit#install-in-claude-code).
3. Send this in the project chat, then paste the text the coordinator replies with into the project's instructions:

   ```text
   Set up this project: follow the project setup in skill "project-process" from user-kit for <owner>/<repo>.
   ```

4. For Android checks, link your computer to the project.
````
