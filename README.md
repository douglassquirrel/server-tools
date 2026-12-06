# server-tools

Small command-line tools for driving servers from a Mac and sharing what is on them: running
commands and long jobs, copying files, keeping a log. Each tool is a Python 3.9 standard-library
program with no daemon and no third-party package, built test-first.

The first tool is **`card`**, which shares one graphics card on a server between several users
(projects, and the person who owns the server) so that their jobs do not fight over the card's
memory. Jobs run one at a time: the owner's first, then short jobs, then long ones. The owner can
reserve the card for a while; a job marked as stoppable is then stopped and put back at the head of
the queue, and one that is not runs to its end first. Every job has a time limit. `card` runs on
the server whose card it shares, keeps its queue in one folder there, and has no background
process: each `card run` waits its own turn. Nothing in it assumes a particular cloud, machine,
user or path.

## Requirements

- On the server: `python3` 3.9 or later (any Linux or macOS server has one), and a folder `card`
  may write in. Nothing else is installed.
- For development: macOS or Linux with Python 3.9 or later.

## Installation

On the server, from a folder of your choice:

```bash
git clone https://github.com/douglassquirrel/server-tools.git
cd server-tools
./card --help
```

Then make the folder that holds the queue, with a `card.conf` naming the owner:

```bash
mkdir -p ~/card-queue
echo 'OWNER=ana' > ~/card-queue/card.conf
export CARD_DIR=~/card-queue
```

Every user of the card must use the same folder (give it with `--dir DIR` or `CARD_DIR`).

## Quick start

```
$ ./card run --who film --limit 45m --dry-run -- make-video --scene 3
card: would queue job 1 for film: make-video --scene 3 (limit 45m, cannot be stopped); nothing ahead of it.
```

## Usage

```
card [--dir DIR] run --who NAME --limit DURATION [--stoppable] [--no-wait] [--dry-run] -- COMMAND [ARG ...]
card [--dir DIR] status [--json]
card [--dir DIR] reserve DURATION [--who NAME] [--dry-run]
card [--dir DIR] release [--dry-run]
card [--dir DIR] wait JOB
```

A duration is a number and a unit, `s`, `m` or `h`: `90s`, `45m`, `2h`.

### The folder and card.conf

`--dir DIR`, or the environment variable `CARD_DIR`, names the folder. It holds `card.conf`, which
you write, and `state.json` and `lock`, which `card` keeps. `card.conf` has `KEY=value` lines;
`#` starts a comment, and a value may be quoted:

```
# The name whose commands come first, and who reserves by default.
OWNER=ana
# The longest limit counted as a short job (default 30m).
SHORT=30m
# How long a job is given to stop when asked, before it is killed (default 60s).
GRACE=60s
```

### card run

Queues the command, waits its turn, then runs it with its arguments exactly as given (never
through a shell), in a process group of its own, and exits with the command's exit code. The
command's output passes straight through; `card`'s own messages go to stderr.

```
$ ./card run --who film --limit 1m -- echo hello
card: job 1 (film) is queued.
card: job 1 cannot be stopped: a reservation will wait for it to end, at most 1m.
card: job 1 starts: echo hello
hello
card: job 1 ended with exit 0 after 0s.
```

- `--who NAME`: whose job it is. The owner's jobs go first.
- `--limit DURATION`: the longest it may run. At its limit it is sent SIGTERM, and SIGKILL after
  `GRACE`.
- `--stoppable`: the job may be stopped for a reservation (SIGTERM, then SIGKILL after `GRACE`)
  and started again from the beginning when the reservation ends. Carrying on from where it got
  is the command's own business. Without it, `card` says before the job starts that it cannot be
  stopped, and a reservation waits for it.
- `--no-wait`: if it cannot start at once, refuse (exit 121) rather than wait.
- `--dry-run`: say what would be queued and what it would wait for; change nothing.

When it waits, it says why, once each time the reason changes: `job 1 (voices) is running, since
07:59Z`, `the card is reserved for ana until 09:00Z`, or `1 job goes first`. To run a long job
that outlives your connection, start `card run` inside `tmux` or `nohup`.

### card status

Reads only. With `--json`, the same facts as one JSON object for programs: `reservation` (or null),
`running` (or null), `waiting` (in turn order) and `ended` (the last ten).

```
$ ./card status
Reserved: for ana until 19:22Z.
Running: nothing.
Waiting: nothing.
Ended lately:
  job 1 (film) ended at 17:22Z with exit 0 after 0s: echo hello
```

### card reserve and card release

`reserve DURATION` holds the card for the owner (or `--who NAME`) for that long, then lets go by
itself. Only the holder's jobs start meanwhile, ahead of the queue. A stoppable job of another
name that is running is stopped and put back at the head of the queue; one that is not stoppable
runs to its end first. Reserving again as the holder replaces the reservation; another name is
refused while it holds.

```
$ ./card reserve 2h
card: reserved for ana until 19:22Z. Nothing is running.
$ ./card release
card: the reservation for ana is ended.
```

### card wait

`wait JOB` returns when that job has ended, printing one line about it, at once if it has already
ended. Run it in the background (over SSH from another machine, if need be) to be told when a job
ends, without a waiting loop of your own.

```
$ ./card wait 1
job 1 (film) ended at 17:22Z with exit 0 after 0s: echo hello
```

A job whose `card run` process has gone (killed with its tmux session, say) is taken off the queue
the next time `card` looks, and shown as gone.

## Errors and exit codes

| Code | Meaning | What to do |
|---|---|---|
| 0 | done; for `run`, the command's own exit code | |
| 2 | bad arguments (a duration that is not one, no command after `--`) | see `--help` |
| 120 | no folder given, the folder or its `card.conf` is missing, `card.conf` is wrong, or `state.json` cannot be read | the message names the fix; a broken `state.json` can be moved aside, losing the queue |
| 121 | refused: `--no-wait` and the job cannot start now, or the card is reserved for another name | wait, or ask for the reservation to be released |
| 122 | the job was still running at its limit and was stopped | give a longer `--limit` |
| 123 | the command could not be started | check its name and path |
| 124 | `card` itself was stopped (Ctrl-C, SIGTERM, SIGHUP); its job was stopped and taken off | |
| 125 | `wait`: no such job, or it ended too long ago to be remembered | `card status` |

Every message goes to stderr, starts with `card:` and says what happened and what to do.

## Testing

```bash
.venv/bin/pytest          # the whole suite: 95 tests, about 3 seconds, coverage 100%
.venv/bin/ruff check .    # lint
```

No test touches the network or a real server. `tests/tier1/` tests pure functions;
`tests/tier2/` runs `card` against stand-in commands kept in `tests/stubs/`, mostly by calling its
`main` in the test's own process with a fake clock, and in three tests by starting it as a
program. `tests/README.md` says more.

Manual check (Tier 3): on a server, in a scratch folder with a `card.conf`, run `./card run --who
me --limit 1m --dry-run -- true`, then without `--dry-run`, then `./card status`.

## Known limitations and non-goals

- `card` does not see or reserve the card from another machine by itself: run it over SSH.
- It cannot pause a job in place: freezing a job keeps its card memory, so a stoppable job is
  stopped and started again instead.
- It does not send mail or notices; `card wait` is how a user learns that a job has ended.
- It knows names, not people: anyone using the folder can reserve or release under any name.
- One card per folder: a server with several cards needs one folder for each.

## Notes for users

- 6 December 2026: `card` is new; `card status --json` added the same day.

## Contributing

Dev tools (pytest, pytest-cov, ruff, pylint, radon, vulture) go in a `.venv/` here:
`python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`.
