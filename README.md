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

The second is **`after-job`**, run on the Mac: it waits for a job on a server to end (a `card` job,
or a tmux session and a line in its log), copies the results home, and, only when asked and only
when it is safe, stops the server with a command you give it. It connects by ssh only to a server
named in your settings file and present in your known_hosts.

The third is **`server-card`**, run on the Mac: a thin front end that runs `card`'s own commands
on the server, so a project takes and releases the card without writing ssh.

The fourth is **`server-run`**, run on the Mac: it runs one command, or a script, on a named server
over ssh, passes the output through as it arrives, and keeps a log that reads as the terminal
would have, with secrets masked. It was written by an open model working from a task and tests set
here, and checked against those tests and read line by line before it was taken in.

The fifth is **`server-copy`**, run on the Mac, a temporary tool: it copies files and folders to a
server (`put`) or from it (`get`), by tar over the same checked ssh, replaces nothing unless asked,
and checks every file at both ends afterwards. A fuller one, with progress and listing, is to
replace it.

The sixth is **`card-view`**, run on the Mac in Terminal: a live page of the card's queue on a
server, in your browser, served on this Mac only while the command runs. It shows what runs, what
waits, who holds the card, the card's memory and the processes using it, and what ended lately, and
looks again by itself. It reads only.

The seventh is **`vmiao-server`**, run on the Mac: it says whether a server on AWS (virtual Miao) is running, where,
since when and at what cost, and starts or stops it, each start or stop only with an OK for that
one action (a dialog on the Mac, or the code a phone's authenticator app shows). After a start it
checks the server's host key and writes the new address into the settings file.

The eighth is **`server-up`**, run on the Mac: it says whether a server answers over ssh (up, not
answering, or not set up), with no AWS key, and changes nothing.

The ninth is **`card-pause`**, run on the Mac by the server's owner: it takes the card for him without stopping
anyone's job, makes the time longer or ends it, and says what runs and waits, in plain words.

The tenth is **`server-settings`**, run on the Mac: `server-settings check` reads the settings file as every tool
does and checks each server as they all check it before contacting it, contacting nothing and writing nothing. Run
it at the start of a long task.

The eleventh is **`server-setup`**, run on the Mac: a server's set-up, in phases: `inspect`, `check` (the card, the
open module, the hold) and `baseline`, which only read; and `hold status|on|off`, which keeps the NVIDIA driver and
its kernel from being replaced unasked; and `driver list|install`, the NVIDIA driver Ubuntu offers it.

The twelfth is **`server-job`**, run on the Mac: a long run on a server that holds no card (a controller that queues
its own card jobs, say), started as a systemd unit of its own so it outlives the connection, and watched, waited for
and stopped from the Mac.

The thirteenth is **`server-boot`**, run on the machine itself: one program of a project's kept running from the machine's start, with nobody logged in
and no time limit, as a systemd unit of its own (a page that answers on 127.0.0.1, say), and looked at, stopped, started again after a release and taken away.

The fourteenth is **`leak-check`**, run on the machine itself after a private session: whether a marker word is anywhere on it, in memory or on its disks, and what was
written to the disks that are kept since it started.

The fifteenth is **`cleanroom`**, run on the machine itself: it opens and closes every encrypted private drive, so that a session's files, its command log and what programs write land on the drive, and
nothing is left on the machine.

## Requirements

- On the server: `python3` 3.9 or later (any Linux or macOS server has one), and a folder `card`
  may write in. Nothing else is installed. For `after-job`, also `tar`, `tail`, `who` and, with
  `--tmux`, `tmux`, which any Linux server has. For `server-copy`, `tar` and `python3`.
- On the Mac, for `after-job`, `server-card`, `server-run` and `server-copy`: `ssh` and `tar`, which macOS has. On the server, for `--card-job` or
  `--stop`: `card` from server-tools 3959c15 or later (the first with `status --json`).
- On the Mac, for `vmiao-server`: the AWS command-line tool (`brew install awscli`), an AWS key that
  may describe, start and stop the one instance, and a secret set holding it (see "vmiao-server").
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

On the Mac, the tools that reach a server (`server-card`, `card-pause`, `after-job`, `server-run`, `server-copy`,
`server-up`, `card-view`, `vmiao-server`), and `server-settings`, which checks it, read one settings file (see "The settings file" under after-job). They look for
it in `--settings FILE`, then in `SERVER_TOOLS_SETTINGS`, then as `servers.conf` in the folder you run them from. To
run them from any folder, name it once in your shell's startup file (`~/.zshrc` for Terminal's zsh), then open a new
Terminal window:

```bash
echo 'export SERVER_TOOLS_SETTINGS="$HOME/servers/servers.conf"' >> ~/.zshrc
```

