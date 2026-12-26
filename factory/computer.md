# The `computer` command

Lets many agents share one computer. For example, three sessions work on two games on one Windows workstation. One tunes a flame and needs the GPU, one compiles, and one waits for the GPU. Without a guard, two compiles fail each other and two full-size renders run out of memory. With it, each one starts when there is room.

The command ships in the `factory` plugin as [scripts/computer.py](scripts/computer.py). It needs Python 3.9 or later and nothing else. It runs on Windows, macOS and Linux.

## Set it up

Run this on the computer, once per user account:

```sh
python3 <factory plugin folder>/scripts/computer.py setup
```

It measures memory, GPU memory and disk space, and proposes how many places each type has. Change a number with `--type gpu=1/2`: the first is used while you use the computer, the second otherwise. Run it again with `--yes` to write the settings and install the command in `~/.factory-computer`.

Every project on the computer then uses that one copy: `~/.factory-computer/computer` in a Unix shell or Git Bash, and `computer.cmd` in the same folder in PowerShell. After a plugin update, run `setup --yes` again. It keeps your settings.

## Places and jobs

A **place** belongs to a work item for as long as its work lasts, often hours. `gpu` is a place, and so is a phone or a license.

| Command | What it does |
| --- | --- |
| `computer gate acme/game/41 --needs gpu` | Waits until every place the item needs is free, then takes them all at once |
| `computer release acme/game/41` | Gives the places back and closes the editor the item left open |
| `computer status` | Shows places and holders, waiting items, running and waiting jobs, and free memory |
| `computer idle` | Exits with 0 when nobody uses the computer: no person, and no session holds a place, waits for one, or runs or queues a job. Otherwise with 75 |

- An item is named `<project>/<number>`, so items of two projects never mix.
- The order is fair. An item passes an earlier one only if they need none of the same types.
- An item that needs one more place gives back what it has and waits again. Two items can then never block each other.
- A place belongs to the agent session that asked for it. When that process has been gone for 30 minutes, the place is free, and the item's editor closes at the next `status` or when another command waits. Running `gate` again is harmless, and tells a session that came back whether it still has its place. A new session that runs it takes over the place and the editor.
- `computer` and `file:<path>`, which a [queue item](work-queue.md) can also need, take no place here.

A **job** is one command that runs for minutes:

```sh
computer run --kind compile --item acme/game/41 -- Build.bat MyGameEditor Win64 Development ...
```

`--item` is optional. With it, `release` also ends the item's open editor, and cancels one that still waits.

It starts when enough memory and GPU memory are free and no other job holds what it takes. It passes the command's output and exit code through. If the command fails or is killed, everything it started ends with it. What a command that succeeded left running stays, such as a server that others share. On Windows, a job around it that fails still ends it.

| Kind | What it waits for |
| --- | --- |
| `compile` | No other compile runs |
| `package` | No other compile or package runs |
| `headless` | Memory for an engine that draws nothing |
| `picture` | Memory and GPU memory for one full render |
| `editor` | Memory for an open editor. A second one also leaves room for one full render, so open editors never keep all renders waiting. It needs `--reclaim` |
| `measure` | The whole computer: other jobs end first, new ones wait, and no other program may be busy on the GPU |
| `other` | Nothing |

A job can run others inside it, and they use what it already has. For example, an editor job runs a `compile` job, which waits only for other compiles.

| Option of `run` | What it does |
| --- | --- |
| `--minutes 30` | Ends the command, with exit code 124, if it runs longer. The wait to start does not count |
| `--wait-minutes 30` | Gives up, with exit code 75, if the job could not start by then. A job that can start at its first look always does. A `measure` gives up after 60 minutes |
| `--alone` | Exits with 76 if someone used the computer during a `measure`, and says so if that could not be told |

The memory numbers are starting guesses. `~/.factory-computer/jobs.jsonl` lists each job that ran. Set better numbers for a kind under `kinds` in `~/.factory-computer/computer.json`, or for one job with `--memory-mib` and `--gpu-mib`.

A job that can close early, such as an open editor, starts with `--reclaim '["command", "argument"]'`. When another job needs its memory, `computer` runs that command. Give it full paths, because it runs in the environment of the session that needs the memory. It can be run again while an earlier run of it still works. The command exits with 0 if the job was unused and closes. `COMPUTER_RECLAIM` in its environment says why it is asked: `needed`, or `released` and `session-gone`, which mean that its item is over. Then the job ends after a minute, whatever the answer. An editor that is in use holds back only the job that needs its memory, not the jobs behind it.

## Settings

`~/.factory-computer/computer.json`:

| Setting | Default | Meaning |
| --- | --- | --- |
| `types` | `gpu`, if the computer has an NVIDIA GPU | Places by type: `inUse` while you use the computer, `away` otherwise |
| `inUseMinutes` | 10 | You use the computer if there was a key or mouse input in the last minutes. An agent's input counts as yours. Where the idle time can't be read (macOS, Linux), you always count as there |
| `graceMinutes` | 30 | How long the place of a dead session is kept |
| `marginMiB` | 2048 | Memory kept free when a job starts. Other programs can still take it later. They can also have more than this command can see: it can't tell how much of the memory in use belongs to which program |
| `watchGpu` | Set by `setup` | Whether GPU memory can be read here. If it can, a render waits while a reading fails |
| `kinds` | The table above | What a job of each kind takes. A setting you give changes only that setting of the kind |
