# Person's machine

Work needing the person's computer (local tools) runs there in a Remote Control session
(`start_remote_control`). `list_devices` shows which of their computers can be reached now: use any
that can do the work.

A session there pauses while the computer sleeps and stops when the Claude desktop app quits. Before the
project's first one on a computer, ask the person to leave the app open and to set "Keep computer awake for
Claude Code" to "While Remote Control is on" in its settings, under Claude Code. The session has no project
memory, queue or PR events, so its thread gives it what it needs and does the work with those.

What a thread learns about one computer (its system, what is installed, a trap) goes below, under
that computer's name.