(with your own file's path in place of `$HOME/servers/servers.conf`).

## Quick start

```
$ ./card run --who film --name "scene 3" --limit 45m --dry-run -- make-video --scene 3
card: would queue job 1 for film: make-video --scene 3 (limit 45m, cannot be stopped); nothing ahead of it.
```

## Usage

```
card [--dir DIR] run --who NAME --name TEXT --limit DURATION [--stoppable] [--no-wait] [--no-output] [--dry-run] -- COMMAND [ARG ...]
card [--dir DIR] status [--json]
card [--dir DIR] reserve DURATION [--who NAME] [--wait] [--dry-run]
card [--dir DIR] release [--who NAME] [--free] [--dry-run]
card [--dir DIR] usage [--since YYYY-MM-DD] [--json]
card [--dir DIR] wait JOB [--output]
card [--dir DIR] stop JOB [--who NAME]
```

A duration is a number and a unit, `s`, `m` or `h`: `90s`, `45m`, `2h`.

### The folder and card.conf

`--dir DIR`, or the environment variable `CARD_DIR`, names the folder. It holds `card.conf`, which
you write, and `state.json`, `lock`, `usage.log` and `output/`, which `card` keeps. `card.conf` has `KEY=value` lines;
`#` starts a comment, and a value may be quoted:

```
# The name whose commands come first, and who reserves by default.
OWNER=ana
# The longest limit counted as a short job (default 30m).
SHORT=30m
# How long a job is given to stop when asked, before it is killed (default 60s).
GRACE=60s
# Optional: a command that empties the card, for release --free (here, ComfyUI's own call).
FREE=curl -s -X POST http://127.0.0.1:8188/free -H "Content-Type: application/json" -d '{"unload_models": true, "free_memory": true}'
# Optional: a command whose first line says the card's memory in use, for status.
MEMORY=nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
# Optional: the command that stops the server, with its own delay, for stop-after; and the one that calls it off.
SHUTDOWN=shutdown -h +10
SHUTDOWN_CANCEL=shutdown -c
# Optional: the folder of service files, for card services (relative to this folder, or whole).
SERVICES=services
# Optional: the long-jobs window, in UTC (it may cross midnight): see "card window and the long-jobs window".
LONG_WINDOW=00:00-06:30
# Optional: yes runs each service's START in a systemd scope of its own (systemd-run --scope), so that only its STOP
# ends it, not the end of the unit or ssh session of whatever card run started it; no, or no line: as before.
SCOPE=yes
# Optional: a folder that must be a disk of its own (a device under /dev/ mounted exactly there) for a job to run: with no such disk, card refuses a job, both
# when it is taken and when its turn comes, saying that what is written there would be lost at the next restart (exit 130). No line: nothing is checked.
WORK_DISK=/data/work
```

### card run

Queues the command, waits its turn, then runs it with its arguments exactly as given (never
through a shell), in a process group of its own, and exits with the command's exit code. The
command's output passes through as it comes (its stdout to stdout, its stderr to stderr); `card`'s
own messages go to stderr.

**Every job outlives the connection that started it.** If `card run` is hung up (the ssh connection
dropped, the terminal closed), or its own output can no longer be written, it carries on without a
word: the job waits its turn, runs to its end, and its end is recorded, as if nothing had happened.
Everything the job writes, and `card`'s own lines about it, is also kept in `output/N.log` in the
folder (readable by `card`'s user only), for `card wait N --output`; it goes when `card` forgets the
job's end (it remembers the last 50). Ctrl-C and SIGTERM still stop the job (exit 124).

**A job leaves nothing behind.** card runs each job in a process group of its own. When the job's command ends,
whichever way, anything it started that is still running in that group (a model server left loaded, say) is asked to
stop (SIGTERM), and killed after GRACE if it has not: `card: job N left processes running in its process group; card
ended them.` The job's exit code is its own, as before. A process that left the group on purpose (`setsid`, a daemon
that detaches) is not seen; nor is anything when `ps` cannot be run.

```
$ ./card run --who film --name "hello" --limit 1m -- echo hello
card: job 1 "hello" (film) is queued.
card: job 1 cannot be stopped: a reservation will wait for it to end, at most 1m.
card: job 1 starts: echo hello
hello
card: job 1 ended with exit 0 after 0s.
```

- `--who NAME`: whose job it is. The owner's jobs go first.
- `--name TEXT` (needed): a very short name for the job, 1 to 40 characters on one line, such as
  `"edit-video test"`. card then speaks of it by number and name, `job 1 "edit-video test" (film)`,
  in its own lines, in `status` (and `status --json`'s `name`), in `wait` and in `card-view`. A job
  without one is refused (exit 2), and nothing is queued.
- `--limit DURATION`: the longest it may run. At its limit it is sent SIGTERM, and SIGKILL after
  `GRACE`.
- `--expect DURATION`: the time the job is expected to take, at most its limit (more is refused, exit 2). card counts
  the job short or long by it, not by the limit, which stays the ceiling. `card status` and `--dry-run` show it
  (`limit 10m, expected 2m, ...`); a job that runs past it goes on to its limit, and its ending line says so:
  `job 4 (film) ended at 01:12Z with exit 0 after 14m, over its expected 3m: ...`.
- `--stoppable`: the job may be stopped for a reservation (SIGTERM, then SIGKILL after `GRACE`)
  and started again from the beginning when the reservation ends. Carrying on from where it got
  is the command's own business. Without it, `card` says before the job starts that it cannot be
  stopped, and a reservation waits for it.
- `--no-wait`: if it cannot start at once, refuse (exit 121) rather than wait.
- `--no-output`: the job's output goes nowhere: its stdout and stderr go to `/dev/null`, nothing of them is kept in `output/N.log` and nothing is copied to card's own
  streams (for a job that serves private words). Card's own lines about the job (queued, starts, ended) are said and kept as for any job, and its end is recorded as
  for any job (21 December 2026).
- `--uses NAME` (again for more): a service the job uses (see "card services"). `--keeps NAME` (again for
  more): a service to be left loaded although the job does not use it. Each name must be a service
  card can use: one that is not there, or cannot be used, or a name given to both, is refused before
  anything is queued (121, or 2 for both), saying why. They are kept on the job and shown by
  `status`, as `limit 1m, cannot be stopped; uses alpha and beta; keeps gamma: COMMAND`, and in
  `status --json` (`uses`, `keeps`). **Before the job starts, card stops every loaded service it neither uses nor keeps**
  (loaded: card started it, or its HEALTH answers), saying `card: job N: stopping NAME (not used by this job).`; a
  STOP that fails refuses the job (exit 130, its command never run). **Then it starts each service the job uses that
  does not answer, in the order the job names them (`--uses` first to last)** (`card: job N: starting NAME.`), in a session of its own, and asks its HEALTH every 2 s until it
  answers (`card: job N: NAME answers, after 42s.`) or its WAIT runs out, or HEALTH exits 3, meaning down (`NAME's HEALTH
  says it is down`: no more waiting); one that will not start or answer is stopped
  again and refuses the job (130). The job's `--limit` counts from its own command, after the loading. A job naming
  neither needs no services folder. **Before each START, with MEMORY in card.conf, card checks the service's NEEDS
  twice:** against the memory really free (waiting up to 30 seconds for it), and, added to the NEEDS of every other
  service whose HEALTH answers now (one on card's record that does not answer is not counted: it may have died
  unseen), against the card's whole memory, so that a service that starts small and grows (ComfyUI) is not
  started beside another whose share leaves it no room. Over the card: the job is refused at once, 130, `card: job 5:
  beta needs 58G, and the services loaded need alpha (38G): together 96.0G, more than the card's whole 95.6G: the job
  is not run.` A service with no NEEDS counts as nothing.
- `--dry-run`: say what would be queued and what it would wait for; change nothing.

When it waits, it says why, once each time the reason changes: `job 1 (voices) is running, since
07:59Z`, `the card is reserved for ana until 09:00Z`, or `1 job goes first`.

### card status

Reads only. With `--json`, the same facts as one JSON object for programs: `reservation` (or null),
`running` (or null), `waiting` (in turn order) and `ended` (the last ten); and `short`, card.conf's SHORT in seconds
as the file has it now, with a `short` on the running job and each waiting one, true when card counts it as short
(its size, or its limit if it has none, at most SHORT).

When card was put on the server by `server-card install`, status starts with the version installed, from the
INSTALLED file beside its code: `Installed: server-tools 1eb23c3a1b2c (2026-12-10T16:05:00Z).`; `--json` gains
`installed` (`what`, `when`). A card without that file says nothing of it.

With a SERVICES folder in card.conf, a line after the memory line says what card has loaded on the card, from its
own record (it asks no service anything): `Loaded: alpha since 07:52Z (job 5); beta since 07:58Z (not started by
card).`, or `Loaded: nothing.`; `--json` gains `loaded`, the record as kept (`{"alpha": {"since": SECONDS, "job":
5}}`).

```
$ ./card status
Reserved: for ana until 19:22Z.
Running: nothing.
Waiting: nothing.
Ended lately:
  job 1 (film) ended at 17:22Z with exit 0 after 0s: echo hello
```

### card window and the long-jobs window

With `LONG_WINDOW=HH:MM-HH:MM` in card.conf (UTC; it may cross midnight, as `22:00-04:00`), long jobs wait for the
window. A job's **size** is its `--expect`, else its `--limit`, plus, for each service it `--uses` that card has not
on its record as loaded when the job is queued, how long that service's last start took to answer (card keeps it under
`starts` in its state), or its `WAIT` if card has never seen it start; a job is **long** when its size is over `SHORT`,
and jobs are ranked short or long by their size. Then:

- A project's long job that cannot be stopped is **held** outside the window, and inside it too when it would not end
  before the window shuts. A held job keeps its place among the long jobs; card passes over it to the next job that
  may start. `card run` says `job 4 waits: held for the long-jobs window, 00:00Z to 06:30Z.` (or `held: it would not
  end before the long-jobs window shuts at 06:30Z`); `--no-wait` refuses it with those words (121).
- A long job that can be stopped (`--stoppable`) may run by day while no short job waits. When a short job comes, it
  is stopped, put back among the long jobs (not at the head of the queue, as after a reservation), and started again
  from the beginning once no short job waits: `job 4 is stopped for job 5, a short job, outside the long-jobs window;
  it will start again when no short job waits.` Inside the window it is never stopped for a short job. It gives way
  while card is still starting a service it uses, too: the service being started is stopped first.
- The owner's jobs are never held or stopped for the window (PLAN.md, open question 48).
- Without `LONG_WINDOW`, nothing changes.
- card reads card.conf each time it looks at the queue, so a change to SHORT or LONG_WINDOW counts at once for every
  `card run`, those already waiting included. If card.conf is then wrong or gone, card goes on with the settings it read
  last and says so once: `card: card.conf cannot be used now (card.conf line 5: unknown setting 'COLOUR': ...); card
  goes on with the settings it read last.` (A wrong card.conf is still refused when a `card run` starts.)

`card window open` or `card window close` (the owner only; `--who` defaults to OWNER) opens or shuts the window by
hand until its next edge by its hours: opened at 08:00Z with the hours 00:00-06:30, it stays open until 00:00Z and
then by its hours until 06:30Z. Opened by hand, a long job starts whatever its size. It prints the status line:

```
Long-jobs window: 00:00Z to 06:30Z, open: opened by ana until 00:00Z, then by its hours.
```

`card status` shows the window after the reservation lines (`Long-jobs window: 00:00Z to 06:30Z, shut (opens in
16h).`), and each held job's reason before its limit: `job 2 (film), held for the long-jobs window, 00:00Z to 06:30Z;
limit 2h, cannot be stopped: make video`. `--json` gains `long_window` (`hours`, `open`, `next_edge`, `set_by`, the
name that set it by hand or null) and `held` (the reason, or null) on each waiting job.

### card reserve and card release

`reserve DURATION` holds the card for the owner (or `--who NAME`) for that long, then lets go by
itself. Only the holder's jobs start meanwhile, ahead of the queue. A stoppable job of another
name that is running is stopped and put back at the head of the queue; one that is not stoppable
runs to its end first. Reserving again as the holder replaces the reservation. Another name is
refused while it holds; with `--wait` it queues instead (the owner's ahead of the others'), and
takes the card when its turn comes. `status` lists the reservations waiting.

`--after-current` makes a reservation that stops nobody. If another name's job is running
(stoppable or not), it is left to run, and the reservation begins when it ends, for the whole
duration from then; meanwhile it holds the card as any reservation does, and never runs out.
With nothing running, or the holder's own job running, it is an ordinary reservation. `status`
shows a waiting one as `Reserved: for local-llm-trial for 15m once job 397 ends.`, and `release`
ends it as any other.

```
$ ./card reserve 15m --after-current
card: reserved for ana for 15m once job 1 (film) ends; it is left to run, and ends by 08:59Z at the latest.
```

`release` ends the reservation now; with `--who NAME`, only if that name holds it. With `--free`
it then runs `FREE` from `card.conf` and prints what it says, so the next holder finds the card
empty (exit 126 if it fails). Services that keep a model loaded with no call to unload it (vLLM)
are not emptied this way: stopping them is their own project's job.

```
$ ./card reserve 2h
card: reserved for ana until 19:22Z. Nothing is running.
$ ./card release
card: the reservation for ana is ended.
```

### card usage

Each job that ran, and each reservation when it ends, adds a line to `usage.log` in the folder:
who, from, to. `usage [--since YYYY-MM-DD] [--json]` sums the finished use by name, to share the
server's cost; a job run during its own project's reservation counts under both. Reads only.

```
$ ./card usage
No use of the card recorded yet.
```

### card wait

`wait JOB` returns when that job has ended, printing one line about it, at once if it has already
ended, and exits with the code `card run` gave the job: the command's own, or 122 (stopped at its
limit), 123 (could not start), 124 (stopped with `card` itself), 127 (its `card run` process had
gone) or 128 (stopped with `card stop`). Run it in the background (over SSH from another machine, if
need be) to be told when a job ends, without a waiting loop of your own; a session whose connection
dropped while `card run` ran gets the job's code and output back this way.

```
$ ./card wait 1
job 1 (film) ended at 23:04Z with exit 0 after 0s: echo hello
```

With `--output`, the job's kept output comes first on stdout, and the line goes to stderr:

```
$ ./card wait 1 --output
card: job 1 (film) is queued.
card: job 1 cannot be stopped: a reservation will wait for it to end, at most 1m.
card: job 1 starts: echo hello
hello
card: job 1 ended with exit 0 after 0s.
job 1 (film) ended at 23:04Z with exit 0 after 0s: echo hello
```

A job whose `card run` process has gone (killed, say) is taken off the queue the next time `card`
looks, and shown as gone. So is every job, and every reservation waiting, queued before the machine last started: card keeps the
boot's id with each, so that another process with the same number cannot keep a gone job on the queue.

### card log

```
card [--dir DIR] log JOB
```

Prints the kept output of a job (`output/N.log` in card's folder) on stdout, exactly as it was kept, **whether the job waits, runs or has ended, and never waits**: `wait JOB --output` prints it only
after the job has ended. A job that kept no output says so on stderr (`card: job 3 kept no output.`), and exits 0; a job that is not there is refused (125, as `wait` refuses it). It writes and changes
nothing. It is for the login that may run card as the service account (the sudoers rule of `server-setup service-account` names card, so every verb is allowed) and cannot read `output/`, which only the
account enters: `sudo -n -u miao /data/work/server-tools/current/card --dir /data/card-queue log 3`. (Built 21 December 2026 by Miao, tasks 173 and 174; not yet tried on a machine.)

### card stop

`stop JOB` stops a job on purpose: one waiting is taken off the queue, and one running is stopped by
its own `card run` (SIGTERM, then SIGKILL after `GRACE`), which then exits 128. `stop` returns once
the job has ended, with the line `wait` would print. With `--who NAME` it stops the job only if it is
that name's (121 if not); 125 if there is no such job, or it has already ended.

```
$ ./card stop 2
card: job 2 (film) is being stopped.
job 2 (film) stopped by card stop at 23:04Z after 1s: sleep 600
```

### card stop-after and cancel-stop

```
card [--dir DIR] stop-after JOB --who NAME [--within DURATION] [--dry-run]
card [--dir DIR] cancel-stop [--who NAME]
```

`stop-after JOB` plans that the server stops itself once that job has ended **and the card is
empty**: nothing running or waiting, no reservation, none waiting to reserve. A job anyone queues
meanwhile keeps the card busy, so nobody's work is cut off. `card` looks at every change of its
state, and runs `SHUTDOWN` from `card.conf` once (the delay is the command's own: `shutdown -h
+10` gives ten minutes). The plan lapses after `--within` (default 12h, at most 24h). One plan at a
time; JOB must be waiting or running. `cancel-stop` ends the plan, and if `SHUTDOWN` has already
run, calls it off with `SHUTDOWN_CANCEL`. `status` shows the plan.

`card` does not check anyone's OK for the stop: on the Mac, `vmiao-server stop-after` asks for it
and then runs this. It is bookkeeping, not a lock. Without `SHUTDOWN` in `card.conf`, it is
refused.

```
$ ./card stop-after 1 --who local-llm-trial
card: the server will stop after job 1 "scene" (film) ends and the card is empty, until 06:43Z.
$ ./card status
Reserved: no.
Server stop: after job 1 ends and the card is empty, until 06:43Z (local-llm-trial).
Running: job 1 "scene" (film) since 18:43Z, limit 1m, cannot be stopped: sleep 3
Waiting: nothing.
Ended lately: nothing.
```

Once job 1 has ended, `status` says `Server stop: asked of the server at 18:43Z, after job 1
(local-llm-trial).`, and:

```
$ ./card cancel-stop
card: the planned server stop after job 1 is cancelled; the server's shutdown was called off (SHUTDOWN_CANCEL ran).
```

### card services

```
card [--dir DIR] services [--json]
card [--dir DIR] services --check NAME
```

A service is a program that jobs share on the card, started and stopped by commands its own
project writes. Each one is a file `NAME.conf` in the folder `SERVICES` names in `card.conf`, in
`card.conf`'s own form, with `START`, `STOP` and `HEALTH` (commands), `MAINTAINER` (who keeps the
file; shown, never enforced) and, optionally, `NEEDS` (the card memory it needs, as `86G` or `512M`: with `MEMORY` in card.conf, checked before START, below) and
`WAIT` (how long `card` waits for `HEALTH` to answer after `START`, in card's durations: 90s, 20m;
10m if not given; `services --json` gives it as `wait`, in seconds):

```
# kept by film-director-tools
START=sh -c "echo starting"
STOP=/bin/echo stopping
HEALTH=/bin/echo ok
MAINTAINER=film-director-tools
NEEDS=40G
WAIT=20m
```

A service that answers over HTTP, a language model above all, may also say where and how, so that a job using it can
learn that from `card services --json`; each line is optional:

- `ENDPOINT`: the URL it answers at; it must begin `http://` or `https://` and hold no space.
- `MODEL`: the name a request sends, as any text.
- `CONTEXT`: the context window in tokens it was started with, a whole number (the digits 0 to 9, not 0).

- `SANDBOX` (21 December 2026; model-manager's Request 49): the name of a sandbox set (1 to 40 of `a-z`, `0-9` and `-`). The service's START then runs in a transient
  systemd unit `card-svc-NAME` (`systemd-run --collect -p Type=oneshot -p RemainAfterExit=yes`, with the set's fixed sandbox lines: see `server-boot add --sandbox`), not as a plain
  child or in a `SCOPE=` scope (the sandbox wins). The set is `/etc/card-sandbox/SET.conf`, read afresh at each start; one with no file or a wrong one makes the service
  unusable (said by `services`, `services --check` and `run --uses`), and a start whose memory disk is not mounted is refused (130) before anything is started. STOP
  runs `systemctl stop card-svc-NAME` first, then the service's own STOP, also when the set has gone since (a loaded service is always stoppable); a unit that is not there
  is harmless. `services` shows `sandbox: SET`, and `--json` has `sandbox`. **Tried on a Lima machine on 21 December 2026 (a START that returns at once and leaves a child in its own session: the child, the pid file in the memory disk, STOP and HEALTH all fine; card run inside a sandboxed unit worked as root, which starts its own sandboxed unit); not yet on virtual Miao, and not as a user other than root.**

A bad one makes the file unusable, with the line and why (`chat.conf line 9: CONTEXT: 'lots' is not a whole number
of tokens: give one such as 131072`). `services` shows each one given after `health:`; `--json` gives `endpoint`,
`model` and `context` for every service, null where not given. From an invented folder:

```
$ ./card services
chat (model-manager-tools), needs 60G
  start: sh -c 'echo starting'
  stop: /bin/echo stopping
  health: /bin/echo ok
  endpoint: http://127.0.0.1:8000/v1/chat/completions
  model: example/chat-model
  context: 131072 tokens
$ ./card services --json
{"services": [{"name": "chat", "start": ["sh", "-c", "echo starting"], "stop": ["/bin/echo", "stopping"], "health": ["/bin/echo", "ok"], "maintainer": "model-manager-tools", "needs": "60G", "wait": 600, "endpoint": "http://127.0.0.1:8000/v1/chat/completions", "model": "example/chat-model", "context": 131072}], "unusable": []}
```

Before a job runs, `card run` stops the loaded services the job neither uses nor keeps, and starts those
it uses that do not answer (see "card run"). Because `START` and `STOP`
will run as `card`'s own user, a file anyone else could change is never used: the folder and each
file must be owned by that user **or by root** (21 December 2026: a release's `services/` folder, which root owns so that the service account cannot change its own code, can be the folder; a third user's is never used) and not writable by group or others, and each file must be a plain
file, not a link. NAME is letters, digits, `.`, `_` and `-`, starting with a letter or digit; other
files in the folder are passed over.

`services` lists each service in name order, then each file that cannot be used, with why, and
exits 129 if there is one; `--json` gives the same as `{"services": [...], "unusable": [{"name",
"why"}]}`. `services --check NAME` reads that one file the same way and looks whether each
command's program is there (a path that can be run, or found on PATH); it runs nothing. From an
invented folder:

```
$ ./card services
painter (film-director-tools), needs 40G
  start: sh -c 'echo starting'
  stop: /bin/echo stopping
  health: /bin/echo ok
broken: cannot be used: broken.conf has no HEALTH: a service file needs START, STOP, HEALTH and MAINTAINER
$ ./card services --check painter
card: service painter: the file is right, and its programs are there (sh, /bin/echo, /bin/echo).
$ ./card services --check paint
card: there is no service 'paint': the services are broken and painter
```

Without `SERVICES` in `card.conf`, `services` says `No services: card.conf names no SERVICES
folder.` and exits 0.

With `MEMORY` in `card.conf`, the list ends with the services on card's record of those loaded (those it started,
whose HEALTH it is not asked here), their NEEDS, the sum and the card's whole memory, and `--json` gives the same as
`"loaded": {"services": [{"name", "needs"}], "needs_mib", "total_mib"}` (null without MEMORY, or when it cannot be
read). From an invented folder:
```
loaded: alpha (38G), beta (58G): 96.0G of the card's 95.6G
```

### card install-release

```
card install-release FILE [--projects FOLDER] [--allow-older] [--dry-run]
card install-release --back NAME [--projects FOLDER] [--dry-run]
```

On the box, by hand, as the user who owns `/data/work` (root): puts a release file from the stick in `FOLDER/NAME/releases/ID` and
switches `FOLDER/NAME/current` to it by one rename. The stick may be mounted read only: the file is read and never changed.
**No card folder and no `card.conf` are needed.** FOLDER is the projects folder: `--projects`, else the one card is installed in
(`PROJECTS/server-tools/releases/ID`; from a checkout it is refused, 2: give `--projects`). With the read-only root on, only
`/data/work` is written, so it works with no maintenance start.

It checks the file whole first (the header, the size, the SHA-256, the project's name, and that no member of the tar is an absolute
path, has `..` or is a link out of the release): a file damaged or cut short is refused (132) and **nothing is changed**. It
unpacks into `releases/ID.partial` and renames it whole, and only then switches `current`, so a stick pulled out half-way leaves
`current` as it was (a `.partial` left is cleared at the next run). Files keep their execute bits and lose write for group and others;
`INSTALLED` holds `NAME ID`, the time of the install and `made: TIME`. **Nothing old is deleted, and a program running keeps the
code it started with.** Whether it must be stopped before `current` is switched is each project's to say.

- The same release again: `card: nothing to do: NAME ID is the current release already.`, exit 0, nothing changed.
- **An older release** (its `made` before the current one's) is refused (132), naming `--back`; `--allow-older` installs it all the same.
- A release already on the box is switched to without being unpacked again.
- **`--back NAME`** is the way back: it switches `current` to the release installed just before the current one (by the time in
  `INSTALLED`), one step at a time. Two installs in the same second cannot be told apart (it says there is no release before).
- `--dry-run` says what would be done and changes nothing.

```
$ card install-release /mnt/t7/film-try/releases/film-try-92712a2e2c7b.release
card: installed film-try 92712a2e2c7b (made 2026-12-19T11:02:44Z): /data/work/film-try/current now points to releases/92712a2e2c7b (it pointed nowhere).
$ card install-release --back film-try
card: went back: /data/work/film-try/current now points to releases/7c8452c0ac5c (film-try 7c8452c0ac5c, installed 2026-12-19T11:03:07Z; it pointed to releases/1fe2d0179eab).
```

(Tried on a throwaway Ubuntu machine: three releases from a second disk mounted read only, two restarts with the read-only root on; `/data/work`
kept every release and `current`, a file written in `/etc` was gone. Not yet on the real box, or from a real stick: what device the
stick has and whether the box's kernel mounts its filesystem is a check by hand on the day.) Exit codes: 132 the file is refused or
cannot be read, an older release without `--allow-older`, or no release to go back to; 133 the release could not be put in its folder, or
`current` could not be switched; 2 bad arguments.

## after-job

```
after-job [--settings FILE] [--dry-run] NAME --card-job N [--expect-exit CODE] [options]
after-job [--settings FILE] [--dry-run] NAME --tmux SESSION --log PATH --marker TEXT [options]
options: [--copy SERVER_PATH LOCAL_FOLDER]... [--exclude PATTERN]... [--stop] [--ignore-user NAME]... [--give-up DURATION]
```

### The settings file

`--settings FILE`, by default `servers.conf` in the working folder. Relative paths in it are from
its own folder, and `~` is your home folder:

```
[project]
log = server-log
known_hosts = known_hosts

[server gex]
address = 203.0.113.7
user = root
key = keys/id_example
# optional: port = 22
# the card command on the server (needed for --card-job and --stop)
card = /srv/card/card --dir /srv/card-queue
# commands run here, on the Mac, to stop the server and to say its state (needed for --stop)
stop = ./stop-my-server
state = ./say-server-state
# optional: the command on the server listing the processes using the card (for card-view)
processes = nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader
# optional: the command on the server printing llama-swap's /running (for card-view's llama-swap line)
llama_swap = curl -s -m 3 http://127.0.0.1:8090/running
```

A server's section may also name `projects = FOLDER`, an absolute folder on the server under which
each project has a folder of its own, `FOLDER/PROJECT`, PROJECT being its name (`/data/work`, so
film-director-tools' own folder is `/data/work/film-director-tools`). It is the one folder within
which `server-copy rm` and `get --remove` let that project remove its files. There is no map to keep:
a project's folder is its name, by convention.

A server must be in this file, and its address must have a line in the `known_hosts` named here
(`after-job` never adds one), or it is refused before anything connects. ssh is run with that
known_hosts only, the key given, `BatchMode` and `StrictHostKeyChecking=yes`. The stop and state
commands are split into words as a shell would, and run without one.

### What it does

1. **Waits** for the job to end, asking the server every minute on a new connection: with
   `--card-job N`, until `card status --json` shows job N ended; with `--tmux SESSION`, until the
   tmux session has gone. It says when it starts waiting (once the server has answered), and each
   hour that it is still waiting. A lost connection (ssh timing out or refused) is asked again each
   minute, and it says when the connection is back. After `--give-up` (default 1h) of failed tries
   it gives up, stops nothing, and says the server may still be running and costing. Time the Mac
   spends asleep does not count towards `--give-up`.
2. **Copies** each `--copy SERVER_PATH LOCAL_FOLDER`, whatever the job's outcome, by rsync as `server-copy home`
   copies (the Mac's own rsync over the same checked ssh), leaving out `--exclude` patterns (rsync's: `*.safetensors`,
   `big dir/`), into LOCAL_FOLDER (made if missing). Only what changed comes: a file already there with the same size
   and time is left alone, and one that differs is replaced; nothing is deleted. A copy cut off by a lost connection
   carries on where it stopped once the connection is back, and the server is never stopped on a copy that did not
   finish. SERVER_PATH must be given from `/`, and LOCAL_FOLDER must not be a file: both are refused at the start,
   before anything connects (exit 2).
3. **Checks the outcome:** a card job must have ended by itself with exit `--expect-exit` (default
   0); a tmux job must have `--marker` in the last five lines of `--log`.
4. **Stops**, only with `--stop`, only if the outcome is right, every copy worked, card has nothing
   running or waiting and no reservation, and nobody is logged in (`who`) but `--ignore-user`
   names. Then it runs `stop`, then `state`, and prints their output.

Every step goes to stdout with its UTC time, and to `after-job-YYYY-MM-DD.log` in the project's
log folder. The last line says how it ended. From a test run against an invented server (its long
temporary paths shortened here):

```
08:00:00Z gex: waiting for card job 7.
08:03:00Z gex: job 7 ended with exit 0.
08:03:00Z gex: copied /srv/results to /Users/me/results: 3 files came, 20 bytes.
08:03:00Z gex: safe to stop: card is idle and nobody is logged in.
08:03:00Z gex: stop: stopping the server
08:03:00Z gex: state: stopped
08:03:00Z gex: stopped gex after job 7.
```

**What it needs from the Mac.** While it runs, `after-job` keeps the Mac from idle sleep itself
(macOS's `caffeinate -i`, for as long as `after-job` runs), so there is no need to wrap it in
`caffeinate`. A closed lid, or sleep chosen from the menu, still puts the Mac to sleep: then nothing
is asked until it wakes. Time asleep does not count towards `--give-up`; an ssh call open when the
Mac slept ends within about three minutes of waking (ssh's keep-alive) and is asked again. The
Mac needs a network that the server's firewall lets in; on another network every try fails until
`--give-up`.

`--dry-run` connects once, says where the job stands, what it would wait for and copy, and
whether it would stop as things are now; it copies, stops and logs nothing.

```
$ after-job gpu --card-job 7
after-job: there is no server 'gpu' in the settings file: it has gex
```

### Exit codes

| Code | Meaning |
|---|---|
| 0 | done: the job ended as expected (and, with `--stop`, the server was stopped) |
| 2 | bad arguments |
| 120 | the settings file is missing or wrong, or lacks `card`, `stop` or `state` for this run |
| 121 | the server is refused: not in the settings file, or not in known_hosts |
| 122 | the server's key cannot be read |
| 123 | gave up: no connection for the `--give-up` time; nothing stopped |
| 124 | the job did not end as expected, or card or tmux did not answer; nothing stopped |
| 125 | a copy failed; nothing stopped |
| 126 | not safe to stop (a card job, a reservation, someone logged in); nothing stopped |
| 127 | the stop or state command failed or could not start |
| 130 | interrupted (Ctrl-C); nothing stopped |

## server-card

```
server-card [--settings FILE] [--server NAME] VERB [card's own arguments for VERB]
```

Run on the Mac, so a project takes and releases the card on a server without writing ssh. VERB is
one of `card`'s own: `status`, `reserve`, `release`, `run`, `wait`, `usage`, `stop`, `services`, `cancel-stop` and `window` (or `install` and `bundle`, server-card's own: below); its arguments are
passed to `card` on the server exactly as given, and `card`'s output and exit code come back.

```
server-card reserve 2h --who film-director --wait
server-card run --who film-director --name "scene 3" --limit 45m -- make-video --scene 3
server-card release --who film-director --free
server-card status
server-card usage --since 2026-12-01
server-card wait 7 --output
server-card stop 7 --who film-director
server-card services --check comfyui
server-card cancel-stop --who local-llm-trial
```

It reads the same settings file as `after-job` (the server's `card` line names the `card`
command there), and connects, with the same checks, only to a server named there and in its
known_hosts. `--server NAME` picks one; with only one server in the file it may be left out.

**One settings file for every project:** without `--settings`, both `server-card` and `after-job`
read the file named by `SERVER_TOOLS_SETTINGS`, else `servers.conf` in the working folder. Projects
that share a server set `SERVER_TOOLS_SETTINGS` to one file (here, `~/projects/servers/servers.conf`,
with its known_hosts beside it); when the server's address changes at a start, whoever starts it
writes the new address there once.

It never starts or stops a server. Connections are not retried: a server it cannot reach is exit
143, and ssh's own line says why. A `run` ended on the Mac (Ctrl-C, a lost connection) is not
stopped on the server: the job goes on to its end there. `server-card wait N --output` gives its
code and output when it has ended, and `server-card stop N` stops it on purpose. The job's number is
in `card`'s first line, `card: job N (NAME) is queued.`

| Code | Meaning |
|---|---|
| card's own | whatever `card` on the server returned (see its table below) |
| 2 | bad arguments, or a verb `card` does not have |
| 140 | the settings file is missing or wrong, names no `card` for the server (or, for `install`, no `projects` folder), or names several servers and `--server` names none |
| 141 | the server is refused: not in the settings file, or not in known_hosts |
| 142 | the server's key cannot be read |
| 143 | the server cannot be reached (it may be stopped) |
| 144 | `install`, `bundle`: it could not be done (no commit, changes not committed, git failing, or the copy failing on the server: the message says which) |

### server-card install

```
server-card [--settings FILE] [--server NAME] install [--commit REF] [--sudo] [--dry-run]
server-card [--settings FILE] [--server NAME] install --who PROJECT --checkout FOLDER [--commit REF] [--dry-run]
```

The first form puts this checkout's card onto the server; the second, another project's checkout into that project's
own folder there (see "Another project's checkout", below).

Puts this checkout's `card`, `server-job` and `servertools/` onto the server, from the Mac. It is server-card's own verb, not
`card`'s. Its folder on the server is this project's own by the projects convention, `PROJECTS/server-tools`, PROJECTS
being the server's `projects` setting (`/data/work/server-tools` on virtual Miao; without one, 140). install takes the
checkout's latest commit (refusing if `card`, `server-job` or `servertools/` has changes not committed, so what goes is exactly
that commit), makes the archive with `git archive` on the Mac, sends it in one
ssh call, unpacks it into `FOLDER/releases/ID` (ID: the commit's first 12 characters; a copy cut short is left as
`ID.partial` and never used), writes `INSTALLED` there (the commit and the time), takes away the group's and
others' write permission from everything in it (git's archive carries 664 and 775, and card refuses a service file
others can write), and then switches the link `FOLDER/current` to it in one step. A release already on the server is
switched to as it is, unpacked and changed no further. A job already running keeps the code it started with; nothing old is deleted;
card's queue folder and `card.conf` are not touched. It never starts the server. The settings' `card` line then names
`FOLDER/current/card`.

**Only what changed is sent** (15 December 2026, Request 23). Before sending, install asks the server, in one ssh call, what the
release now live (`current`) holds: each file's SHA-256 and mode. It then sends only the files that are new or differ, in the same
archive form, with a list of the others, and the server makes each of those a hard link to the same file of that release: so the new
release is still a whole, separate folder (`ID.partial` until done; nothing old is deleted), its unchanged files sharing their bytes
with the old release's on the disk. It says `server-card: sent 1 of 5 files (12 of 300059 bytes); the rest are linked from
releases/1eb23c3a1b2c.` before the usual line. A damaged file in the live release (its hash or mode differs) is sent again. Nothing
is shared with a release that is missing, has no `INSTALLED` file, or belongs to another project, and then the whole commit goes as
before; if the answer cannot be read it says `server-card: sending the whole commit: the release now live could not be read.` If
`current` is switched by someone else while install prepares, install stops with exit 144 and changes nothing (run it again).

```
$ server-card install
server-card: installed server-tools 1eb23c3a1b2c on gex: /data/work/server-tools/current now points to releases/1eb23c3a1b2c (it pointed to releases/90934e6a7b8c).
```

(from the tests' stand-ins: not yet run against the real server.) `--dry-run` asks the server only where `current`
points, and copies nothing. It needs `git` on the Mac (Xcode's command-line tools) and `tar` and `python3` on the
server.

`--commit REF` installs the commit REF names (a hash, a tag, `HEAD~1`) in place of the latest: the way back when a new
card misbehaves. Changes not committed do not matter then, since the archive is made from the commit. A release that
is already on the server is switched to without unpacking anything. A commit git does not know is 144 (`server-card:
no commit REF in the checkout ...`), and nothing is sent; a REF that is empty or starts with `-` is refused (2).

```
$ server-card install --commit 90934e6
server-card: installed server-tools 90934e6a7b8c on gex: /data/work/server-tools/current now points to releases/90934e6a7b8c (it pointed to releases/1eb23c3a1b2c).
```

#### Another project's checkout

`install --who PROJECT --checkout FOLDER` does the same for another project's git checkout on the Mac: the whole of
its latest commit (or `--commit REF`), everything git has committed and nothing else (not a file beside the checkout,
not one left out of git), goes into that project's own folder on the server, `PROJECTS/PROJECT` (the server's
`projects` setting, then the name), as `releases/ID`, with `current` switched to it. A job then runs it as
`PROJECTS/PROJECT/current/COMMAND`. FOLDER is the top folder of the checkout; any change not committed there, an
untracked file too, refuses the install (144). PROJECT is letters, digits, `.`, `_` and `-` (else 2); a server with no
`projects` line is 140; the folder that is server-tools' own install is refused (144), so no checkout can take the
card's place. `INSTALLED` holds the project's name, the commit and the time.

```
$ server-card install --who model-bench-tools --checkout ~/code/model-bench-tools
server-card: installed model-bench-tools 1eb23c3a1b2c on gex: /data/work/model-bench-tools/current now points to releases/1eb23c3a1b2c (it pointed nowhere).
```

(from the tests' stand-ins: not yet run against the real server.) Refusals, each 144 and before anything is sent:
`FOLDER is not a git checkout`, `FOLDER is not the top folder of its checkout (PREFIX within it)`, `FOLDER has changes
not committed`, `no commit REF in FOLDER`.

### server-card bundle

```
server-card bundle --out FOLDER [--commit REF] [--dry-run]
server-card bundle --out FOLDER --who PROJECT --checkout FOLDER [--commit REF] [--dry-run]
```

For the box that has no network (Miao after `network off`): a project's committed files as **one checked file**, to be carried on a
stick and installed there with `card install-release` (below). It runs on the Mac, uses no ssh and no settings file, and writes
`FOLDER/PROJECT-ID.release` (ID: the commit's first 12 characters), **never over a file** (144), written whole (a `.partial` renamed) and
read back through the same checks `install-release` makes before it is kept. The first form is server-tools' own tools
(`card`, `server-job`, `server-boot`, `server-setup`, `leak-check`, `cleanroom`, `servertools/`, from this checkout; changes not committed there refuse it, as `install` does);
the second, another project's whole committed tree, from FOLDER's latest commit or `--commit REF` (a name `server-tools` is refused:
the own tools are the first form). `--dry-run` says the file's name and writes nothing.

The file is a text header (`format: 1`, `project`, `id`, `commit`, `made`, `size`, `sha256`, one per line), a blank line and the tar
of `git archive`. `size` and `sha256` are the tar's.

```
$ server-card bundle --out /Volumes/miao-models/server-tools/releases
server-card: wrote /Volumes/miao-models/server-tools/releases/server-tools-87be082cb4d2.release: server-tools 87be082cb4d2 (made 2026-12-19T11:00:56Z), 788692 bytes, SHA-256 efb8ca89...cfead50da849 of the file; install it on the box with card install-release.
```

(Tried on a throwaway Ubuntu machine, with a second disk as the stick: `kept-scripts/try-install-release.sh`; not yet on the real box or a real stick.)
Refusals, each 144 and with `nothing was written`: `FOLDER is not a folder`, the file is there already, a checkout that is no git checkout or
has changes not committed, no such commit, `git made an archive that is no release`, the file could not be written (the stick is
full). A flag shortened, repeated or given as `--flag=value`, `--out` missing, or `--who` without `--checkout` is 2, with the usage.

## card-pause

```
card-pause [--settings FILE] [--server NAME] [DURATION] [--for NAME] [--more DURATION | --end] [--dry-run]
```

Run on the Mac, for the server's owner: take the card for yourself without stopping anyone's job, make the time
longer, end it, and see the picture in plain words. It finds the server as `server-card` does and runs `card`'s own
verbs there (`status --json`, `reserve --after-current`, `release`), one ssh call each; it adds words, not powers, and
never starts or stops a server.

- `card-pause` alone: the picture, changing nothing.
- `card-pause 1h`: `card reserve 1h --after-current` for card's owner (`--for NAME` for another name): a job running is
  left to finish and the hour starts when it ends; card's own lines are passed on, then the picture.
- `card-pause --more 30m`: the time held made longer: a hold waiting on a job gets 30m more; one under way, what is left
  plus 30m. Nothing held: refused (121).
- `card-pause --end`: `card release` for whoever holds it, then the picture (what goes next). Nothing held: it says so.
- `--dry-run`: card's own dry run of the reserve or release; no picture.

The picture (from the tests' invented server):

```
Held: for squirrel for 1h, from when job 7 ends.
Running: job 7 "scene" (film-director) since 07:59Z, ends by 08:59Z at the latest.
Waiting, in turn order: job 8 "eval" (local-llm-trial), job 9 (film).
```

Exit codes: card's own, passed on (card's message with it, even when its `status` fails); 2 for arguments that do
not go together (a DURATION with `--more` or `--end`, `--more` with `--end`, `--for` without a DURATION); 140 to 143
as for `server-card`.

## server-up

```
server-up [--settings FILE] [--server NAME] [--json]
```

Says whether a server answers, with no AWS key and no OK, so a project can tell whether the server
is running before it sends work. It checks the server as every tool here does (named in the
settings file, `--settings`, else `SERVER_TOOLS_SETTINGS`, else `servers.conf` here; in its
known_hosts; its key readable), then asks it `cat /proc/uptime` over the same checked ssh, giving
up after 5 seconds to connect and 10 in all. It starts, stops and wakes nothing, takes no turn on
the card, and writes nothing.

```
$ server-up
server-up: vmiao is up (it answers over ssh), up 1d02h.
$ server-up --json
{"server": "vmiao", "state": "up", "up_seconds": 97189}
$ server-up --server nosuch
server-up: there is no server 'nosuch' in the settings file: it has vmiao
```

"Up" promises only that the server answers over ssh with your key: nothing of the card or a
service, which may still be starting. When it does not answer: `server-up: vmiao is not answering
over ssh: it may be stopped, starting, or unreachable from here. vmiao-server state, with the AWS
key, gives the fuller answer.` (`--json`: `"state": "not answering"`). When the server is not set
up, the settings' own message on stderr (`--json`: `{"server", "state": "not set up", "why"}` on
stdout as well).

| Code | Meaning |
|---|---|
| 0 | up: the server answers over ssh |
| 2 | bad arguments |
| 140 | the settings file is missing or wrong, or names several servers and `--server` names none |
| 141 | the server is not in the settings file, or not in known_hosts |
| 142 | the server's key cannot be read |
| 143 | not answering: stopped, starting, or unreachable from here |

## server-settings

```
server-settings check [--settings FILE] [--server NAME]
```

Reads the settings file (found as every tool finds it) and checks each server in it, in the file's order, or only
the one `--server` names, as every tool checks a server before it contacts it: the server is in the file, has a
`card` and a `projects` line, has the four AWS lines all or none, is in known_hosts, and its key can be read. Every
server is checked before anything is said. It contacts no server and writes nothing, not even a log. Run it at the
start of a long task, so that a line missing for its last step is found before its first.

```
$ server-settings check
server-settings: /Users/ana/servers.conf is right: server vmiao has address, user, key, card, projects and the AWS lines
```

A server with no AWS lines is said as `has address, user, key, card and projects`. The first wrong server stops it,
with that server's refusal, the one every tool would give, on stderr:

```
server-settings: /Users/ana/servers.conf: [server vmiao] has no projects line: add one, such as projects = /data/work (every step of server-tools needs it)
```

| Code | Meaning |
|---|---|
| 0 | the settings file is right for every server checked |
| 2 | bad arguments |
| 190 | the settings file is missing or wrong, names no server, or a server lacks a line |
| 191 | the server is not in the settings file, or not in known_hosts |
| 192 | the server's key cannot be read |

## server-setup

```
server-setup [--settings FILE] [--server NAME] inspect
server-setup [--settings FILE] [--server NAME] check [--card TEXT]
server-setup [--settings FILE] [--server NAME] baseline --out FOLDER
server-setup [--settings FILE] [--server NAME] hold status
server-setup [--settings FILE] [--server NAME] hold on|off [--dry-run]
server-setup [--settings FILE] [--server NAME] driver list
server-setup [--settings FILE] [--server NAME] driver install [--driver NAME] [--dry-run]
server-setup [--settings FILE] [--server NAME] update [--dry-run]
server-setup [--settings FILE] [--server NAME] log status|on|off [--dry-run]
server-setup [--settings FILE] [--server NAME] block on [--minutes N] [--dry-run]
server-setup [--settings FILE] [--server NAME] block keep|status|off [--dry-run]
server-setup [--settings FILE] [--server NAME] block report [--out FOLDER]
server-setup [--settings FILE] [--server NAME] names start [--minutes N]
server-setup [--settings FILE] [--server NAME] names stop|report [--out FOLDER]
server-setup [--settings FILE] [--server NAME] memlog start [--minutes N]
server-setup [--settings FILE] [--server NAME] memlog stop|report [--out FOLDER]
server-setup [--settings FILE] [--server NAME] freeze --out FOLDER [--models PATH]... [--checksums]
server-setup [--settings FILE] [--server NAME] first-boot [--package NAME]... [--dry-run]
server-setup [--settings FILE] [--server NAME] accept [--here] [--expect FILE] [--out FOLDER]
server-setup accept --here --burn-in memory|disks|card|all [--time TIME] [--scratch FOLDER]...
             [--blank-disk DEVICE]... [--read-disk DEVICE]... [--card-load COMMAND] [--programs FOLDER]
             [--out FOLDER] [--dry-run]
server-setup [--settings FILE] [--server NAME] network status [--here]
server-setup [--settings FILE] [--server NAME] network open --days N [--here]
server-setup network off --here [--dry-run]
server-setup network reopen --here [--dry-run]
server-setup stick fill --to FOLDER [--expect FILE] [--programs FOLDER] [--commit REF] [--dry-run]
server-setup stick check --to FOLDER
server-setup read-only on --here [--network-open] [--work-on-the-system-disk] [--dry-run]
server-setup read-only status --here
server-setup read-only off --here [--dry-run]
server-setup folder-links --here FROM=TO... [--dry-run] [--work-on-the-system-disk]
server-setup log-folders --here [--log-group GROUP] [--dry-run] [--work-on-the-system-disk]
server-setup log-folders status --here
server-setup no-traces on|off --here [--dry-run]
server-setup no-traces status --here
server-setup service-account --here --user NAME --log-group NAME --login NAME --card PATH [--read-journal] [--any-command] [--dry-run]
```

The machine set-up, from the Mac, in phases; then, for offline tests, `block`, `names`, `memlog` and `freeze` (below, "The
offline kit"). Each verb finds and checks the server as every tool does. `inspect`,
`check` and `baseline` **only read**: one ssh call each, whose command (fixed, nothing of yours in it) changes nothing
on the server. `hold` is the first that changes something, and only what is said under "hold" below.

- `inspect`: the machine's facts, as the server gives them: system and kernel, drives, the NVIDIA card, memory,
  processor, the packages held, what wants a reboot, and the space on `/` and `/data`.
- `check`: one line each, `ok` or `FAIL`: the card answers (nvidia-smi), its name has `--card TEXT` (if given), the
  open kernel module, every installed NVIDIA package held, and the kernel the server boots next has the NVIDIA module
  of the running driver's version (else a reboot would leave the card without its driver); a reboot wanted is a
  `note`, not a failure.
- `baseline --out FOLDER`: the fuller record, written **on the Mac** as `FOLDER/baseline-SERVER-YYYY-MM-DDTHHMMZ.txt`
  (FOLDER made if missing; a record already there is never written over).

```
$ server-setup check --card "RTX PRO 6000"
server-setup: vmiao: ok: the card answers: NVIDIA RTX PRO 6000 Blackwell Server Edition, 97887 MiB, driver 595.112.07
server-setup: vmiao: ok: the card's name has RTX PRO 6000
server-setup: vmiao: ok: the open kernel module (Dual MIT/GPL)
server-setup: vmiao: ok: all 11 installed NVIDIA packages are held
server-setup: vmiao: ok: the next kernel, 7.0.0-1021-aws, has the NVIDIA module 595.112.07, as running
server-setup: vmiao: note: a reboot is wanted, for dbus, linux-image-7.0.0-1021-aws, linux-base, libc6
server-setup: vmiao: check passed (5 of 5)
$ server-setup baseline --out ~/baselines
server-setup: vmiao: baseline written to /Users/ana/baselines/baseline-aws-2026-12-12T1253Z.txt (153 lines)
```

| Code | Meaning |
|---|---|
| 0 | done; for `check`, every check passed |
| 2 | bad arguments |
| 200 | the settings file is missing or wrong, or names several servers and `--server` names none |
| 201 | the server is not in the settings file, or not in known_hosts |
| 202 | the server's key cannot be read |
| 203 | the server does not answer over ssh, or not within 2 minutes |
| 204 | `check`: a check failed |
| 205 | `baseline`: the record cannot be written (it is there already, or its folder cannot be made) |
| 206 | `hold status`: the hold is not complete |
| 207 | `hold on` or `off`: the change failed on the server, or left the hold not as asked (what is not is said) |
| 208 | `hold`: nothing to hold, or the kernel the server boots next cannot be read (nothing is changed) |
| 209 | `driver install`: the hold is on (run `hold off` first) |
| 210 | `driver install`: no driver to choose, or the one named is not offered or not open |
| 211 | `driver`: the server has no `ubuntu-drivers` (Ubuntu's package `ubuntu-drivers-common`) |
| 212 | `driver install` or `update`: a process is using the card |
| 213 | `driver install` or `update`: not approved in the dialog (cancelled, nobody answered, or it could not be shown) |
| 214 | `driver install`: the install failed on the server, or ran and the driver is not installed |
| 215 | `update`: the upgrade failed on the server (the hold was put back) |
| 216 | `update`: the kernel booted next has not the driver's NVIDIA module (not rebooted; the hold was put back) |
| 217 | `update`: the server did not come back within 10 minutes of the reboot |
| 218 | `update`: the server is back, but not as expected (another kernel, another driver, or the hold not complete) |
| 219 | `log status`: the command log is not complete (what is not is said) |
| 220 | `log`: the read failed on the server (for a user not root, sudo refused, say) |
| 221 | `log on` or `off`: the change failed on the server, or left the log not as asked |
| 222 | `log on`: a new ssh call did not come through our wrapper; our ssh setting goes again by itself within two minutes |
| 223 | `log on`: not approved in the dialog (cancelled, nobody answered, or it could not be shown) |
| 224 | `block keep`: the block is not on |
| 225 | `block`: the read or the change failed on the server (or, for `block report`, the read) |
| 226 | `block on`: a new ssh call did not come through; the block goes by itself at its time |
| 227 | `block on`: not approved in the dialog (cancelled, nobody answered, or it could not be shown) |
| 228 | `names` and `memlog`: the read or the change failed on the server |
| 229 | `freeze`: the read failed on the server, or ended before its end (nothing is written) |
| 230 | `freeze`: a `--models` path is not on the server (the rest is written) |
| 231 | `first-boot`: the hold is on (`update` is for later) |
| 232 | `first-boot`: the read or the change failed on the server, or did not take |
| 233 | `first-boot`: not approved in the dialog |
| 234 | `accept`: a check was not ok, or the read failed |
| 235 | `accept`: the expected values cannot be read, or the report cannot be written |
| 236 | `accept --burn-in`: something was not ok, or it was stopped by hand |
| 237 | `accept --burn-in`: refused before anything was started, or its report cannot be written |
| 238 | `network off` or `network reopen`: refused or not confirmed: nothing was changed |
| 239 | `network off`: something is still open, or what keeps it closed cannot be written; `network reopen`: it went part way (run it again), or a file of the same name is not ours |
| 240 | `network status`: something is open, or the read failed |
| 241 | `network open`: its record cannot be written |
| 242 | `stick fill`: refused, or the drive cannot be written: what was there is as it was |
| 243 | `stick check`: the files are not as listed, or the list cannot be read |
| 244 | `read-only on` or `off`: refused: nothing was changed; `update`, `driver install` or `first-boot`: refused while the system disk is read-only |
| 245 | `read-only on` or `off`: the change failed, and was taken back; or the real system disk could not be closed again, as it says: restart |
| 246 | `read-only status`: the system disk is not read-only, now or at the next start, or the layer in memory is nearly full, or the read failed |
| 247 | `folder-links`: refused: nothing was changed |
| 248 | `folder-links`: a folder or a link could not be made, as it says |
| 249 | `log-folders`: refused: nothing was changed |
| 250 | `log-folders`: the change failed, as it says: what was done before it is kept; run it again |
| 251 | `log-folders status`: the log is not kept on /data/work as it should be, or it could not be read |
| 252 | `no-traces on` or `off`: refused: nothing was changed |
| 253 | `no-traces on` or `off`: it went part way, as it says: run it again |
| 254 | `no-traces status`: something could still reach the disk, now or after the next start, or the read failed |

### first-boot

```
server-setup [--settings FILE] [--server NAME] first-boot [--package NAME]... [--dry-run]
```

Makes a fresh Ubuntu server ready for the rest of its set-up. It reads the server, asks your OK in a dialog that says what will change,
changes it, and reads it again:

1. **Automatic updates off:** our file `/etc/apt/apt.conf.d/99server-tools-no-updates`, and the timers that fetch something by themselves
   (apt's two, fwupd's, the message of the day's news and update-notifier's) disabled. Remove the file and enable the timers to undo it.
2. **snapd removed and kept out** (our file `/etc/apt/preferences.d/server-tools-no-snapd`), when no snap but the base ones is installed.
   If another snap is there, or the snaps cannot be listed, snapd is left and a `note` says why.
3. **Everything upgraded** (`apt-get full-upgrade`), your changed configuration files kept.
4. **The packages you name** with `--package` installed.
5. **The firewall on** (19 December 2026; qiang's adjustments, Settled 162 and 164): `ufw` installed if it is missing, everything coming in denied, everything going out allowed, and **ssh (22/tcp) allowed in from the home network only**: the network of the interface the default route leaves by (read from `ip route`), not the Mac's one address, which the router may change. **It is left off, with a note, when that would shut the session out**: the machine has no default route, or this ssh session comes from outside the home network (a session at the machine's own keyboard has nothing to shut out). It never turns ssh passwords off: `accept` and `network status` say that, and only after a login with a key is shown. Written by Miao (task 130, tests first; one mending round). A read that says nothing of the firewall (an older answer) adds no step. Tried so far only as a dry run on a Lima machine (Ubuntu 26.04.1, 19 December 2026): its read found the network `192.168.5.0/24` and the step said `would turn the firewall on: ssh in from 192.168.5.0/24 only, all other connections in denied`; the real change asks your OK in a dialog. **Tried for real on a clone of it, 20 December 2026** (`kept-scripts/try-ufw.sh`): the firewall came on with one rule (`22/tcp ALLOW IN 192.168.5.0/24`, everything else denied), ssh still answered, a second run said `nothing to do`, a restart kept the firewall and the rule, and from two network namespaces on the machine only a source inside the home network reached ssh, and nothing reached a service on the machine's own address (port 8080). **The guard had never worked over ssh and now does:** the read ran as `sudo -n sh -s`, and sudo drops `SSH_CLIENT`, so the address the session comes from was always empty and a session from outside the home network was never refused; the read is now `sudo -n env "SSH_CLIENT=$SSH_CLIENT" sh -s --`. On a Lima machine, whose tunnel gives sshd no address (`UNKNOWN`), the step is therefore left off with a note; on a real network the address is there. **At the machine's keyboard, if the firewall ever shuts you out: `sudo ufw disable`** (tried; `sudo ufw --force enable` turns it on again).

Steps already done are left out, so it can be run again: after a failure it says which step failed and what was done before it, and a second
run goes on from there. It does not reboot: a `note` says when a reboot is wanted. It is refused once `hold on` has been run (231):
`update` is for later. `--dry-run` says each step and changes nothing. The change is given an hour.

On the throwaway Ubuntu machine, 19 December 2026:

```
$ server-setup first-boot --package libgl1 --package cmatrix --dry-run
server-setup: setup-test: first-boot: Ubuntu 26.04.1 LTS
server-setup: setup-test: first-boot: would turn automatic updates off: our file /etc/apt/apt.conf.d/99server-tools-no-updates, and 5 timers: apt-daily.timer, apt-daily-upgrade.timer, fwupd-refresh.timer, motd-news.timer, update-notifier-download.timer
server-setup: setup-test: first-boot: would remove snapd and keep it out (our file /etc/apt/preferences.d/server-tools-no-snapd): no snap needs it
server-setup: setup-test: first-boot: would upgrade 9 packages (by the package lists as last fetched; it fetches them first)
server-setup: setup-test: first-boot: would install 2 packages: libgl1, cmatrix
server-setup: setup-test: --dry-run: nothing was changed
```

### accept

```
server-setup [--settings FILE] [--server NAME] accept [--here] [--expect FILE] [--out FOLDER]
```

Looks a new machine over and says one line a check: its processor, release, kernel, graphics card, memory, disks, the disks' health, the hardware
errors in the kernel's log, its network links and radios. It only reads. Over ssh, or with `--here` at the machine itself, as root, with no
settings file; the lines are the same. Each is `ok`, `NOT OK` or `to note`. Exit 0 when nothing is `NOT OK`, else 234.

**What is expected comes from a file** you write from the machine's order or build sheet, `--expect FILE`: `KEY=VALUE` lines, `#` for a comment. A key
you leave out is only noted. Without the file only the disks' health and the kernel's errors are judged, and it says so.

| Key | Example | ok when |
|---|---|---|
| `PROCESSOR`, `RELEASE`, `CARD` | `CARD=Example RTX 9` | the text is in what the machine says |
| `DRIVER` | `DRIVER=595` | the driver's version is that, or begins with it and a dot |
| `CUDA` | `CUDA=13.2` | at least that version |
| `CARD_MEMORY`, `MEMORY` | `MEMORY=250G` | at least that many GiB |
| `CARD_POWER` | `CARD_POWER=600W` | exactly that power limit |
| `MODULES` | `MODULES=4x64G` | that many memory modules, all alike, of that size |
| `DISK` (once for each) | `DISK=2T Example SSD` | a disk within a tenth of that size, with that text in its model |
| `DISK_HOURS` | `DISK_HOURS=50` | no disk has been on for longer |

With no graphics driver yet the card is only seen on the bus and `to note`: run it again once the driver is in. The disks' health needs `smartctl`
(Ubuntu's `smartmontools`) on the machine; without it, it is `to note`. `--out FOLDER` also writes the lines to a file of its own there, never
over another.

On virtual Miao (a rented server), over ssh, 19 December 2026, some lines left out:

```
$ server-setup accept --expect vmiao-expect.conf
server-setup: vmiao: accept: ok: the release: Ubuntu 26.04.1 LTS (expected 26.04)
server-setup: vmiao: accept: ok: the card: NVIDIA RTX PRO 6000 Blackwell Server Edition (expected one RTX PRO 6000 Blackwell)
server-setup: vmiao: accept: ok: the card's power limit: 600 W (expected 600 W)
server-setup: vmiao: accept: ok: the driver's CUDA: 13.2 (expected at least 13.2)
server-setup: vmiao: accept: to note: the memory: 124.8 GiB
server-setup: vmiao: accept: ok: hardware errors in the kernel's log: none (expected none)
server-setup: vmiao: accept: accept passed: 7 ok, 12 to note
```

**What the box shows to the network, and its clock** (19 December 2026; qiang's Request 14 mail and Squirrel's yes, Settled 162 to 164): `accept` ends with six more lines, read-only like the rest. **ssh logins with a password** are `ok` when off; when on they are "to note" (`on; no login with a key is shown yet, so it stays on for now`) until the journal shows a login with a key, and then `NOT OK` (qiang's adjustment, so that nobody is shut out: at the first `accept` passwords are expected to be on). **ssh login as root** is `ok` when off or by key only, `NOT OK` when `yes`. **What listens on the network** is `ok` when it is ssh alone (the DHCP client's 68/udp is allowed and said), `NOT OK` and named when anything else listens on an address other than the machine's own; **what listens on this machine only** (127.0.0.1) is listed, "to note". **The firewall (ufw)** is `ok` on, "to note" off. **The time (UTC)** says the time, the time zone and whether network time is on, always "to note": the clock is set by hand. Written by Miao (tasks 125 to 128, tests first). Tried only against stand-ins: not yet run on a machine (a throwaway Ubuntu machine and virtual Miao are the next tries).

**The monthly look** (20 December 2026; qiang's Request 19, part 2; Settled 173): `accept` ends with seven more lines for one disk (two more for each further disk), read-only like the rest, for the look at an air-gapped box once a month. In this order: **`/data/work` a disk of its own** (`ok` when a device is mounted exactly there; `NOT OK`: "nothing is mounted there, so what is written is lost at the next restart"); **room on /data/work** (`NOT OK` from 90% used); **the system disk** (`ok` when read-only, an overlay; "to note" when it can be written, with its kind); **the card's errors** (`NOT OK` for an Xid in the kernel's log, an uncorrected memory error or a page waiting to be retired, each counted; "to note" for corrected memory errors alone, or when the card says `[N/A]`: "does not report memory errors"); **the card's temperature at rest** (`NOT OK` from 70 °C); and for each disk **its wear** (`NOT OK` from 80% used) and **its temperature** (`NOT OK` from 70 °C), from `smartctl -j -A` (anything it cannot read is "to note": "not known: it could not be read"). A machine with no `smartctl` shows the disks as not known; for good it needs the package on the box (the T7's `debs`, installed by `first-boot` while the network is open: waits for Scan's list). The thresholds are set in `servertools/serverlook.py`.

### accept --burn-in

```
server-setup accept --here --burn-in memory|disks|card|all [--time TIME] [--scratch FOLDER]... [--blank-disk DEVICE]...
             [--read-disk DEVICE]... [--card-load COMMAND] [--programs FOLDER] [--out FOLDER] [--dry-run]
```

Puts a new machine under load for hours, to find a fault before it is relied on. It runs **at the machine itself**, as root (`sudo`), with no
settings file: hours over ssh would hang on the connection. From another machine, start it there with `server-job`.

| Part | What runs | For | ok when |
|---|---|---|---|
| `memory` | `stress-ng` writes and checks patterns in 90% of the memory available, then `memtester` goes once over up to 4 GiB | 4h | no errors, it ran its whole time, and at least 80% of what it asked for was really held |
| `disks` | `fio` on each disk named, one after the other, pass after pass of at most 100 GB, written and read back | 1h each | no errors, and at least one pass finished |
| `card` | the command you give with `--card-load`, stopped at its time | 1h | it ran its whole time, and the card drew at least 80% of its power limit |
| `all` | the three at once (without `memtester`) | 1h | all of these |

**The card is spared when it gets too hot.** Every 5 seconds the card is asked how far it is from its own highest working temperature. Its load is stopped once 5
degrees or fewer are left, before the card has to slow itself (or at 80 C, if it does not say its limit), and the check is `NOT OK: the card's load: stopped after 12m:
the card reached 80 C, 5 C below its limit of 85 C`. A card that does not answer three times in a row is not left under load either. In `all`, the memory and the disks go on.

Every part also says, afterwards: the hardware errors the kernel wrote down during it, each disk's health beside its health before
(`smartctl`), and the hottest temperatures seen. What cannot be looked at is `to note`, never `ok`. **One exception (20 December 2026):** in the
`disks` part, and in `all` at once, a disk whose health `smartctl` cannot say (the program is not there, or it says nothing) is **`NOT OK`** and the run
does not pass (exit 236): the disks are what is being tested. In the `memory` and `card` parts it stays a note. `accept` without `--burn-in` is
unchanged: the disks' health is to note there.

**The disks are named**, each in one of three ways:

- `--scratch FOLDER`: a disk in use. One scratch file in that folder, `server-tools-burn-in`, of at most half the room left, removed afterwards.
- `--read-disk /dev/NAME`: a whole disk, only read.
- `--blank-disk /dev/NAME`: a whole disk, **written over**. Refused unless the disk is blank (no partition, filesystem or other mark that `lsblk` or
  `wipefs` finds, and not mounted), and then only once you type its name at the keyboard.

Nothing is installed. A program that is not on the machine is taken from a folder of Ubuntu packages (`--programs FOLDER`, the `.deb` files of
`stress-ng`, `fio`, `memtester` and `smartmontools` and what they depend on), unpacked into a temporary folder that is removed at the end.
Ctrl-C, a hang-up or a `kill` stops everything it started and removes the scratch files; nothing is judged then.
`--out FOLDER` also writes the report to a file of its own there, never over another. `--dry-run` says each command and runs none.

On the throwaway Ubuntu machine, 19 December 2026 (20 seconds in place of 4 hours; a virtual machine has no disk health or sensors):

```
$ sudo ./server-setup accept --here --burn-in memory --time 20s --programs ../debs --out ../reports
server-setup: here: accept: burn-in memory: 20s
server-setup: here: accept: ok: the memory test: no errors in 20s (expected no errors for 20s)
server-setup: here: accept: ok: the memory it held: 1285 MiB (expected at least 1046 MiB)
server-setup: here: accept: ok: a second memory test: no errors in one pass of 726 MiB (expected no errors)
server-setup: here: accept: ok: hardware errors in the kernel's log during it: none (expected none)
server-setup: here: accept: to note: the health of vda afterwards: not looked at: smartctl says nothing of it
server-setup: here: accept: to note: the hottest sensors: none could be read
server-setup: here: accept: burn-in memory passed: 4 ok, 4 to note
$ sudo ./server-setup accept --here --burn-in disks --blank-disk /dev/vdb --programs ../debs
server-setup: here: accept: /dev/vdb is not blank: it holds gpt; nothing was started
```

(Two more lines about disks left out.) And the card, on virtual Miao, 19 December 2026, 90 seconds in place of an hour, with a load that holds about
90 GB of the card and multiplies large tables:

```
server-setup: here: accept: ok: the card's load: ran for 1m (expected to run for 1m)
server-setup: here: accept: ok: the card's power: at most 601 W (expected at least 480 W, 80% of its 600 W limit)
server-setup: here: accept: to note: the card's temperature: at most 69 C
server-setup: here: accept: burn-in card passed: 3 ok, 4 to note
```

On a server others use, start the card's part through `card run`, so that it waits its turn; the memory part takes 90% of the memory.

### network open and network status

```
server-setup [--settings FILE] [--server NAME] network open --days N [--here]
server-setup [--settings FILE] [--server NAME] network status [--here]
```

For a machine that has a network only while it is set up. `network open` writes down when the set-up began and by when it must end, 1 to 365 days
later, in `/etc/server-tools/network-window`; it opens nothing. `network status` and `check` then say when the limit is past: a reminder, not a
stop; nothing closes the network but `network off`. **Run again on a window that is open, `network open` moves the limit,** counted from now, and keeps the
start: so the set-up may be given the days it takes, and more when it takes longer. A closed window may be opened again.

On a throwaway Ubuntu machine, 19 December 2026:

```
$ sudo ./server-setup network open --days 3 --here
server-setup: here: network open: the set-up window is open from 2026-12-19T09:34:37Z to 2026-12-22T09:34:37Z (3 days); network off closes it
$ sudo ./server-setup network open --days 10 --here
server-setup: here: network open: the set-up window, open since 2026-12-19T09:34:37Z, now ends 2026-12-29T09:34:37Z (10 days from now; it was to end 2026-12-22T09:34:37Z); network off closes it
$ sudo ./server-setup network open --days 366 --here
server-setup: --days: '366' is not a whole number of days from 1 to 365
```

`network status` shows in one report whether the network is closed, and only reads: each link (down, with no address), each radio (blocked), the
default route (none), the Wi-Fi and Bluetooth modules (kept from loading), the links at the next start (kept down), connections with other machines
(none), whether an address was taken since this start, what `block`'s log saw trying to get out, and the set-up window. Exit 0 only when nothing is
open, else 240. Before `network off` it rightly shows the network open; after it, it passes only once the machine has been restarted.

On a throwaway Ubuntu machine, at the first start after `network off`, 19 December 2026:

```
$ sudo ./server-setup network status --here
server-setup: here: network status: ok: the link eth0: down, no address (expected down, no address)
server-setup: here: network status: ok: the default route: none (expected none)
server-setup: here: network status: ok: the Wi-Fi and Bluetooth modules: kept from loading (expected kept from loading)
server-setup: here: network status: ok: the links at the next start: kept down (expected kept down)
server-setup: here: network status: ok: connections with other machines: none (expected none)
server-setup: here: network status: ok: the network since this start: no address was taken (expected no address was taken)
server-setup: here: network status: to note: what tried to get out since this start: not known: server-setup block is not on here
server-setup: here: network status: ok: the set-up window: closed at 2026-12-19T04:46:30Z (expected closed)
server-setup: here: network status: network status passed: 7 ok, 1 to note
```

`network status` ends with the same six lines as `accept` (what the box shows to the network, and its clock; see "accept", above), after its own, from the same read (Miao's tasks 125, 126 and 129).

### network off

```
server-setup network off --here [--dry-run]
```

Closes a machine's network for good at the end of its set-up, for a machine that is to work with no network at all. It runs **at the machine's own
keyboard only**, as root: over ssh, or inside tmux or screen, it is refused, since it cuts whatever it is run through. It says what it found, asks
you to type `off`, and then:

1. **Keeps the radios' modules from loading:** our file `/etc/modprobe.d/server-tools-no-radio.conf`, with `cfg80211`, `bluetooth`, `btusb` and the
   Wi-Fi and Bluetooth drivers found on the machine.
2. **Keeps every link down:** our file `/etc/systemd/network/00-server-tools-off.network`, which comes before any other network file, so netplan's
   and cloud-init's files can stay as they are.
3. **Keeps them down early in a start too**, where the boot image is made by dracut (Ubuntu 26.04): its own network file would bring a cable up and take
   an address for a moment at every start. Our file `/etc/dracut.conf.d/90-server-tools-off.conf` puts the file of step 2 in the image, and
   `update-initramfs` makes the images anew, in about a minute.
4. **Cuts the network now:** every radio blocked, every link down, NetworkManager's networking off where it runs.

What keeps it closed is written before anything is cut; if that fails, nothing is cut (239). Then it reads the machine again, says a line for each
link, radio and route, writes the closing in the set-up window's record (`/etc/server-tools/network-window`), and prints the commands that undo it.
Reboot afterwards: until then a radio's module may still be loaded, though blocked. Run again with everything closed, it does nothing.

On a throwaway Ubuntu 26.04 machine with one wired link, 19 December 2026:

```
$ sudo ./server-setup network off --here
server-setup: here: network off: found: eth0 up; no radios
This closes every network of this machine, now and at every later start: eth0 and 0 radios. Only someone at this keyboard can undo it. Type off to go on: off
server-setup: here: network off: wrote /etc/modprobe.d/server-tools-no-radio.conf: bluetooth, btusb, cfg80211 kept from loading
server-setup: here: network off: wrote /etc/systemd/network/00-server-tools-off.network: every link kept down
server-setup: here: network off: making the boot image anew with that file in it: about a minute
server-setup: here: network off: wrote /etc/dracut.conf.d/90-server-tools-off.conf, and made the boot image anew: no link comes up early in a start
server-setup: here: network off: took down eth0
server-setup: here: network off: ok: the link eth0: down, no address (expected down, no address)
server-setup: here: network off: ok: the default route: none (expected none)
server-setup: here: network off: ok: the Wi-Fi and Bluetooth modules: kept from loading, still loaded until a reboot (expected kept from loading)
server-setup: here: network off: ok: the links at the next start: kept down (expected kept down)
server-setup: here: network off: network off passed: 4 ok, 0 to note
server-setup: here: network off: to undo it, at this keyboard: sudo rm /etc/modprobe.d/server-tools-no-radio.conf /etc/systemd/network/00-server-tools-off.network /etc/dracut.conf.d/90-server-tools-off.conf; for r in /sys/class/rfkill/*/soft; do echo 0 | sudo tee $r; done; sudo update-initramfs -u -k all; sudo reboot
server-setup: here: network off: reboot now, so that the Wi-Fi and Bluetooth modules are gone too
```

After the restart the link was down, no address had been taken since the start, and none of the three modules could be loaded; the undo line
brought the network back. It has not yet been tried on a machine with Wi-Fi or Bluetooth.

Since 20 December 2026 it names the better way back first: `to open it again, at this keyboard: server-setup network reopen --here; if that will not
run, the last resort follows`, and then the long line above, which stays as the last resort.

### network reopen

```
server-setup network reopen --here [--dry-run]
```

The way back from `network off` (qiang's Request 18; Squirrel: a line of some 250 characters copied by hand from a photograph is a poor failsafe).
At the machine's own keyboard only, as root: over ssh, or inside tmux or screen, it is refused (238), as `network off` is (`--dry-run` works anywhere).
It says what it found, asks you to type `reopen`, and **undoes exactly what `network off` did, and nothing else:**

1. **Removes the files `network off` wrote,** `/etc/modprobe.d/server-tools-no-radio.conf`, `/etc/systemd/network/00-server-tools-off.network` and
   `/etc/dracut.conf.d/90-server-tools-off.conf`, **only those that carry its own first line**: a file of the same name that is not ours is left, said, and
   the run ends 239. Where the third was there, `update-initramfs` makes the boot image anew (about a minute).
2. **Unblocks every radio** (`/sys/class/rfkill/*/soft` to 0), turns NetworkManager's networking on where it runs, and tells networkd to read its files again.
3. Reads the machine again and says a line for each radio, for the modules and for the links at the next start; writes the reopening in the set-up
   window's record (`closed=` out, `reopened=TIME` in), so that `network status` goes on to say the network is open again, not NOT OK; and says to
   **restart**: the links come up, and the radios' modules load, at the next start. It does not bring a link up now.

It does **not** touch the firewall, the ssh settings or any network's name or password. Under the read-only root (`read-only on`) it is refused (238),
nothing changed, and says what to type first: `sudo ./server-setup read-only off --here`, then `sudo reboot`, since what it does in `/etc` would be lost at
the next start. If it stops part way (a file it cannot remove, a boot image that cannot be made: the file is put back so that the next run makes it again,
and it says the network may stay down at the next start), it ends 239, and **run again finishes the job**. With nothing of `network off`'s left, it says so
and does nothing. It is the same program from the T7's `tools/` folder, so it is there if the box's own copy is damaged.

On a throwaway Ubuntu 26.04 machine with one wired link, 20 December 2026 (the wrong word first, then the right one):

```
$ sudo ./server-setup network reopen --here
server-setup: here: network reopen: found: closed by network off: /etc/modprobe.d/server-tools-no-radio.conf, /etc/systemd/network/00-server-tools-off.network, /etc/dracut.conf.d/90-server-tools-off.conf
This opens every network of this machine again, undoing what network off did: it removes the 3 files that keep it closed. It does not touch the firewall, ssh or any network's name or password. Type reopen to go on: reopen
server-setup: here: network reopen: removed /etc/modprobe.d/server-tools-no-radio.conf
server-setup: here: network reopen: removed /etc/systemd/network/00-server-tools-off.network
server-setup: here: network reopen: making the boot image anew without that file: about a minute
server-setup: here: network reopen: removed /etc/dracut.conf.d/90-server-tools-off.conf, and made the boot image anew
server-setup: here: network reopen: ok: the Wi-Fi and Bluetooth modules: free to load at the next start (expected free to load at the next start)
server-setup: here: network reopen: ok: the links at the next start: free to come up (expected free to come up)
server-setup: here: network reopen: network reopen passed: 2 ok, 0 to note
server-setup: here: network reopen: restart now, so that the links come up and the radios and their modules are loaded
```

Typing `no` at the question said `not confirmed: nothing was changed` (238); run again at once, it said `nothing to do: nothing network off did is left`. After the
restart the link was up with its address and route, and `network status` said `ok: the set-up window: reopened at 2026-12-20T01:43:25Z (expected open again)`.

After the restart, `network status` reads the reopened record: each link up with an address, each radio on, a default route, the modules free to load,
the links free to come up, an address taken since the start (expected now, a note if none), and the window `open again`. `network open --days N` after a reopening starts or extends a window as before; `network off`
after it closes everything again (and drops the reopening from the record).

### stick

```
server-setup stick fill --to FOLDER [--expect FILE] [--programs FOLDER] [--commit REF] [--dry-run]
server-setup stick check --to FOLDER
```

Puts these tools on a USB drive, for a machine with no network, and checks them there. Neither form connects to anything or reads a settings file.

`fill` runs where this checkout is. `--to` is the drive's top folder, which must be there already: an unplugged drive is an error, never a new folder. It
writes only `server-tools/current` on the drive:

| There | What |
|---|---|
| `tools/` | this checkout's newest commit (or `--commit REF`), without its tests; refused while anything is not committed |
| `expect.conf` | the file given with `--expect`, for `accept`; a wrong line in it is refused now, not at the machine |
| `debs/` | the Ubuntu packages (`.deb`) in the folder given with `--programs`, for `accept --burn-in` |
| `FILLED` | the commit and the time |
| `SHA256SUMS` | the sum of every file above, as `sha256sum -c` reads it |

What was not given is said. Everything is written beside the copy already there and read back first; then the old copy becomes `before-TIME`, and the new
one `current`. Nothing is written over or deleted, so old copies are yours to remove. If anything fails, what was there stays as it was.

`check` reads every file of `current` and names each that is missing, changed or not in the list. It runs on the Mac or at the machine. It passes over the
files macOS adds on such drives (`._NAME`, `.DS_Store`). Right after `fill`, the Mac may answer from its memory: the check that counts is the one at the machine.

On an imitation of an exFAT drive, filled on the Mac and then mounted read-only on a throwaway Ubuntu 26.04 machine, 19 December 2026:

```
$ ./server-setup stick fill --to "/Volumes/miao-models 1" --expect expect-lima.conf --programs debs
server-setup: stick: server-tools 7e575b09d855: 77 files
server-setup: stick: expected values: expect-lima.conf
server-setup: stick: 29 Ubuntu packages
server-setup: stick: filled /Volumes/miao-models 1/server-tools/current: 108 files, read back as written
server-setup: stick: the copy that was there is kept as before-2026-12-19T073516Z
$ cd /mnt/t7/server-tools/current
$ sha256sum -c --quiet SHA256SUMS
$ ./tools/server-setup stick check --to /mnt/t7
server-setup: stick: 108 files as listed (server-tools 7e575b09d855, filled 2026-12-19T07:35:16Z)
```

### read-only

```
server-setup read-only on --here [--network-open] [--work-on-the-system-disk] [--dry-run]
server-setup read-only status --here
server-setup read-only off --here [--dry-run]
```

Makes a machine's system disk read-only at every start, with a layer in memory over it: programs write as before, but what they write to the system disk is gone at the next
start. Other disks and partitions that are mounted writable stay so, and what is on them is kept. At the machine itself, as root. For Ubuntu 26.04, whose boot image is made
by `dracut` and can do this by itself; nothing is installed.

- **`on`** writes our file `/etc/default/grub.d/90-server-tools-read-only.cfg`, which puts the word `rd.overlay` on the kernel's command line, runs `update-grub`, and says what
  stays writable. It takes hold **at the next start**. It comes last in a set-up: it is refused before `network off` (or add `--network-open`), since anything set up
  afterwards would be gone at the next start. If GRUB does not take it, our file is taken back. **It is refused when `/data/work` is not a disk of its own** (a mount from a `/dev/` device): everything written there would be in the memory layer and gone at the next start, with no error; `--work-on-the-system-disk` goes on all the same, for a test machine.
- **`status`** is ok (exit 0) when the system disk is read-only now, will be at the next start, and the layer is less than 80% full. After `read-only off` it is not ok (246) and says `writable: read-only is off`: right while something is being set up, no fault. The layer shares a fifth of the machine's
  memory with everything else in `/run`; a machine that fills it fails in odd ways, and a restart empties it.
- **`off`** opens the real system disk for a moment, takes our file away, runs `update-grub` there and closes it again. From the next start on the system disk is writable,
  **until `on` again**. This is the way to change or update anything on it.

On a throwaway Ubuntu 26.04 machine, 19 December 2026 (`read-only on` and a restart came before):

```
$ sudo ./server-setup read-only status --here
server-setup: here: read-only status: ok: the system disk: read-only, under a layer in memory (expected read-only, under a layer in memory)
server-setup: here: read-only status: ok: the next start: read-only too (expected read-only too)
server-setup: here: read-only status: ok: the layer in memory: 38 MiB of 390 MiB used, 9% (expected under 80%)
server-setup: here: read-only status: to note: writable besides it, and kept: /boot, /boot/efi
server-setup: here: read-only status: read-only status passed: 3 ok, 1 to note
$ sudo ./server-setup read-only off --here
server-setup: here: read-only off: took away /etc/default/grub.d/90-server-tools-read-only.cfg, and made GRUB's settings anew: the system disk is writable from the next start on, until read-only on
server-setup: here: read-only off: restart now: sudo reboot
```

### folder-links

```
server-setup folder-links --here FROM=TO... [--dry-run] [--work-on-the-system-disk]
```

Makes folders on `/data/work`, the disk that is kept under the read-only root, and links to them from where programs look: for example `/data/hf` and `/data/card-queue`, which would otherwise be folders of the system disk and gone at each
start (the card's queue, its `card.conf` and its record of jobs; the Hugging Face folder in which model-manager-tools' `model-links` writes). At the machine itself, as root. **Run it after `/data/work` is mounted as a disk of its own, before
`model-links`, and before `read-only on`.**

- Each `FROM=TO` is two whole paths. `TO` must be under `/data/work`; `FROM` must not be. For each pair it makes the folder `TO` if it is missing (what is in it is kept) and the link `FROM` to it, and says so. **Run again, it changes nothing** (a plain `ln -s` run
  twice makes a link inside the folder).
- **It looks at everything first and makes nothing if anything is wrong** (247): not root; a pair that is not two whole paths; `TO` not under `/data/work`; `FROM` inside `/data/work`; a `FROM` given twice; `/data/work` not a disk of its own
  (`--work-on-the-system-disk` for a test machine); a `FROM` that is a real folder or file ("move what it holds to TO first"), or a link to somewhere else; a `TO` that is a file. A folder or link that cannot be made is said, with what was made before kept (248).
- `--dry-run` says what would be made.

On a throwaway Ubuntu machine with a disk of its own for `/data/work`, 19 December 2026; then `read-only on` and two restarts; a file was written through `/data/hf` after the first restart, and one in `/etc`:

```
$ sudo ./server-setup folder-links --here /data/hf=/data/work/hf /data/queue-try=/data/work/queue-try --dry-run
server-setup: here: folder-links: /data/hf: would make, a link to /data/work/hf (and the folder)
server-setup: here: folder-links: /data/queue-try: would make, a link to /data/work/queue-try (and the folder)
server-setup: here: folder-links: --dry-run: nothing was changed
$ sudo ./server-setup folder-links --here /data/hf=/data/work/hf /data/queue-try=/data/work/queue-try
server-setup: here: folder-links: /data/hf: made, a link to /data/work/hf (the folder is made too)
server-setup: here: folder-links: /data/queue-try: made, a link to /data/work/queue-try (the folder is made too)
server-setup: here: folder-links: 2 made
$ sudo ./server-setup folder-links --here /data/hf=/data/work/hf /data/queue-try=/data/work/queue-try
server-setup: here: folder-links: /data/hf: a link to /data/work/hf already
server-setup: here: folder-links: /data/queue-try: a link to /data/work/queue-try already
server-setup: here: folder-links: nothing to do: every link is there already
```

After the second restart: `/data/hf/x: kept through the link`; `/etc/fl-lost`: gone. On a machine whose `/data/work` is on the system disk: `folder-links: /data/work is not a disk of its own: ...; nothing was changed` (247), and
`read-only on` says the same (244). Where an old real folder stood at `/data/card-queue`, it said `/data/card-queue is there, and is a real folder or file: move what it holds to /data/work/card-queue first`.

### log-folders

```
server-setup log-folders --here [--log-group GROUP] [--dry-run] [--work-on-the-system-disk]
server-setup log-folders status --here
```

Keeps the machine's command log (auditd's, which `log on` sets up) and its journal (where tlog's terminal recordings go) on `/data/work`, so that they last through a restart under the read-only root. Without it, `read-only on` keeps only `/data/work`, `/boot` and `/boot/efi`: the audit log and the journal are written to memory and gone at each restart. At the machine itself, as root. **Run it after `log on` and after `/data/work` is mounted as a disk of its own, and before `read-only on`** (changes made in `/etc` under it are lost).

- **It looks at everything first and changes nothing if anything is wrong** (249): not root; `/data/work` not a disk of its own (`--work-on-the-system-disk` for a test machine); auditd not set up (`log on` not run); `/var/log/journal` a link to somewhere else; a file in `/var/log/audit` or `/var/log/journal` that would be moved over one already in `/data/work/log`.
- **Then, in this order, each said as it is done:** `/data/work/log/audit` and `/data/work/log/journal` are made; auditd is stopped; its files are moved there; `/etc/audit/auditd.conf` is given `log_file = /data/work/log/audit/audit.log` and `ignore` for `disk_full_action`, `disk_error_action`, `space_left_action` and `admin_space_left_action` (**a log that cannot be written never stops the box or a job**; the ceiling of `log on`, 10 files of 200 MB, is kept); three systemd drop-ins are written; auditd is started; `/var/log/journal` is moved to `/data/work/log/journal` and made a link to it; `systemd-journald` is restarted (`Storage=persistent`, at most 1 GB).
- **The three drop-ins** answer what a real machine did when it was tried (19 December 2026): `auditd.service.d/server-tools-work.conf` waits for `data-work.mount` and, where the disk is mounted a moment later, makes auditd **try again every two seconds without end** (it gave up after five tries in ten seconds, and the run's audit log was lost); `journald.conf.d/server-tools-keep.conf` keeps the journal; `systemd-journal-flush.service.d/server-tools-work.conf` says `RequiresMountsFor=/data/work` (systemd does not follow the link `/var/log/journal` when it orders mounts: the flush ran at 1.6 s, the disk was mounted at 2.6 s, and the boot's journal stayed in memory and was lost at the next restart).
- **Run again it changes nothing** (`nothing to do: the log is kept on /data/work already`); a machine done by an earlier version of this command, with an older drop-in, is mended by running it again. A step that fails (250) says so and what was done before it is kept: run it again.
- `/data/work` must be in `/etc/fstab` (`nofail` is wise); **a machine whose disk is missing starts all the same** (tried: it reached `running`, ssh answered, a command ran, auditd went on trying), but systemd waits 90 seconds for the missing disk before it goes on, three minutes in the try; `x-systemd.device-timeout=10s` in the fstab line shortens that.
- **`--log-group GROUP`** (21 December 2026; qiang's Request 22): the command log may be read by that group. `/data/work/log/audit` is given the group (mode 0750), and `auditd.conf` gets
  `log_group = GROUP`, so auditd gives its log files the group too. The group must be on the machine (refused first, nothing changed, otherwise: make it with `server-setup service-account`).
  Run again with the same group it says `nothing to do`. The journal is not changed (`/data/work/log/journal` stays with the group `systemd-journal`): the login reads it through `service-account --read-journal`.
- Not done here: the log of a private session (kept on the open encrypted drive, none left on the box) is `cleanroom`'s.

On a throwaway Ubuntu machine (Lima) with a disk of its own for `/data/work` in `/etc/fstab`, the audit rule written by hand as `log on` writes it (`log on` asks the Mac's OK), 19 December 2026; then `read-only on`, and two restarts. A command (`/bin/echo lg-marker-N`) and a line to the journal (`logger -t lg-try lg-journal-N`) were made before the first restart and after each:

```
$ sudo ./server-setup log-folders --here --dry-run
server-setup: here: log-folders: would make /data/work/log/audit and /data/work/log/journal
server-setup: here: log-folders: would stop auditd
server-setup: here: log-folders: would move entries from /var/log/audit to /data/work/log/audit
server-setup: here: log-folders: would update /etc/audit/auditd.conf
server-setup: here: log-folders: would write /etc/systemd/system/auditd.service.d/server-tools-work.conf, /etc/systemd/journald.conf.d/server-tools-keep.conf and /etc/systemd/system/systemd-journal-flush.service.d/server-tools-work.conf
server-setup: here: log-folders: would reload daemon and start auditd
server-setup: here: log-folders: would move /var/log/journal to /data/work/log/journal and link it
server-setup: here: log-folders: would restart systemd-journald
server-setup: here: log-folders: --dry-run: nothing was changed
$ sudo ./server-setup log-folders --here
server-setup: here: log-folders: done: the log is kept on /data/work
$ sudo ./server-setup log-folders --here
server-setup: here: log-folders: nothing to do: the log is kept on /data/work already
```

After the second restart: all three marks in `/data/work/log/audit/audit.log`; `lg-journal-1 lg-journal-2 lg-journal-3` in the journal read from `/data/work/log/journal`; the boot's lines in memory and on the disk the same in number (1595 and 1595); auditd and journald active. With the same machine started with no `/data/work` disk at all: it reached `running`, ssh answered and a command ran; auditd tried again every two seconds. Without the first drop-in, auditd was `failed` after the first restart and recorded nothing; without the third (tried with the fstab line), the mark made after the first restart was not on the disk, only in memory.

#### log-folders status

```
server-setup log-folders status --here
```

A read-only look, at the machine, as root (`sudo`), that changes nothing: whether the log is kept as `log-folders` leaves it. It says, one line each: the audit log's place (`log_file` in auditd's settings); auditd's four settings for a full or failing disk (`ignore`); the audit log's ceiling (10 files of 200 MB, rotated: `log on`'s); the journal's place (a link to `/data/work/log/journal`); the three drop-ins (as written, none missing or changed); whether auditd and journald are running; whether `/data/work` is a disk of its own; and, to note, what is kept there (files and size of the audit log and of the journal). Exit 0 when nothing is not ok; **251** when something is not ok, or when it is not run as root. It takes no `--dry-run` and no `--work-on-the-system-disk` (2). Run it after `log-folders`, after each restart under the read-only root, and whenever the log is in doubt.

On the Lima machine of the try above (19 December 2026; `log on`'s ceiling had not been set there, so auditd still had Ubuntu's own 8 files of 50 MB: the one line that is not ok), after `log-folders` and `read-only on` and a restart:

```
$ sudo ./server-setup log-folders status --here
server-setup: here: log-folders status: ok: the audit log's place: /data/work/log/audit/audit.log (expected /data/work/log/audit/audit.log)
server-setup: here: log-folders status: ok: auditd on a full or failing disk: ignore (expected ignore)
server-setup: here: log-folders status: NOT OK: the audit log's ceiling: 8 files of 50 MB, ROTATE (expected 10 files of 200 MB, ROTATE)
server-setup: here: log-folders status: ok: the journal's place: a link to /data/work/log/journal (expected a link to /data/work/log/journal)
server-setup: here: log-folders status: ok: the drop-ins: all three as written (expected all three as written)
server-setup: here: log-folders status: ok: auditd and journald: both running (expected both running)
server-setup: here: log-folders status: ok: /data/work: /dev/vdb1 (expected a disk of its own)
server-setup: here: log-folders status: to note: kept there: audit log 1 file, 19.1 MiB; journal 13 files, 144.0 MiB
server-setup: here: log-folders status: log-folders status NOT passed: 1 not ok, 6 ok, 1 to note
```

Before `log-folders` it said five not ok (the place, the settings, the journal as a folder on the system disk, the drop-ins missing, the ceiling); with the machine started without the `/data/work` disk it said `auditd is not running`, `/data/work: the system disk` and `kept there: nothing yet`.

### no-traces

```
server-setup no-traces on|off --here [--dry-run]
server-setup no-traces status --here
```

Keeps what is in a machine's memory off its disk: without it, Ubuntu can write memory to the disk by itself, as swap, in a sleep or as a crash dump, also under a read-only
system disk. At the machine itself, as root. Nothing is installed. **Run `on` before `read-only on`**: what it writes is on the system disk. All of it takes hold **at the next start**.

| What | How |
|---|---|
| no swap | `systemd.swap=0` on the kernel's command line: the swap lines of `/etc/fstab` are passed over |
| no sleep, no hibernation | `/etc/systemd/sleep.conf.d/90-server-tools-no-traces.conf` |
| no core dumps | `/etc/sysctl.d/90-server-tools-no-traces.conf` hands every core dump to `/bin/false`; apport, which would set it back, is not started, and its switch for Python programs is off (our lines in `/etc/default/apport`, where that file is there) |
| no crash dump of the kernel | `kdump-tools` is not started: where it is installed, it writes memory to `/var/crash` when the kernel fails |
| no bash history, for anyone, ever | our lines at the end of `/etc/bash.bashrc` |
| `/var/tmp` in memory, up to half of it | a mount, `var-tmp.mount`; Ubuntu 26.04 has `/tmp` in memory already |

- **`on`** says each file as it is written. Run again, it writes only what is missing. **It looks first and changes nothing (252)** when it is not root, when the system disk is read-only
  now (`read-only off` and a restart come first), or when a file of the same name is there that is not ours. A step that fails (253) is said, and what was done before it is kept: run it
  again.
- **`status`** looks at what is so now (swap, sleep, core dumps, the kernel's crash dump, bash history, `/tmp` and `/var/tmp`) and at whether all of it is set for the next start. Exit 0 when
  all is well, 254 when not. Under the read-only system disk it looks at the real disk, which the next start uses.
- **`off`** takes our files and our lines away and leaves what is others'.
- **It deletes nothing from before**: an old swap file (`/swap.img`) or an old `~/.bash_history` stays as it was, with what it held. On a machine that has held anything private, delete them
  by hand.
- It is not a check that nothing was written: a program may still write what it likes to the disk, and other programs than bash keep histories of their own (`less`, `python3`, `vim`). Under
  `read-only on` all of that is in memory, and gone at the next start.

On a throwaway Ubuntu 26.04 machine given a swap file and `kdump-tools`, 20 December 2026:

```
$ sudo ./server-setup no-traces on --here
server-setup: here: no-traces on: wrote /etc/default/grub.d/80-server-tools-no-traces.cfg: swap stays off, whatever /etc/fstab says
server-setup: here: no-traces on: wrote /etc/systemd/sleep.conf.d/90-server-tools-no-traces.conf: no sleep and no hibernation
server-setup: here: no-traces on: wrote /etc/sysctl.d/90-server-tools-no-traces.conf: core dumps are thrown away
server-setup: here: no-traces on: wrote /etc/systemd/system/apport.service.d/90-server-tools-no-traces.conf: Ubuntu's crash reports (apport) are not started
server-setup: here: no-traces on: wrote /etc/systemd/system/kdump-tools.service.d/90-server-tools-no-traces.conf: the kernel's own crash dump (kdump-tools) is not started
server-setup: here: no-traces on: added to /etc/default/apport: no crash reports of Python programs
server-setup: here: no-traces on: wrote /etc/systemd/system/var-tmp.mount: /var/tmp is in memory
server-setup: here: no-traces on: wrote /etc/systemd/system/local-fs.target.wants/var-tmp.mount: and so from every start on
server-setup: here: no-traces on: added to /etc/bash.bashrc: bash keeps no history
server-setup: here: no-traces on: made GRUB's settings anew
server-setup: here: no-traces on: restart now: sudo reboot; then: sudo ./server-setup no-traces status --here
$ sudo reboot
$ sudo ./server-setup no-traces status --here
server-setup: here: no-traces status: ok: swap: none (expected none)
server-setup: here: no-traces status: ok: sleep and hibernation: refused (expected refused)
server-setup: here: no-traces status: ok: core dumps: thrown away (expected thrown away)
server-setup: here: no-traces status: ok: the kernel's own crash dump: not loaded (expected not loaded)
server-setup: here: no-traces status: ok: bash history: not kept (expected not kept)
server-setup: here: no-traces status: ok: /tmp: in memory (expected in memory)
server-setup: here: no-traces status: ok: /var/tmp: in memory (expected in memory)
server-setup: here: no-traces status: ok: the next start: all of it set (expected all of it set)
server-setup: here: no-traces status: no-traces status passed: 8 ok, 0 to note
```

Before it, `status` said seven not ok, and a program that crashed left a 62 KB dump of its memory in `/var/crash`; after the restart the same crash left nothing, `systemctl suspend`
was refused and a shell kept no history. `status` said the same with `read-only on` over it, where `off` was refused; after `read-only off`, a restart and `off`, Ubuntu's two files were
byte for byte as before.

### service-account

```
server-setup service-account --here --user NAME --log-group NAME --login NAME --card PATH [--read-journal] [--any-command] [--dry-run]
```

Makes the **service account** a machine's programs run as (card, llama-swap, the chat pages), the **group** that may read its logs, and the **sudoers rule** that lets one login
run card as the account: for Miao, `--user miao --log-group miao-logs --login squirrel --card /data/work/server-tools/current/card`. At the machine itself, as root, **before
`read-only on`** (it writes in `/etc`). Nothing is installed. The names and the path are arguments: nothing about one machine is in the code.

| What | How |
|---|---|
| the account | `useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin NAME`: no password (locked), no sign-in, no home |
| the group | `groupadd --system GROUP`, and the login put in it (`usermod --append --groups GROUP LOGIN`) |
| the rule | `/etc/sudoers.d/server-tools-service-account`, mode 0440: `LOGIN ALL=(NAME) NOPASSWD: CARD`, checked with `visudo -c -f` before it is put in place |
| with `--read-journal` | the login is also put in the group `systemd-journal` (`usermod --append --groups systemd-journal LOGIN`), so that it reads the journal; refused (229, nothing changed) when the machine has no such group; run again it says `in the group systemd-journal already` |
| with `--any-command` | the rule is `LOGIN ALL=(NAME) NOPASSWD: ALL` instead of naming card: the login may run **any** command as the account, with no password (still nothing as root). For `server-run --run-as` and `server-copy --run-as`, which run their commands on the server as the account. `--card` is still given and checked, and not used in the rule. Run again with or without it, the rule that says something else is replaced (said) |

- **What the rule allows, and what it does not:** the login runs the one program at that path as the account, with no password: `sudo -n -u miao /data/work/server-tools/current/card ...`.
  Any other program as the account, card as root and anything else as root is refused by sudo. Card can start a job (`card run -- COMMAND`), and that runs as the account too:
  the rule is as wide as card's own commands, which is what it is for.
- **The group is only the group.** The folders and files that hold logs must be given to it (group `GROUP`, mode 0640, a folder 0750): that is not done here. Each tool that keeps a log
  does it, when it is given the group: `server-boot add --log-group` (a program's log), `server-boot mount add --group` (a memory disk) and `server-setup log-folders --log-group` (the command log).
  The journal is read through `systemd-journal` instead: that is `--read-journal`. Card's own job logs (`output/N.log` in card's folder, 0600 in a folder only the account enters) stay private to the account
  on purpose, and card has no verb that prints one: the login reads them only as root, with his own sudo (tried 21 December 2026, round 1 of the account tests).
- **It looks first and changes nothing (229)** when it is not root, when a name is not a plain one (small letters, digits, `_` and `-`, starting with a letter), when the account and the
  login are the same or either is root, when the card path is not a whole path of plain characters (letters, digits, `_ . + -` and `/`), when the login has no account on the machine, or
  when the account is there already but is not a service account (it signs in, has a password, is number 0, or has a home other than `/nonexistent`): such an account is **never changed**.
- **Run again** it makes only what is missing; a rule that says something else is replaced (said). A step that fails is said and what was made before is kept (230): run it again.
- **`--dry-run`** says what would be made and changes nothing. The card path need not exist yet.

Tried on a throwaway Ubuntu 26.04 machine, 21 December 2026 (`kept-scripts/try-service-account.sh`): the real run made all four; the second said "nothing to do"; the login ran
card as the account with no password; another program as the account, card as root and `true` as root were each refused ("I'm afraid I can't do that"); `su miao` said "This account is
currently not available" and, as the login, asked for a password it cannot be given; an account with the shell `/bin/bash` was refused and left as it was.

### hold

`hold` keeps the server's NVIDIA driver, and the kernel it was built for, from being replaced unasked (by
unattended-upgrades, or an upgrade by hand), so that a reboot never leaves the card without its driver. What it holds:
every installed package whose name begins `nvidia`, `libnvidia` or `linux-modules-nvidia`, and the packages that pull
in the kernel the server boots next (on aws `linux-aws`, `linux-image-aws`, `linux-headers-aws`; on a plain Ubuntu
machine `linux-virtual` and the like).

- `hold status` reads only: each package held or not, and whether our own apt file is there as it should be. Exit 0
  when all are held, the file is right and (on a server with `snap`) snapd's automatic refreshes are held, else 206.
- `hold on` holds what is not yet held (`apt-mark hold`) and writes **our own** apt file,
  `/etc/apt/apt.conf.d/52server-tools-hold`, whose `Unattended-Upgrade::Package-Blacklist` keeps unattended-upgrades
  off the same packages. Ubuntu's own `50unattended-upgrades` is never touched: apt adds the two lists together.
- On a server with `snap`, `hold on` also runs `snap refresh --hold=forever` (snapd's automatic refreshes, which look up the Snap
  Store every 4 hours, stop; a refresh you ask for by name still works), `hold off` runs `snap refresh --unhold` (there is one such
  hold on a machine, so `off` lifts it whoever set it), and `hold status` says `snap refreshes: held` or `NOT held`. With no
  snapd nothing is said or run. Tried on virtual Miao on 16 December 2026: `snap refresh --time` then said `hold: forever`.
- `hold off` lets go only of what `hold on` holds, and removes only our file. It is how a deliberate update starts.
- `--dry-run` says what `on` or `off` would change, and changes nothing. With nothing to change, neither changes
  anything.
- After a change it reads the server again and says what it found. As root the change runs as is; as another user,
  through `sudo -n`, which must not ask for a password.

Tried on a throwaway Ubuntu 26.04 machine (logging in as a user, so through `sudo -n`), 12 December 2026:

```
$ server-setup hold on --dry-run
server-setup: setup-test: hold on: would hold 4: linux-headers-generic, linux-headers-virtual, linux-image-virtual, linux-virtual
server-setup: setup-test: hold on: would write our file /etc/apt/apt.conf.d/52server-tools-hold
server-setup: setup-test: --dry-run: nothing was changed
$ server-setup hold on
server-setup: setup-test: hold on: held 4: linux-headers-generic, linux-headers-virtual, linux-image-virtual, linux-virtual
server-setup: setup-test: hold on: wrote our file /etc/apt/apt.conf.d/52server-tools-hold
server-setup: setup-test: hold complete (4 of 4 held, and our file)
$ server-setup hold off
server-setup: setup-test: hold off: unheld 4: linux-headers-generic, linux-headers-virtual, linux-image-virtual, linux-virtual
server-setup: setup-test: hold off: removed our file /etc/apt/apt.conf.d/52server-tools-hold
server-setup: setup-test: hold off (none of 4 held, no file of ours)
```

And on virtual Miao (named vmiao in the settings), where the packages were held by hand, reading only:

```
$ server-setup hold on --dry-run
server-setup: vmiao: hold on: would hold 1: linux-aws
server-setup: vmiao: hold on: would write our file /etc/apt/apt.conf.d/52server-tools-hold
server-setup: vmiao: --dry-run: nothing was changed
```

### driver

`driver list` reads only: each NVIDIA driver Ubuntu offers the server for compute (`ubuntu-drivers list --gpgpu`),
its kernel modules package, which is installed and which is running, and which one `driver install` would choose.
`driver install` installs one, Ubuntu's own way: `ubuntu-drivers install --gpgpu nvidia:SUFFIX`, then `apt-get
install -y nvidia-utils-BRANCH-server` (or `nvidia-utils-BRANCH`).

- The driver: `--driver NAME`, one that `driver list` shows and an open one (the card needs the open kernel module).
  Without it, the open driver already installed, or else the newest `-server-open` offered.
- It refuses, changing nothing: while the hold is on (run `hold off` first, and `hold on` after); while any process
  uses the card; when the server has no `ubuntu-drivers`; and without your OK, given in a dialog on the Mac that names
  the driver and the server (Cancel is the default; nobody answering gives up after 5 minutes).
- `--dry-run` says what it would install, after the same checks, and opens no dialog.
- It never reboots and never holds: when it is done it says so, and what to do next (reboot, `server-setup check`,
  `server-setup hold on`). The install is given 30 minutes.

On virtual Miao, 12 December 2026 (reading only; the hold is on there):

```
$ server-setup driver list
server-setup: vmiao: driver: nvidia-driver-595-server-open (modules linux-modules-nvidia-595-server-open-aws): installed, running 595.112.07
server-setup: vmiao: driver: nvidia-driver-620-server-open (modules linux-modules-nvidia-620-server-open-aws)
server-setup: vmiao: driver: nvidia-driver-580-server-open (modules linux-modules-nvidia-580-server-open-aws)
server-setup: vmiao: driver: nvidia-driver-595-server (modules linux-modules-nvidia-595-server-aws): not open
…
server-setup: vmiao: driver install would choose nvidia-driver-595-server-open (installed already)
$ server-setup driver install --driver nvidia-driver-620-server-open --dry-run
server-setup: vmiao: the hold is on: run server-setup hold off first, and hold on after; nothing was installed
```

A real install has not yet been run by this command: it waits for a GPU server where the driver may change (see
"Known limitations").

### update

`update` brings the server's packages up to date deliberately, kernel and NVIDIA packages included, and reboots it,
so that the hold never has to be broken by hand. In order, stopping at the first thing wrong:

1. It reads the server once: what a full upgrade would change, the packages held that have a newer version offered,
   the kernel booted next and its NVIDIA module, the driver installed and running, and the hold.
2. It refuses while a process uses the card (212). With nothing to change and the newest kernel running it says so
   and stops, changing nothing.
3. `--dry-run` says how many packages would change (new, upgraded, removed), each held package with a newer version,
   and that the hold would be let go and put back and the server rebooted; it opens no dialog. (It counts from the
   package lists as last fetched; the update itself fetches them first.)
4. It asks your OK in a dialog on the Mac, naming the server and how many packages change (213 without it).
5. It lets the hold go, fetches the package lists and makes the full upgrade (`apt-get update`, then `apt-get -y
   dist-upgrade`, keeping your own config files), within 30 minutes. If that fails, it puts the hold back (215).
6. It checks that the kernel booted next has the NVIDIA module of the installed driver; if not, it puts the hold back
   and does not reboot (216).
7. It puts the hold back (`hold on`), reboots the server over ssh, and waits for it to come back with a new boot id,
   for at most 10 minutes (217).
8. It reads the server again: the kernel running must be the one it expected, the driver running the one installed,
   and the hold complete (218 if not). Then it says to run `server-setup check`.

**Under `read-only on` it is refused** (244; `driver install` and `first-boot` too): what it installs would be in the memory layer and gone at the next start, while a new kernel would stay on
`/boot`, which is writable. The whole way:

1. At the machine: `sudo ./server-setup read-only off --here`, then restart.
2. From the Mac: `server-setup update` (it restarts the machine), then `server-setup check`.
3. At the machine: `sudo ./server-setup read-only on --here`, restart, then `read-only status --here` and `no-traces status --here`.

Tried so on a throwaway machine with a real kernel update in it, 20 December 2026: the new kernel ran, the hold was back on, and both `status` passed. **Never run `apt` by hand under `read-only
on`.** Tried too: the upgrade broke off, the new kernel stayed on `/boot`, and after `read-only off` the machine started it with only the boot image's few drivers, laid over
`/usr/lib/modules` in memory; a second upgrade then seemed to go well and was gone at the restart. The way out, with the disk writable: `sudo umount -l /usr/lib/modules`, then `sudo apt-get
install --reinstall` with the installed packages that have the running kernel's number in their names (`dpkg -l "linux-*$(uname -r | sed s/-generic//)*"`, the lines that start with `ii`),
then restart.

On the throwaway Ubuntu machine, 13 December 2026, after an update the night before:

```
$ server-setup --settings lima/servers.conf update --dry-run
server-setup: setup-test: update: nothing to update, and the server runs its newest kernel: nothing was changed
```

On virtual Miao, 13 December 2026, with the card emptied first (the list of packages held cut short here):

```
$ server-setup update --dry-run
server-setup: vmiao: update: would change 12 packages (2 new, 10 upgraded, 0 removed)
server-setup: vmiao: update: then the hold put back, and a reboot (running kernel 7.0.0-1018-aws now)
server-setup: vmiao: update: from the package lists as last fetched; the update fetches them first
server-setup: vmiao: --dry-run: nothing was changed
$ server-setup update
server-setup: vmiao: update: upgraded
server-setup: vmiao: update: the kernel booted next, 7.0.0-1021-aws, has the NVIDIA module 595.112.07, as the driver
server-setup: vmiao: hold on: held 14: libnvidia-cfg1-595-server, libnvidia-compute-595-server, linux-aws, …
server-setup: vmiao: hold on: wrote our file /etc/apt/apt.conf.d/52server-tools-hold
server-setup: vmiao: hold complete (14 of 14 held, and our file)
server-setup: vmiao: update: rebooting vmiao (boot 8f0b40c2-b7e7-4344-a077-f84b6949a72a)
server-setup: vmiao: update: waiting for vmiao to come back (at most 10 minutes)
server-setup: vmiao: update: back: running kernel 7.0.0-1021-aws, driver 595.112.07
server-setup: vmiao: update: done: the new kernel runs and the hold is on; now run server-setup check
```

From the start, the dialog included, to `done`: 76 seconds. The card must be empty: a service card left loaded after a job
counts as in use (212). A short card job that uses no service makes card stop it.

### log

`log` keeps a record on the server itself of what is done there, beside server-run's log on the Mac, with two tools
from Ubuntu's archive: **tlog** records what a person at a terminal sees (typed input is not kept, so no password is),
and **auditd** records every program started, by anyone, with its whole command line, its time, the account it ran as
and the account that logged in behind it, through sudo too.

- `log status` reads only, and says nine things: tlog and auditd installed; our four files there as `log on` writes
  them (the session wrapper `/usr/local/sbin/server-tools-session`, the ssh setting
  `/etc/ssh/sshd_config.d/60-server-tools-log.conf`, the line that makes `/run/utmp` at every boot
  `/etc/tmpfiles.d/server-tools-utmp.conf`, and the audit rule `/etc/audit/rules.d/60-server-tools.rules`); tlog able
  to record; auditd running with our rule; the audit log's ceiling ours; and Ubuntu's message of the day off for ssh
  sessions. Exit 0 when all nine are, else 219.
- `log on` asks your OK in a dialog on the Mac, then installs what is missing and sets up the rest in one go. Every ssh
  session of the settings file's user then goes through our wrapper: a session that sends a command (every tool here)
  runs it exactly as before, its output, errors and exit code unchanged; a person at a terminal is recorded by tlog, or,
  if tlog cannot record, still gets a shell, told the session is not recorded. The audit log is kept to 10 files of
  200 MB (about a day on vmiao), the oldest dropped. Ubuntu's message of the day is turned off for every ssh session:
  it ran about 50 programs at every tool call; people lose its banner (`run-parts /etc/update-motd.d` shows it).
- **The ssh setting is made safely**: before sshd is reloaded, a timer is set to take the setting out again in two
  minutes, and only a new ssh call that comes through the wrapper stops it. If that call fails, `log on` says so (222)
  and the setting goes by itself, so nobody is shut out.
- `log off` takes away exactly what `log on` set up, with no dialog: our four files, the setuid, the audit log's
  ceiling (back to the values `log on` found) and the message of the day (back on). tlog and auditd stay installed.
- `--dry-run`, with `on` or `off`, says what it would change, and changes nothing.

**Reading the logs**, on the server, through `server-run SERVER 'COMMAND'` or at a terminal there:

```
journalctl -t tlog-rec-session -o cat -n 5                    # the newest recorded pieces, one JSON line each
sudo ausearch --input-logs -k server-tools-exec -i -ts today   # every program started today, by whom
sudo aureport --input-logs -x --summary -ts today              # the programs started today, counted
```

Each recorded piece names its session (`rec`), the user, and what was shown (`out_txt`); what was typed is not kept.
Give `ausearch` and `aureport` `--input-logs`: through server-run they would otherwise read their standard input and
find nothing. Playing a session back with `tlog-play` needs a terminal of its own and has not yet been tried here.

On the throwaway Ubuntu machine, 13 December 2026, with the OK given in the dialog (`log status`'s nine lines, which
follow, cut short here):

```
$ server-setup --settings lima/servers.conf log on
server-setup: setup-test: log on: the change was made; our ssh setting is taken out again by itself in two minutes unless a new ssh call proves it
server-setup: setup-test: log on: a new ssh call came through our wrapper: our ssh setting is kept
…
server-setup: setup-test: log complete (9 of 9)
$ server-setup --settings lima/servers.conf log off
server-setup: setup-test: log off: the change was made
server-setup: setup-test: log off: done: none of our files, Ubuntu's message of the day on again; tlog and auditd stay installed
```

### The offline kit: block, names, memlog and freeze

For a test of a program that should need no internet (a model served offline, Open WebUI): stop the server's outgoing
connections for a while and see what tried to get out and who asked for names, then record exactly what the server has,
so another can be set up the same. Each verb is one or two ssh calls as the settings file's user, as root by `sudo -n`
where it must be (as `log` is). Nothing here is kept on the server past a reboot.

- **`block on [--minutes N]`** asks your OK in a dialog on the Mac (it stops every project's outgoing connections on
  the server, the card's jobs included), then sets an nft table that drops and logs, with the user id behind it, every
  new outgoing connection (the loopback and answers to connections made to the server, such as our ssh, still pass),
  and two audit rules that record the program behind each connect. A timer takes all of it away by itself after N
  minutes (default 90). Then a new ssh call proves we still get in; if it does not, `block on` says so (226) and the
  block still goes at its time. Already on: nothing changes. `--dry-run` says what it would do, with no dialog.
- **`block keep`** cancels the timer: the block stays until `block off` or a reboot (224 when it is not on). **`block
  off`** takes the table, the rules and the timer away (`--dry-run` says what it would end). **`block status`**: on or
  off, since when, and when it goes by itself.
- **`block report [--out FOLDER]`** reads only, and works after `block off`: every attempt the last block stopped,
  counted by place (address, port, protocol), most first, with the user behind it and the programs that called
  connect() there. A packet sent with no connect() (systemd-resolved's own lookups do this) has its user only. Last, who
  asked systemd-resolved for names (the connects to 127.0.0.53 port 53), which the name watch cannot tell. With
  `--out`, the same lines go to a new file `block-report-SINCE.txt` in FOLDER (made if missing), never over another.
- **`names start [--minutes N]`** watches every name looked up through systemd-resolved (`resolvectl monitor`, in a
  service of its own) and stops by itself after N minutes (default 90); `names stop` stops it sooner; **`names report
  [--out FOLDER]`** counts the names asked since it began, by name and type, and with `--out` writes them to a new file
  `names-report-SINCE.txt`.
- **`memlog start [--minutes N]`** records, every 5 seconds, the main memory in use (total less what is available), the
  swap in use and the card's memory in use (`nvidia-smi`; none where there is no card), in a service of its own
  (`server-tools-memlog`) that writes `/run/server-tools-memlog.csv` (gone at a reboot) and stops by itself after N
  minutes (1 to 1440, default 90); already sampling: nothing changes. `memlog stop` stops it sooner. **`memlog report
  [--out FOLDER]`** reads only: how many samples, the peak of each with the time it was first seen, and any program the
  kernel killed for lack of memory (`journalctl -k`); with `--out` it writes, on the Mac, new files
  `memlog-report-SINCE.txt` and `memlog-SINCE.csv` in FOLDER, never over another. Whether a peak is too high is yours to
  judge: the tool only records. `--dry-run` is refused for `memlog`.
- **`freeze --out FOLDER [--models PATH]... [--checksums]`** reads only and writes **on the Mac**, in FOLDER (made if
  missing), two new files: `freeze-YYYY-MM-DDTHHMMZ.txt`, the system and kernel, the card and driver, every Debian
  package with its version, and every Python environment under the server's `projects` folder with its packages (read by
  its own Python, so no pip is needed); and `models-YYYY-MM-DDTHHMMZ.tsv`, each file under each `--models PATH` with its
  size and time, and with `--checksums` its SHA-256 (slow: up to 6 hours is allowed; run it in the background). If
  either name is taken, both take `-2`, `-3` and on. A `--models` path not on the server is said, the rest written, and
  the exit is 230. `--models` must be given from `/`.

On the throwaway Ubuntu machine, 13 December 2026, its block of 12:01Z ended; scratch paths shortened to `…`:

```
$ server-setup --settings lima/servers.conf block status
server-setup: setup-test: block: off (the last block ran from 2026-12-13T12:01:48Z to 2026-12-13T12:02:30Z)
$ server-setup --settings lima/servers.conf block on --minutes 15 --dry-run
server-setup: setup-test: block on: would block and log every new outgoing connection from setup-test for 15 minutes, with the program behind it; nothing was changed
$ server-setup --settings lima/servers.conf block keep
server-setup: setup-test: block keep: the block is not on
$ server-setup --settings lima/servers.conf block report
server-setup: setup-test: block report: since 2026-12-13T12:01:48Z, until 2026-12-13T12:02:30Z: 41 packets blocked, to 3 places
server-setup: setup-test: block report:  28  192.168.5.2 port 53 (tcp), from systemd-resolve (no connect was seen: it sent without one)
server-setup: setup-test: block report:  11  192.168.5.2 port 53 (udp), from systemd-resolve (no connect was seen: it sent without one)
server-setup: setup-test: block report:   2  93.184.215.14 port 443 (tcp), from claude-test: /usr/bin/python3.14
server-setup: setup-test: block report: names were asked of systemd-resolved by: /usr/bin/getent (4)
$ server-setup --settings lima/servers.conf names start --minutes 5
server-setup: setup-test: names start: watching every name looked up through systemd-resolved on setup-test, for 5 minutes; then it stops by itself (names stop to stop it, names report to see them)
$ server-setup --settings lima/servers.conf names report --out …/names
server-setup: setup-test: names report: since 2026-12-13T13:28:52Z, still watching: 2 lookups of 2 names
server-setup: setup-test: names report:    1  example.org AAAA
server-setup: setup-test: names report:    1  example.net AAAA
server-setup: setup-test: names report: written to …/names/names-report-2026-12-13T132852Z.txt
$ server-setup --settings lima/servers.conf names stop
server-setup: setup-test: names stop: stopped (names report to see what was looked up)
$ server-setup --settings lima/servers.conf freeze --out …/freeze --models /usr/share/doc/adduser --models /data/nowhere
server-setup: setup-test: freeze: written …/freeze/freeze-2026-12-13T1328Z.txt: Ubuntu 26.04.1 LTS, kernel 7.0.0-48-generic, no NVIDIA card; 687 Debian packages; no Python environment
server-setup: setup-test: freeze: written …/freeze/models-2026-12-13T1328Z.tsv: 17 model files, 0.0 GB, without checksums
server-setup: setup-test: freeze: /data/nowhere is not on setup-test: nothing was recorded for it
```

`block on` itself has not yet been run through server-setup (it waits for your OK in the dialog); its server side was
tried by hand on the same machine (on, a new ssh call through, a lookup and https blocked, keep, off, and a block of one
minute ending by itself).

## server-job

```
server-job [--settings FILE] [--server NAME] start --who WHO --name NAME --limit DURATION [--grace DURATION] [--run-as USER] [--dry-run] -- PROGRAM [ARG...]
server-job [--settings FILE] [--server NAME] status --who WHO --name NAME [--json]
server-job [--settings FILE] [--server NAME] output --who WHO --name NAME [--lines N | --all]
server-job [--settings FILE] [--server NAME] wait --who WHO --name NAME [--every DURATION]
server-job [--settings FILE] [--server NAME] stop --who WHO --name NAME [--dry-run]
server-job [--settings FILE] [--server NAME] list --who WHO
```

For a program that runs for hours on the server and holds no card: a controller that queues its own work as card jobs
cannot itself be a card job, since card runs one job at a time. Each run is a systemd transient unit,
`server-job-WHO-NAME`, made by `systemd-run` (as root, through `sudo -n` for a user who is not):

- **start** runs PROGRAM with its arguments exactly as given (never through a shell, and systemd's own expansion of
  `$VAR` turned off), as the settings file's user, in `/data/work/WHO`, and returns at once. It outlives the ssh
  connection. Its output (stdout and stderr) goes to `/data/work/WHO/jobs/NAME.log`. At `--limit` (needed; at most
  24h) it is stopped as `stop` does. A name already running is refused (240). A new run of an ended name keeps the old
  run's files, renamed `NAME-STARTTIME.*`. `--dry-run` says what it would start.
- **stop** sends SIGTERM to the run and to everything it started, and SIGKILL after `--grace` (default 30s; at most 10m).
  A run not running is said, exit 0.
- **status** says `running since T`, `ended T with exit N`, `ended T by stop`, `ended T at its limit`, `ended T when the
  server restarted`, `ended T by signal S`, or `gone` (the server went down hard while it ran, and nothing recorded its
  end). `--json` gives it as one object. **output** gives the last `--lines` (20) or `--all` of its log. **list** gives
  each of WHO's runs in a line.
- **wait** asks its status every `--every` (30s) until it ends, waiting through a lost connection, and exits with the
  run's own code: 124 if it ended by stop, its limit or a signal, as `card wait` does, and 243 if the server restarted.
  Run it in the background on the Mac.
- WHO and NAME are 1 to 40 of `a-z`, `0-9` and `-`, beginning with a letter or digit. On the server, the log and the
  end record are plain files, and `systemctl status server-job-WHO-NAME` shows a running one.

On the throwaway Ubuntu machine, 13 December 2026 (its settings file named with `--settings`):

```
$ server-job start --who it-test --name nap --limit 10m -- /bin/sleep 300
server-job: setup-test: it-test/nap: started 2026-12-13T20:06:16Z, limit 600s: /bin/sleep 300
$ server-job start --who it-test --name nap --limit 10m -- /bin/sleep 300
server-job: setup-test: it-test/nap: a run of it is going since 2026-12-13T20:06:16Z: nothing was started
$ server-job start --who it-test --name lines --limit 1m -- /bin/sh -c 'for i in 1 2 3; do echo "line $i: it'"'"'s \$HOME"; sleep 1; done; exit 3'
server-job: setup-test: it-test/lines: started 2026-12-13T20:06:16Z, limit 60s: /bin/sh -c 'for i in 1 2 3; do echo "line $i: it'"'"'s \$HOME"; sleep 1; done; exit 3'
$ server-job wait --who it-test --name lines --every 2s
server-job: setup-test: it-test/lines: running since 2026-12-13T20:06:16Z: waiting for it to end
server-job: setup-test: it-test/lines: ended 2026-12-13T20:06:19Z with exit 3 (started 2026-12-13T20:06:16Z)
$ server-job output --who it-test --name lines --all
line 1: it's $HOME
line 2: it's $HOME
line 3: it's $HOME
$ server-job list --who it-test
server-job: setup-test: it-test/lines: ended 2026-12-13T20:06:19Z with exit 3 (started 2026-12-13T20:06:16Z)
server-job: setup-test: it-test/nap: running since 2026-12-13T20:06:16Z
$ server-job stop --who it-test --name nap
server-job: setup-test: it-test/nap: stopped
$ server-job status --who it-test --name nap --json
{"who": "it-test", "name": "nap", "state": "stopped", "started": "2026-12-13T20:06:16Z", "ended": "2026-12-13T20:06:21Z", "exit": null, "signal": "TERM", "stopped": "2026-12-13T20:06:21Z"}
```

| Code | Meaning |
|---|---|
| 0 | done; for `wait`, the run's own exit code (whatever it is) |
| 2 | bad arguments |
| 124 | `wait`: the run ended by stop, its limit or a signal |
| 200 | the settings file is missing or wrong, or names several servers and `--server` names none |
| 201 | the server is not in the settings file, or not in known_hosts |
| 202 | the server's key cannot be read |
| 203 | the server does not answer over ssh, or not within a minute (15 for stop): see `server-job status` |
| 240 | `start`: a run of that name is going |
| 241 | the read or the change failed on the server (systemd-run or systemctl refused, say) |
| 242 | no run of that name |
| 243 | `wait`: the server restarted while the run went, so its end is not its own |

### server-job --here: on the server itself

```
server-job --here VERB ...     (each verb and its flags as above)
```

For a program on the server that must start, watch or stop a run with no Mac: run server-job there, from
server-tools' install (`/data/work/server-tools/current/server-job` on vmiao, put there by `server-card install`). With
`--here` it reads no settings file and uses no ssh: each verb's script is the very one it would send through ssh,
given to the server's own `sh`, with `sudo -n` in front for `start` and `stop` when the account is not root. The units
and files are the same, so a run started from the Mac is seen, waited for and stopped with `--here`, and the other way
round. A run uses the account that runs server-job (root on vmiao). Messages say `this server` where they would name
the server.

- `--here` with `--settings` or `--server`: 2, `server-job: --here runs on this server itself and reads no settings:
  leave out --settings and --server`.
- No answer within the time limit, `sh` or `sudo` not to be found, or sudo asking for a password (`run it as root, or
  give ACCOUNT sudo without a password`): 241. `wait` stops at such a failure rather than waiting through it, since
  there is no connection to lose. 200 to 203 never come with `--here`.

It needs the server's `python3` (3.9 or later), systemd, and root or sudo without a password; no setting.

On aws, 14 December 2026, from a shell there (run `here-b` started from the Mac):

```
$ /data/work/server-tools/current/server-job --here start --who server-tools --name here-a --limit 1m -- /bin/sleep 20
server-job: this server: server-tools/here-a: started 2026-12-14T02:28:05Z, limit 60s: /bin/sleep 20
$ /data/work/server-tools/current/server-job --here stop --who server-tools --name here-b
server-job: this server: server-tools/here-b: stopped
$ /data/work/server-tools/current/server-job --here wait --who server-tools --name here-a --every 5s
server-job: this server: server-tools/here-a: running since 2026-12-14T02:28:05Z: waiting for it to end
server-job: this server: server-tools/here-a: ended 2026-12-14T02:28:25Z with exit 0 (started 2026-12-14T02:28:05Z)
$ /data/work/server-tools/current/server-job --here list --who server-tools
server-job: this server: server-tools/here-a: ended 2026-12-14T02:28:25Z with exit 0 (started 2026-12-14T02:28:05Z)
server-job: this server: server-tools/here-b: ended 2026-12-14T02:28:08Z by stop (started 2026-12-14T02:28:07Z)
```

and from the Mac, `server-job status --who server-tools --name here-b` said `server-job: vmiao: server-tools/here-b: ended
2026-12-14T02:28:08Z by stop (started 2026-12-14T02:28:07Z)`.

## leak-check

```
leak-check search [--not-in FOLDER]... [--raw DEVICE]...
leak-check written [--not-in FOLDER]...
```

Run at a machine itself, as root, after a private session. Nothing is installed, and only Python and the machine's own `logger` and `journalctl` are used.

**`search`: is a word anywhere on this machine?** For tests: a made-up marker word is put in a session's documents, and afterwards it must be nowhere.

- **The words are never arguments.** `sudo` and the command log write every command down, and the search would then find its own command. Type one at the prompt, which shows nothing, or give
  a file of them, one a line: `sudo ./leak-check search < FILE` (that file itself is not counted). A word is 8 to 64 letters, digits, `-` and `_`: take one that occurs nowhere else.
- **It looks in** every disk that is mounted, the real disk and the layer in memory under `read-only on`, every folder in memory (`/tmp`, `/run`, `/dev/shm`), swap on a partition, and the
  journal as `journalctl` reads it. At names, at where links lead, and in files: as it is, as UTF-16, as hex (so the command log writes an argument with a space in it), and unpacked from gz, xz,
  bz2, zst and zip (a Word document is a zip).
- **It proves itself each time.** It puts a random word of its own in each of those places and forms, and takes it away again. If it does not find them all, the search is *not complete* (3).
  One line with that random word stays in the journal.
- **The word is never printed**: a path that has it in its name says `[word 1]`, since a recording of the terminal would keep it.
- **`--raw DEVICE`** also reads a whole disk from end to end, for what deleted files left. It cannot unpack what it reads that
  way, and on an encrypted drive it finds nothing, rightly. It takes as long as the disk takes to read.
- **`--not-in FOLDER`** leaves a folder out, and says so: the open private drive, where the word belongs, or the models, which are large and never change.

**`written`: what was written since the machine started to the disks that are kept?** For real sessions, which have no marker word. Under `read-only on` that is `/data/work` and `/boot`; a disk that is read-only by now is looked at too, for what was written there before;
each file is listed with its time. `/boot/grub/grubenv` is there after every start: GRUB writes it.

On a throwaway Ubuntu 26.04 machine with the command log on, 20 December 2026, the word left by real programs in every way we could think of:

```
$ sudo ./leak-check search
The word to look for (nothing is shown as you type):
leak-check: looking in /, /boot, /boot/efi, /data/work, /dev/shm, /mnt/lima-cidata, /run, /run/user/501, /tmp, and 6 places under /run/credentials
leak-check: NOT OK: word 1: /var/log/old.gzip, unpacked
leak-check: NOT OK: word 1: /var/log/old.xz, unpacked
leak-check: NOT OK: word 1: /var/log/old.zstd, unpacked
leak-check: NOT OK: word 1: /var/log/syslog
leak-check: NOT OK: word 1: /var/log/audit/audit.log, as it is and as hex
leak-check: NOT OK: word 1: /var/log/journal/2a0fc5a6ab9c49efbedbec6cbc15217f/system.journal
leak-check: NOT OK: word 1: /var/tmp/last, in its name
leak-check: NOT OK: word 1: /data/work/chats.db
leak-check: NOT OK: word 1: /data/work/for [word 1], in its name
leak-check: NOT OK: word 1: /data/work/plain.txt
leak-check: NOT OK: word 1: /data/work/report.docx, unpacked
leak-check: NOT OK: word 1: /data/work/wide.txt, as UTF-16
leak-check: NOT OK: word 1: /dev/shm/cache
leak-check: NOT OK: word 1: /tmp/[word 1].txt, in its name
leak-check: to note: 1 packed file could not be unpacked, and was looked at as it is: /var/lib/fwupd/metadata/lvfs/firmware.xml.zst.jcat
leak-check: ok: the check itself: it found its own word in all 12 places and forms it had put it in
leak-check: search NOT passed: 14 places hold a word
```

Then `no-traces on`, `read-only on`, a restart, and a session that wrote the word to `/etc`, `/home`, `/var/tmp` and the journal (found in all of them); and after one more restart:

```
$ sudo ./leak-check search
leak-check: looking in /boot, /boot/efi, /data/work, /dev/shm, /mnt/lima-cidata, /run, /run/rootfsbase, /run/user/501, /tmp, /var/tmp, and 4 places under /run/credentials
leak-check: to note: 1 packed file could not be unpacked, and was looked at as it is: /run/rootfsbase/var/lib/fwupd/metadata/lvfs/firmware.xml.zst.jcat
leak-check: ok: the check itself: it found its own word in all 12 places and forms it had put it in
leak-check: search passed: the word is nowhere in the 133711 files and 5.4 GiB looked at
$ sudo ./leak-check written
leak-check: written since the start, 2026-12-20T11:07:22Z, and kept: 1 file on /boot, /boot/efi, /data/work
leak-check: 2026-12-20T11:07:25Z /boot/grub/grubenv
```

That took 26 seconds for 5.4 GiB. After the files were deleted on a plain disk, `search` passed, and `search --raw /dev/vdb1` still found the word twice: **a deleted file is not gone from an
unencrypted disk.** Under `read-only on` nothing but `/data/work` can hold such remains.

**What it cannot see:** a word split in two (a terminal recording may break a line anywhere), packed inside a packed file, or written in another way (a picture, base64); files under a folder
that something else is mounted over; other machines' disks (said as `not looked at`).

| Code | Meaning |
|---|---|
| 0 | `search`: the word is nowhere; `written`: nothing was written |
| 1 | `search`: a word was found; `written`: something was written |
| 2 | bad arguments |
| 3 | `search`: not complete: something could not be looked at, the check did not find its own word, or it was stopped by hand |
| 4 | refused: nothing was looked at |

## cleanroom

```
cleanroom open CODE [--network-open] [--the-main-drive-is-lost] [--dry-run]
cleanroom close [--when-done | --stop-now]
cleanroom backup MAIN BACKUP [--adopt] [--allow-deletions] [--network-open] [--dry-run]
cleanroom status
```

Opens and closes every private drive, at a machine itself, as root, so that nothing private is left on the machine. A private drive is encrypted (LUKS, with an ext4 filesystem on it) and
its label is a code, such as `c07`: a letter and two or three digits, never a name. A code that begins with `i` is one's own and opens at `/mnt/identity`; any other opens at
`/mnt/client/CODE`. One drive is open at a time, and after one was open the machine is restarted before another is. It needs `cryptsetup` and `lsblk`, which Ubuntu has.

**The machine must be set up for it first:** `server-setup log on` and `log-folders`, `no-traces on`, `network off`, `read-only on`, and `/data/work` a disk of its own. And `/etc/cleanroom.conf`, written while
the system disk can be written, names the card's folder (a file with only `CARD=` is enough):

```
CARD=/data/work/card-queue
```

`CARD` is card's own folder: its `card.conf` is brought along at each opening into a folder of its own in the drive's layer (a `SERVICES` in it must be a whole path of a folder **outside** card's own folder, which is a new one in a session: `open` refuses a relative one, or one inside it, saying so (3, nothing changed); and `close` goes on, saying that none of card's services could be stopped, if card cannot list them), and the machine's own card state does not show in the session. **No other line is needed:** everything that programs write anywhere under `/data/work` lands on the drive (below). `FOLDER=` lines, which older files hold (the first design swapped one folder at a time), are still read and are not used: `open` says so, and they can be taken out when `read-only off` is next on.

**`open`** looks first, at nine things, and says each: the system disk is read-only; what is in memory is kept off the disks; the network is closed (`--network-open` goes on all the same, for a
test machine); the command log is kept; `/data/work` is a disk of its own; no other private drive was open since the start; the drive is in, once, and encrypted; card has no job; and no
program writes on `/data/work`. If one is not so, nothing is changed. `--dry-run` stops there. Then, in this order:

1. The passphrase, at `cryptsetup`'s own prompt, which shows nothing. `cleanroom` never holds it. It is asked for only at a terminal, with nothing piped in or out (no `| tail`, no `2> FILE`): with a pipe, `sudo` runs the program in the background, and what is typed is then shown.
2. The drive is mounted. Its filesystem must be **ext4 or xfs** (the overlay's layer cannot lie on exFAT or NTFS: it is refused). **`open` says how much free space the drive has** (`c07 has 238.4 GiB free of 931.5 GiB`: what a program may still write, as `df` says; it never refuses for little space, and a full drive makes a program's write fail with "No space left on device"). `server-boot`'s programs and the services that card has loaded are stopped.
3. The command log goes to the drive from here on, and the journal stays in memory.
4. The machine's own `/data/work` is made read-only, **until the next start**: the disk itself, so that a program that had a file open from before gets an error and cannot write to it.
5. **The overlay.** The machine's own `/data/work` is bound at `/run/cleanroom-lower` (private and read-only), and an overlay is mounted on `/data/work` with that below and the drive's folders `cleanroom/work-upper` and `cleanroom/work-wd` on top (`metacopy=on`). **Everything that programs write anywhere under `/data/work` lands on the drive, at the same path, and nothing on the machine's disk**; what is not written shows through from the machine's own. A program does not need to know of it, and no list of folders is needed (a `chown` or `chmod` of a big file copies none of it; writing to it copies the whole file onto the drive first, so mind the drive's space; a rename of a folder costs nothing). The layer's top folder `work-upper` is given the owner and rights of the machine's `/data/work` at each opening (the overlay shows it as `/data/work` itself); a folder the overlay makes on the way to a new file takes its owner and rights from the machine's folder of the same name.
   **What the machine changes between two sessions** (tried on a real kernel, PLAN.md, Settled 185): a file whose data the layer does not hold (only its owner, rights or times were changed) shows the machine's *current* data with the *old* size if the machine replaced it, and an I/O error if the machine deleted it; a folder a session renamed follows the machine's current folder of the old name (empty if removed; if the machine made a new folder at the old name, the renamed folder shows that one and the old name stays hidden). Nothing crashes, and the machine's own files are never written. **`open` therefore looks through the layer first and says, before the overlay is mounted, which such files and folders the machine has changed or removed** (the first 20), by their paths. A file a session wrote (a copy of its data) is the session's, and the machine's later replacement of it is not seen. Keep the machine from replacing or deleting what a session only chowned or renamed.
6. `/run/miao/open` holds the code of the drive for as long as it is open (**the witness**: a program that must start only then tests for it), `/run/miao/client` too for a client's drive, and the programs of `server-boot` are started again, with their output on the drive: those that ran when the drive was opened, and those added with `--only-if-exists /run/miao/open`
   (started only now, after the witness is there, whether they ran before or not; `close` stops the ones that run, and with the witness gone a restart of the machine leaves them skipped).

If a step fails, all is put back, last first, and the drive is locked. What `cleanroom` keeps on the drive is in its folder `cleanroom/`: `log/audit`, `boot`, `work-upper` (what the sessions wrote, at the paths under `/data/work`), `work-wd` (the overlay's own) and `code`.

**`close`** locks the drive. It never unmounts by force, and never says "unplug it" before the drive is locked.

- **Plain:** refused while a job of card runs or waits, or a program has a file open on the drive or on `/data/work` or stands in one of its folders: it names them, and the drive stays open. Services that card has loaded may have been stopped by then, which it says.
- **`--when-done`:** nothing new starts (`/run/miao/closing` says so to programs that look, and card is held), jobs that wait are taken off the queue, and what runs is let finish. Ctrl-C leaves the drive open.
- **`--stop-now`:** the same, and card's jobs are stopped as `card stop` does. Other programs are only named.

Then the services and programs are stopped, the command log goes to memory, **it names the machine's own files that the session changed or deleted** (the drive's copy of a changed file hides a newer version of the machine's own, and a deleted one stays hidden, until it is taken off the drive: `the machine's own files that this session changed or deleted ... : film.txt (changed), gone.txt (deleted)`), the overlay and the lower layer are unmounted, the drive is unmounted and locked, and it says whether anything was written to the machine's own disks while the drive
was open. Afterwards **restart the machine** before any other work: until then `/data/work` is read-only and what programs had in memory may still be there. The witness `/run/miao/open` is gone.

**If it ends badly:** after a power cut, just start the machine: nothing of the session is on it, and the drive opens again as before. If the drive was pulled out, run `cleanroom close`, which lets it go, and
restart.

**`open` and a backup drive.** A drive that carries a backup's mark (below) is **not opened**: the drive is mounted read-only first, so a refusal leaves it byte for byte as it was, and it says to open the main drive
instead. `--the-main-drive-is-lost` opens a backup all the same, when its main drive is lost or broken: the mark is moved into the drive's own folder (`cleanroom/was-a-backup`), and the drive is the main drive from then on
and needs a backup of its own (`cleanroom backup CODE NEWCODE --adopt`). A drive that carries another pair's mark, or a mark that cannot be read, is never opened.

**`backup MAIN BACKUP`** brings a backup drive up to date from its main drive, so that a private drive has a second copy that was made at the machine and left no trace on it. Both drives are plugged in and are asked for their
passphrases, the main one first. The backup carries a **mark**, `.cleanroom-pair` (`MAIN=c07 BACKUP=c08`), on the backup only, which says whose backup it is; the first time, `--adopt` takes a drive that has no mark as the
backup of MAIN (it asks for both codes, not only `yes`, and writes the mark only once the copy is made and compared). It refuses a backup with no mark, one that is another drive's, the pair the wrong way round (it says
which is which), the same drive twice, and a private drive that is open. It looks first, as `open` does (the system disk, the memory, the network, the command log, no drive opened since the start, both drives
in and encrypted, **no job of card, and no program writing on `/data/work`**; `--dry-run` stops there), and needs `/etc/cleanroom.conf` for the card's folder. Then:

1. Both drives are unlocked and **mounted read-only** (`/mnt/cleanroom-backup/main` and `/copy`). The main drive is never written.
2. What would change is counted with a dry `rsync -aHAXnci --delete` and said: new, changed and deleted, each listed (the first 20; the record has all). It **stops, with nothing copied**, when 20 or more of the
   backup's files, and more than 5 in 100, would be deleted, or the backup holds a file newer than any on the main drive (work done on the backup that would be lost); `--allow-deletions` goes on all the same.
3. It asks for `yes` (or the two codes). Nothing has been written on a drive until it is typed.
4. **The machine is made quiet:** `server-boot`'s programs and the services that card has loaded are stopped (`stopped for now: ...`), the backup is made writable, the command log goes to the backup
   (`.cleanroom-backup-log/audit`) and the journal to memory, nothing may still write on `/data/work`, and `/data/work` is made **read-only until the next start**. From this moment the leak check counts.
5. `rsync -aHAX --delete` copies the main drive onto the backup (the mark and the record folder are not copied and not deleted), and the same dry `rsync` compares the two. The mark is written (`--adopt`) only if
   they are the same; the record of the run, `backup-STAMP.txt` with every name, is kept on the backup, in `.cleanroom-backup-log`, and never over another.
6. The command log goes back to memory, the backup and then the main drive are unmounted and locked, and it says whether anything was written to the machine's own disks. **Restart the machine before any other
   work**: the programs stay stopped and `/data/work` read-only until then.

If a step fails before the copy, all is put back, last first, and both drives are locked; the programs are started again and `/data/work` is writable again, **but a card service that was stopped stays stopped**, and it says so.
Stopped by hand (Ctrl-C) at the question, or by answering anything but `yes`, it changes nothing. A copy that stops half way leaves the main drive unharmed and the backup holding some of it: it says so and asks for
a restart, and the run is done again after it.

Exit codes of `backup`: 0 the two are the same and nothing was written to the machine; 1 the two are the same but something was written to the machine's own disks, or they are **not** the same after the copy
(it says which names); 3 refused, all as it was; 4 stopped half way (the copy) or something could not be put back or locked (restart, and `cleanroom close`).

On a throwaway Ubuntu 26.04 machine with two pretend USB drives, 20 December 2026 (network open, so `--network-open`; the nine lines of the look left out; the backup had been adopted before; a program of `server-boot`
was running). The one leak-check line is the pretend drive's own image file, which that machine keeps on a disk of its own, as above:

```
$ sudo ./cleanroom backup c07 c08 --network-open
cleanroom: backup c07 c08 passed: 8 ok, 1 to note
cleanroom: type the passphrase of c07, then that of c08: nothing is shown as you type
cleanroom: c07 is unlocked and mounted read-only at /mnt/cleanroom-backup/main; c08 at /mnt/cleanroom-backup/copy
cleanroom: c08 is the backup of c07, as its mark says
cleanroom: to copy c07 onto c08: 1 new, 0 changed, 0 deleted, 1 only touched
cleanroom:   new: third.txt
Copy c07 onto c08 now? Type yes: yes
cleanroom: stopped for now: in-house-tools/page
cleanroom: the command log is on c08 now, and the journal in memory
cleanroom: /data/work is read-only until the next start
cleanroom: copying c07 onto c08 ...
cleanroom: copied, and compared: the two are the same
cleanroom: the record of this run is on c08, in .cleanroom-backup-log
cleanroom: the command log is in memory now, until the next start
cleanroom: leak check: NOT OK: written to the machine's own disks while c07 and c08 were open:
cleanroom: 2026-12-20T16:45:34Z /mnt/usb-images/pretend-usb-1.img
cleanroom: c07 and c08 are closed and locked: you can unplug them. Restart the machine before any other work: sudo reboot
$ sudo ./cleanroom backup c08 c07
cleanroom: c08 is the backup of c07, so it cannot be copied from: the main drive goes first: cleanroom backup c07 c08; c07 and c08 are locked, and all is as it was
$ sudo ./cleanroom open c08
cleanroom: c08 is the backup of c07: open c07, the main drive, instead (if the main drive is lost or broken: cleanroom open c08 --the-main-drive-is-lost); c08 is locked, and all is as it was
```

The same run before the machine was made quiet listed the page's own writes under `leak check: NOT OK` too (it was found by trying it, 20 December 2026); and a refused `open c08` left the drive's image byte for byte as it was.

**What it does not do:** it does not make a drive, or close the network. Programs' leftovers in memory last until the restart. Terminal recordings (`log on`) are made for ssh sessions
only, so what is typed at the machine's own keyboard is in the command log as programs started, and the screen is not recorded.

On a throwaway Ubuntu 26.04 machine with a pretend USB drive, 20 December 2026 (its network open, so `--network-open`; the nine lines of the look left out; a job was running and one waiting when it was closed):

```
$ sudo ./cleanroom open c07 --network-open
cleanroom: open c07 passed: 8 ok, 1 to note
cleanroom: type the drive's passphrase: nothing is shown as you type
Enter passphrase for /dev/sda:
cleanroom: unlocked, and mounted at /mnt/client/c07
cleanroom: the first time that this drive is opened here: its folder cleanroom was made
cleanroom: stopped for now: in-house-tools/page
cleanroom: the command log is on the drive now, and the journal in memory
cleanroom: /data/work is read-only until the next start
cleanroom: on the drive, in their place: /data/work/card-queue, /data/work/in-house-tools/direct
cleanroom: started again, with its output on the drive: in-house-tools/page
cleanroom: c07 is open at /mnt/client/c07. When you are done: sudo ./cleanroom close
$ sudo ./cleanroom close
cleanroom: c07 stays open: job 1 "scene" (film) runs, job 2 "later" (film) waits: let them end, or close with --when-done or --stop-now
$ sudo ./cleanroom close --when-done
cleanroom: job 2 "later" (film) was waiting, and is taken off the queue
cleanroom: waiting for job 1 "scene" (film) to end; Ctrl-C leaves the drive open
cleanroom: stopped: the card's service talk, in-house-tools/page
cleanroom: the command log is in memory now, until the next start
cleanroom: leak check: NOT OK: written to the machine's own disks while c07 was open:
cleanroom: 2026-12-20T12:39:18Z /mnt/usb-images/pretend-usb-0.img
cleanroom: c07 is closed and locked: you can unplug it. Restart the machine before any other work: sudo reboot
```

(The file named there is the pretend drive itself, which that machine keeps on a disk of its own.)

| Exit code | What |
|---|---|
| 0 | all is well |
| 1 | `open`: the drive is open, but a program did not start again; `backup`: the two are not the same after the copy, or something was written to the machine; `close`: closed, but something was written to the machine's own disks, or the drive had been pulled out |
| 2 | bad arguments |
| 3 | refused, not opened, not closed, or not backed up: all is as it was; `status`: a drive was opened only half way (cleanroom was killed): close it, and restart |
| 4 | stopped half way (`backup`: the copy stopped, or something could not be put back or locked; restart). `open`: restart the machine. `close`: the drive is **not locked yet**: run it again |

## server-boot

```
server-boot --here add --who WHO --name NAME --user USER [--folder DIR] [--env KEY=VALUE]... [--stop-wait TIME] [--sandbox SET] [--log-group GROUP] [--only-if-exists PATH] [--dry-run] -- PROGRAM [ARG...]
server-boot --here list [--who WHO]
server-boot --here status --who WHO --name NAME
server-boot --here stop|start|restart --who WHO --name NAME
server-boot --here log --who WHO --name NAME [--lines N]
server-boot --here remove --who WHO --name NAME [--dry-run]
server-boot --here mount add --path /run/NAME --size SIZE --mode MODE --owner USER [--group GROUP] [--dry-run]
server-boot --here mount remove --path /run/NAME [--dry-run]
server-boot --here mount status --path /run/NAME
server-boot --here mount list
```

Keeps one program of a project's running from a machine's start, with nobody logged in and no time limit: a page that answers on 127.0.0.1, say. Run it on the
machine itself (Ubuntu with systemd; `python3` 3.9 or later); it reads no settings file and uses no ssh. For a run that ends, use `server-job`; for what holds the
graphics card, a service of `card`'s.

- **`add`** writes a systemd unit, `/etc/systemd/system/server-boot-WHO.NAME.service`, and starts it. PROGRAM is a whole path, and it and its arguments reach the
  program exactly as given: no shell reads them. It must stay in the foreground. It runs as `--user` (always to be given; give root only if it must be), in `--folder`
  (`/data/work/WHO` if not given), once `/data/work` is mounted. `--env` sets a variable, and may be given again. **No secret belongs there:** everyone on the machine
  can read the unit. `--dry-run` shows the unit and changes nothing. A name that is there already is refused: `remove` it first to change it.
- **If it ends,** however it ends, it is started again after 5 seconds. If it ends 5 times within a minute it is left stopped, and `status` says so.
- **`restart`** after a new release: the program is started anew, from wherever its path leads now (through a `current` link, say).
- **`stop`** lasts until the machine's next start, or `start`. It asks the program to end (SIGTERM), and kills it after `--stop-wait` (30s if not given; at most 10m).
  **`remove`** is for good; the output is kept.
- **Its output** goes to `/data/work/WHO/boot/NAME.log`, which is added to and never emptied: a program that says much fills the disk. `log` gives its last `--lines`
  (20). A Python program holds its output back when it goes to a file: give it `--env PYTHONUNBUFFERED=1`.
- **`status`** is ok (exit 0) when the program runs and starts with the machine. `add`, `start` and `restart` look again after 3 seconds, so a program that ends at
  once is said at once (250; it stays added).
- `add`, `stop`, `start`, `restart` and `remove` need root (`sudo` in front). `add` and `remove` are refused while the system disk is read-only
  (`server-setup read-only`), since they would be undone at the next start.
- WHO and NAME are 1 to 40 of `a-z`, `0-9` and `-`, beginning with a letter or digit. `/data/work/WHO` must be there.
- **`mount`: a memory disk** (21 December 2026; model-manager's Request 49). `mount add` writes a systemd mount unit `/etc/systemd/system/run-NAME.mount` (a tmpfs of
  `--size`, such as `512M` or `4G`, never more than half the machine's memory, `--mode` four octal digits, owned by `--owner`; `nosuid,nodev`, never `noexec`), made at each
  start of the machine before the programs that need it, and mounts it now. What is written in it is gone when the machine stops, or when `mount remove` runs; `mount
  remove` is refused while a program of `server-boot` still needs it. `mount list` and `mount status --path` say whether it is mounted and made at each start (`status`
  is 0 only then). The path is always `/run/NAME`, NAME of `a-z`, `0-9` and `_`. `mount add` and `mount remove` need root and are refused on a read-only system disk.
- **`mount add --group GROUP`** (21 December 2026; qiang's Request 22): the memory disk belongs to that group instead of the owner's own, so that a group may read what is written in it:
  give `--mode 2750` (setgid), and files made in it belong to the group too. The group must be on the machine (refused otherwise, nothing changed, as a missing owner is).
- **`add --log-group GROUP`** (same date): the program's log may be read by that group. The unit gets `UMask=0027`, and the program's log folder `/data/work/WHO/boot` is given the group and the mode
  2750, so a file of the log is made 0640. The group must be on the machine (refused, nothing changed, otherwise; a failure to give the folder takes the unit back). A sandboxed program's log is in its
  memory disk, so the group is given there, by `mount add --group`. Nothing here makes the group: that is `server-setup service-account`.
- **`add --only-if-exists PATH`** (same date): the unit starts only while that whole path is there (systemd's `ConditionPathExists=`). With the file missing systemd skips the start: no failure, no
  restarts, nothing left in a failed state. `add` then says `not started: PATH is not there: it is started once the file is there`, and `status` and `list` say the same, not "stopped" or
  "failed". The program is added all the same, and starts at once if the file is there. It is for a program that must run only while something is open: `cleanroom open` writes `/run/miao/open`,
  and starts such programs after it (see `cleanroom`). Not for a file that comes and goes while the program runs: the condition is tried at each start, not afterwards.
- **`add --sandbox SET`**: the program's unit gets systemd's sandbox: `ProtectSystem=strict`, `ProtectHome=read-only`, `PrivateTmp=yes`, `NoNewPrivileges=yes`,
  `PrivateDevices=no`, and `ReadWritePaths=` the set's memory disk and each path the set allows. The set is the file `/etc/card-sandbox/SET.conf` (root's, writable by no
  one else; read afresh at each `add`), which holds only `MEMORY=/run/NAME` (a memory disk `server-boot mount` made) and one `ALLOW=PATH` line for each path that may be written
  besides; the sandbox's lines themselves are fixed in the code, so no file can weaken them. Its output goes to `MEMORY/WHO-NAME.log` in memory, not to the work disk; `log`,
  `status` and `remove` follow it, and `status` says when the program does not run because the memory disk is not mounted. `add` refuses (247, nothing changed) a set with no
  file or a wrong one, a memory disk that is not mounted or not one `server-boot mount` made, and an `ALLOW` path that is not a directory. **Tried on a Lima machine (real systemd, stand-in programs) on 21 December 2026: every wrong write refused, every allowed one made, `PrivateTmp` as said, the word nowhere on a disk; not yet on virtual Miao.**


On a throwaway Ubuntu 26.04 machine, 19 December 2026 (a page, `python3 -m http.server`, as `nobody`; a program with odd arguments; one that keeps ending), with a restart of
the machine between the first part and the second, nobody logged in:

```
$ sudo ./server-boot --here add --who boot-try --name page --user nobody -- /usr/bin/python3 -m http.server 8190 --bind 127.0.0.1
server-boot: add: boot-try/page: wrote /etc/systemd/system/server-boot-boot-try.page.service: it starts with the machine, as nobody, in /data/work/boot-try: /usr/bin/python3 -m http.server 8190 --bind 127.0.0.1
server-boot: add: boot-try/page: its output goes to /data/work/boot-try/boot/page.log
server-boot: add: boot-try/page: running since 2026-12-19T08:43:16Z (process 2007)
$ sudo ./server-boot --here add --who boot-try --name page --user nobody -- /usr/bin/true
server-boot: add: boot-try/page: it is there already: server-boot --here restart starts it anew; to change it, remove it first; nothing was changed
$ sudo ./server-boot --here add --who boot-try --name fails --user nobody -- /usr/bin/false
server-boot: add: boot-try/fails: wrote /etc/systemd/system/server-boot-boot-try.fails.service: it starts with the machine, as nobody, in /data/work/boot-try: /usr/bin/false
server-boot: add: boot-try/fails: its output goes to /data/work/boot-try/boot/fails.log
server-boot: add: boot-try/fails: not running: it ended (exit 1), and is started again in a few seconds; its output: /data/work/boot-try/boot/fails.log
$ ./server-boot --here status --who boot-try --name fails
server-boot: status: boot-try/fails: not running: it ended 5 times within a minute (the last time exit 1), and is left stopped: server-boot --here start tries again
server-boot: status: boot-try/fails: starts with the machine, as nobody, in /data/work/boot-try: /usr/bin/false
server-boot: status: boot-try/fails: its output goes to /data/work/boot-try/boot/fails.log
$ ./server-boot --here list
server-boot: list: boot-try/fails: not running: it ended 5 times within a minute (the last time exit 1), and is left stopped: server-boot --here start tries again
server-boot: list: boot-try/odd: running since 2026-12-19T08:43:20Z (process 2128)
server-boot: list: boot-try/page: running since 2026-12-19T08:43:53Z (process 2742); it ended and was started again once
$ sudo -u nobody ./server-boot --here stop --who boot-try --name page
server-boot: stop: boot-try/page: it needs root: run it with sudo in front; nothing was changed
```

(`page` had been killed with `kill -9` and started itself again: the "once".) After the restart of the machine, `up 0 minutes; logged in: 0`: the page answered 200 at once, and:

```
$ sudo ./server-boot --here restart --who boot-try --name page
server-boot: restart: boot-try/page: running since 2026-12-19T08:44:03Z (process 1660)
$ sudo ./server-boot --here stop --who boot-try --name page
server-boot: stop: boot-try/page: stopped, until the machine's next start or server-boot --here start
$ sudo ./server-boot --here remove --who boot-try --name page
server-boot: remove: boot-try/page: took away /etc/systemd/system/server-boot-boot-try.page.service: it is stopped, and starts with the machine no more
server-boot: remove: boot-try/page: its output is kept: /data/work/boot-try/boot/page.log
```

The program with odd arguments (`it's $HOME 100% "q" \ é`, a lone `;`, an empty one, one with a line's end, and a variable holding quotes, `%`, `$` and a backslash) was given every one of them as it was
written. With the read-only root too (`server-setup read-only on`, then a restart; the program added before it): the page answered 200 from the read-only system disk with nobody logged in, `status` was ok, `add` and `remove` were refused (247, `the system disk is read-only under a layer in memory ... server-setup read-only off first, and restart`), and `stop`, `start` and `restart` worked, since they write nothing on the system disk. Not tried: on Miao itself.

| Code | Meaning |
|---|---|
| 0 | done; for `status`, it runs, and starts with the machine |
| 2 | bad arguments |
| 247 | `add`, `stop`, `start`, `restart`, `remove`: refused: nothing was changed |
| 248 | the change or the read failed, as it says |
| 249 | no program of that name |
| 250 | it is not running, or does not start with the machine |

## card-view

```
card-view [--settings FILE] [--server NAME] [--port N] [--no-open] [--every SECONDS]
card-view --here --dir DIR [--processes COMMAND] [--llama-swap COMMAND] [--port N] [--no-open] [--every SECONDS]
```

Run on the Mac, in Terminal, to keep a page of the card's queue open in your browser. It prints the
page's link, opens it, and serves it until you press Ctrl-C (or close the window):

```
$ card-view
card-view is serving vmiao's card at http://127.0.0.1:8418/?t=…
It runs only while this command runs: stop it with Ctrl-C.
^Ccard-view stopped.
```

The page shows the server (its address, whether it can be reached and how long it has been up, or
since when it has not been reached and when it was last seen); the reservation; the job running
(its number, who, its command, since when, its limit, its expected time if it has one, and then when it is expected
to end, `expected to end at 08:02Z`, or, past that, `2m over its expected 3m`; whether it can be stopped); the reservations
and jobs waiting, in turn order; the card's memory in use (`MEMORY` in `card.conf`) and each process
using the card, with its memory and its command line, marked when memory is held while no job runs;
and the last ten jobs ended, newest first, with how each ended. It looks again every 30 seconds
(`--every`, at least 10) and when you press Refresh; it follows your light or dark setting and fits
a phone's width.

- **It reads only.** Each look is one ssh connection to the server, with the same checks as
  `server-card` (a server named in the settings file and in its known_hosts, its key readable, a
  `card` line), which runs `card status --json` and reads `/proc/uptime`. Nothing on the server is
  written, started or stopped.
- **Processes using the card**, optional: give the server a `processes` line in the settings file,
  a command on the server that prints each process's number, a comma and its memory, one a line:

  ```
  processes = nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader
  ```

  Each process's command line is then read with `ps` and shown shortened, with secrets masked
  (values after `--api-key`, `--token` and `--password`, `NAME=` values whose name ends in KEY,
  TOKEN, PASSWORD or SECRET, and Hugging Face tokens). Without the line the page shows only the
  card's memory in use.
- **What llama-swap is loading**, optional: give the server a `llama_swap` line, a command on the
  server that prints llama-swap's `/running` (read only), such as:

  ```
  llama_swap = curl -s -m 3 http://127.0.0.1:8090/running
  ```

  The card's section then has one more line, `llama-swap`: `q27-fp8 loading` (llama-swap's
  `starting`) or `q27-fp8 ready`, each with `seen since 08:00Z`, the time this page first saw that
  state (`/running` gives no times of its own; the page starts counting when card-view starts);
  `nothing loaded`; or `not answering` when the command printed nothing or something that is not
  `/running`'s answer, which is never an error of the page. Without the line there is no such line.
  Another state is said in llama-swap's own word.
- **On the server itself: `--here`.** Run on the server, `card-view --here --dir DIR` looks at the
  `card` program beside it, in the folder DIR holds `card.conf` in (or `CARD_DIR`), by running the
  same one command in `sh` there: no ssh, no settings file (so `--settings` and `--server` are
  refused), and the page says `this machine`. `--processes COMMAND` and `--llama-swap COMMAND` give
  the commands the settings file's `processes` and `llama_swap` lines would. It is still read only,
  still on 127.0.0.1 with a token, still in the foreground until Ctrl-C; it opens no browser where
  the server has no `open` program. To see the page from the Mac, reach its port through an ssh
  tunnel yourself.
- **On this Mac only.** It serves on 127.0.0.1, never on the network, and every address needs the
  random token in the link it printed (403 without it). It runs no background process: the page
  stops answering when the command stops, and says so.
- `--port N`: the port (default 8418; 0 for any free one). If it is in use, a free one is used and
  it says which. `--no-open`: do not open the browser.

| Code | Meaning |
|---|---|
| 0 | stopped with Ctrl-C |
| 2 | bad arguments (`--every` under 10, a port that is not one; `--here` without `--dir`, with `--settings` or `--server`, or `--dir`, `--processes` or `--llama-swap` without `--here`) |
| 160 | the settings file is missing or wrong, names no `card` for the server, or names several servers and `--server` names none; with `--here`, the `card` program beside card-view is missing |
| 161 | the server is refused: not in the settings file, or not in known_hosts |
| 162 | the server's key cannot be read |
| 164 | it could not serve on 127.0.0.1 at the port |

A server that cannot be reached is not an error, and card-view keeps running: the page says the
server cannot be reached, since when, when it was last seen, what that may mean (stopped, or still
starting) and what ssh said, and keeps looking; it shows the queue again as soon as the server
answers. The settings file is read afresh at every look, so a new address written there when the
server starts again is used at once; a settings file that cannot be read at that moment is said on
the page, and read again at the next look.

## server-run

```
server-run [--settings FILE] [--dry-run] [--timeout DURATION] (--server NAME | NAME) COMMAND
server-run [--settings FILE] [--dry-run] [--timeout DURATION] (--server NAME | NAME) --script FILE
server-run [--settings FILE] [--dry-run] [--timeout DURATION] [--stdin] [--server NAME | NAME] --args PROGRAM [ARG...]
server-run --help
```

Runs a command on the server NAME over ssh. The server is named either as the first argument or
with `--server NAME`, as in `server-copy` and `server-card`; not both. With `--args`, it may be left
out when the settings file has only one server (refused, naming them, when it has several or none);
with a COMMAND or `--script`, it must be given, since `server-run 'ls'` would read `ls` as a server.

```
$ server-run --dry-run --args ls -l "/data/my clips"
would run: ssh -F /dev/null -i …/keys/id_example -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o 'UserKnownHostsFile="…/known_hosts"' -o GlobalKnownHostsFile=/dev/null -o ServerAliveInterval=30 -o ServerAliveCountMax=6 -o ConnectTimeout=30 -p 22 -T -- root@203.0.113.7 'ls -l '"'"'/data/my clips'"'"''
would log to: …/server log/2026-12-08.log
$ server-run --server gex gex 'ls'
server-run: give the server either with --server or as NAME, not both
```

The command is given one of three ways:

- **`--args PROGRAM [ARG...]`**, for programs that call it: every word after `--args` is one
  argument of the command, quoted for the server's shell, so it arrives exactly as given (spaces,
  quotes, `$`, newlines, words that begin with `-`); none is read as `server-run`'s own flag.
  `server-run gex --args ls -l "/data/my clips"`.
- **COMMAND**, one argument, sent to the server's shell unchanged, so quote it as a whole
  (`server-run gex 'ls -l /data'`); a command that begins with `-` goes after `--`.
- **`--script FILE`** sends the file to `bash -s` on the server.

**`--timeout DURATION`** (90s, 45m, 2h, 1.5h) stops a run still going at that limit, counted from when ssh
starts: ssh is ended, exit 126, `server-run: the run was stopped at its time limit of 45m; the command may still
be running on the server` on stderr, and the log entry ends `unfinished: time limit 45m`. Ending ssh does not stop
the command on the server: to be sure it stops, run it under `card`, whose own `--limit` stops it there. A dry run
adds `would stop it after: 45m`.

The command's standard output and error come back as they arrive, byte for byte, and `server-run`
exits with the command's own exit code. Its own standard input is passed on to the command only with
`--stdin` (for a JSON job, say; not with `--script`), and is not logged; without it the command gets
none. A dry run with `--stdin` says `would pass on: standard input` and reads nothing.

**`--run-as USER`** (21 December 2026; qiang's question of that day, Squirrel: "add --run-as miao to server-run and server-copy, as server-job already has"): the command, the script
or the `--args` program is run on the server as USER: the one command sent over ssh becomes `sudo -n -u USER -- sh -c COMMAND` (a dry run shows it). For a server whose folders belong to a
service account such as `miao` and whose ssh login is another user. It needs a sudo rule that lets the login run commands as USER with no password: for `miao`,
`server-setup service-account --any-command` (its default rule names only card). The name is plain (1 to 31 of `a-z`, `0-9`, `_` and `-`, beginning with a letter); anything else is
refused before ssh starts (exit 120: `server-run: --run-as NAME: give 1 to 31 of a-z, 0-9, _ and -, beginning with a letter`). Standard input, the output, the exit code and the log are as without it.
`HOME` is the user's (for `miao`: `/nonexistent`). Written by Miao (task 177) and tested here with a stand-in sudo; **tried on virtual Miao on 21 December 2026 (19:36Z)**: as `miao`, `HOME=/nonexistent`; a script, `--args` and the exit code go through; the refusals; it needs `--any-command` on the machine first.

It reads the same settings file as `after-job` and `server-card` (`--settings`, else
`SERVER_TOOLS_SETTINGS`, else `servers.conf` here): `[project]` with `log` and `known_hosts`, and a
`[server NAME]` with `address`, `user`, `key` and, optionally, `port`; the `card`, `stop`, `processes` and
`state` lines the other tools use are allowed and left alone. A server not in the file, or not in
its known_hosts, is refused before anything connects, and ssh is told to check the host key against
that file only.

Each run is logged in the `log` folder, one file per UTC day (`YYYY-MM-DD.log`, folder mode 700,
files mode 600, only appended to): a first line with the time, an id and the server, the command,
each line of output, and the exit code and seconds taken. What is logged is cleaned as a terminal
shows it (carriage returns settled, colours dropped) and has secrets masked (Hugging Face tokens,
`--password` and `--token` values, `NAME=` values whose name ends in PASSWORD, TOKEN or SECRET, the
password in a URL); what is passed through is not. A run stopped by Ctrl-C or a signal, or whose
connection dropped (ssh's 255), is marked unfinished; one killed outright is marked so by the next
run.

`--dry-run` makes every check and says what it would do, connecting to nothing:

```
$ SERVER_TOOLS_SETTINGS=$PWD/site/servers.conf ./server-run --dry-run gex 'nvidia-smi --list-gpus'
would run: ssh -F /dev/null -i /…/site/keys/id_example -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o 'UserKnownHostsFile="/…/site/known_hosts"' -o GlobalKnownHostsFile=/dev/null -o ServerAliveInterval=30 -o ServerAliveCountMax=6 -o ConnectTimeout=30 -p 22 -T -- root@203.0.113.7 'nvidia-smi --list-gpus'
would log to: /…/site/server-log/2026-12-08.log
$ ./server-run nope uptime
server-run: there is no server 'nope' in the settings file: it has gex
```

To run a job that uses the graphics card, take the card in turn with `server-card run`; a plain
`server-run` does not take it. `server-run` never starts or stops a server.

| Code | Meaning |
|---|---|
| the command's own | the command ran; 255 is also ssh's own code for a failed or dropped connection, then logged as unfinished |
| 120 | the command line is wrong |
| 121 | the settings file is missing, cannot be read, or is wrong |
| 122 | the server is refused: not in the settings file (the message names those there are), not in known_hosts, or known_hosts cannot be read; with `--args` and no name, the file has several servers or none |
| 123 | the key or the script file is missing or cannot be read |
| 124 | the log cannot be written (before ssh starts; a log that fails later is said once, and the run goes on) |
| 125 | `ssh` is not on PATH |
| 126 | the run was stopped at its time limit (`--timeout`); the command may still be running on the server |
| 128 + N | stopped by signal N |

A command can itself exit with 120 to 125; the message on stderr, which always starts
`server-run:`, says when the code is `server-run`'s own.

When ssh cannot connect it exits 255, and `server-run` adds one plain line after ssh's own, naming the
likely cause; the log entry ends with the same cause:

```
Host key verification failed.
server-run: the host key of server gex does not match the one in known_hosts: the server may have been replaced, or its address given to another machine. Check before trusting it; server-run never changes known_hosts.

ssh: connect to host 203.0.113.7 port 22: Operation timed out
server-run: cannot reach server gex (203.0.113.7): it may be stopped, or its address in the settings file out of date. server-run never starts a server.
```

The second is said for ssh's "Operation timed out", "Connection timed out", "Connection refused" and
"No route to host" on connecting, and for "Could not resolve hostname". A connection lost after it was
made, and a command's own 255, get no line of their own and are logged `unfinished: connection failed or
lost`. Only the start of stderr is looked at (16 KB), where ssh says why it could not connect.

## server-copy (temporary)

```
server-copy [--settings FILE] [--server NAME] [--dry-run] [--replace] put LOCAL... SERVER_FOLDER
server-copy [--settings FILE] [--server NAME] [--dry-run] [--replace] get SERVER_PATH... LOCAL_FOLDER
server-copy [--settings FILE] [--server NAME] [--dry-run] [--replace] --remove --who PROJECT get SERVER_PATH... LOCAL_FOLDER
server-copy [--settings FILE] [--server NAME] [--dry-run] home [--exclude PATTERN]... [--check] SERVER_PATH... LOCAL_FOLDER
server-copy [--settings FILE] [--server NAME] [--json] ls SERVER_FOLDER
server-copy [--settings FILE] [--server NAME] [--dry-run] --who PROJECT rm SERVER_PATH...
```

No flag is taken from its first letters: `--dry` for `--dry-run` is refused (exit 2). Flags may come before or after
the verb, and between the paths.

**`--run-as USER`** (21 December 2026; qiang's question of that day, Squirrel: "add --run-as miao to server-run and server-copy, as server-job already has"), for `put`, `get`, `ls` and `rm` (and `get --remove`):
every command that server-copy runs on the server (the `tar`, the `mkdir`, the python3 that looks at files and the one that removes) is run as USER through `sudo -n -u USER -- sh -c COMMAND`, so that
what is written there is USER's and not the ssh login's (for a service account such as `miao` that owns the project folders). It needs a sudo rule that lets the login run commands as USER with no
password: `server-setup service-account --any-command`. A plain name only (1 to 31 of `a-z`, `0-9`, `_`, `-`, beginning with a letter), refused with exit 2 before anything is asked of the server;
refused for `home` (rsync as USER is not built). Give it as `--run-as=NAME` for a name that begins with `-` (argparse reads `--run-as -x` as another flag). Written by Miao (task 176) and tested here with a
stand-in sudo; **tried on virtual Miao on 21 December 2026 (19:36Z)**: `put`, `ls`, `get`, `rm` as `miao`, the files `miao`'s, the copy back identical, a dry run copies nothing.

`put` copies each local file or folder into SERVER_FOLDER on the server; `get` copies each file or
folder on the server into LOCAL_FOLDER here. The folder copied into is made if missing. It reads the
settings file as `server-card` does (`--settings`, else `SERVER_TOOLS_SETTINGS`, else
`servers.conf` here; `--server NAME`, or the only server there), and connects only to a server
named there and in its known_hosts. The server needs `tar` and `python3`. Like every tool here it refuses a server
whose section lacks a line some step needs (`card`, `projects`, the AWS lines all or none), with one exception: a
plain `get`, which needs none of them, so that results can always be copied home. It says each missing line on stderr
(`server-copy: FILE: [server vmiao] has no projects line (not needed to copy files home): add one`) and copies as usual.
`get --remove` still needs `projects`, and refuses without it.

```
server-copy put "beat 03" voice.wav /data/film-director/in
server-copy get /data/clips/beat-03.mp4 ~/film/clips
server-copy --dry-run get /data/clips ~/film/clips
server-copy ls /data/clips
server-copy --json ls /data/clips
```

- **It replaces nothing unless asked.** Before copying, it looks whether any name it would make (the
  last part of each path) is already in the folder copied into; if so it copies nothing and names
  them all. With `--replace`, files of the same name are written over. Nothing is ever deleted.
- **It checks the copy.** Afterwards it lists every file copied, with its size, at both ends; a file
  missing or of another size is an error that names it. Then it says, on stdout:
  `server-copy: copied 3 files, 37 bytes to /data/in on gex`.
- `--dry-run` makes the same checks (it connects once, and only reads), says what it would copy and
  how much, and copies nothing.
- **It says how far it has got**, on stderr, at most once a second: `server-copy: 12 files, 734003200
  bytes so far` (the files wholly copied, and the bytes of file data so far, the file being copied
  included; counted over all the paths of one copy). A copy shorter than a second says nothing of
  it. Standard output still has only the one line above, at the end.
- **`ls` lists the files and folders directly in a server folder**, sorted by name, one line each: size
  in bytes, last change in UTC, name (`2000 2026-12-09T11:31:20Z b clip.mov`), so a line splits on its
  first two spaces. A folder's name ends `/`; its size is the bytes of every file below it, and its
  time the latest change of it or of anything below it (a link's own time, never its target's), so an
  old job folder can be picked by age: `103 2026-12-09T12:31:20Z J1/`. Links below a folder are never
  followed or counted; a link directly in the listed folder is listed as what it points to (a link to a
  folder with nothing below it counted). `--json` gives a list of `{"name", "kind", "size", "modified"}`,
  `kind` being `file` or `folder`, and a folder also `files`, the count below it: the exact form for
  names with odd characters. An empty folder lists nothing (`[]`). A folder that is missing or is a
  file: exit 155. It connects once and only reads.
- **`rm` removes a project's own files and folders on the server**, only strictly inside its own
  folder, `PROJECTS/PROJECT` (the server's `projects` setting, see "The settings file" under
  after-job), never the folder itself or anything outside it. `--who PROJECT` names the project; a
  name that is not a project's name (`../x`, `a/b`) is refused (158). Each path is checked before
  anything is removed: on the Mac (absolute, no `.` or `..` part, inside the project's folder: else
  158), then on the server (there: else 155; its real path, links followed,
  inside its folder: else 158, "leads outside ... by a link"). One path failing removes nothing. A
  folder goes whole (`shutil.rmtree`, which removes a link inside as a link, never what it leads
  to); a file or a link with `os.remove`. One line each: `server-copy: removed /data/work/film/jobs/J1
  on gex (a folder: 2 files, 10 bytes)`. `--dry-run` makes every check and says `would remove ...`,
  then `nothing was removed (a dry run)`. A removal failing part way is 159, naming what was removed
  and what was not. Any name is data: quotes, `%`, newlines. A server whose settings have no
  `projects` line refuses every `rm` (158), naming the line to add. Work a project keeps elsewhere on
  the server must be moved into its own folder first (by the project itself; server-tools helps on
  request).
- **`get --remove --who PROJECT` copies home, then removes what it copied on the server**, as `rm`
  removes it, and only once the copy is checked at both ends. The server paths are checked as `rm`
  checks them on the Mac before anything is copied (158, nothing copied); a copy that fails or comes
  out short (153, 154, 156, 157) removes nothing. The server's own check (a link leading outside the
  project's folder) comes at the removal: then the copy home stays and nothing is removed (158). With
  `--dry-run` it says what it would copy and then what it would remove.
- It never starts or stops a server, and does not retry. A lost connection leaves the copy
  incomplete: run it again with `--replace`.

### home: results copied home again and again

`home` copies each server path (a file or a folder, given from `/`) into LOCAL_FOLDER with the Mac's own rsync
(`/usr/bin/rsync`, which comes with macOS; the server needs rsync too, which Ubuntu has), over ssh with the same checked
options every tool here uses: the settings' server only, its known_hosts, its key. So:

- **A second copy brings only what changed**: a file of the same size and time here is left alone.
- **A cut copy is finished**: a file left part-copied (`--partial`) is completed, the part already here matched.
- `--exclude PATTERN` leaves out what matches (rsync's own patterns: `*.safetensors`, `big dir/`); give it again for
  more. `--check` compares every file's sum, not only its size and time: it catches a file changed with the same size
  and time, and is slow on large files, so it is not the default.
- **It never removes anything**, here or on the server, and writes nothing outside LOCAL_FOLDER, which it makes if
  missing. A named folder comes whole into LOCAL_FOLDER (a trailing `/` makes no difference), as with `get`.
- **It says, for each path**, what came: `server-copy: home from gex: 3 files came (20000011 B) of 5 files and folders
  in /data/work/trial/results, into /Users/me/results` (the bytes are those of the files that came; an excluded file
  is not counted among the files and folders). `--dry-run` says `would bring home from gex: 4 files of 6 files and
  folders in ...; nothing was copied`, and makes nothing here.
- Paths are copied one rsync each, in order, and the first that fails stops it: the rest are not tried.
- It takes a server lacking a line only other steps need, as a plain `get` does.

`get` stays as it was, for a checked one-off copy and for `get --remove`; `home` is for results copied home again and
again. Tried for real against a test machine (13 December 2026), with the commands below:

```
server-copy home --exclude '*.safetensors' "/tmp/home-try/it's a dir" ~/results      # 3 files came, 20000011 B
server-copy home --exclude '*.safetensors' "/tmp/home-try/it's a dir" ~/results      # 0 files came (0 B)
server-copy home --check --exclude '*.safetensors' "/tmp/home-try/it's a dir" ~/results  # the changed a.txt came
server-copy home /tmp/home-try/nowhere ~/results                                     # exit 161
```

Its own codes: a server path not given from `/` is 2; LOCAL_FOLDER that is a file 155; no rsync on this Mac 160; rsync
exit 23 or 24 (a path missing on the server, or a file that vanished there while copying) 161; rsync exit 12 or ssh's
255 (not reached, or the connection lost) 153; any other rsync failure 162, with the last line it said. A copy
stopped part way is carried on by running the same command again.

Its own refusals, run against an invented settings file:

```
$ ./server-copy put site/nothing /data/in
server-copy: /…/site/nothing is not here, or is not a file or folder
```

| Code | Meaning |
|---|---|
| 0 | copied, and every file checked at both ends |
| 2 | bad arguments |
| 150 | the settings file is missing or wrong, or names several servers and `--server` names none |
| 151 | the server is refused: not in the settings file, or not in known_hosts |
| 152 | the server's key cannot be read |
| 153 | the server cannot be reached (it may be stopped), or the connection was lost part-way |
| 154 | a name to be copied is already in the folder copied into, and `--replace` was not given |
| 155 | a path to copy or remove is missing, or is not a file or a folder |
| 156 | tar failed, here or on the server (the message says which), or the check on the server failed |
| 157 | the copy is not complete: a file is missing or of another size at the far end |
| 158 | `rm`: not this project's to remove (outside its own folder, the folder itself, a link leading out, a `--who` that is not a project's name, or no `projects` line for the server) |
| 159 | `rm`: a removal failed part way (the message names what was removed and what was not) |
| 160 | `home`: there is no rsync on this Mac (`/usr/bin/rsync`) |
| 161 | `home`: the copy is not complete (rsync exit 23 or 24: a path missing on the server, or a file vanished there): run it again to carry on |
| 162 | `home`: rsync failed in another way (the message gives its last line) |

## vmiao-server

```
vmiao-server [--settings FILE] [--server NAME] state [--json]
vmiao-server [--settings FILE] [--server NAME] start [--retry-minutes N] [--code CODE] [--dry-run]
vmiao-server [--settings FILE] [--server NAME] stop [--code CODE | --unattended] [--dry-run]
vmiao-server [--settings FILE] [--server NAME] allow-stop [--within DURATION] [--reason TEXT] [--code CODE]
vmiao-server [--settings FILE] [--server NAME] stop-after JOB [--within DURATION] [--code CODE] [--dry-run]
vmiao-server [--settings FILE] [--server NAME] firewall [--json]
vmiao-server [--settings FILE] [--server NAME] let-me-in [--keep RANGE]... [--code CODE] [--dry-run]
```

Run on the Mac, through the secret set that holds the AWS key, so the key is in the environment
and nowhere else:

```
secrets run aws-example -- vmiao-server state
vmiao: running at 203.0.113.7 since 2026-12-09T06:35Z (7 h 53 min, about 54.71 EUR at 6.94 EUR an hour)
```

(`secrets` is lobster-tools' command; any way of putting the variables in the environment will do.)
It needs `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` (read by `aws` itself), and, for `--code`,
`TOTP_SEED`. It never reads a key from a file and never prints one.

### The settings

The server's section of the settings file (the same file the other tools read) gains four lines,
none of them secret:

```
[server vmiao]
address = 203.0.113.7
user = root
key = ~/.ssh/server-key
aws_instance = i-0123456789abcdef0
aws_region = eu-north-1
# the secret set holding the key, named in messages
aws_secret = aws-example
# the rate shown with the running time
hourly_cost = 6.94 EUR
```

The server must be in known_hosts, as for every tool here: its key there is the one a started server
is checked against.

Like every command here, vmiao-server refuses a server whose section lacks a line some step of server-tools needs
(`card`, `projects`), before it asks AWS anything. `stop` is the one exception: stopping needs neither, and a server
that costs money must always be stoppable. It says each missing line on stderr and stops the server as usual:

```
vmiao-server: /Users/ana/servers.conf: [server vmiao] has no projects line (not needed to stop the server): add one
```

### state

Reads only, and needs no OK: the state AWS gives (`running`, `stopped`, `pending`, `stopping`, …),
and for a running server its address, when it was last started and what it has cost since at
`hourly_cost`. If the server's section names a `card`, a running server's `card` is asked, over the
same checked ssh as the other tools, what is on the card, and a second line says it:

```
card: job 7 running for film-director; 2 waiting; reserved for ana until 16:00Z
card: idle since 2026-12-09T12:10Z (2 h 25 min)
card: could not be asked (cannot reach the server: ssh exit 255)
```

"Idle since" is the later of the last job's end and the server's start. A card that cannot be asked
never makes `state` fail. `--json` gives the same as `{"server", "state", "address", "since",
"minutes", "cost", "currency", "card"}`, with nulls where there is none; `card` is `{"running",
"waiting", "reserved", "idle_since", "idle_minutes"}`, or `{"problem"}`.

### The last known state, for anyone to read

Each time `vmiao-server` has AWS's answer about the server (`state`, `start`, `stop`, and each look
while it waits for a start or a stop, but never under `--dry-run`), it writes it to
`aws-server-state-NAME.json` beside the settings file (NAME the server's name there), mode 644, so
that a program with no AWS key can say "running since 06:00Z" and the cost:

```
{"server": "vmiao", "state": "running", "since": "2027-01-15T06:00:00Z", "minutes": 120, "cost": 13.88, "currency": "EUR", "read": "2027-01-15T08:00:00Z"}
```

It is `state --json`'s answer without the address and the card, with `read`, when AWS was asked.
It is vmiao-server's last look, not a watch: a missing file, or an old `read`, means "not known". A
file that cannot be written is said on stderr (`vmiao-server: the state file PATH cannot be written
(WHY): going on without it`) and the command goes on, its exit code unchanged.

### start and stop, and the OK

A stopped server is started, and a running one stopped, only with an OK for that one action:

- **On the Mac, a dialog**: "Start the AWS server vmiao? It costs about 6.94 EUR an hour while it
  runs." (or, to stop, how long it has run, what it has cost and what is on the card, as `state`
  says it: "On the card: job 7 running for film-director. A stop cuts that off."), with Cancel as
  the default. A stop prints the card line before it asks, with `--code` too.
  Anything but Start (or Stop) changes nothing; a dialog nobody answers gives up after 5 minutes.
- **Away from the Mac, `--code`**: the 6 digits the phone's authenticator app shows for
  vmiao-server. A code is taken for about a minute after it is shown, and only once. No dialog
  is opened.

To set up the phone: in Terminal (not where anyone can read it), make a seed with
`/usr/bin/python3 -c 'import base64,os; print(base64.b32encode(os.urandom(20)).decode())'`;
add it to the authenticator app as a setup key (time-based); put it in the secret set with
`secrets set --add --min-length 32 aws-example TOTP_SEED`; then clear the window.

What `start` does: asks AWS to start the server (with `--retry-minutes N`, again every 3 minutes
while AWS has no capacity, for up to N minutes; one OK covers them all); waits for it to run, up to
10 minutes; reads the new address's host key with `ssh-keyscan` and compares it with the one
known_hosts holds for the server's old address. Only if it is the same does it add the new
address's line to known_hosts and write the new address into the settings file, changing nothing
else there. A server already running, or starting, needs no OK: `start` then only brings the
settings up to its address.

What `stop` does: asks AWS to stop the server (never to terminate it) and waits for it to stop, up
to 10 minutes. A server already stopped is left as it is.

`--dry-run` opens no dialog, but checks a `--code` if one is given (and takes it), then asks AWS's
own dry run, which checks the key may start or stop the server and changes nothing:

```
$ secrets run aws-example -- vmiao-server start --dry-run
vmiao is running at 203.0.113.7
the settings already have that address
```

(A running server needs no start; for a stopped one the dry run says `dry run: AWS says it would
start vmiao; nothing was started`.)

Every start and stop is recorded in the settings' log folder, in `aws-server-YYYY-MM-DD.log`: the
folder it was run from, each asking and its answer, each request to AWS and what came back, the
host key check, and what was written, each line with its UTC time. No code, seed or key is ever
written there. If the record cannot be written, nothing is asked or done. The last code taken is
kept, as a number of 30-second steps, in `aws-server-last-code` beside it.

| Code | Meaning | What to do |
|---|---|---|
| 0 | done, or nothing to do | |
| 2 | bad arguments | see `--help` |
| 170 | the settings file is missing or wrong, the server lacks one of the four aws lines, or several servers and no `--server` | the message names the line |
| 171 | the server is not in the settings file or not in known_hosts | |
| 172 | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` or `TOTP_SEED` missing, or the seed not base32 | run it through `secrets run SET --` |
| 173 | not approved: cancelled, the dialog gave up or could not be shown, a wrong or used code | ask again; away from the Mac, `--code` |
| 174 | AWS refused (its words are shown), did not answer, or `aws` is not installed | |
| 175 | AWS has no capacity for the server now | try later, or `--retry-minutes N` |
| 176 | the server is in a state this cannot act on (stopping, starting, gone), or did not get there in 10 minutes | `vmiao-server state` |
| 177 | **the server's host key is not the one known**: nothing was written | do not connect; tell the server's owner |
| 178 | the started server does not answer on its ssh port | `vmiao-server start` again in a few minutes |
| 179 | the settings file, known_hosts, the record or the code file cannot be written or read | the message names the file |
| 180 | `stop-after`: card on the server refused it (its words are shown), or could not be asked | |
| 181 | `stop --unattended`: card has work on the server, or cannot be asked; the OK given ahead is kept | try later |
| 182 | `firewall`: the server's firewall keeps this Mac out | `vmiao-server let-me-in`, or add the address it names in AWS's console |
| 183 | `let-me-in`: the Mac's address is not one public IPv4 address (a private, carrier-shared or IPv6 address) | try from another network, or add a rule in AWS's console |

### An OK given ahead: allow-stop and stop --unattended

For a stop nobody will be there to answer (after-job stopping the server when a night's work is
done), the OK is given beforehand, for one stop:

```
secrets run aws-example -- vmiao-server allow-stop --within 12h --reason "night queue"
```

asks in the dialog ("Allow the AWS server vmiao to be stopped once, without asking, until
20:00Z? (night queue)"), or takes `--code`, and keeps the OK in `aws-server-stop-allowed.json` in
the log folder, signed with `TOTP_SEED`, so no OK written by hand is taken. `--within` is a
number and `m` or `h`, at most `24h`. A new one replaces one not used.

`vmiao-server stop --unattended` then stops the server with no dialog and no code, only on such an OK
for this server, not past its time, and uses it up first, so one OK never covers two stops. It
refuses (181), keeping the OK, while `card` says a job runs or waits or the card is reserved, or
cannot be asked. It needs `TOTP_SEED` in the environment too, to check the signature. `--dry-run`
checks the OK without using it.

### stop-after: the server stops itself after a job

```
secrets run aws-example -- vmiao-server stop-after 257 --within 12h
```

asks for the OK ("Let the AWS server vmiao stop itself after job 257 ends and the card is empty,
until 20:00Z?", or `--code`), then has `card` on the server plan it (`card stop-after`, above), so
the Mac need not stay awake. It needs the server running, at the address in the settings, with a
`card` line, and `SHUTDOWN` in the server's `card.conf`. `card`'s own words are passed on; a
refusal by `card` is 180, and nothing is planned. `--dry-run` asks no OK and has `card` say what
it would do. To call it off: `server-card cancel-stop` from the Mac, or `card cancel-stop` on the server.

### firewall

Reads only. It finds the Mac's public address (from `https://checkip.amazonaws.com`), reads the
server's security groups from AWS, and says whether a rule lets the Mac in on the server's ssh
port, then lists each rule for that port with its description, so old ones can be named for
removal:

```
the Mac's address now: 198.51.100.4
vmiao: the firewall lets this Mac in on ssh (port 22), by 198.51.100.0/24 (home)
rules for ssh (port 22):
  198.51.100.0/24  home
  203.0.113.5/32  hotel wifi
```

(from the tests' stand-ins: it has not yet been run against AWS.) Exit 0 if let in, 182 if kept
out, naming `let-me-in` and the address to add. It never adds or removes a rule. The AWS key needs leave to read
security groups (`ec2:DescribeSecurityGroups`); without it, AWS's refusal is 174 and says so.

### let-me-in

For a Mac on a new network (a café, the phone in a taxi), which the server's firewall keeps out. It looks as
`firewall` does, then, with an OK (the dialog, or `--code`), adds one rule: TCP on the server's ssh port only, from
the Mac's address now as a `/32`, to the first security group the server lists, described `vmiao-server let-me-in`
and the time. In the same OK it removes the rules it added before (their description starts `vmiao-server
let-me-in `), except the one for the address now and any range given with `--keep`. Rules it did not add (a home
address added by hand in AWS's console, say) are never touched. The rule is added first and the old ones removed
after, so a failure never shuts the Mac out:

```
$ secrets run aws-llm-trial -- vmiao-server let-me-in
the Mac's address now: 192.0.2.9
to add: 192.0.2.9/32 to sg-0123456789abcdef0, for ssh (port 22)
to remove: 203.0.113.5/32 from sg-0fedcba9876543210 (vmiao-server let-me-in 2027-01-14T19:30Z)
added 192.0.2.9/32 to sg-0123456789abcdef0
removed 203.0.113.5/32 from sg-0fedcba9876543210
vmiao: this Mac (192.0.2.9) is let in on ssh (port 22)
```

The dialog names each old rule by its address and when it was added (in UTC, read from its description): "Let this
Mac (192.0.2.9) in to the AWS server vmiao on ssh (port 22), and remove the old firewall rule that lets in 203.0.113.5,
added yesterday at 19:30 UTC?"; with only old rules to remove, "Remove the firewall rule on the AWS server vmiao that
lets in 203.0.113.5, added by let-me-in yesterday at 19:30 UTC?".

(from the tests' stand-ins.) With nothing to do (let in, no old rule of its
own) it says so and asks nothing. `--dry-run` asks no OK and has AWS check each change without making it. Each step
goes in the day's record. It refuses an address that is not one public IPv4 address (183). The AWS key needs three
permissions: `ec2:DescribeSecurityGroups`, `ec2:AuthorizeSecurityGroupIngress` and
`ec2:RevokeSecurityGroupIngress`; AWS's refusal of any of them is 174 and names the one missing. A rule added and an
old one then refused: said plainly, the old rule left. It never starts or stops the server.

## Errors and exit codes: card

| Code | Meaning | What to do |
|---|---|---|
| 0 | done; for `run`, the command's own exit code | |
| 2 | bad arguments (a duration that is not one, no command after `--`) | see `--help` |
| 120 | no folder given, the folder or its `card.conf` is missing, `card.conf` is wrong, the `SERVICES` folder is not there, or `state.json` cannot be read | the message names the fix; a broken `state.json` can be moved aside, losing the queue |
| 121 | refused: `--no-wait` and the job cannot start now, or the card is reserved for another name; `stop --who`: the job is another name's; `stop-after`: no `SHUTDOWN`, a stop already planned, a job not waiting or running; `cancel-stop --who`: another name's plan; `services --check`: no such service; `window`: no `LONG_WINDOW`, or not the owner | wait, or ask for the reservation to be released; the message says which |
| 122 | the job was still running at its limit and was stopped | give a longer `--limit` |
| 123 | the command could not be started | check its name and path |
| 124 | `card` itself was stopped (Ctrl-C, SIGTERM); its job was stopped and taken off. A hang-up does not stop it | |
| 125 | `wait`, `stop`: no such job, or it ended too long ago to be remembered; `stop`: it has already ended | `card status` |
| 126 | `release --free`: the `FREE` command failed or could not start; `cancel-stop`: `SHUTDOWN_CANCEL` failed, or is missing once `SHUTDOWN` has run | check `card.conf`; call the shutdown off by hand (`shutdown -c`) |
| 127 | `wait`: the job's `card run` process had gone before it ended | run it again |
| 128 | the job was stopped with `card stop` (for `run` and `wait`) | |
| 129 | `services`: a service file is wrong or unsafe, or the `SERVICES` folder can be written by others than `card`'s user; `services --check`: that, or a command's program is not there | the message says which file and why; `chmod go-w` the folder or file |
| 130 | `run`: a loaded service the job does not use could not be stopped (its STOP failed, could not start, or did not end in 2m), or a service it uses would not start (START failed, could not start, or did not end in 2m) or did not answer within its WAIT; or `WORK_DISK` in card.conf is not a disk of its own (nothing is started, nothing queued if it is refused when taken; a job that waited is taken off); the job was not run | the message names the service, or the folder: stop the service by hand, or mend its STOP, or restart the machine so that the disk is mounted, and run the job again |
| 131 | the queue's folder, or a file in it (`card.conf`, `state.json`, `lock`), cannot be read or written by card's user: `card: cannot write the queue in FOLDER (permission denied): run card as the queue's owner, or ask its owner` (or `cannot read`) | run card as the user that owns the queue folder, or ask that user |
| 132 | `install-release`: the release file is refused or cannot be read (damaged, cut short, of another format, a bad name, a member that could write outside its folder), it is older than the current one and `--allow-older` was not given, or there is no release to go back to: nothing was changed |
| 133 | `install-release`: the release could not be put in its folder, or `current` could not be switched: `current` is as it was |

Every message goes to stderr, starts with `card:` and says what happened and what to do.

## Testing

```bash
.venv/bin/pytest          # the whole suite: 3132 tests, about 160 seconds, coverage 97%
.venv/bin/ruff check .    # lint
```

Coverage is measured for `servertools/`, counting the runs the tests start as programs too: 100%
for most tools; `server-run` and `server-setup` (with `hold` and `driver`) are at 96% to 97%, and `vmiao-server`,
`card` and `card-pause` at 99% (`tests/README.md` says which lines and why). `vmiao-server`'s tests run with only the
stand-ins and `/bin` on PATH, so the real `aws` and `osascript` cannot be reached: no test asks AWS anything or opens a
dialog; `server-setup driver`'s dialog is the same stand-in.
`tests/server_run/` holds the suite `server-run` was written against and this project's own tests of
what was changed here. No test is marked slow.

No test touches the network or a real server, and none sees a `SERVER_TOOLS_SETTINGS` set in your
shell (`tests/conftest.py` removes it for every test). `tests/tier1/` tests pure functions;
`tests/tier2/` runs `card` and `after-job` against stand-in commands kept in `tests/stubs/` (for
`after-job`, a stand-in ssh that records every call and runs the server's command here), mostly by calling their
`main` in the test's own process with a fake clock, and in a few tests by starting them as a
program. `tests/README.md` says more.

Manual check (Tier 3): on a server, in a scratch folder with a `card.conf`, run `./card run --who
me --name check --limit 1m --dry-run -- true`, then without `--dry-run`, then `./card status`. For `after-job`,
from the project's folder on the Mac: `after-job NAME --card-job N --stop --dry-run` against the real
server, which connects once and changes nothing. For `server-up`: run it, and `--json`, against the real server
(it asks only the uptime). For `card-view`: run `card-view` against the real
server and look at the page (it reads only), then Ctrl-C. For `vmiao-server`, on a copy of the
settings: `state` (then read `aws-server-state-NAME.json` beside the settings), `state --json` and `start --dry-run`
while the server runs, which ask AWS only to
describe it; then, with the owner at the Mac, `stop --dry-run` (AWS's own dry run) and a
`--dry-run` with `--code`, which start or stop nothing.

## Known limitations and non-goals

- `server-setup driver install` has not yet installed a driver for real: its every refusal and its dry run were tried
  on aws and on a throwaway Ubuntu machine, but an install needs a GPU server whose driver may change (a second
  instance, or virtual Miao in a deliberate window with the card empty), each on the owner's word. The approval is a dialog on
  the Mac only: there is no `--code` for it, as vmiao-server has.
- `card` does not see or reserve the card from another machine by itself: run it over SSH.
- It cannot pause a job in place: freezing a job keeps its card memory, so a stoppable job is
  stopped and started again instead.
- It does not send mail or notices; `card wait` is how a user learns that a job has ended.
- It knows names, not people: anyone using the folder can reserve or release under any name.
- One card per folder: a server with several cards needs one folder for each.
- `after-job` copies with tar, not rsync: it copies everything each time, and does not delete what
  is gone on the server. It decides only whether a stop is safe; you decide whether to ask for one.
- `server-run` does not copy files (use `server-copy`), and takes no time limit yet.
- `server-copy` is temporary: it shows no progress, does not list a folder, and copies a whole
  folder each time, with no skipping of files already there.
- `vmiao-server` knows one instance per server section, reads only what AWS and `card` say, and
  is no guard against someone starting or stopping the server elsewhere
  (AWS's console, another key). Unattended stops (after-job's `--stop`, a server's own shutdown)
  do not go through it.
- `card services` reads and checks service files only; nothing starts or stops a service yet. A
  `SERVICES` that is a link to a folder is refused as not there, and anything in the folder named
  `NAME.conf` that is not a plain file (a folder, say) is said to be "a link". `--check`'s list of
  the services there names wrong files too, so long as they are safe.

## Notes for users
- 21 December 2026: **card has a new verb `log JOB`** (qiang's Request 24, round 1; Squirrel: "verb for a log"): the kept output of a job, at once, whether it waits, runs or has ended (`wait JOB --output` waits for the end first). **And card, run as a user who is not root, now uses a `SERVICES` folder and service files that root owns** (no group or other may write them): a release's own `services/` folder can be named in `card.conf` as it is. **`cleanroom open` refuses a `SERVICES=` that is relative or inside card's own folder** (3, nothing changed), and `cleanroom close` goes on, saying that no service was stopped, when card cannot list its services. Not yet in a release on any machine.
- 21 December 2026: **logs readable by a group, and a program that starts only while a file is there** (qiang's Request 22 and model-manager's ask; `server-boot`, `server-setup` and `cleanroom`).
  New, all optional: `server-boot add --log-group GROUP` (the log folder gets the group and 2750, the unit `UMask=0027`) and `--only-if-exists PATH` (the unit starts only while the file is there: the
  private page and `/run/miao/open`); `server-boot mount add --group GROUP` (a memory disk of that group, with `--mode 2750`); `server-setup log-folders --log-group GROUP` (auditd's log); `server-setup
  service-account --read-journal` (the login also reads the journal). `cleanroom open` now also starts the programs added with `--only-if-exists /run/miao/open`, after the witness is written. A program
  added before this change has no such lines and works as it did. Nothing here makes the group: that is `service-account`.
- 21 December 2026: **`cleanroom open` and `close` run card as the owner of card's folder** when that is a user other than root (the service account `miao`): card refuses a services folder that is not its own user's, and files made by root in `miao`'s folder would have locked `miao` out. A card folder that is root's is as before.
- 21 December 2026: **`server-job start --run-as USER`** (qiang's Request 22): the run goes as that user (its folder is chowned to it, the unit runs with `--uid`) in place of the ssh login; without the flag it is the login, as before.
- 21 December 2026: **card refuses `SCOPE=yes` plainly when it is not root** (written by Miao, task 164): "SCOPE=yes in card.conf cannot start NAME: card runs as miao, not root, and systemd lets only root start a scope: take SCOPE out of card.conf" (exit 130), before turning linger on. On Miao leave `SCOPE` and `SHUTDOWN` out of card.conf.
- 21 December 2026: **`server-card install --sudo`** (qiang's Request 22): every call the install makes on the server goes through `sudo -n env TAR_OPTIONS=--no-same-owner sh -c ...`, for a server whose folder belongs to a service account and a login that is not it: the release is made by root, readable by everyone, and its files are not given the number of the Mac's user. Without `--sudo` nothing changes.
- 21 December 2026: **card takes a loaded service off its record when it is gone at a job's end** (qiang's Request 24, round 2, finding E; model-manager asked for a plan; written by Miao, tasks 178 and 179; plan: PLAN.md and `requests/plan-card-stale-loaded-2026-12-21.md`): `status` used to keep saying "Loaded: SERVICE" after a chat model's own stop ended the model (llama-swap's idle stop and `llama-swap-job`'s) until the next job or a restart. Now, when a job that ran ends (before its end is recorded, so the next job cannot be loading), card asks HEALTH of each service on the loaded record that the job **used or kept**; if it says nothing answers, and again 2 seconds later, the entry goes and card says `job N: SERVICE is gone (HEALTH says nothing answers): taken off the loaded record.` A service that still answers stays loaded (a film's model kept for the next job); a HEALTH that does not end in time or cannot be run keeps the entry; no STOP is run. **Tested here with stand-ins, and tried on virtual Miao on 21 December (20:55Z, `kept-scripts/r2-gone-try.sh`): a job that stopped its model itself left "Loaded: nothing" and the line above; a job that just ended left the model loaded and said nothing; a job that used nothing stopped the loaded model as unused.**
- 21 December 2026: **`server-run --run-as USER` and `server-copy --run-as USER`, and `server-setup service-account --any-command`** (qiang's question of 14:49Z; Squirrel: "widen squirrel's rule to run any command as miao, and add --run-as miao to server-run and server-copy, as server-job already has"): the command goes to the server as `sudo -n -u USER -- sh -c COMMAND`, so what a tool writes there is the service account's; the login's rule must allow it (`--any-command`: `LOGIN ALL=(USER) NOPASSWD: ALL`, nothing as root). `servers.ssh_argv` does it, for every command of both tools. Tested here with a stand-in sudo; **tried on virtual Miao (19:36Z, `kept-scripts/r2-run-as-try.sh`)**: all as said; the rule there is now `ubuntu ALL=(miao) NOPASSWD: ALL` (its cloud-init rule still lets `ubuntu` run anything as root).
- 21 December 2026: **`server-setup service-account` is new** (qiang's Request 22; Squirrel: the service account is `miao`, his login `squirrel`, the group `miao-logs`): it makes the account, the group and the sudoers rule that lets the login run card as the account, at the machine itself, before `read-only on`. See "service-account". Nothing of it is on the T7 yet.
- 21 December 2026: **card, run by a user who is not root, says why it cannot start a service with a `SANDBOX=` line** (written by Miao, task 161): "card runs as miao, not root: systemd lets only root start such a unit. Start the service with server-boot (server-boot --here add --sandbox casual --user miao), not with card: the job is not run." (exit 130). It used to say only "START failed (exit 1)". A service with no `SANDBOX=` line is not changed.
- 20 December 2026: **`cleanroom open` says how much free space the drive has**, one line right after "unlocked, and mounted" (`c07 has 40.0 GiB free of 100.0 GiB`; model-manager's request, Squirrel: "yes do it"). It says only: no refusal for little space (a program's write fails with "No space left on device" by itself); if the space cannot be read, the line says so and the drive still opens.
- 20 December 2026: **`cleanroom open` gives the layer's top folder `work-upper` the owner and rights of the machine's `/data/work`** at each opening (the overlay shows it as `/data/work` itself: before, a program of the machine's group could be refused a new folder directly under `/data/work` in a session when the machine's folder was group-writable), **and looks through the layer before the overlay is mounted**: files whose owner or rights a session changed (the layer holds none of their data) and folders a session renamed depend on the machine's own, and `open` now names, with the machine's path, those the machine has replaced, deleted, removed or changed since (up to 20, then a count); it only says, and opens anyway. Tried on a real kernel (PLAN.md, Settled 185). Files put on the drive by hand: use `chown --reference` and `chmod --reference` on each folder on the way (`open` does the top one), or put them through an opened drive and the overlay does it.
- 20 December 2026: **`cleanroom open` now puts an overlay on `/data/work`** in place of the list of folders: the machine's own `/data/work` (its disk made read-only, bound at `/run/cleanroom-lower`) is the layer below, and the drive's folders `cleanroom/work-upper` and `cleanroom/work-wd` the layer above, so that everything written anywhere under `/data/work` lands on the drive and nothing on the machine's disk; `server-job` starts with a drive open (its `chown` of `/data/work/WHO` lands on the drive). **`/etc/cleanroom.conf` needs only `CARD=`;** `FOLDER=` lines are read and not used. The drive must hold ext4 or xfs. `close` names the machine's own files that the session changed or deleted. `/run/miao/open` exists only while a drive is open (a witness for programs that must start only then). A drive opened with the old design has its work under `cleanroom/work/`; it is not read any more (no real drive was in use). Tried on a throwaway machine before it was built (PLAN.md, question 118).
- 20 December 2026: `cleanroom backup MAIN BACKUP` is new (qiang's Request 21): it brings a private drive's backup up to date from the main drive, which is mounted read-only, with a mark on the backup, a count of what would change that stops at too many deletions, a comparison afterwards and a record on the backup. **Like `open`, it makes the machine quiet before it copies:** `server-boot`'s programs and the card's loaded services are stopped, nothing may write on `/data/work`, which is read-only until the restart; it needs `/etc/cleanroom.conf`, and its look now includes the card's jobs and programs writing on `/data/work`. `open` refuses a drive that carries a backup's mark (`--the-main-drive-is-lost` opens it).
- 20 December 2026: `cleanroom` is new, a command of its own for a machine with encrypted private drives: `open CODE`, `close` (`--when-done`, `--stop-now`) and `status`. While a drive is open the command log and the folders named in `/etc/cleanroom.conf` are on it, and `/data/work` is read-only. It goes with the release, beside `leak-check`. Tried on a throwaway machine with pretend drives, not yet on a real one.
- 20 December 2026: `leak-check written` now looks at disks that are read-only by now too, the real system disk under `read-only on` (`/run/rootfsbase`) among them: it used to pass over them, so what was written to a disk before it was made read-only was not listed.
- 20 December 2026: `server-setup read-only status` now says `writable: read-only is off` after `read-only off`, and `writable until the restart` between `read-only on` and the restart (cast-tools). Exit codes are as they were: 246 until the system disk is read-only now and at the next start.
- 20 December 2026: `leak-check` is new, a command of its own, for a machine after a private session: `search` says whether a word is anywhere on it, in memory or on its disks, and `written` lists what was written since it started to the disks that are kept. It goes with the release, beside `server-setup`.
- 20 December 2026: `server-setup update`, `driver install` and `first-boot` are refused (244) while the server's system disk is read-only under `read-only on`: what they install would be gone at the next start, and a new kernel would stay on `/boot` without its modules. See "update" for the whole way, tried.
- 20 December 2026: `server-setup no-traces on|status|off --here` is new: what is in a machine's memory is kept off its disk (no swap, no sleep or hibernation, no core dumps, no crash dump of the kernel, no bash history, `/var/tmp` in memory), from the next start on. Run it before `read-only on`. Tried across five restarts on a throwaway Ubuntu 26.04 machine.
- 20 December 2026: `server-card install` and `server-card bundle` of server-tools' own tools now take `server-setup` too (Squirrel, qiang's sheet): an installed release, on the box too, holds `server-setup` beside `card`, `server-job` and `server-boot`, so `sudo /data/work/server-tools/current/server-setup accept --here` works once the T7 is away. Written by Miao (tasks 146 and 147); before this a release held only the programs that run on the server.
- 20 December 2026: `server-boot status`, `start` and `restart` now say when `/data/work` did not mount: a program that systemd refused for the disk (its unit needs `/data/work`) shows "not running: /data/work is not mounted (systemd says data-work.mount failed), so this was not started: mount the disk (restart the machine), then server-boot --here start", where `status` said "stopped" and `start` passed on systemctl's "A dependency job failed". Written by Miao (task 145), tried before on Lima: nothing runs when the disk is missing.
- 20 December 2026: `accept` (and so `accept --here`) ends with seven more lines for the monthly look at the box (qiang's Request 19, part 2; Miao wrote the code, tests here): `/data/work` a disk of its own and its room, the system disk read-only, the card's errors and temperature at rest, each disk's wear and temperature. See "The monthly look" under accept. `smartctl` has to be on the box for the disks; the package waits for Scan's list.
- 20 December 2026: card.conf has a new setting, `WORK_DISK=/data/work` (qiang's Request 19, part 1; written by Miao, tests here): with it, `card run` refuses a job (exit 130) when that folder is not a disk of its own, when the job is taken and again when its turn comes, before any service of the job is started; a job already waiting is kept. No line, no check, so virtual Miao is unchanged. Miao's card.conf needs the line at set-up.
- 20 December 2026: `server-setup network reopen --here` is new (qiang's Request 18): the way back from `network off`, at the machine's own keyboard only. It removes only the files `network off` wrote, unblocks the radios, turns NetworkManager's networking on where it runs, makes the boot image anew where `network off` had, writes the reopening in the set-up window's record, and says to restart; `network status` then reads the network as open again. It never touches the firewall, ssh or a network's name or password. Refused over ssh, in tmux or screen, and under the read-only root (238, with the lines to type first); run again after a part-way stop (239) it finishes. `network off` now names it before its long last-resort line, which is unchanged. Tried on a throwaway Ubuntu machine, the whole circle (off, restart, status, reopen, restart, status, off, status, reopen; `kept-scripts/try-network-circle.sh`); **not tried with Wi-Fi or Bluetooth** (the machine has no radio).
- 20 December 2026: `accept --burn-in disks` (and `all`) now ends `NOT passed` when a disk's health cannot be read (no `smartctl`, or it says nothing): that disk's line is `NOT OK`, exit 236. It used to be `to note` and the run passed. Install `smartmontools` (the packages on the T7, `stick fill --programs`) before the disks' test. The memory and card parts and plain `accept` are unchanged.
- 20 December 2026: on the T7 every project's releases go in `NAME/releases/` (qiang's sheets say so): `server-card bundle --out /Volumes/miao-models/NAME/releases`, and at the box `card install-release /mnt/t7/NAME/releases/FILE`. The examples in "card install-release" and "server-card bundle" said `releases/` and `/mnt/stick/releases/`; they now agree. Nothing in the commands changed.
- 20 December 2026: `card-view` has two new things (model-manager's asks). A server in the settings file may have a `llama_swap` line (a command printing llama-swap's `/running`), and the page then shows one more line, `llama-swap: q27-fp8 loading` / `ready` / `nothing loaded` / `not answering`, with since when it first saw that state; and `card-view --here --dir DIR` runs on the server itself with no ssh and no settings file. The new key is in the list the settings error message gives (`... processes, llama_swap, aws_instance ...`). A `card-view` started before this change refuses a `llama_swap` line until it is started again; the other commands read the line and leave it alone. Nothing else changes; card-view still reads only.
- 21 December 2026: **a casual sandbox (model-manager's Request 49), written by Miao and tested here, tried on a Lima machine on 21 December 2026 (not yet on virtual Miao):** `server-boot --here mount add|remove|list|status` (a memory disk), `server-boot --here add --sandbox SET` (the program's unit sandboxed, its output in the memory disk), a service file's `SANDBOX=SET` line in card (START in a transient unit, STOP of the unit first), and `card run --no-output`. The set is `/etc/card-sandbox/SET.conf` (`MEMORY=` and `ALLOW=` lines only). Nothing changes for a program or a service without them.
- 20 December 2026: `server-setup first-boot`'s firewall step now refuses a session that comes from outside the home network, as it was meant to: its read ran under `sudo`, which drops `SSH_CLIENT`, so the guard had never seen an address. A session whose address sshd cannot tell (a Lima machine's tunnel says `UNKNOWN`) leaves the firewall off, with a note. The step itself was tried on a clone of the Lima machine: on, one rule, ssh answers, a restart keeps it, a second run changes nothing; `sudo ufw disable` at the keyboard turns it off.
- 19 December 2026: `accept` and `network status` end with six more lines, read only: ssh logins with a password (a fault only after a login with a key is shown), ssh login as root, what listens on the network (ssh only), what listens on this machine only, the firewall, and the time in UTC with the time zone and network time (to note). Miao's tasks 125 to 129, tests first. `first-boot` has the firewall step (ufw, ssh from the home network only; Miao's task 130), not yet tried on a machine. Squirrel's yes, 10:35Z.
- 19 December 2026: `server-card bundle` and `card install-release` are new (qiang's Request 14): a project's committed files as one checked release file for the T7 and, at the box, by hand, its install with the old release kept, `--allow-older` and `--back NAME`; they work with the read-only root on (only `/data/work` is written) and need no card folder. Written by Miao through `lmt-code` (tasks 119 to 124, tests first; one mending round). Tried on a throwaway Ubuntu machine with a second disk as the stick, across two restarts with the read-only root on (`kept-scripts/try-install-release.sh`); not yet on the real box or a real stick. `server-card install` is unchanged.
- 19 December 2026: `server-setup folder-links` is new: folders on `/data/work` and links to them (`/data/hf`, `/data/card-queue`), so that what is written there is kept under the read-only root. `read-only on` is refused where `/data/work` is not a disk of its own (`--work-on-the-system-disk` for a test machine). Written by Miao through `lmt-code` (tasks 116 to 118; 116 in three rounds, the others in one), tried across two restarts on a throwaway Ubuntu machine.
- 19 December 2026: `server-setup network open` run again on a window that is open now moves its limit (counted from now; the start stays), and takes 1 to 365 days (it was 1 to 14); it used to refuse with 241. Written by Miao through `lmt-code` (tasks 114 and 115, one round each, adopted as they were); tried on a throwaway Ubuntu machine.
- 19 December 2026: `server-card install` carries `server-boot` too, with `card`, `server-job` and `servertools/` (Miao's task 113, one round).
- 19 December 2026: `server-boot` is new: a program of a project's kept running from the machine's start (`add`, `list`, `status`, `stop`, `start`, `restart`, `log`, `remove`), asked for by
  in-house-tools for its page on Miao. The flags were written by Miao through `lmt-code` (task 112, two rounds) and its module begun the same way (task 111, three rounds) and finished by hand
  (Squirrel, question 105: "finish it"). Tried across a restart on a throwaway Ubuntu 26.04 machine; not yet on Miao.
- 6 December 2026: `card` is new; `card status --json` added the same day.
- 6 December 2026: `after-job` is new.
- 7 December 2026: `after-job` holds up across a lost connection and a sleeping Mac: time asleep no
  longer counts towards `--give-up`; it says when the connection is back and each hour that it is
  still waiting; giving up says the server may still be running; it keeps the Mac from idle sleep
  itself; a server's `card` too old for `status --json` is named as such. Its output has new lines,
  and the first "waiting" line now comes once the server has answered.
- 7 December 2026: `server-card` is new. `card` gains `reserve --wait` (queued reservations), `release --who`
  and `--free`, `usage`, and FREE and MEMORY in `card.conf`; a reservation by another name is now refused
  with a pointer to `--wait`, and `status` shows reservations waiting and the card's memory. The server's
  `card` must be brought up to date for `server-card`. `after-job` and `server-card` read
  `SERVER_TOOLS_SETTINGS` when `--settings` is not given.
- 8 December 2026: `server-run` is new. It reads `SERVER_TOOLS_SETTINGS` as the others do. It does
  not yet copy files or list a server's folder, pass its own standard input on, or take a time limit.
- 8 December 2026: `server-run` gains `--args PROGRAM [ARG...]`, each word sent to the server as given,
  and `--stdin`, which passes its own standard input on to the command.
- 8 December 2026: `card status` and `card wait` no longer crash on a job taken off the queue before it
  started (when card itself was stopped while it waited): it is listed as "taken off ... before it started".
- 8 December 2026: `server-copy` is new, and temporary: `put` and `get` by tar over ssh, with no
  progress; a fuller one is to replace it.
- 8 December 2026: `server-copy put` no longer sends macOS's extended attributes or its hidden `._`
  files, so the server's tar no longer warns about them.
- 8 December 2026: every `card` job outlives the connection that started it: a hang-up, or output
  that can no longer be written, no longer stops `card run` (a hang-up used to be exit 124). Each
  job's output is kept in `output/N.log` in card's folder. `card wait N` now exits with the code
  `card run` gave the job (it used to exit 0 for any ended job), 127 for a job whose `card run` had
  gone; `--output` prints the kept output. `card stop N [--who NAME]` is new (exit 128 for the job).
  `server-card` passes `stop` on. The server's `card` must be brought up to date for these.
- 8 December 2026: `server-run` takes `--server NAME` in place of the NAME argument, as `server-copy`
  and `server-card` do; with `--args`, the name may be left out when the settings file has only one
  server. NAME as the first argument works as before.
- 8 December 2026: `card-view` is new. A server in the settings file may have a `processes` line,
  which `card-view` uses and the other tools leave alone.
- 9 December 2026: `card-view` reads the settings file at every look, so it follows the server to a new
  address after a stop and start, and explains on the page when the server cannot be reached.
- 9 December 2026: `card run --name TEXT` gives a job a short name, shown with its number wherever card
  speaks of it (`job 1 "edit-video test" (film)`), in `status --json` as `name`, and in `card-view`.
  Optional for now, to become required: give your jobs names. The server's `card` must be brought up to
  date for it.
- 9 December 2026: `card run` refuses a job without `--name` (exit 2). The server's `card` must be
  brought up to date for it; jobs sent without a name are then refused there.
- 9 December 2026: `server-run --timeout DURATION` stops a run still going at that limit, exit 126. Written by
  Miao through local-model-tools' `lmt-code` (write, then two mending rounds), checked on the server, read here.
- 9 December 2026: when ssh cannot connect, `server-run` says why in a line of its own after ssh's: the host key
  does not match known_hosts, or the server cannot be reached. The exit code is still 255; the log entry ends
  `unfinished: host key does not match` or `unfinished: cannot reach the server`. Written by Miao through
  `lmt-code` (write, one mending round), read and tightened here.
- 9 December 2026: the test suite no longer reads the settings file named by a `SERVER_TOOLS_SETTINGS` set in
  your shell.
- 9 December 2026: `server-copy` says how far a copy has got on stderr, at most once a second (`N files, B bytes so
  far`); stdout is unchanged. Written by Miao through `lmt-code` (write, two mending rounds), finished here.
- 9 December 2026: `server-copy ls SERVER_FOLDER` lists the files in a server folder (size, UTC time, name; `--json`
  for a list of objects). An unknown verb now says `is not put, get or ls`. Written by Miao through `lmt-code` (write,
  one mending round).
- 9 December 2026: `server-run`'s message when the log stops taking lines once a run has started now says that the run
  went on and its exit code is the command's own (it used to read like the exit-124 refusal); the message for a
  server missing a key names every key a server may have. Written by Miao through `lmt-code` (one mending round).
- 9 December 2026: `server-card`, `server-copy`, `after-job` and `card-view` refuse an empty path in the settings file
  (`log =`, `key =`): it used to be taken as the settings file's own folder.
- 9 December 2026: `server-run` reads its settings with the same reader as `server-card`, `server-copy` and `after-job`.
  Its exit codes are unchanged (121 settings, 122 server refused, 123 key), but the words of those refusals are now
  the shared ones, naming the settings file (`there is no server 'nope' in the settings file: it has gex`); ssh also gets
  `-o ConnectTimeout=30`, so a server that does not answer is given up after 30 seconds; keys are read in any case
  (`Address` is `address`); and a `card`, `stop` or `state` command that cannot be split into words is refused, as
  the other tools refuse it. Written by Miao through `lmt-code` (one mending round).
- 9 December 2026: `card` ends what a job leaves running in its process group when the job ends, and says so (see
  "A job leaves nothing behind"). The server's `card` must be brought up to date for it. Written by Miao through
  `lmt-code` (two mending rounds).
- 9 December 2026: `vmiao-server` is new. Every tool's settings reader now takes a server's `aws_instance`,
  `aws_region`, `aws_secret` and `hourly_cost` lines, and names them among the keys a server may have.
- 9 December 2026: `vmiao-server` adds `allow-stop` and `stop --unattended` (an OK given ahead for one stop),
  `stop-after JOB` (the server stops itself after a job on its card, with the OK) and `firewall` (reads only). `card`
  adds `stop-after` and `cancel-stop`, and two optional settings, `SHUTDOWN` and `SHUTDOWN_CANCEL`; `card status
  --json` gains `stop_after`, and an unknown setting's message names the two new ones. Nothing changes for a
  `card.conf` without them. Not yet tried against the real server or AWS.
- 10 December 2026: `card` takes an optional setting `SERVICES` (a folder of service files) and a new verb,
  `services` (and `services --check NAME`), which lists and checks them and starts nothing; exit code 129 is new. An
  unknown setting's message names SERVICES too. Nothing changes for a `card.conf` without it. Written by Miao through
  `lmt-code` (two mending rounds); the server's `card` must be brought up to date for it.
- 10 December 2026: `vmiao-server` keeps its last known state in `aws-server-state-NAME.json` beside the settings file,
  for anyone to read with no AWS key (see "The last known state"). Nothing else changes; a file that cannot be
  written is said and passed over.
- 10 December 2026: `server-card` passes on two more of card's verbs, `services` (and `services --check NAME`) and
  `cancel-stop`, which the server's card has had since db5eb2d. Written by Miao through `lmt-code` (one mending round).
- 10 December 2026: `card run` takes `--uses NAME` and `--keeps NAME` (services; checked, kept on the job and shown,
  nothing started yet); `status` shows them on a job's line. Nothing changes for a job naming neither. Written by
  Miao through `lmt-code` (two mending rounds); the server's `card` must be brought up to date for it.
- 10 December 2026: `card reserve` takes `--after-current`: a reservation that waits for the job running to end,
  stopping nobody, and begins then (see "card reserve and card release"). Plain `reserve` is unchanged. Written by
  Miao through `lmt-code` (one mending round); the server's `card` must be brought up to date for it.
- 10 December 2026: `server-up` is new: it says whether a server answers over ssh, with no AWS key (see
  "server-up"). Written by Miao through `lmt-code` (two mending rounds), the first in local-model-tools' blocks format.
- 10 December 2026: before a job starts, `card run` stops the loaded services it neither uses nor keeps (with a
  SERVICES folder in card.conf); a STOP that fails refuses the job with exit 130. Written by Miao through `lmt-code`.
  The server's `card` must be brought up to date for it.
- 10 December 2026: with a SERVICES folder in card.conf, `card status` gains a line saying what is loaded on the card
  (`Loaded: alpha since 07:52Z (job 5).`, or `Loaded: nothing.`), and `--json` gains `loaded`. Nothing changes
  without SERVICES. Written by Miao through `lmt-code` (first round, as written).
- 10 December 2026: `vmiao-server let-me-in` is new: with an OK, it lets the Mac in on the server's ssh port from the
  network it is on, and takes off the rules it added before (see "let-me-in"); exit code 183 is new. `firewall`'s
  line for a Mac kept out now names it. The AWS key needs leave to change security groups for it. Not yet run
  against AWS.
- 10 December 2026: a service file may say `WAIT=` (how long card waits for it to answer once started; 10m if not
  given); `services --json` gains `wait`, and an unknown key's message names WAIT. Nothing is started yet. Written
  by Miao through `lmt-code` (one mending round). The server's `card` must be brought up to date for it.
- 10 December 2026: `card run` now starts the services a job names with `--uses` (each one not already answering) and
  waits for its HEALTH, before the job's command; one that will not start or answer refuses the job with exit 130. A
  job's `--limit` now counts from its own command, not from when its turn came. Nothing changes for a job naming no
  service. Written by Miao through `lmt-code` (two tasks, one mending round). The server's `card` must be brought up
  to date for it.
- 10 December 2026: `card-pause` is new: the server's owner takes the card without stopping anyone, makes the time
  longer (`--more`) or ends it (`--end`), and sees the picture in plain words (see "card-pause"). It needs the
  server's card to have `reserve --after-current` (since 49ea924). Written by Miao through `lmt-code` (one mending
  round). Not yet run against the real server.
- 10 December 2026: a server's section in the settings file may have `install = FOLDER`, an absolute folder on the
  server that is server-tools' own, for `server-card install` (being built); the messages that list a server's keys
  now end `hourly_cost and install`. Nothing changes for a settings file without it. Written by Miao through
  `lmt-code` (first round, as written).
- 10 December 2026: `server-card install` is new: it puts this checkout's card onto the server, into a new folder
  under the server's `install` folder, and switches `current` to it (see "server-card install"); exit code 144 is
  new, and the list of verbs in a refusal now ends `and install`. Written by Miao through `lmt-code` (two mending
  rounds). Not yet run against the real server.
- 10 December 2026: `card status` starts with `Installed: server-tools ID (WHEN).` when card was put on the server by
  `server-card install` (it reads the INSTALLED file beside its code), and `--json` gains `installed`. Nothing changes
  for a card without that file. Written by Miao through `lmt-code` (one mending round).
- 10 December 2026: `server-card install --commit REF` installs an older (or any) commit of the checkout, the way
  back when a new card misbehaves. install's other refusal now reads `install takes only --dry-run and --commit REF`.
  Written by Miao through `lmt-code` (one mending round). Not yet run against the real server.
- 10 December 2026: `vmiao-server let-me-in`'s dialog says "Remove" and names each old rule by its address and when it
  was added ("... that lets in 203.0.113.5, added yesterday at 19:30 UTC?"); its lines say "to remove" and "removed"
  where they said "to take off" and "took off".
- 10 December 2026: the settings file may have `[owners SERVER]` sections, naming each project's own folders on that
  server (for removing files, being built); a section of another name is refused with words that now end `[project],
  [server NAME] and [owners NAME]`. Nothing changes for a settings file without one. A card-view or other command
  started before this change refuses such a section until it is started again. Written by Miao through `lmt-code`
  (one mending round).
- 10 December 2026: `server-copy --who PROJECT rm SERVER_PATH...` is new: it removes a project's own files and
  folders on the server, only inside the folders `[owners SERVER]` names as its own (see "server-copy"); exit codes
  158 and 159 are new, and 155 covers a path to remove. The refusal of an unknown verb now ends `put, get, ls or rm`;
  `ls` with `--replace` or `--dry-run` is refused with words of its own for each. Written by Miao through `lmt-code`
  (copyremove.py: two mending rounds; the verb: first round, form tidied here).
- 10 December 2026: `server-copy --remove --who PROJECT get ...` is new: it removes what it copied on the server once
  the copy is checked at both ends. `--who` with `put`, `ls`, or `get` without `--remove` is now refused with the words
  `--who is for rm and get --remove`. Written by Miao through `lmt-code` (first round, as written).
- 10 December 2026: `server-copy ls` lists folders too, their names ending `/`, with the bytes below each and the
  latest change below each; `--json` entries gain `kind` (and a folder `files`). A reader of `ls`'s lines that took
  every line for a file must now pass over lines ending `/`. Written by Miao through `lmt-code` (one mending round).
- 10 December 2026: a project's own folder on a server is now `PROJECTS/PROJECT`, by convention, PROJECTS being the
  server's new `projects` setting (`projects = /data/work`); `rm` and `get --remove` act only inside it. The
  `[owners SERVER]` section of earlier this evening is gone: a settings file with one is refused again, and the words
  for an unknown section end `[project] and [server NAME]` once more. Messages listing a server's keys now end
  `hourly_cost, install and projects`. A card-view started before this change refuses a `projects` line until it is
  started again. Written by Miao through `lmt-code` (four tasks, first round each).
- 11 December 2026: `server-card install --who PROJECT --checkout FOLDER` is new: it installs another project's
  committed checkout into its own folder on the server, `PROJECTS/PROJECT/current` (see "Another project's
  checkout"). install's other refusal now reads `install takes only --dry-run, --commit REF and --who PROJECT
  --checkout FOLDER`, and `--help` lists both forms. Nothing else changes for `server-card install` alone. Written by
  Miao through `lmt-code` (two mending rounds). Not yet run against the real server.
- 11 December 2026: card's service files may have `ENDPOINT=`, `MODEL=` and `CONTEXT=` (see "card services");
  `card services --json` gives `endpoint`, `model` and `context` for every service, null where not given, and the
  words for an unknown setting now end `NEEDS, WAIT, ENDPOINT, MODEL and CONTEXT`. Nothing changes for a file without
  them. Written by Miao through `lmt-code` (two mending rounds). On the server since 11 December 2026, 10:59Z.
- 11 December 2026: `server-card install` alone takes server-tools' own folder on the server from the `projects`
  setting, `PROJECTS/server-tools`, as for any project; the `install` line is no longer read (a server without one is
  no longer refused; one without `projects` is, 140). On aws the folder is the same, `/data/work/server-tools`, so
  nothing moves. Written by Miao through `lmt-code` (first round, as written).
- 11 December 2026: the `install` key is gone from the settings file: a server's section with an `install` line is
  refused as an unknown key, and the words listing a server's keys end `hourly_cost and projects`. Take the line out
  of your settings (the shared settings' was taken out the same moment). A card-view started before this change must
  be started again. Written by Miao through `lmt-code` (first round, as written).
- 11 December 2026: `server-card install` (both forms) leaves nothing in a new release that its group or others can
  write: before, files came out 664 and folders 775, and card refused service files installed that way. A release
  installed before this change keeps its modes: install a new commit to get one without. Written by Miao through
  `lmt-code` (one mending round, for length).
- 11 December 2026: a service's START, STOP or HEALTH that outruns its limit is now killed with everything it started
  (its whole process group), not only its own process; each runs in a session of its own. A command that ends in time
  leaves what it started running, as before: a START that starts a server and returns is unchanged. Written by Miao
  through `lmt-code` (first round, as written).
- 11 December 2026: while card waits for a service it started to answer, `card stop` on the job, or SIGTERM or SIGINT
  to its `card run`, now ends the wait within 2 seconds: card runs the service's STOP and refuses the job (130),
  `stopped by card stop while waiting for NAME to answer` (or `by SIGTERM`). Before, nothing could end it until the
  service's WAIT ran out. Written by Miao through `lmt-code` (first round; a blank line's spaces tidied here).
- 11 December 2026: card has a long-jobs window (bernstein's Request 61): `LONG_WINDOW=HH:MM-HH:MM` in card.conf
  (UTC), `card window open|close` (the owner only), a job's size (its limit plus the WAIT of services it uses that are
  not loaded), and `card status` showing the window and why a job is held. Jobs are now ranked short or long by their
  size, not their limit alone: a short job that uses a service that is not loaded may now count as long. Without
  LONG_WINDOW nothing else changes. See "card window and the long-jobs window". Written here, not by Miao (PLAN.md,
  Settled 82). Not built yet: `card run --detach`, and `card run --dry-run` saying whether a job would be held.
- 11 December 2026: before card starts a service a job uses, it checks the service's NEEDS (`86G`, `512M`) against
  the card's free memory, read from card.conf's MEMORY (`USED MiB, TOTAL MiB`). Too little free: card waits up to 30
  seconds for memory to be given back, then refuses the job (130, `NAME needs 86G and the card has 12.3G free`) and
  starts nothing; a NEEDS over the whole card is refused at once. A NEEDS that is not a size, or a MEMORY that cannot
  be read, is not checked, and card says so. Without NEEDS or MEMORY nothing changes. Written by Miao through
  `lmt-code` (two mending rounds; imports and indentation tidied here).
- 11 December 2026: while card waits for a service it started to answer, a HEALTH that exits 3 means the service is
  down: card stops waiting at once, runs its STOP and refuses the job (130, `NAME's HEALTH says it is down`). Any other
  exit but 0 is still "not yet"; elsewhere (before starting, and to see what is loaded) 3 is only "not answering".
  A HEALTH that never exits 3 works as before. Written by Miao through `lmt-code` (first round, as written).
- 12 December 2026: `card run --expect DURATION`, the time a job is expected to take, at most its `--limit` (which
  stays its ceiling). card counts a job short or long, ranks it and holds it for the long-jobs window by its expected
  time, not its limit: a clip with `--limit 10m --expect 2m` is short. `card status` and `--dry-run` show it; a job that
  runs past it goes on to its limit and its ending line says `over its expected 3m`. Without `--expect`, nothing
  changes. Written by Miao through `lmt-code` (four tasks; one docstring shortened here).
- 12 December 2026: every command but server-run checks, before it contacts the server, that the server in the
  settings file has a `card` line, a `projects` line, and the four AWS lines all or none, and refuses with one line
  naming the file, the server and the line to add (each command's own exit code for wrong settings: server-copy 150,
  server-card and card-pause 140, card-view 160, vmiao-server 170, after-job 120). So a line missing for a task's last
  step stops it at its first. server-run checks only its own lines, as before. Written by Miao through `lmt-code`
  (one mending round). (film-director-tools' Request 08; a check-only command, `server-settings check`, is to come.)
- 12 December 2026: `vmiao-server stop` takes a server with no `card` or `projects` line: it says each such line on
  stderr (`... has no projects line (not needed to stop the server): add one`) and stops the server as usual, so a
  server can always be stopped. Every other verb still refuses it.
- 12 December 2026: card reads card.conf each time it looks at the queue, so a change to SHORT or LONG_WINDOW counts
  at once for every `card run`; before, each kept the settings it started with, and after a change the older and newer
  ones could each wait for the other. And a long job that can be stopped gives way to a short one while its service is
  still starting, not only once its command runs. Both count only for `card run`s started after the install. Written
  here, not by Miao, at Squirrel's word (PLAN.md, Settled 98).
- 12 December 2026: a new command, `server-settings check`, checks the settings file as every tool does, contacting
  nothing: one line per server when all are right, else the first refusal (exit 190, 191 or 192). Call it at the start
  of a long task. See "server-settings". Written by Miao through `lmt-code` (no mending round).
- 12 December 2026: a plain `server-copy get` takes a server with lines missing that only other steps need (`card`,
  `projects`, the AWS lines): it says each on stderr (`... (not needed to copy files home): add one`) and copies as
  usual, so results can always be copied home. `get --remove`, `put`, `ls` and `rm` still refuse. Written by Miao
  through `lmt-code` (one long line wrapped here).
- 12 December 2026: card-view gives the running job's expected end (`expected to end at 08:02Z`) and, past it, how far
  over it is (`2m over its expected 3m`); each job's line already gave its expected time beside its limit. Restart a
  card-view started before 06:14Z on 12 December to see either. bernstein's Request 65; written by Miao through
  `lmt-code` (one long line wrapped here).
- 12 December 2026: `card status --json` gives `short`, card.conf's SHORT in seconds, and a `short` (true or false) on
  the running job and each waiting one, as card itself counts it; a program watching the card need not keep its own
  copy of SHORT. The text form is unchanged. bernstein's Request 68; written by Miao through `lmt-code` (one mending
  round). On aws from its install (see the diary).
- 12 December 2026: a new command, `server-setup`, phase 1 of the machine set-up: `inspect`, `check [--card TEXT]` and
  `baseline --out FOLDER`, each reading only (see "server-setup"). Written by Miao through `lmt-code` (two mending
  rounds; one long line wrapped here).
- 12 December 2026: `server-setup check` says whether the kernel the server boots next has the NVIDIA module of the
  running driver's version (FAIL if not: a reboot would leave the card without its driver). Written by Miao through
  `lmt-code` (no mending round; long lines wrapped here). local-llm-trial's suggestion.
- 12 December 2026: a job's size counts how long each service it uses took to answer at its last start, in place of
  the service's WAIT (the longest card waits), so a short job from a cold service that answers in seconds (ComfyUI)
  is no longer counted long and held for the long-jobs window. A service card has never seen start still counts its
  WAIT. film-director-tools' Request 13; written by Miao through `lmt-code` (two tasks, no mending round).
- 12 December 2026: `server-setup hold status|on|off [--dry-run]`: holds the NVIDIA driver and the packages that pull in
  the kernel the server boots next, and writes its own apt file so that unattended-upgrades leaves them alone; `hold
  off` undoes exactly that. New codes 206, 207, 208 (see "server-setup"). Written by Miao through `lmt-code` (two
  tasks: three rounds, two of them mending, then one round; lint tidies here). Tried on a throwaway Ubuntu machine;
  on vmiao, held since 19:16Z (14 packages and our file).
- 12 December 2026: `server-setup driver list` and `driver install [--driver NAME] [--dry-run]`: the NVIDIA drivers
  Ubuntu offers the server, and one installed Ubuntu's own way, only with the hold off, the card idle and an OK in a
  dialog on the Mac. New codes 209 to 214. `--help` now says what server-setup does (no longer "Read a server").
  Written by Miao through `lmt-code` (two tasks: three rounds, two of them mending, then one round; one long line
  wrapped here). Tried on aws reading only, and on a throwaway Ubuntu machine; no real install yet.
- 13 December 2026: `server-setup update [--dry-run]`: the deliberate update. With the card idle and an OK in a
  dialog, it lets the hold go, makes the full upgrade, checks the next kernel has the driver's NVIDIA module, puts the
  hold back, reboots and waits for the server to come back, then reads it again. New codes 215 to 218; 212 and 213 now
  cover `update` too. Written by Miao through `lmt-code` (two tasks: three rounds, two of them mending, then two rounds,
  one of them mending; one long line wrapped here). Tried for real on a throwaway Ubuntu machine, and on aws (13
  December, 02:02Z: 12 packages, back on 7.0.0-1021-aws with driver 595.112.07, `check passed (5 of 5)`).
- 13 December 2026: **server-setup no longer takes a flag from its first letters**: `--dry` for `--dry-run`, `--sett`
  for `--settings` and the like are refused (exit 2). Write each flag in full.
- 13 December 2026: `server-setup log status|on|off [--dry-run]`: a command log kept on the server itself, tlog for
  people at a terminal and auditd for every program started, with an OK in a dialog for `log on`; every tool here
  runs through it unchanged, and Ubuntu's message of the day is turned off for ssh sessions while it is on. New codes
  219 to 223. Written by Miao through `lmt-code` (three tasks: three rounds, two of them mending, then three rounds, the
  second tidied here, then one round). Tried for real on a test machine (on, a recorded session, the logs read, off),
  and turned on for aws on 13 December 2026, 09:54Z.
- 13 December 2026: **`server-copy home`** is new: copies results home with rsync, bringing only what changed and
  finishing a cut file, with `--exclude` and `--check`; new codes 160 to 162. `get` is unchanged. **server-copy no
  longer takes a flag from its first letters** (`--dry` for `--dry-run` is refused, exit 2), and its flags may now come
  after the verb. Written by Miao through `lmt-code` (two tasks: two rounds, one of them mending, then one round).
- 13 December 2026: **after-job copies by rsync** (`--copy`), as `server-copy home` does: a copy run again brings only
  what changed, and one cut by a lost connection carries on; the server needs rsync (Ubuntu has it). Its line is now
  `copied PATH to LOCAL: 3 files came, 20 bytes.` (what came, not all that is there), and a failed copy gives rsync's
  words, still exit 125. `--exclude` takes rsync's patterns (`*.safetensors` as before). A `--copy` server path not
  given from `/`, or a LOCAL_FOLDER that is a file, is refused at the start (exit 2); **no flag is taken from its first
  letters** (`--card` for `--card-job` is refused). Written by Miao through `lmt-code` (two tasks, one round each).
- 13 December 2026: **server-setup's offline kit** is new: `block on|keep|off|status|report`, `names
  start|stop|report` and `freeze`, for offline tests (see "The offline kit"); new codes 224 to 230. The other verbs are
  unchanged. Written by Miao through `lmt-code` (six tasks, two or three rounds each).
- 13 December 2026: `server-copy home` and after-job's `--copy` read **GNU rsync's** count of what came (`bytes`, and
  numbers with commas) as well as the Mac's own rsync's, so the count stays right if GNU rsync (Homebrew's) is ever the
  one on PATH. Nothing else changes. server-setup's code is split in two (`serverfacts.py` holds its read-only phase's
  commands and judging); what it does and says is unchanged. Written by Miao through `lmt-code`.
- 13 December 2026: **`server-job`** is new: a long run on a server that holds no card, started as a systemd unit
  of its own, watched, waited for and stopped from the Mac (see "server-job"). Written by Miao through `lmt-code` (three
  tasks, two or three rounds each).
- 13 December 2026: **card refuses a START whose NEEDS, with the loaded services', pass the card's whole memory**
  (130, each service named with its NEEDS), besides its check of the memory free; `card services` ends with the
  loaded services' NEEDS and their sum, and `--json` has `loaded`. Installed on aws at 23:10Z. Two of its three
  parts were written here, not by Miao, while the card was in use.
- 14 December 2026: **`server-job --here`** runs server-job on the server itself, with no ssh and no settings file,
  for a program there that starts and watches runs with no Mac (see "server-job --here"). The same units and files as
  from the Mac. Without `--here` nothing changes. `server-card install` now sends `server-job` too; installed on vmiao
  at 02:27Z (9f191ab581f5). Written by Miao through `lmt-code` (three tasks, one round each).
- 14 December 2026: **card says so when its user may not read or write the queue folder** (131: `cannot write the
  queue in FOLDER (permission denied): run card as the queue's owner, or ask its owner`), in place of a Python
  traceback; a `state.json` it may not read is no longer met with the advice to move it aside. Not yet installed on
  aws. Written by Miao through `lmt-code` (two tasks).
- 14 December 2026: **`SCOPE=yes` in card.conf** runs each service's START in a systemd scope of its own
  (`systemd-run --scope --unit=card-service-NAME`), so a service is ended only by its STOP, never by the end of the
  unit or ssh session of the card run that started it (two shared services died so on aws that morning). Without the
  line, nothing changes. And the check of the loaded services' NEEDS counts only services whose HEALTH answers, so one
  that died unseen no longer refuses a START. Service files need no change. Written by Miao through `lmt-code` (two
  tasks, one round each).
- 14 December 2026: `card run` starts a job's services in the order the job names them (`--uses A --uses B` starts A, then
  B), not in name order as before, so one job can name a service that must be up before another starts. A job naming one
  service, or services already answering, sees no change. Written by Miao through `lmt-code` (task 86, one round).
- 15 December 2026: **card's record of loaded services no longer outlives the machine.** A service whose `since` is before
  the machine's last boot (now minus `/proc/uptime`) cannot be running, so `card status` (also `--json`) leaves it out, and
  the next command that changes card's state takes it off the record. After a stop and a start, `Loaded:` says `nothing`
  until a job loads something again. A service that began at the boot itself or later stays; a machine whose uptime cannot
  be read changes nothing; no HEALTH is asked. A service that dies while the machine stays up is not caught by this.
  Written by Miao through `lmt-code` (task 87, one mending round).
- 15 December 2026: **`server-card install` sends only the files that changed** since the release now live (Request 23 from
  film-director-tools: a 23 MB release took three minutes over a slow link, whatever the change). The server hard-links the unchanged
  files from the live release, so each release is still a whole folder and nothing old is deleted; a one-line change now sends one
  small file. The usual `installed` line is the same, with one line before it saying how many files were sent. No new flag; the
  full send happens when nothing usable is live (none, no `INSTALLED`, another project's) or the answer cannot be read. Written by
  Miao through `lmt-code` (tasks 88a and 88b, two mending rounds and one).
- 16 December 2026: **`aws-server` is now `vmiao-server`** (the factory's word for the rented server is "virtual Miao"). The
  verbs, flags, exit codes and settings are unchanged; the command's messages begin `vmiao-server:`, and its dialogs say
  "virtual Miao" where they said "the AWS server". The files it writes keep their names (`aws-server-state-NAME.json`,
  `aws-server-DATE.log`, `aws-server-stop-allowed.json`, `aws-server-last-code`) so that what reads them keeps working, and a
  firewall rule whose description starts `aws-server let-me-in` is still taken as the command's own (new rules start
  `vmiao-server let-me-in`). The server is now named `vmiao` in the shared settings file (it was `aws`): `--server aws` becomes `--server vmiao`, and the state file is `aws-server-state-vmiao.json`. Words written by Miao through `lmt-code`
  (tasks 90a, 90b, 90c, 91 and 92).
- 16 December 2026: **`server-setup memlog start|stop|report`** (new): records main memory, swap and the card's memory every
  5 seconds through a test window, with the peaks and what the kernel killed for lack of memory (see "The offline kit").
  The refusals of `--minutes` and `--out` now name memlog as well (`--minutes is for block on, names start and memlog
  start`; `--out is for block report, names report and memlog report`). Exit 228 now also covers `memlog`. Its first real run
  was through a 2 h 50 min window on virtual Miao (16 December 2026): 2019 samples, main memory in use peaked at 80,237 MiB
  (of 124 GiB), no swap, the card's memory at 96,972 MiB, nothing killed.
- 16 December 2026: **`server-setup hold` also holds snapd's automatic refreshes** (Squirrel: "yes it should"), on a server that has
  `snap`: `hold on` runs `snap refresh --hold=forever`, `hold off` runs `snap refresh --unhold`, and "hold complete" now needs the
  refreshes held: its words become `hold complete (7 of 7 held, our file, and the snap refresh hold)`. A server with no snapd is as
  before. Exit codes unchanged. Run `server-setup hold on` again on a server you set up earlier to add it.
- 16 December 2026: **card turns linger on before it starts a service in a scope** (`SCOPE=yes`): a service started by tmux ended
  about ten seconds after the last ssh session of its user unless that user lingers (`loginctl enable-linger`; it was how ComfyUI died).
  Before a service's START card asks `loginctl show-user UID --property=Linger --value`; if it is not `yes`, card turns it on and says so
  (`loginctl disable-linger UID` undoes it); if it cannot, it says so and starts the service all the same. No loginctl: nothing is done
  or said. Tried on virtual Miao on 16 December 2026 with linger switched off for root: card said `linger was off for 0: turned it on,
  so a service's tmux panes outlive the ssh sessions`, started a test service, and its tmux session was still there 20 seconds after the
  last ssh session ended. Written by Miao through `lmt-code` (tasks 94 and 95, one round each).
- 19 December 2026: `server-setup first-boot` is new: a fresh Ubuntu server upgraded, its automatic updates off, snapd removed and kept out
  unless a snap needs it, and the packages you name installed. Tried on the throwaway Ubuntu machine.
- 19 December 2026: `server-setup accept --here --burn-in` is new: a new machine's memory, disks and graphics card under load, at the machine
  itself, judged by what was held, written and drawn. Memory and disks tried on the throwaway Ubuntu machine, the card on virtual Miao.
- 19 December 2026: `server-setup network off --here` is new: every radio blocked and every link down, kept so at every later start, at the
  machine's own keyboard only. Tried on a throwaway Ubuntu machine across a restart, and undone; not yet on one with Wi-Fi.
- 19 December 2026: **card keeps the boot's id with each job and each reservation waiting**, and takes off the queue what was queued before
  the machine last started, even if another process now has its number. A job queued by an older card has no boot id and is judged by its
  process alone, as before, so installing this card drops no running job. Written by Miao through `lmt-code` (tasks 100 to 102, one round
  each).
- 19 December 2026: `server-setup check` says when a machine's set-up window is open (a `note`), and fails (204) once it is past its
  limit: it reads the window's record, `/etc/server-tools/network-window`. With no record, or a closed window, it says what it always said.
  Written by Miao through `lmt-code` (task 105, one round).
- 19 December 2026: `server-setup accept` is new: a new machine looked over beside what is expected of it, over ssh or with `--here` at the machine.
  `server-setup network open` and `network status` are new: the set-up window's record, and one report that shows a machine's network is closed.
  Written by Miao through `lmt-code` (tasks 96 to 99, 103, 104 and 106); tried on a throwaway Ubuntu machine and on virtual Miao.
- 19 December 2026: `server-setup stick fill` and `stick check` are new: these tools, the expected values and the burn-in's packages on a USB drive,
  with a list of sums, for a machine with no network. Written by Miao through `lmt-code` (tasks 107 and 108).
- 19 December 2026: `accept --burn-in --programs FOLDER` passes over the `._NAME.deb` files macOS leaves beside packages on an exFAT drive; before, one
  of them stopped it.
- 19 December 2026: the memory part of `accept --burn-in` runs from a read-only drive too: `stress-ng` is given the machine's own temporary folder. Before,
  it failed at once there (`temp-path '.' must be readable and writeable`).
- 19 December 2026: `accept --burn-in card` and `all` stop the card's load when the card comes within 5 degrees of its own limit, or no longer answers; the line with its
  temperature says the limit too. Not yet seen to happen on a real card: 69 C was the most on a rented server, whose limit is 85 C.
- 19 December 2026: `server-setup read-only on`, `status` and `off` are new: the system disk read-only at every start, under a layer in memory. Begun by Miao through `lmt-code`
  (tasks 109 and 110), the first finished by hand; tried across restarts on a throwaway Ubuntu 26.04 machine.
- 19 December 2026: `server-setup network off` is refused (238) while the system disk is read-only: what keeps the network closed would be gone at the next start.
- 19 December 2026: `server-setup log-folders` is new: it keeps the command log (auditd's) and the journal (tlog's recordings) on `/data/work`, so that they last through a restart under the read-only root. Run it after `log on` and before `read-only on`. Tried on Lima: it found that auditd gave up at the start where the disk is mounted late, and that the boot's journal stayed in memory where systemd flushed it before the mount; both are mended by its drop-ins (README, "log-folders"). `/data/work` must be in `/etc/fstab`.
- 19 December 2026: `server-setup log-folders status --here` is new (read-only; 251 when the log is not kept as it should be). The exposure read of `accept` and `network status` now finds the logins by key by the program that logs them (`sshd` or `sshd-session`): on Ubuntu 26.04 each ssh connection is a unit of its own and the old read found none, so a box with ssh passwords on was never judged a fault.

## Contributing

Dev tools (pytest, pytest-cov, ruff, pylint, radon, vulture) go in a `.venv/` here:
`python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`.
