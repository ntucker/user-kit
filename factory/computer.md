# The `computer` command

Lets many agents share one computer. For example, three sessions work on two games on one Windows workstation. One tunes a flame and needs the GPU, one compiles, and one waits for the GPU. Without a guard, two compiles fail each other and two full-size renders run out of memory. With it, each one starts when there is room.

The command ships in the `factory` plugin as [scripts/computer.py](scripts/computer.py). It needs Python 3.9 or later and nothing else. It runs on Windows, macOS and Linux.

## Set it up

Run this on the computer, once per user account:

```sh
python3 <factory plugin folder>/scripts/computer.py setup
```

It measures memory, GPU memory and disk space, and proposes how many places each type has. Change a number with `--type gpu=1/2`: the first is used while you use the computer, the second otherwise. Run it again with `--yes` to write the settings and install the command in `~/.factory-computer`.

If you play a game on this computer, name it, so that no job takes frames from you:

```sh
python3 <factory plugin folder>/scripts/computer.py setup --yes --game "MyGame*=-unattended" --editor "UnrealEditor.exe=-unattended"
```

While a program of that name is open, no new job starts (`--game`), or no measurement does (`--editor`). Jobs that already run go on. A program that was started with the argument after the `=` does not count. So have your scripts start the game with it. Each project adds its own names.

Every project on the computer then uses that one copy: `~/.factory-computer/computer` in a Unix shell or Git Bash, and `computer.cmd` in the same folder in PowerShell. After a plugin update, run `setup --yes` again. It keeps your settings. To update from version 2, let no project run any `computer` command meanwhile, also no `gate`. Setup refuses while a job or an item waits, or a job runs: `computer status` shows them.

## Places and jobs

A **place** belongs to a work item for as long as its work lasts, often hours. `gpu` is a place, and so is a phone or a license.

| Command | What it does |
| --- | --- |
| `computer gate acme/game/41 --needs gpu` | Waits until every place the item needs is free, then takes them all at once |
| `computer release acme/game/41` | Gives the places back and closes the editor the item left open |
| `computer status` | Shows places and holders, waiting items, running and waiting jobs, and free memory |
| `computer idle` | Exits with 0 when nobody uses the computer: no input and no job in the last 10 minutes, no program of a person open, and no session that holds a place, waits for one, or runs or queues a job. Otherwise with 75. `--minutes 30` asks for longer |

- An item is named `<project>/<number>`, so items of two projects never mix.
- The order is fair. An item passes an earlier one only if they need none of the same types.
- An item that needs one more place gives back what it has and waits again. Two items can then never block each other.
- A place belongs to the agent session that asked for it. When that process has been gone for 30 minutes, the place is free, and the item's editor closes at the next `status` or when another command waits. Running `gate` again is harmless, and tells a session that came back whether it still has its place. A new session that runs it takes over the place and the editor, and is told which process has it. If the editor is closing already, `gate` waits until it has closed.
- `computer` and `file:<path>`, which a [queue item](work-queue.md) can also need, take no place here.

A **job** is one command that runs for minutes:

```sh
computer run --kind compile --item acme/game/41 -- Build.bat MyGameEditor Win64 Development ...
```

`--item` is optional. With it, `release` also ends the item's open editor, and cancels one that still waits.

It starts when enough memory and GPU memory are free and no other job holds what it takes. It passes the command's output and exit code through. If the command fails or is killed, everything it started ends with it. What a command that succeeded left running stays, such as a server that others share. On Windows, a job around it that fails still ends it, unless it broke away from its job object, as an engine's cache server does. What a Microsoft Store app started can stay too, so give the full path of a program that isn't one. For Python, that is its `sys.executable`.

| Kind | What it waits for |
| --- | --- |
| `compile` | No other compile runs |
| `package` | No other compile or package runs |
| `headless` | Memory for an engine that draws nothing |
| `picture` | Memory and GPU memory for one full render |
| `editor` | Memory for an open editor. A second one also leaves room for one full render, so open editors never keep all renders waiting. It needs `--reclaim` |
| `measure` | The whole computer: other jobs end first, new ones wait, no other program may be busy on the GPU, and no program named with `--editor` or `--game` may be open |
| `other` | Nothing |

