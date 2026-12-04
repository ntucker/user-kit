---
name: project-process
description: Gives a repository the person's multi-agent project process as its own files (PROJECTS.md, .agents/projects with autoland and project setup, docs/plans) and later merges the kit's improvements into them. Use when the person asks to add PROJECTS.md, autoland or the project process to a repository, when a new app's repository is being set up, or when they ask to update, sync or pull the latest process into one. Not for following the process while working in a repository, which its own PROJECTS.md covers.
---

# Project process

A repository on this process owns its copy: agents there read only the repository's files, and the person changes any rule by editing them. The templates in this skill are where those files start and where shared improvements arrive from. Both tasks run one script, in a checkout of the repository on a branch from its default branch:

```sh
python3 <skill-dir>/scripts/sync_process.py <checkout>
```

It needs `git` and network access to `github.com/ntucker/user-kit`. Don't read the templates to copy or compare them by hand; the script does both. Either task ends in one pull request, which the person merges by hand.

## Adding the process

The script adds `PROJECTS.md`, `.agents/projects/` and `docs/plans/README.md`, and records the template version in `.agents/projects/template-version`. Then:

1. Fill in what is the repository's: the title, the "This repository" list and the upstream list in `PROJECTS.md`, and `<owner>/<repo>` wherever it appears. Delete a line that has nothing to say. Other angle-bracket words (`<head>`, `<N>`, `<goal>`) are for the agent doing the work later; leave them.
2. The process relies on `GOALS.md` (what the app is for, who uses it, which changes need an Android check) and on a deploy workflow whose `github-actions[bot]` comment on a PR names the commit its preview shows. Add either if missing.
3. Add the README section below.

In your reply:

- Say the sign-off defaults to their Staff reviewer and ask whether they want a different one. For a different one, rewrite the "Sign-off review" line: who posts it and what its approval of a head commit looks like.
- Ask how thorough reviews should be: simplify and clean-code after every push (the default), or once per PR to spend fewer tokens. For once per PR, edit that step in `PROJECTS.md`.
- List the steps only they can do. On the repository: give Claude's GitHub App access, allow squash merging, and add Cursor Bugbot and a Staff reviewer for it ([bot template](https://x.ai/bot/qxiHkZRVsbD_Xo7-Faxxi)); without these every PR waits for their merge. Then, once the pull request is merged, send the setup line from the README in their project chat.

The README says how to build and serve the app locally as the deploy does, where the latest Android build of `main` is, and:

````markdown
## Contributing with Claude

To work on this repo through a Claude project on claude.ai:

1. Create a project and attach `<owner>/<repo>` (or your fork) and <its upstream repositories>.
2. Install [user-kit](https://github.com/ntucker/user-kit#install-in-claude-code).
3. Send this in the project chat, then paste the text the coordinator replies with into the project's instructions:

   ```text
   Set up this project: read .agents/projects/setup.md from main in <owner>/<repo> and follow it.
   ```

4. For Android checks, link your computer to the project.
````

## Updating the process

The script merges what changed in the templates since the recorded version into the repository's files and prints one line per file. What the repository changed stays as it is.

- `CONFLICT`: the repository and the template changed the same lines. Resolve the markers, keeping the repository's choice where the two disagree on a rule, and name each such place in the pull request.
- A new value to fill in (as when adding): fill it from the repository.
- In the pull request, list what the update changes in how agents work, one line each.

A repository whose process files predate this skill has no recorded version: ask the person before running the script there, since it would only add the files the repository lacks.
