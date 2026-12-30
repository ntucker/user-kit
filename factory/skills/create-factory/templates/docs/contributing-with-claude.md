# Contributing with Claude

Agents in a Claude project on claude.ai can take a change to `<owner>/<repo>` from idea to merged
pull request. For example, you write "Add a dark mode toggle to settings" in the project chat. A
worker thread opens a pull request, reviews it after every push, answers the reviewers, and merges
it once the required checks and the sign-off review pass. The agents follow
[`PROJECTS.md`](../PROJECTS.md).

## Before you start

- Connect your GitHub account to Claude: [Connect GitHub](https://claude.ai/connect-github).
- Install the [Claude GitHub App](https://github.com/apps/claude/installations/select_target) on
  the repository you will push to. If you contribute through a fork, install it on your fork.
- Add the user-kit marketplace and its plugins to your Claude account. You do this once, for all
  your projects:

  1. Open [claude.ai/customize](https://claude.ai/customize), or select Customize in the Claude
     app's left sidebar. Then open the Plugins tab.
  2. Select Add, then Add marketplace, then Add from a repository. Enter `ntucker/user-kit`.
  3. From that marketplace, install `user-kit` and `factory`. Also install the skill pack for each kind
     of project you work on: `user-kit-web` for web apps, `user-kit-gamedev` for games. If you install
     both, Claude turns off the one a project doesn't use when it sets that project up. Claude's public
     directory has a different plugin that is also called Factory.

  A plugin marked "Installed locally" is only on your computer. The project's threads run in the
  cloud and need the plugins on your account: without them, the agents' work queue may be missing.

## Set up the project

You do this once per project.

1. On claude.ai, open Code, then Projects, then New project. Under Context, add `<owner>/<repo>`
   (or your fork) and `<its upstream repositories>`.

   ![The New project dialog with a repository added under Context](https://github.com/ntucker/user-kit/blob/main/factory/docs/images/new-project.png?raw=true)

2. In the project, open the settings (the gear at the top of the chat), then Environment. Choose a
   cloud environment, then select Edit. Every project that uses the environment gets the same plugins,
   so use separate environments for web projects and games.

   ![Project settings, Environment, with a cloud environment chosen](https://github.com/ntucker/user-kit/blob/main/factory/docs/images/environment.png?raw=true)

3. Open Setup script and add these lines:

   ![The Edit cloud environment dialog with its Setup script entry](https://github.com/ntucker/user-kit/blob/main/factory/docs/images/edit-environment.png?raw=true)

   ```sh
   claude plugin marketplace add ntucker/user-kit
   claude plugin install factory@user-kit --scope user
   ```

   They install the [factory plugin](https://github.com/ntucker/user-kit/tree/main/factory), which
   the agents use, and the user-kit plugin it depends on. Claude adds this project's skill pack in
   step 6.
4. Send this in the project chat:

   ```text
   Set up this project: read .agents/projects/setup.md from main in <owner>/<repo> and follow it.
   If you can't read it, start one thread that follows it and sends you the steps only you can do.
   ```

5. Answer the coordinator's questions about the project's goal and scope. The coordinator is the
   Claude that answers in the project chat.
6. Claude proposes a change to the environment's setup script. It installs this project's skill pack,
   turns off the packs the project doesn't use, and sets up the work queue. Read it before you accept
   it, because the script runs as root. If Claude gives you the change as text instead, make it yourself.
7. If Claude gives you the project's instructions as text instead of saving them, paste them into the
   settings, under General, Project instructions.

## Work in the project

- Ask for a change in the project chat. The coordinator starts a worker thread for it. It also
  starts a worker on every ready item in the project's work queue, where workers record follow-up
  work. When no item is ready, it starts one worker on the oldest open issue that no queue item
  links. To limit how many workers run or how many tokens they spend, tell the coordinator.
- Answer the decision cards that workers post in their threads. They ask when a choice changes what
  you asked for, or needs access only you can give.
- A pull request for work you asked for merges on its own once every check `PROJECTS.md` requires,
  the sign-off review, and a last automated review before merging all pass. If `PROJECTS.md` names
  no required check or no sign-off review, the pull request waits for a person to merge it. It also
  waits if it changes a file that sets the rules, such as `PROJECTS.md`, `AGENTS.md` or `.github/`
  ([Autoland](../.agents/projects/autoland.md) lists them all), or if your GitHub account cannot
  merge on the repository.