A job can run others inside it, and they use what it already has. For example, an editor job runs a `compile` job, which waits only for other compiles.

Jobs run side by side as long as memory and GPU memory allow. How busy the processor is does not count, because it only makes jobs slower.

| Option of `run` | What it does |
| --- | --- |
| `--takes desktop` | Takes turns with other jobs that name the same thing. Example: two games that each show a window. `--takes compiler` waits for compiles too. A name has small letters, digits and `-`, and starts with a letter. `whole` is not free |
| `--minutes 30` | Ends the command, with exit code 124, if it runs longer. The wait to start does not count |
| `--wait-minutes 30` | Gives up, with exit code 75, if the job could not start by then. Time in which a person plays does not count. A job that can start at its first look always does. A `measure` gives up after 60 minutes |
| `--alone` | Exits with 76 if someone used the computer during a `measure`, and says so if that could not be told |

The memory numbers are starting guesses. `~/.factory-computer/jobs.jsonl` lists each job that ran. Set better numbers for a kind under `kinds` in `~/.factory-computer/computer.json`, or for one job with `--memory-mib` and `--gpu-mib`.

A job that can close early, such as an open editor, starts with `--reclaim '["command", "argument"]'`. When another job needs its memory, `computer` runs that command. If your shell changes the quotes, write the list to a file and give `@<file>`. Give it full paths, because it runs in the environment of the session that needs the memory. It can be run again while an earlier run of it still works. The command exits with 0 if the job was unused and closes. `COMPUTER_RECLAIM` in its environment says why it is asked: `needed`, or `released` and `session-gone`, which mean that its item is over. Then the job ends after a minute, whatever the answer. An editor that is in use holds back only the job that needs its memory, not the jobs behind it.

### Work inside a running script

`run` starts a command. If a script does the work itself, it takes a turn for its own process instead:

```powershell
$ticket = computer begin --kind compile --process $PID
if ($LASTEXITCODE) { throw 'No turn' }
try { Build-MyGame } finally { computer end $ticket }
```

- `begin` waits like `run`, then prints a ticket. It takes the same options, except `--minutes` and `--alone`.
- The turn ends with `end`, or when the process ends. What the script started then lives on, so the script must end it. Nothing here ever ends the process itself. A script whose job has `--reclaim` is only asked to close.
- `computer end <ticket> --only compiler` gives back one thing early and keeps the rest. A job of `run` can do this too: its ticket is in `COMPUTER_JOB`. For example, an editor needs the compiler only while it starts.
- If the script starts other jobs inside its turn, it first sets `COMPUTER_JOB` to the ticket. Without it they are refused, because they could wait for the script itself. `COMPUTER_JOB=0` is for a job that has nothing to do with the script's turn.
- `--process` takes the id that the operating system uses. In Git Bash, `$$` is another number: use `cat /proc/$$/winpid`.

## Settings

`~/.factory-computer/computer.json`:

| Setting | Default | Meaning |
| --- | --- | --- |
| `types` | `gpu`, if the computer has an NVIDIA GPU | Places by type: `inUse` while you use the computer, `away` otherwise |
| `inUseMinutes` | 10 | You use the computer if there was a key or mouse input in the last minutes. An agent's input counts as yours. Where the idle time can't be read (macOS, Linux), you always count as there |
| `graceMinutes` | 30 | How long the place of a dead session is kept |
| `marginMiB` | 2048 | Memory kept free when a job starts. Other programs can still take it later. They can also have more than this command can see: it can't tell how much of the memory in use belongs to which program |
| `programs` | None | Programs that a person uses, by name, where `*` stands for anything. `unless` is the argument that marks a run by a script. `holds` is `jobs` (`--game`) or `measure` (`--editor`) |
| `watchGpu` | Set by `setup` | Whether GPU memory can be read here. If it can, a render waits while a reading fails |
| `kinds` | The table above | What a job of each kind takes. A setting you give changes only that setting of the kind |
