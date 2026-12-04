# Person's machine

Work needing the person's PC (local tools) runs on GLADOS, a Windows PC: threads start a Remote
Control session (`start_remote_control`).

Git on Windows has no GitHub sign-in there; WSL's `gh` does. To push from GLADOS, run
`git -c credential.helper='!gh auth git-credential' push` in WSL.
