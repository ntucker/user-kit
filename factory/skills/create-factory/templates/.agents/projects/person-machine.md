# Person's machine

Work needing the person's computer (local tools) runs there in a Remote Control session
(`start_remote_control`). `list_devices` shows which of their computers can be reached now: use any
that can do the work.

A session there differs from a cloud thread:

- It has no project memory, queue or PR events, and may lack the Workflow tool. Its thread tells it what it
  needs, and handles those and the post-push review itself.
- The person and other sessions use the same disk. It works in a worktree of its own, and removes it once all
  its work is pushed and its thread no longer needs it.

What a thread learns about one computer (its system, what is installed, a trap) goes below, under
that computer's name.
