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
**`ning-server`** does the same for a server on Nebius (Ning), through Nebius's own command-line tool `nebius`; a stop
is always asked of Nebius, never made by shutting the machine down from inside (see "ning-server").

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

The sixteenth is **`server-hours`**, run on the Mac: how many hours a rented server was up, what its card did in them (jobs running, their services
loading, idle), and what each cost, by day, by project and by service. It asks the server one question and reads only.

The seventeenth is **`work-backup`**, run on the machine itself, once a month: it copies the machine's ordinary work onto an encrypted drive, reads back what it wrote, and never copies anything private.

The eighteenth is **`which-drive`**, run on the Mac or on Linux before a drive is erased: what each external drive that is plugged in is, by its serial number and a list of your drives, and whether it
may be erased. It only reads.

The nineteenth is **`card-try`**, run on the Mac: a commit tried on a server's card with nothing installed: its files in a scratch folder there, one command as a card job, what it said and made brought home, and the folder taken away.

## Requirements

- On the server: `python3` 3.9 or later (any Linux or macOS server has one), and a folder `card`
  may write in. Nothing else is installed. For `after-job`, also `tar`, `tail`, `who` and, with
  `--tmux`, `tmux`, which any Linux server has. For `server-copy`, `tar` and `python3`.
- On the Mac, for `after-job`, `server-card`, `server-run` and `server-copy`: `ssh` and `tar`, which macOS has. On the server, for `--card-job` or
  `--stop`: `card` from server-tools 3959c15 or later (the first with `status --json`).
- On the Mac, for `vmiao-server`: the AWS command-line tool (`brew install awscli`), an AWS key that
  may describe, start and stop the one instance, and a secret set holding it (see "vmiao-server").
- On the Mac, for `ning-server`: Nebius's command-line tool (`brew install --cask nebius`), a service account's key
  that may look at, start and stop the one machine, and a secret set holding it (see "ning-server").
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

On the Mac, the tools that reach a server (`server-card`, `card-try`, `card-pause`, `after-job`, `server-run`, `server-copy`,
`server-up`, `server-hours`, `card-view`, `vmiao-server`, `ning-server`), and `server-settings`, which checks it, read one settings file (see "The settings file" under after-job). They look for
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
card [--dir DIR] run --who NAME --name TEXT --limit DURATION [--stoppable] [--idle-check COMMAND] [--give-way DURATION] [--shares SERVICE] [--no-wait] [--no-output] [--dry-run] -- COMMAND [ARG ...]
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
you write, and `state.json`, `lock`, `usage.log` and `output/`, which `card` keeps (a link or a pipe in the place of one of its files is refused, 120: take it away, and card makes its own). `card.conf` has `KEY=value` lines;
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
# yes needs card to run as root. user does the same when card runs as an ordinary user (the account miao): the scope
# is in that user's own user manager (systemd-run --user --scope), which needs linger on: loginctl enable-linger USER, as root.
SCOPE=yes
# Optional: a command listing the processes that use the card, one a line, named by card free when memory is still in use.
HOLDERS=nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader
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
job's end (it remembers the last 50). Ctrl-C, Ctrl-\ and SIGTERM still stop the job (exit 124); Ctrl-Z does nothing to `card`.

**`card run` stays with its job** (27 December 2026). If the queue's disk is full, the output is kept no further, which is said once, and the job goes on. If the queue cannot be looked at for a while (`state.json` cannot be read), that is said once too, and the job goes on with its limit. Limits, the time a job has to stop and a
service's WAIT count the time that goes by, whoever sets the machine's clock meanwhile.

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
- `--give-way DURATION`: for work that can wait for everybody else's. The job starts only when no job **without** this flag runs, waits, or has ended within that time (`15m`; at most `24h`), so that it does not
  slip in between another project's jobs and unload the models they share. While it waits, card says why: `it gives way, and job 5 waits`, or `it gives way until 14:00Z, as job 7 ended at 13:45Z`. A long job that only
  waits for the long-jobs window is not waited for. Jobs with the flag keep card's usual order among themselves. It decides only when the job **starts**: once it runs, it is not stopped for another job.
- **A short job for the service that is loaded goes first** (model-bench-tools' Request 60): where the short job whose turn it is would stop a service that is loaded (one it neither `--uses` nor `--keeps`), while nothing runs, card takes before it the next short job whose services (`--uses`) are all loaded, and some of them that one would stop, and whose own start would stop nothing that the first uses. While jobs run, nothing passes: a job that could join them is never held for one that needs the card alone, and no sharer starts past a job that cannot share. So three one-second jobs on one model are not split by another project's job, with the model thrown out and loaded again between them. **No other job starts before the one passed over once three have, nor five minutes after it first gave way** (counted on it from its own first look, so a job that never starts cannot hold it); it then waits at most for the end of the last that started. Only projects' short jobs pass, or are passed over: the owner's, those put back, long ones and those with `--give-way` keep their place, and among jobs of one service the order stays. `card status` says it on the job's line, and its `--json` in `passed_over` (null where nothing is to be said): `job 7 goes first, as it uses qwen, which is loaded, and this job would stop it: passed over 1 time since 14:02Z, no other job starts before it after 2 more, nor after 14:07Z`, and afterwards `passed over 3 times since 14:02Z (jobs 7, 8 and 9), for the loaded qwen`; the job keeps `passed` (`times`, `since`, `by`, the jobs that went first, and `for`, the services). With nothing loaded it is first come, first served, as before; a first job with no `--uses` would stop what is loaded, so it can be passed over.
- `--shares SERVICE`: the job uses this one service, and may run **beside other jobs that share it**, as many at once as the service's file allows: "Several jobs at once on one service", below.
- `--idle-check COMMAND`, with `--stoppable`: for a job that holds the card while what it serves may be doing nothing (a chat model
  waiting for the next message). COMMAND is one argument, a program and its arguments as you would type them
  (`--idle-check "llama-swap-job idle q27-fp8"`); card splits it into words and runs it **with no shell**, so nothing in it is
  expanded. It must exit 0 when the job is idle and anything else when it is not or cannot tell. card runs it only while the job
  runs **and another job waits that could start** if this one were not running (the queue's order, a reservation and the long-jobs
  window decide that as always), at each look of its own, giving it 10 seconds. A job that can start beside those that run
  (`--shares`) ends nobody, and card looks once more when the check has said idle. When it says idle, the job is stopped as for a
  reservation and **ended, not put back**: `job 4 was idle and job 5 waits: it was stopped, and is not put back.`, exit 135; what it
  served starts it again when it is next wanted. A check that cannot be run, or does not end in time, counts as not idle, and card
  says so once. A job is never stopped on a doubt, and never while nobody waits. What "idle" means is the check's own business:
  card looks at nothing of the job's.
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

#### Several jobs at once on one service: --shares

One job at a time has the card. The exception is by consent: a service that can answer several at once says so in its file, with `SHARE=N` (how many jobs at once), and each job says so for itself, with `--shares SERVICE`:

```
$ ./card run --who film --name part --limit 5m --shares flash --dry-run -- ./job.sh
card: would queue job 1 for film: ./job.sh (limit 5m, cannot be stopped; shares flash (at most 3 at once)); nothing ahead of it.
```

- **When a job starts beside others:** when every job that runs shares the same service, fewer than N run, none of them is still getting the service ready, no reservation waits for one of them to end, and the job is the next in card's usual order. A job that shares nothing, or another service, has the card alone, as ever; and while it is the next in order, no sharer starts past it, so it gets its turn. What `card run` says then:

```
card: job 4 "four" (lab) is queued.
card: job 4 waits: flash is shared by 3 jobs, the most that its file allows (SHARE=3).
card: job 4 shares flash with jobs 2 and 3.
card: job 4 starts: ./job.sh four 8
```

- `--shares flash` counts as `--uses flash` (both may be given); `--uses` of another service beside it is refused (exit 2). `--keeps`, `--stoppable`, `--give-way` and `--no-wait` may be given with it. A job that gives way joins only others that give way; a job without `--give-way` may join it.
- **A job that joins others starts nothing and stops nothing.** If the service does not answer it (asked three times, 5 seconds apart), it is not started again under those who use it: `card: job 4: flash does not answer, and jobs 2 and 3 share it: it was not started again: the job is not run.`, exit 130.
- **Refused at once, also in a dry run (exit 121):** a service whose file has no `SHARE=`; and card.conf without `SCOPE` (unless the service has a `SANDBOX`), since the service would then end with the job that started it, under the others.
- **A reservation** stops every sharer of another name that can be stopped, and waits for the rest; `reserve --after-current` waits for them all. While the card is reserved for a name, that name's own jobs may share. By day (the long-jobs window) long sharers give way to a short job: none if it can join them, one if one place is enough, all if it needs the card alone.
- What they share is the model's memory and its speed: each gets less of it. A job's own time in `card usage` is counted whole, so the names together may come to more than the clock; `server-hours` counts each moment once, in equal parts.

### card status

Reads only. With `--json`, the same facts as one JSON object for programs: `reservation` (or null),
`running` (or null), `waiting` (in turn order) and `ended` (the last ten); and `short`, card.conf's SHORT in seconds
as the file has it now, with a `short` on the running job and each waiting one, true when card counts it as short
(its size, or its limit if it has none, at most SHORT). Each job, the ended ones too, has `user`, the login name `card run` ran
under; `who` stays the project it was run for. A job queued by a card older than this has no `user`.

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
who, from, to, and for a job its name, the services it uses and when card took it off the queue. A job that is stopped and put back in the queue (for a reservation, or for a short job by day) adds a
line for each time it ran; its times are added, and it is counted once. `usage [--since YYYY-MM-DD] [--json]` sums the finished use by name, to share the
server's cost; a job run during its own project's reservation counts under both. Reads only.
A job whose `card run` was killed, or that ran when the machine crashed, has no known end: its line has `"lost": true`, its `to` is only when card noticed, and `usage` names it and counts none of its time
(`Not counted, as its end is not known: job 5 (film)`; `--json`: `lost`, a list).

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
after the job has ended. A job that kept no output says so on stderr (`card: job 3 kept no output.`), and exits 0; a job that is not there is refused (125, as `wait` refuses it). A kept output that cannot be read (it belongs to another user, say) is one line on stderr, nothing on stdout, and exit 131:
`card: cannot read job 3's kept output, /data/card/output/3.log (permission denied): run card as the queue's owner, or ask its owner`; `wait JOB --output` says the same and exits 131 too, where `wait JOB`
alone still says how the job ended, with its code. It writes and changes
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
empty**: nothing running or waiting, no reservation, none waiting to reserve, and no `card hold` that stands (`status`
names the hold that the stop waits for; at most until the plan's own time). A job anyone queues
meanwhile keeps the card busy, so nobody's work is cut off. `card` looks at every change of its
state, and, while the stop is planned, once a minute by itself (a small helper that `stop-after` starts, so that the stop comes
too when a reservation runs out and nobody uses `card` any more; `status` says if it is gone), and runs `SHUTDOWN` from `card.conf` once (the delay is the command's own: `shutdown -h
+10` gives ten minutes). The plan lapses after `--within` (default 12h, at most 24h). One plan at a
time; JOB must be waiting or running. Where a hold or a reservation stands, `stop-after`, its `--dry-run` and `status` name it, and say so if it ends after the plan's time, as the stop will not come then: `card: It waits for the end of hold 1
(film, until 13:00Z) too. Hold 1 ends after this plan's time: the server will not stop unless film ends it sooner.` `status` shows the plan.

`cancel-stop` ends the plan, and if `SHUTDOWN` has already run, calls it off with `SHUTDOWN_CANCEL`; if that fails (126) the plan stays, as the server may still stop. Where `SHUTDOWN` *may* have run (it failed, or the plan's job is over), it
runs `SHUTDOWN_CANCEL` too, and the plan is gone in any case; if it could not be called off, it says so: make sure with `shutdown -c`.

**A stop that did not come is told, not forgotten,** as a rented server costs money while it runs:

- **`SHUTDOWN` failed:** the plan stays, and it is tried again each minute until the plan's time: `Server stop: FAILED at 23:01Z (SHUTDOWN exit 1), after job 5 (lab): the server is still running. It is tried again until 06:43Z.`
- **The plan's time passed:** `Server stop: LAPSED at ...`, or `Server stop: FAILED (...): given up at ...`, `and the server runs on.`
- **The machine was started again:** a plan of before does not stop the server under whoever uses it now: `Server stop: OVER, ...: the machine has started again since, so it will not come.`
- **`SHUTDOWN` ran, and an hour later the machine is still up** (somebody typed `shutdown -c`, say): `Server stop: asked of the server at 18:43Z on 25 December, after job 1 (lab), and it did not come: the server runs on.` Jobs are taken again. So
  the delay in `SHUTDOWN` must be shorter than an hour.

`status` says the last three until the next `stop-after` or `cancel-stop`. With `--json` the plan is `stop_after` (with `failed`: `at` and `why`, once it has failed), and one that is over is `stop_over`, with `how` (`lapsed`, `restarted`, `did not come`, or `failed: ...`) and `ended`; both are null
if there is nothing to tell.

**Once `SHUTDOWN` is begun,** `run` refuses new jobs (121), as they would be cut off some minutes later, and `reserve` and `hold` say `the server is being stopped, asked at ...: sudo /data/work/server-tools/releases/ID/card --dir FOLDER cancel-stop calls it off`.

The helper has a systemd scope of its own on a queue of root's, or with `SCOPE=user`; so a stop that is planned from inside a `server-job` outlives that job. Elsewhere it ends with the job's unit: `stop-after` says so when it is typed there, and `status` says it once it is gone.

**Whom `card` works as when root calls it.** On a queue whose folder is an account's (`miao`'s), `card` becomes that account before it reads anything of it, and stays it: root would otherwise run what the account's `card.conf` names, and delete what its `state.json` names. So `status`, `reserve`, `stop-after`
and the rest do for root what they do for that account. Only `run` refuses (134): start a job as the account yourself. `install-release` is root's own work, and stays so; only its look for a `card hold` is made by a process of the queue's account. Root stays root only on a queue that is its own alone, with the files that `card` keeps there and each folder above it; else `card` refuses (134) and says why. As root, `card` works out once which folder a link leads to, and uses that one.

**The stop is noted first, and asked for then:** `card` writes that it is being asked for (`asking` in `stop_after`), lets its lock go, runs `SHUTDOWN` and notes how that ended, so nobody waits for the lock meanwhile. On a full disk, where it cannot be noted, only the plan's helper asks, which stays and remembers it. `cancel-stop` waits for a `SHUTDOWN` that runs, and calls it off after. Where the plan is gone but the server may still stop, it says so and ends with 138.

**Whom `SHUTDOWN` and `SHUTDOWN_CANCEL` run as:** as `card` itself, so as the account whose queue it is; `stop-after` says so when root planned the stop. That account must be allowed to stop the server, for instance with `SHUTDOWN=sudo -n shutdown -h +10`, `SHUTDOWN_CANCEL=sudo -n shutdown -c` and a rule of root's in `/etc/sudoers.d` (checked with `visudo -c`):

```
miao ALL=(root) NOPASSWD: /usr/sbin/shutdown -h +10, /usr/sbin/shutdown -c
```

Each has a minute. A `SHUTDOWN` that did not end by then is ended, and counts as asked, as it may have worked: if the server is still up an hour later, `status` says that the stop did not come. What it leaves behind in the background goes on.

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
card: the planned server stop after job 1 is cancelled, and SHUTDOWN_CANCEL ran, as the server had been asked to stop: look that it stays up.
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

**`STOP` ends with 0 where there is nothing to stop,** as when the service has died or was stopped by hand (for tmux, for example: `sh -c "tmux -S FILE kill-session -t NAME 2>/dev/null || ! tmux -S FILE has-session -t NAME 2>/dev/null"`).
`card` runs it for each service on its record, whether that still lives or not, and takes any other exit for a service that could not be stopped: then a job is refused, and a private drive stays open at `cleanroom close`.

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

- `SHARE` (25 December 2026): how many jobs may use the service at once, a whole number from 1 (`SHARE=7`), for jobs that ask for it with `card run --shares`; without it, one job at a time. Take it from what the program serves at once, less any place kept for others. **A card from before this line cannot read a file that has it: the whole service is unusable there.** Put it in only once the new release is on that server, and take it out before going back to an older one.
- `ONLY_WHERE` (23 December 2026; model-manager-tools' Request 52): a whole path (it begins with `/`). **The service is offered only on a machine where something is at
  that path**: a folder, a file, or a link that leads to one. It is for one set of service files that goes to several machines, when what a service needs (a model's folder)
  is on some and not on others. The path is taken as text (spaces are kept; nothing in it is expanded, and it is never given to a shell) and asked of the file system afresh
  at every call, so a model copied in later is offered with no other change. Where the path is there the service is as any other; `services` shows `only where: PATH` and
  `--json` has `only_where` (only for a service whose file has the line). **Where it is not there:** `services` leaves the service out of its list and names it apart, after
  the files that cannot be used (`NAME: not offered on this machine: PATH is not there`), and that is no fault: no exit 129 for it. `--json` names it in a third list,
  `not_offered` (`name` and `why`), which is always there, empty when every service is offered. `services --check NAME`, `run --uses NAME` and `run --keeps NAME` refuse
  with that reason and **exit 136**, before anything is queued, stopped or started; a path that goes after a job was queued refuses the job at its start (130). A service
  that is already loaded when its path goes is still card's: it is counted as loaded and stopped by its STOP as any other. A value that does not begin with `/` makes the
  file unusable (129), as any bad line does. An older card does not know the line and calls a file that has it unusable: put the line in a file only where every machine's
  card is this version or later.

```
$ ./card services
chat (model-manager-tools), needs 60G
  start: sh -c 'echo starting'
  stop: /bin/echo stopping
  health: /bin/echo ok
  endpoint: http://127.0.0.1:8000/v1/chat/completions
  model: example/chat-model
  context: 131072 tokens
big: not offered on this machine: /private/tmp/try/store/big-model is not there
$ ./card services --check big
card: service big: not offered on this machine: /private/tmp/try/store/big-model is not there
$ ./card run --who ana --name try --limit 1m --uses big -- true
card: --uses big: service big is not offered on this machine: /private/tmp/try/store/big-model is not there
$ mkdir /private/tmp/try/store/big-model
$ ./card services --check big
card: service big: the file is right, and its programs are there (sh, /bin/echo, /bin/echo).
```

(Run on a Mac on 23 December 2026 in an invented folder, whose long path is cut to `/private/tmp/try` here; the first `services` exits 0, the two refusals 136.)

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
{"services": [{"name": "chat", "start": ["sh", "-c", "echo starting"], "stop": ["/bin/echo", "stopping"], "health": ["/bin/echo", "ok"], "maintainer": "model-manager-tools", "needs": "60G", "wait": 600, "endpoint": "http://127.0.0.1:8000/v1/chat/completions", "model": "example/chat-model", "context": 131072}], "unusable": [], "not_offered": [], "loaded": null}
```

Before a job runs, `card run` stops the loaded services the job neither uses nor keeps, and starts those
it uses that do not answer (see "card run"). Because `START` and `STOP`
will run as `card`'s own user, a file anyone else could change is never used: the folder and each
file must be owned by that user **or by root** (21 December 2026: a release's `services/` folder, which root owns so that the service account cannot change its own code, can be the folder; a third user's is never used) and not writable by group or others, and each file must be a plain
file, not a link. NAME is letters, digits, `.`, `_` and `-`, starting with a letter or digit; other
files in the folder are passed over.

`services` lists each service in name order, then each file that cannot be used, with why, and
exits 129 if there is one, then each service not offered on this machine (`ONLY_WHERE`, above), which is no fault;
`--json` gives the same as `{"services": [...], "unusable": [{"name", "why"}], "not_offered": [{"name",
"why"}], "loaded": ...}`. `services --check NAME` reads that one file the same way and looks whether each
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

**A service card started is in a scope of its own with `SCOPE=`** (`yes` when card runs as root; `user` when it runs as an ordinary user,
such as the service account `miao`). Without it, a service's START runs inside whatever started `card run`: a `server-job` unit, an ssh
session. When that ends, the service ends with it, although another job may be using it. With `SCOPE=user`, START runs as
`env XDG_RUNTIME_DIR=/run/user/UID systemd-run --user --scope --quiet --collect --unit=card-service-NAME -- START...`, in the user's own
user manager, and only the service's STOP ends it. The user manager runs only while linger is on for the user (`loginctl enable-linger miao`,
as root; it survives a restart). Without linger, card refuses the job and starts nothing (exit 130):

```
card: job 10: SCOPE=user in card.conf cannot start standin-a: miao's user manager is not running (/run/user/999 is missing): turn linger on for miao as root (sudo loginctl enable-linger miao), or take SCOPE out of card.conf: the job is not run.
```

**A service that has gone is taken off card's record, and one that is silent is stopped.** When a job is queued, card asks HEALTH of every service on its record of loaded
services. When a job ends, it asks the services that job used or kept. One whose HEALTH fails twice, 2 seconds apart, and ends with **3 (down)** the second time is
taken off the record, and the job's output says so. **With any other code it may be hanging, with the card's memory still held** (27 December 2026): it stays on the record, `card status` says `which does not answer` (`--json`: `"silent": true`), it counts as not loaded for the order of the queue and for sizes, and the next job that does not use it runs its STOP, and does not start while that fails. So let a HEALTH end with 3 where the service is down for certain, and a STOP with 0 where there is nothing to stop. A service that a running job is still starting is left alone when another job is
queued: it is on the record from the moment card starts it, and does not answer until it is up. Once a service is taken off, `card status`
no longer lists it, and the next job that uses it starts it again:

```
card: job 8: standin-a is gone (HEALTH says nothing answers): taken off the loaded record.
```

A HEALTH that does not end within 10 seconds counts as an answer, so a service that is only slow is kept. Those 10 seconds are spent
in the queued job's time (and at a job's end, before the card goes to the next job), so a HEALTH should answer quickly.

### card free

```
card [--dir DIR] free [--dry-run] [--reserve DURATION [--who NAME]]
```

Stops every loaded service, so that the card is empty: those on card's record, and those whose HEALTH answers though card did not start
them, each by its STOP. No job is queued. It refuses, stopping nothing, while a job runs or waits or the card is reserved (exit 121). While
it stops them the card is reserved for `card free` itself, so that no job starts meanwhile on a service that is being stopped; that ends with
it, and by itself after some minutes if it was killed. It never starts or stops the server. With `MEMORY` in card.conf it prints the memory in use before and after. If more than 500 MiB are still in
use after the stops, or a STOP failed, it says so (exit 130). With `HOLDERS` in card.conf, it then lists what holds the memory. Run on
the Mac, it is `server-card SERVER free`.

- `--dry-run`: say what would be stopped and reserved; stop nothing.
- `--reserve DURATION`: after a clean free, reserve the card for `--who NAME` (card.conf's `OWNER` if not given) for that long, as
  `card reserve` does, so that no other name's job loads a service again meanwhile. `--who` without `--reserve` is refused (exit 2).

Run while a job runs, then when it has ended (from the Lima try of 22 December 2026, the service account `miao`):

```
$ card free
card: the card is not free: job 12 (film) is running: nothing was stopped.
$ card free --dry-run --reserve 30m --who film
card: would stop standin-a.
card: would reserve the card for film for 30m.
$ card free --reserve 30m --who film
card: stopped standin-a.
card: the card is free: stopped standin-a.
card: reserved for film until 14:16Z. Nothing is running.
```

With nothing loaded it says `card: nothing is loaded: the card is free.` (exit 0); with `MEMORY` in card.conf only if at most 500 MiB are in use, else it says who holds it (130). With no `SERVICES` line in card.conf it refuses (121):
card knows no service.

### card hold

```
card [--dir DIR] hold --who NAME --for DURATION "WHAT IS BEING DONE"
card [--dir DIR] hold --renew N --for DURATION --who NAME
card [--dir DIR] hold --end N --who NAME
```

Says that a piece of work is being done on this server, though the card may be empty just now: a film between two of its pictures, a measurement. **It reserves nothing:** jobs run as usual. `status` shows it, and an install
stops at it: `server-card install` (144) and `card install-release` (132) refuse while one stands, unless `--although-held NAME` is given. **A stop of the server heeds it too:** `after-job --stop` (126) and `stop --unattended` (181) refuse and name it, a planned stop (`stop-after`) waits for its end, and `stop` by hand names it in the dialog. So end it when the work is done: a forgotten one keeps a rented server up, and paid for, until its time. **Everybody who reads the status sees the words, so no client's name and nothing private.**

- `--for`: at most 24h. It ends by itself then, whatever became of whoever wrote it; `--renew` gives it a new time, counted from now; `--end` ends it.
- Several may stand at once, each with a number that is never used again. Another name's cannot be ended or renewed (121), nor one that is over (121).
- WHAT is 1 to 200 characters, put on one line; it is shown, never run.
- **An install that cannot tell whether one stands is refused too,** saying why: card's state there cannot be read, `card status` failed, or its answer makes no sense. `--although-held NAME` goes on, and says so. It goes on by itself, saying so, only where nothing can stand: no card on the server yet (the program is not found, and card's folder there holds no `state.json`: where one is there, card has worked, and what is missing may be its `python3` or the path in your settings), or one older than holds; for `card install-release`, where nobody named card's folder and there is none in the usual place. A lost connection stops `server-card install` at once (143).
- **`--although-held NAME` is for a person who has looked and asked, never on one's own judgement:** NAME is who said yes, whoever the hold belongs to or the server's owner. It cannot be checked, so it is kept: before anything is sent or changed, a line goes into `PROJECTS/server-tools/although-held.log` on that machine: when, which release, who said yes, and beside which hold (`2026-12-25T15:00:00Z film-director 1a2b3c4d5e6f: film said yes: hold 1, film, since 08:00Z until 16:00Z: the third film`). If the line cannot be written, nothing is installed. Nothing is kept in a dry run, or where no hold stands.

```
$ card hold --who film --for 8h "the third film"
card: hold 1: film until 16:00Z: the third film. It reserves nothing: jobs run as usual. It ends by itself then; sooner with: sudo /data/work/server-tools/current/card --dir /data/card-queue hold --end 1 --who film
$ card status
Work going on: hold 1, film, since 08:00Z until 16:00Z: the third film
Reserved: no.
$ card hold --end 1 --who film
card: hold 1 (film: the third film) is ended.
```

In `status --json` the list is `holds`, always there: a card that is older has none.

### card install-release

```
card install-release FILE [--projects FOLDER] [--allow-older] [--dry-run] [--onto-the-open-pretend-drive]
card install-release --back NAME [--projects FOLDER] [--dry-run] [--onto-the-open-pretend-drive]
```

On the box, by hand, as the user who owns `/data/work` (root): puts a release file from the stick in `FOLDER/NAME/releases/ID` and
switches `FOLDER/NAME/current` to it by one rename. The stick may be mounted read only: the file is read and never changed.
**No card folder and no `card.conf` are needed.** FOLDER is the projects folder: `--projects`, else the one card is installed in
(`PROJECTS/server-tools/releases/ID`; from a checkout it is refused, 2: give `--projects`). With the read-only root on, only
`/data/work` is written, so it works with no maintenance start.

**As root it takes no file that another account than root could change** (132; 26 December 2026): the file's sum lies in the file itself, so it proves a whole copy, not whose it is. What was looked at is what is read: where the path leads through a link, the file behind it, and no other that the link is turned to meanwhile; a file that is not there is refused with the same code. A stick that root mounted read-only is right; from a login's home, copy it first: `sudo cp FILE /root/`.

It checks the file whole first (the header, the size, the SHA-256, the project's name, and that no member of the tar is an absolute
path, has `..` or is a link out of the release): a file damaged or cut short is refused (132) and **nothing is changed**. It
unpacks into `releases/ID.partial` and renames it whole, and only then switches `current`, so a stick pulled out half-way leaves
`current` as it was (a `.partial` left is cleared at the next run). Files keep their execute bits and lose write for group and others;
`INSTALLED` holds `NAME ID`, the time of the install and `made: TIME`. **Nothing old is deleted, and a program running keeps the
code it started with.** Whether it must be stopped before `current` is switched is each project's to say.

- **While a private drive is open it is refused** (132; `--back` and `--dry-run` too), and says which drive: the release would land on the drive, not on the machine, and would hide every later one whenever that drive is open. Close the drive first. `--onto-the-open-pretend-drive` installs it all the same: **for a test with a pretend drive only, never on a machine with a client's drive in it.**
- The same release again: `card: nothing to do: NAME ID is the current release already.`, exit 0, nothing changed. Made by root it is refused (132) if a file of that release could be changed by another account.
- A release's folders and files have their own rights (755; 644 for a file that is not run), whatever the umask of whoever installs it.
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

**A file naming several servers may name a default** (22 December 2026), one more `[project]` line:

```
[project]
log = server-log
known_hosts = known_hosts
default = gex
```

The server a command uses is the one `--server` names; else the only one in the file; else the default; else it
refuses and asks for `--server`, listing the servers. The default must name a `[server NAME]` of the same file, or
the file is refused: `[project] default 'desk' names no server in this file (it has: gex, lab)`. It is used by
vmiao-server, card-pause, card-view, server-card, server-copy, server-job, server-setup and server-up; `server-run`
always names its server, and `server-settings check` checks every server unless one is named.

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
   running or waiting, no reservation and no `card hold`, and nobody is logged in (`who`) but `--ignore-user`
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
| 124 | the job did not end as expected, or card or tmux did not answer, or a private drive was opened on the server meanwhile; nothing stopped |
| 125 | a copy failed; nothing stopped |
| 126 | not safe to stop (a card job, a reservation, a card hold, someone logged in); nothing stopped |
| 127 | the stop or state command failed or could not start |
| 130 | interrupted (Ctrl-C); nothing stopped |

## server-card

```
server-card [--settings FILE] [--server NAME] [--run-as USER] VERB [card's own arguments for VERB]
```

Run on the Mac, so a project takes and releases the card on a server without writing ssh. VERB is
one of `card`'s own: `status`, `reserve`, `release`, `run`, `wait`, `log`, `usage`, `stop`, `services`, `cancel-stop`, `window` and `free` (or `install` and `bundle`, server-card's own: below); its arguments are
passed to `card` on the server exactly as given, and `card`'s output and exit code come back.

**`--run-as USER`** (21 December 2026; qiang's ask at Squirrel's word, bernstein's mail of 22:16Z; written by Miao, task 181): card is run on the server as that user, as `sudo -n -u USER -- CARD ARGUMENTS` (card itself, with no `sh -c`: on Miao the sudoers rule names card alone), so the job card starts, its output and its files are USER's, not the login's. It is needed because `card run` called by root against a queue that `miao` owns is refused (exit 134). Given before the verb; a name that is not 1 to 31 of a-z, 0-9, _ and -, beginning with a letter, is refused before any connection (exit 2), and so is `--run-as` with `install` or `bundle`. Without it nothing changes. `server-card` now also refuses a shortened flag (exit 2).

```
server-card reserve 2h --who film-director --wait
server-card run --who film-director --name "scene 3" --limit 45m -- make-video --scene 3
server-card release --who film-director --free
server-card status
server-card usage --since 2026-12-01
server-card wait 7 --output
server-card log 7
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

It never starts or stops a server. A server it cannot reach is exit 143, and ssh's own line says why.

**When the connection is lost** (24 December 2026; film-director's Request 17): a job goes on at the server whatever becomes of the connection, and `run` and `wait` go on waiting for it. A dead
link is noticed after a minute; then `server-card` tries again after 5, 10, 20 and then every 30 seconds, says so, and once the server answers waits for the same job over the new connection. Its
exit code is the job's own, as if nothing had happened:

```
card: job 417 (film) is queued.
Read from remote host 203.0.113.7: Connection reset by peer
server-card: job 417 goes on at gex: when it has ended, its whole output follows, from its beginning.
server-card: the connection to gex was lost: trying again in 5s.
server-card: connected to gex again, after 5s.
```

(From the test suite's invented server.) What the job printed before the cut is then seen twice, and nothing is lost. After 30 minutes without a connection it gives up with exit 143 and says how to collect the job; time the
Mac slept is not counted as more than 2 minutes. From the second try on it says that a Mac on a new network may be kept out by the server's firewall: once that is mended it goes on by itself. If the connection was lost before card had said the job's
number, `run` ends at once with 143, for the job may or may not be queued: look at `server-card status` before you run it again. The other verbs are asked once.

A `run` ended on the Mac with Ctrl-C is not stopped on the server: the job goes on to its end there. `server-card wait N --output` gives its
code and output when it has ended, and `server-card stop N` stops it on purpose. The job's number is
in `card`'s first line, `card: job N (NAME) is queued.`

| Code | Meaning |
|---|---|
| card's own | whatever `card` on the server returned (see its table below) |
| 2 | bad arguments, or a verb `card` does not have |
| 140 | the settings file is missing or wrong, names no `card` for the server (or, for `install`, no `projects` folder), or names several servers and `--server` names none |
| 141 | the server is refused: not in the settings file, or not in known_hosts |
| 142 | the server's key cannot be read |
| 143 | the server cannot be reached (it may be stopped), or not for half an hour after `run` or `wait` lost it |
| 144 | `install`, `bundle`: it could not be done (no commit, changes not committed, git failing, or the copy failing on the server: the message says which) |
| 223 | a private drive is open on the server, or was since its last start, or that cannot be told: nothing is shown or done beside one (see "server-card") |

**Never beside a private drive** (27 December 2026). While `cleanroom` has one open, closes one or backs one up, and after that until the server's next start, card's folder, the jobs' logs and the projects' folders may be the drive's. So **every call from the Mac to a server asks for `cleanroom`'s marks first,** in the same command, and does nothing where there is one, with the line `a private drive (/run/miao/open is there, or cannot be looked at): nothing is done beside it`. Three need not ask, as they show nothing and change nothing of it:
`server-up`, the plain look whether a server answers, and `server-setup block keep` (it only keeps a block that is on, which would else end in the midst of the session). `server-run` leaves the question out only with `--beside-a-drive` (see "server-run"). **`server-run`, `server-card`, `card-pause`, `server-job`, `server-hours`, `server-copy` and `card-try`** end with 223. The others say it in their own way: every verb of `server-setup` that goes to a server as a read or a change that failed, with that verb's own code; `card-view` on its page;
`after-job` ends with 124 (`--copy`: 125) and stops no server, `server-card install` with 144, and `vmiao-server` and `ning-server` show it in the place of what card says. While such a command runs, a shell of it stands in `/data/work` on the server, so that `cleanroom open` sees it (a `card-view` left running does so at each look: an `open` typed in that moment may refuse and name a `sh`; type it again).
**An older checkout does not ask, and nothing on the server can stop it:** every checkout of these tools on a Mac, and the release on the server, must be of 27 December 2026 or later.

### server-card install

```
server-card [--settings FILE] [--server NAME] install [--commit REF] [--sudo] [--although-held NAME] [--dry-run]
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

**An install made by root goes only into folders that are root's alone** (25 December 2026): with `--sudo`, or where the settings' user is root, `PROJECTS`, `PROJECTS/WHO` and its `releases/` must belong to root, with no write permission for others or for a group but root's. Whoever can change one of them can put another release in the place of the one
installed, and what root or another person then runs from there is theirs. Else it is refused (144) before anything is sent, `--dry-run` too, with whose the folder is and the two lines that put it right: look first at what lies in `releases/`. Subfolders in which a project's programs write may be their account's. An account that installs in its own folder, without `--sudo`, is not
held to this. `card install-release` keeps the same rule on its machine (132).
**And only a release that is root's alone is switched to** (25 December 2026): what an account put in a release stays its own after the folder was given to root. So root links no such file into the new release (it is sent), and refuses a release that is there already, or that `--back` would go back to, if anything in it is another account's or may be written by others: it names the first and says how to take that release out of the way.
**Whole, and on the disk:** the server counts the bytes that came before it unpacks them (`the release did not arrive whole`: nothing is changed, send it again), and writes all out to the disk before the release gets its name, before `current` is switched, and once more before it is said. If only the last of these fails, it says that `current` points to the new release and that a power cut may undo it (144). A connection lost during the install itself is 143 with `it is not known whether current was switched`: `--dry-run` says where it points, and the same
install can be made again.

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
(`card`, `server-job`, `server-boot`, `server-setup`, `leak-check`, `cleanroom`, `work-backup`, `which-drive`, `servertools/`, from this checkout; changes not committed there refuse it, as `install` does);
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

## card-try

```
card-try [--settings FILE] [--server NAME] [--run-as USER] --who WHO --name TEXT --limit TIME --out FOLDER [--expect TIME] [--uses SERVICE]... [--join]
         [--only PATH]... [--with FILE]... [--keep PATTERN]... [--dry-run] COMMIT -- COMMAND [ARG...]
```

Tries a commit on a server's card with **nothing installed**, in one command that keeps what it saw (model-manager-tools' Request 78). Run it on the Mac, from the top folder of the checkout whose commit it is:

```
card-try --server gex --run-as miao --who film --name "release trial" --limit 10m --expect 3m --uses qwen --only film --only trials --keep '*.png' --keep out --out ../tries HEAD -- ./trials/run.sh
```

1. It looks at the commit and at the server, and refuses what stands against the try (below), before anything is sent.
2. The commit's files, as git has them (a change that is not committed is not sent, and it says how many there are), go packed to a new folder there, `PROJECTS/WHO/card-try-COMMIT`. `--only PATH`: only this file or folder of the commit, again for more: a whole checkout can be slow to send. `--with FILE`: a file of your own too,
   to the top of that folder; never in the place of one of the commit's.
3. COMMAND runs in it as **one stoppable job of card's**, with `--who`, `--name`, `--limit`, `--expect` and `--uses` as `card run` takes them; card's own lines say its number and what it waits for; its command there reads `sh FOLDER/begin COMMAND`, which tells it from any other try's. A stoppable job that gives way to a reservation is put back and begins again, in the same folder. The output comes as it is
   said, and a lost connection is waited out, as with `server-card run`.
4. **Then what it saw comes home,** also when it failed, was stopped or met its limit: to a new folder `COMMIT-TIME` in `--out`, with `output.log` (the whole output, with card's lines) and, under `files/`, every file that a `--keep` asks for. `*` stands for anything, a `/` too; a folder's name for all below it. No link is
   followed: one that fits is named and not brought, as is a pipe or a socket. At most 100 MB come home in all; of more, nothing does (226).
5. Only then is the folder there taken away.
6. It ends with COMMAND's own exit code, and the last line says so.

**One rule for all that goes wrong.** After the command each step is made once: how it ended is asked, what it left is copied, the folder is taken away. Whatever fails (a file that cannot be read, a connection that is lost, an output that card does not give), nothing more is done and the folder there stays. The last line is always the same: where
it is, and three commands to type: the one that shows whether a job of it still runs, `server-copy get`, and `server-copy rm`. The exit is 226 where COMMAND's end is known, 227 where it is not.

**For invented material only:** all that is kept comes to this Mac.

**Never beside a private drive.** While `cleanroom` has one open, closes one or backs one up, and after that until the server's next start, nothing is sent (223). Each step asks that again itself, in the same command on the server, as the connection may have been away for long: if a drive was opened meanwhile, no job is queued, none of card's output is
read, nothing comes home and nothing is taken away (227, or 226 where COMMAND's end was known already). And each step stands in `/data/work` there to its end, so that `cleanroom open` sees it, names it and does not go on.

**It refuses (223, nothing sent) also** where the folder of an earlier try of the same commit is still there; where the login is root and no `--run-as` is given; and **while another project is at the card:** a job of theirs runs or waits, the card is reserved for them, a `card hold` of theirs stands, or a
job of theirs ended less than 15 minutes ago (it may be one of a chain). It says whose; `--join` queues the job all the same.

**Ctrl-C** (or a kill) while COMMAND runs ends it there, or takes its job off the queue; what there is comes home and the folder is taken away: exit 229. The stop is asked for once: where the server does not answer just then, or card refuses, the job goes on and the folder stays (227). A second Ctrl-C, or one after COMMAND's end, breaks off at once. **A closed
window** ends COMMAND, or takes its job off the queue, and no more: the folder stays (226; 227 where card did not confirm the stop), and the next try of that commit names it. Under `nohup` a closed window ends nothing. `--dry-run` looks at the commit and the server, says what would be done, and sends nothing.

It needs `python3` (3.9 or later) and `tar` there, and with `--run-as` a sudo rule that lets the login run any command as USER. It starts no service from the folder: card starts what its own settings name.

| Code | Meaning |
|---|---|
| COMMAND's own | COMMAND ended by itself |
| 2 | bad arguments; nothing was sent. (COMMAND's own 2 comes with the line `the command ended with exit 2`) |
| 220 | the settings, the commit, a file of `--with` or the folder of `--out` cannot be used; nothing was sent |
| 221 | the server is not in the settings file or not in known_hosts, or its key cannot be read |
| 222 | the server cannot be reached; nothing was sent |
| 223 | not now (above), or what stands against it cannot be told; nothing was sent |
| 224 | the files could not be sent or unpacked |
| 225 | COMMAND has no exit of its own: card did not take the job, a service of `--uses` did not start, or COMMAND was stopped, met its limit or could not start. What there was is home |
| 226 | something could not be brought home, or the folder there not taken away: the last line says where it is |
| 227 | how COMMAND ended is not known, and it may go on: the server stayed away for half an hour, say. Its folder stays; the last line says where |
| 228 | COMMAND's own exit is one of 220 to 229: the last line says which |
| 229 | stopped by hand |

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

## server-hours

```
server-hours [--settings FILE] [--server NAME] [--since YYYY-MM-DD] [--until YYYY-MM-DD] [--json]
```

Says what a rented server's hours went on: how long it was up, and in that time how long its card ran jobs, how long it loaded the services those jobs
use, and how long it did neither; each with its cost, by day, then by project and by service. It asks the server one question over the checked ssh, so
the server must be up; it starts and stops nothing, takes no turn on the card, and writes nothing, there or here.

```
$ server-hours
server-hours: gex, 2027-01-13 22:00Z to 2027-01-15 08:00Z, at 2.00 USD for each hour up (days are UTC)

day             up    USD   busy   USD  loading   USD    idle    USD
2027-01-13   2h00m   4.00  0h30m  1.00    0h00m  0.00   1h30m   3.00
2027-01-14  23h00m  46.00  3h00m  6.00    0h45m  1.50  19h15m  38.50
2027-01-15   8h00m  16.00  1h00m  2.00    0h00m  0.00   7h00m  14.00
total       33h00m  66.00  4h30m  9.00    0h45m  1.50  27h45m  55.50

project  jobs   busy  loading   USD  of the hours up
voices      2  2h30m    0h30m  6.00               9%
film        2  2h00m    0h15m  4.50               7%

services     jobs   busy  loading   USD  of the hours up
alpha, beta     1  1h30m    0h30m  4.00               6%
alpha           1  1h00m    0h15m  2.50               4%
no service      1  1h00m    0h00m  2.00               3%
not kept        1  1h00m    0h00m  2.00               3%

Stopped, not counted: 2027-01-14 03:00Z to 2027-01-14 04:00Z (1h00m).
Job 5 (voices) is running: counted to now.
1 job has no loading time on record, from before card kept it: its loading counts as idle.
"not kept" is the jobs from before card kept a job's services.
The card was reserved for 0h30m: while no job ran, that counts as idle.
Not counted: disks, and whatever else the provider bills for. Only its bill says.
```

(From the test suite's invented server.)

- **`--since` and `--until`** are whole days, UTC: from the start of the first to the end of the last. Without them: from the server's first start on record to now.
- **Up** is from the server's own journal (`journalctl --list-boots`), so it does not matter who started the server or how. A gap of up to 5 minutes between
  two starts is a restart and counts as up; a longer one is a stop, and is listed. Hours before the journal begins are not known, and are said so.
- **Busy** is the time of the jobs' own commands, and **loading** the time from when card took a job off the queue to when its command started, both from
  `usage.log` in card's folder, which the settings file's `card` line names with `--dir`. The job running now is counted to now. A job stopped and put back
  counts once, with all its times; one stopped while its services were still loading has that time as busy.
- **A job with no known end** (card marked it as lost, or the server started again while it ran) is named, and none of its time is counted: it is among the idle hours. `--json`: `unended`, a list of `id` and `who`.
- **Idle** is the rest of the hours up. A reservation during which no job ran is idle too; its length is said.
- **The cost** is `hourly_cost` in the settings file for every hour up, so it is reckoned, not read from a bill. With no `hourly_cost` there are hours only.
- **By service:** a job that uses two services is under both names together, so that nothing is counted twice; `no service` is a job that uses none.
- **`--json`** gives the same figures, in seconds, with `cost` (null with no `hourly_cost`), `share` (of the hours up, 0 to 1), and times as `2027-01-13T22:00:00Z`.

| Code | Meaning |
|---|---|
| 0 | the report was given, or nothing is on record in that time |
| 2 | bad arguments |
| 145 | the settings file is missing or wrong, names several servers and `--server` names none, has no card folder, or a wrong `hourly_cost` |
| 146 | the server is not in the settings file, or not in known_hosts |
| 147 | the server's key cannot be read |
| 148 | not answering: its record is on it, so it must be up |
| 149 | it answered, but its record cannot be read: nothing was counted |
| 223 | a private drive is open on the server, or was since its last start, or that cannot be told: nothing is shown or done beside one (see "server-card") |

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

The full reference for `server-setup` (every phase, flag, refusal and exit code) is in [docs/server-setup.md](docs/server-setup.md).
In short: it is run on the Mac, takes a server's set-up in phases (`inspect`, `check`, `baseline`, `hold`, `driver`, `update`, and
the later ones), and connects only to a server named in your settings file.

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

**A service account's own runs** (23 December 2026): `server-job --here start`, run by an account that is not root and
has linger on (`loginctl enable-linger NAME`, as the service account `miao` has for card's `SCOPE=user`), makes the run
a unit in that account's own systemd manager (`systemd-run --user`): no sudo, nothing as root, the run as that account.
It stops such a run the same way. So a program running as `miao`, such as a page, can start and stop its own runs with
no sudo rule. The run's folder `/data/work/WHO/jobs` must be the account's own already. A file `NAME.user-unit` marks such
a run, and every verb finds it. Its owner asks its own manager, and root asks the owner's manager
(`systemctl --user --machine=NAME@`). Any other account, such as a login over ssh, reads its state from the run's files:
running until its end is written, or until the machine starts again. A `stop` of it from the Mac goes through root, as
before. An account without linger, root, and `--run-as` another account go on exactly as before. `--dry-run` says
"in NAME's own systemd manager".

**Whose the folders are.** `start` through root gives `/data/work/WHO/jobs` to the account that the run goes as, and `/data/work/WHO` itself **only if this start makes it** (26 December 2026): one of root's that was there may be the models', the logs' or a project's with a release in it, and
whoever owns such a folder can put something else in its place. So in a folder of root's a run cannot make new things directly in `/data/work/WHO`; a folder of its own below it must be made first, or the folder given to the account by hand (`sudo chown miao: /data/work/WHO`). Where the account could change `/data/work` itself, or the folder above it, root gives
nothing: the account makes the folders. Root makes the folder and the unit and writes nothing in `jobs/`: its files are written, and the log is opened, as the account, so that a link lying there is never followed as root; a `jobs` that is itself a link is refused. No file of the folder is ever run either: what writes down how a run ended stands in the unit.
**A start is refused** (241) where `/data`, `/data/work`, `/data/work/WHO` or its `jobs` belongs to neither root nor the run's account, as when a run is to go as root in a folder of `miao`'s: whoever owns it could put anything in the place of what the run writes. It says whose it is: start it with `--run-as` that account, or under another `--who`. So too while another account's run
goes in the folder that this one would be given. Every read through root (`status`, `output`, `list`) is made as the folder's owner, and a log that is a link is not read.

- **start** runs PROGRAM with its arguments exactly as given (never through a shell, and systemd's own expansion of
  `$VAR` turned off), as the settings file's user, in `/data/work/WHO`, and returns at once. It outlives the ssh
  connection. Its output (stdout and stderr) goes to `/data/work/WHO/jobs/NAME.log`. At `--limit` (needed; at most
  24h) it is stopped as `stop` does. A name already running is refused (240). A new run of an ended name keeps the old
  run's files, renamed `NAME-STARTTIME.*`. `--dry-run` says what it would start.
  **Of two starts of one name at one moment** the second waits up to 30 seconds for the first, and then finds its run: of root's starts, and of an account's own in its own systemd (one of root's and one of the account's are not kept apart).
- **Where a systemd does not answer** (the machine's, on a machine short of memory, say, or an account's own), that is never told as "not running" or "gone": unless the run's end is written, `status` says that it is not known (`unknown` with `--json`), `wait` goes on waiting, and `start` and `stop` fail (241), `stop --dry-run` too.
- **stop** sends SIGTERM to the run and to everything it started, and SIGKILL after `--grace` (default 30s; at most 10m).
  A run not running is said, exit 0. The run is stopped also where that cannot be written down (a full disk, say): it is said, and `status` then does not say `by stop`. A stop that fails gives the line to type on the server.
- **status** says `running since T`, `ended T with exit N`, `ended T by stop`, `ended T at its limit`, `ended T when the
  server restarted`, `ended T by signal S`, or `gone` (nothing recorded its end: the server went down hard while it
  ran, or, if it has not restarted since, its disk may have been full). `--json` gives it as one object. **output** gives the last `--lines` (20) or `--all` of its log. **list** gives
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
| 223 | a private drive is open on the server, or was since its last start, or that cannot be told: nothing is shown or done beside one (see "server-card") |
| 243 | `wait`: the server restarted while the run went, so its end is not its own, or nothing recorded its end |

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

`sudo ./leak-check search < FILE` looks for words anywhere on this machine (its disks, what is kept in memory, swap, the journal); `sudo ./leak-check written` says what was written since the start to the disks that are kept. At the machine itself; the words
are never arguments. `sudo ./leak-check watch --only-in FOLDER -- COMMAND` runs a command and names every path that it wrote elsewhere, also what it deleted again. The options, what is looked at and what is not, and the exit codes: [docs/leak-check.md](docs/leak-check.md).

## cleanroom

```
cleanroom open CODE [--pages-stopped] [--network-open] [--the-main-drive-is-lost] [--dry-run]
cleanroom close [--when-done | --stop-now]
cleanroom backup MAIN BACKUP [--adopt] [--allow-deletions] [--the-main-drive-is-right] [--network-open] [--dry-run]
cleanroom status
```

Opens and closes every private drive, at a machine itself, as root, so that nothing private is left on the machine. A private drive is encrypted (LUKS, with an ext4 filesystem on it) and
its label is a code, such as `c07`: a letter and two or three digits, never a name. A code that begins with `i` is one's own and opens at `/mnt/identity`; any other opens at
`/mnt/client/CODE`. One drive is open at a time, and after one was open the machine is restarted before another is. It needs `cryptsetup` and `lsblk`, which Ubuntu has.

**The machine must be set up for it first:** `server-setup log on` and `log-folders`, `no-traces on`, `network off`, `read-only on`, and `/data/work` a disk of its own. And `/etc/cleanroom.conf`, written while
the system disk can be written, names the card's folder (a file with only `CARD=` is enough), and the folders that must hold nothing on the machine's own disk, a line each, if there are any:

```
CARD=/data/work/card-queue
EMPTY=/data/work/model-manager-tools/run/private
PAGE=model-manager-tools/casual-page
PAGE=/run/casual/run/webui.pid open-webui serve
PAGE=/run/casual/run/webui-run.pid webui
PAGE=/run/casual/voice/run/webui.pid open-webui serve
PAGE=/run/casual/voice/run/webui-run.pid webui
PAGE=/run/casual/vllm/qwen4-fp8.pid vllm serve qwen4-fp8
PAGE=/run/casual/vllm/qwen4-fp8-vision.pid vllm serve qwen4-fp8-vision
PAGE=/run/casual/vllm/qwen4-fp8-voice.pid vllm serve qwen4-fp8-voice
```

`CARD` is card's own folder, **directly in `/data/work`** (one deeper, such as `/data/work/film/queue`, is refused: in a session `film` would be root's, and nobody else could write in it): its `card.conf` is brought along at each opening into a folder of its own in the drive's layer (a `SERVICES` in it must be a whole path of a folder **outside** card's own folder, which is a new one in a session: `open` refuses a relative one, or one inside it, saying so (3, nothing changed); and `close` goes on, saying that none of card's services could be stopped, if card cannot list them), and the machine's own card state does not show in the session. `card.conf` must be the file itself: a link is refused. On the drive it is written new each time; whatever a session left in its place, or in the place of card's folder, is taken away.

**The folder `cleanroom` on the drive** is where all this lies. `cleanroom` makes it at the first opening, root's and shut to all others, and refuses a drive (3, locked again) on which it is a link, a file, another account's or open to others: root would write where somebody else could lead it. 

`EMPTY` names a folder that a program uses only while a private drive is open, such as the data folder of a private chat page. Nothing should ever be in it on the machine's own disk: if something is, the overlay (below) would show it in the private session, and a write would copy it onto the drive. `open` refuses then, and names the folder, **never what is in it**. A folder that is not there, or is empty, is right; one that holds anything (a hidden file or an empty folder too), a link or a file in its place, and one that cannot be read are not. It must be a whole path under `/data/work`, and need not be there. Look yourself, take away what is there, and open again.

`PAGE=WHO/NAME` names a page that runs as a program of `server-boot`'s, and **must be the line for one** (a file with a number says nothing in the seconds between two tries of systemd): it is judged by its unit, whether it runs just now or not, and needs to leave no file. `open` **refuses before the passphrase is asked** if that unit was added without `--not-if-exists /run/miao/open`, since it would start it again beside the drive. What works at once: `open CODE --pages-stopped`, which starts none of `server-boot`'s programs again. For good: `server-setup read-only off`, restart, `server-boot remove`, `add` as it was and with the condition, `read-only on`, restart (while the system disk is read-only, `add` refuses). A unit that is not there is right, and said, as the name may be mistyped.

`PAGE=FILE WORDS` is for a page started by hand: it names the file that holds the process number of a page that must not run while a private drive is open, because it keeps what is said in memory until the restart (model-manager-tools' everyday page and voice page, above). The words after the file must all stand in the process's command line; a process that is there and lacks one of them is refused too, and said, as it may be the page and the word wrong (for `webui-run.pid` the one word `webui`: `webui run` writes its number while its command line is still its own, and only then becomes Open WebUI). `open` stops the programs of `server-boot` itself, and leaves such a page stopped only if it was added with `--not-if-exists /run/miao/open`; one that was not, it refuses, as above. A page started by hand it **never stops, since somebody may be talking**: it refuses, and names it. It looks with the other checks, and once more when `/run/miao/open` is there: from then on such a page refuses to start by itself. A file that is not there, or whose process has ended, is right; one that holds no number, or cannot be read, is not. With no `PAGE` line at all, a line says that no page was looked for (`to note`).

**No other line is needed:** everything that programs write anywhere under `/data/work` lands on the drive (below). `FOLDER=` lines, which older files hold (the first design swapped one folder at a time), are still read and are not used: `open` says so, and they can be taken out when `read-only off` is next on.

**`open`** looks first, at ten things, and says each: the system disk is read-only; what is in memory is kept off the disks; the network is closed (`--network-open` goes on all the same, for a
test machine); the command log is kept; `/data/work` is a disk of its own; no other private drive was open since the start; the drive is in, once, and encrypted; card has no job; and no
program writes on `/data/work`, nor stands in it (a shell of somebody's, a copy to the Mac under way; the card's services are only noted); no stop of the machine is planned (looked at always, said only where there is one; `card stop-after`: with no job left it would come in the midst; `card cancel-stop` calls it off); no closing was cut off before the end of its leak check (`cleanroom close` makes it: an opening would begin its time anew); where `card.conf` has no `SCOPE` and names services without a `SANDBOX` that is noted, with the line to add; the machine's own folders are root's alone (`/data/work`, `server-tools` there, its `releases` and the release in use, out of which `sudo ./cleanroom close` is typed: another account that could change one could put its own in the place; the line says how to mend it. `close` never refuses for it); and, where `EMPTY` lines name folders, an eleventh: they hold nothing; and, where `PAGE` lines name files, that no such page runs. If one is not so, nothing is changed. `--dry-run` stops there. Then, in this order:

1. The passphrase, at `cryptsetup`'s own prompt, which shows nothing. `cleanroom` never holds it. It is asked for only at a terminal, with nothing piped in or out (no `| tail`, no `2> FILE`): with a pipe, `sudo` runs the program in the background, and what is typed is then shown.
   Before it `/run/miao/opened` is written, which every call from the Mac looks for, and right after it who writes or stands in `/data/work` is looked at once more: whoever began since the first look is found before the drive can be read. After a wrong passphrase the mark goes again.
2. The drive is mounted. Its filesystem must be **ext4 or xfs** (the overlay's layer cannot lie on exFAT or NTFS: it is refused). **`open` says how much free space the drive has** (`c07 has 238.4 GiB free of 931.5 GiB`: what a program may still write, as `df` says; it never refuses for little space, and a full drive makes a program's write fail with "No space left on device"). `server-boot`'s programs and the services that card has loaded are stopped.
   **What keeps a drive from being opened here (25 December 2026):** its top folder, or a `server-tools` in its layer, that another account than root could change. Whoever owns the top could put another folder in the place of `cleanroom`'s, where root writes; and a `server-tools` in the layer stands in the place of the machine's own while the drive is open. Nothing is written on the drive, it is locked again, and the message gives the lines that mend it by hand: they mount it below `/run/by-hand`, which only root can enter, as programs of the account that owns its top may be running; the look in them shows whose things are and their rights, and no name; and they end with a restart, as nothing marks the machine as one with a private drive open. **Type no name of a file there: the machine's own command log keeps every line.** A top as below for `add-ons` (`chgrp miao`, `chmod 710`) is no hindrance.
   **Card is asked by a process of its own,** which becomes the account whose queue it is before anything of card's begins (`/usr/bin/setpriv`, which every Ubuntu has; where it is missing or fails, the message names it); `cleanroom` itself stays root and reads nothing in that folder. It has 90 seconds for an answer, whatever it says meanwhile (for the stopping of the services 300 from one to the next, 30 minutes in all), and is ended then: `card cannot be asked: it gave no answer within 90 seconds, and was ended`. `open` stops there and undoes what it did; `close` goes on without card, says so, and ends with 1. In one `close` all of card's answers together, the stopping of its services apart, may take ten minutes: then it is not asked any more. **A service whose `STOP` was under way when card was ended** is named: it `may be stopped, or stop in a moment`, as a `STOP` goes on by itself.
3. The command log goes to the drive from here on, and the journal stays in memory. No program may write on `/data/work` now, nor stand in it (a copy to the Mac that is under way does, wherever its files lie, and so does a shell of somebody's: `cd /` first): else `open` names it and puts all back (3). Who stands there at the first look is refused then, before the passphrase; the card's services, which are stopped first, are a note. A service that runs in no group of its own (no `SCOPE` in `card.conf`) cannot be told from a copy or a shell, so whoever stands there is refused then too, with the line that stops it (`card free`); so also where `card` gives no answer. Passed over are the shell and the `sudo` that `cleanroom` itself was typed in, and the message bus that systemd keeps for an account whose home is on the work disk.
4. The machine's own `/data/work` is made read-only, **until the next start**: the disk itself, so that a program that had a file open from before gets an error and cannot write to it. From then on card can note no job, and so start no service; who came just before is looked for once more. The `EMPTY` folders are looked at once more now, when nothing can be put in them any more.
5. **The overlay.** The machine's own `/data/work` is bound at `/run/cleanroom-lower` (private and read-only), and an overlay is mounted on `/data/work` with that below and the drive's folders `cleanroom/work-upper` and `cleanroom/work-wd` on top (`metacopy=on`). **Everything that programs write anywhere under `/data/work` lands on the drive, at the same path, and nothing on the machine's disk**; what is not written shows through from the machine's own. A program does not need to know of it, and no list of folders is needed (a `chown` or `chmod` of a big file copies none of it; writing to it copies the whole file onto the drive first, so mind the drive's space; a rename of a folder costs nothing). The layer's top folder `work-upper` is given the owner and rights of the machine's `/data/work` at each opening (the overlay shows it as `/data/work` itself); a folder the overlay makes on the way to a new file takes its owner and rights from the machine's folder of the same name.
   **What the machine changes between two sessions** (tried on a real kernel, PLAN.md, Settled 185): a file whose data the layer does not hold (only its owner, rights or times were changed) shows the machine's *current* data with the *old* size if the machine replaced it, and an I/O error if the machine deleted it; a folder a session renamed follows the machine's current folder of the old name (empty if removed; if the machine made a new folder at the old name, the renamed folder shows that one and the old name stays hidden). Nothing crashes, and the machine's own files are never written. **`open` therefore looks through the layer first and says, before the overlay is mounted, which such files and folders the machine has changed or removed** (the first 20), by their paths. A file a session wrote (a copy of its data) is the session's, and the machine's later replacement of it is not seen. Keep the machine from replacing or deleting what a session only chowned or renamed.
6. `/run/miao/open` holds the code of the drive for as long as it is open (**the witness**: a program that must start only then tests for it), `/run/miao/client` too for a client's drive, and the programs of `server-boot` are started again, with their output on the drive: those that ran when the drive was opened, and those added with `--only-if-exists /run/miao/open`
   (started only now, after the witness is there, whether they ran before or not; `close` stops the ones that run, and with the witness gone a restart of the machine leaves them skipped). A program that was
   added with neither that condition nor `--not-if-exists /run/miao/open` is named in a line of its own, as it runs beside the drive now: see whether it may. One whose first try failed is named there too, and `ended, and is started again in a few seconds` is said of it (exit 1): systemd
   tries again every five seconds, and the next try may stay up. Then the `PAGE` lines are looked at once more: a page that came up with the programs is refused, and all is put back.

If a step fails, or Ctrl-C is pressed, all is put back, last first, and the drive is locked; the command log goes to memory for that. Once it is locked the marks go, `/data/work` is writable again, the logs go back onto it, and then the programs are started again, so that a page added with `--not-if-exists /run/miao/open` starts too. **Where the drive cannot be locked, its marks stay, `/data/work` stays read-only, the logs stay in memory and nothing is started** until the restart, which it says: every call from the Mac and every everyday page goes by those marks, and nothing of the drive must land on the machine's own disk. What a session before left shut until the restart (the disk, the journal) stays so in any case. `all is as it was` is said only when every program that ran before runs again; one that does not is named, with `restart the machine before anything else`, and the exit code is 4. What `cleanroom` keeps on the drive is in its folder `cleanroom/`: `log/audit`, `boot`, `work-upper` (what the sessions wrote, at the paths under `/data/work`), `work-wd` (the overlay's own) and `code`.

**`close`** locks the drive. It never unmounts by force, and never says "unplug it" before **every** private drive is locked: after a `backup` that was cut off two are open, and it closes both, naming each; if one cannot be closed, the other still is, and each that is open is named. `status`, `open` and `backup` name each drive that is open, one that is only unlocked and mounted nowhere too (3). **A private drive that somebody opened by hand under another name** (`cryptsetup open /dev/sda old-c07`) is found by its label, named with the lines that lock it, and never touched (3). A closing that could not make its leak check says `leak check: NOT made: WHY` and ends with 1; and one that finds no drive open but a session not closed to its end (it was killed outright just after the lock) makes the check then, takes the marks away, and ends with 1 too. If card has a service loaded whose file has a fault or is gone, card cannot stop it: `open` and `backup` refuse and name it, `close` names it, goes on, and ends with 1, as that service may still run with what it read; so too where the services cannot be listed.

- **Plain:** refused while a job of card runs or waits, or a program has a file open on the drive or on `/data/work` or stands in one of its folders: it names them, and the drive stays open. Who stood in `/data/work` from before the opening stands in the machine's own disk below the drive's layer, and does not count: the shell that `./cleanroom open` was typed in, or an account's message bus. That goes by the number of that disk itself (`/run/cleanroom-lower`), and only for where a program stands: one that was started from the drive's layer, or has a library of it loaded, is named wherever it stands. If the drive cannot be unmounted all the same, whoever was passed over is named. **Typed in a shell that entered `/data/work` after the opening,** `close` says so at once, in each of its three ways, with `cd /` and the whole line to type; where a shell around it stands there too (after `sudo -s`, or in a `tmux` that was begun there), which `cd /` does not move, it names them all and says to leave them with `exit`. For somebody else's shell it says `(cd / leaves it)`, and for a message bus that began in the session the line that ends it alone (`sudo pkill -x -u ACCOUNT dbus-daemon`). The jobs, and the programs that are no service of card's, are looked at **before `/run/miao/closing` is written:** a program that looks for that mark and ends its own work goes on where the close is refused. A program is a service's if it, or one of its parents, runs in the group that `card` gave the service: so what a service's `tmux` started is the service's too. Where a service answers and nothing runs in a group of its own, it cannot be told from other programs: with `SCOPE` in `card.conf` the close is refused, and names `--stop-now`, which stops it; without `SCOPE` the closing goes on, which is said, and services may have been stopped before a program refuses it. A service that has died counts as none. Where `card` cannot be asked, any program refuses the close.
- **`--when-done`:** nothing new starts (`/run/miao/closing` says so to programs that look, in each of the three ways once the closing goes on, and card is held), jobs that wait are taken off the queue, and what runs is let finish. Where somebody else has reserved the card, it cannot be held, and `close` says so: a job of theirs may still start. Ctrl-C leaves the drive open.
- **`--stop-now`:** the same, and card's jobs are asked to stop, as `card stop` does, and waited for; Ctrl-C leaves the drive open then too. Other programs are only named.

**A stop of the machine that was planned in the session** (`card stop-after`) is called off before the services are stopped, in each of the three ways, and said: `the machine's stop that was planned after job 7 (lab) is called off, as it would have come in the midst of the closing: stop the machine yourself once the drive is unplugged, if it is wanted still`. Where it was asked for already and cannot be called off, that is said with `card`'s own words, and the closing goes on. A plan that a full drive keeps from being taken away is named, with what to do, and held back while the drive is being closed: `card` asks for no planned stop while `/run/miao/closing` is there, which is root's and in memory, so it holds on a drive where nothing can be noted. While `card` calls it off a Ctrl-C waits for its answer (three minutes at most), which is said before.
**Where the drive stays open, for whatever reason, the last line says what becomes of such a stop:** `c07 stays open: stopped by hand. The machine's stop that is planned after job 7 (lab) STANDS, and may come as soon as card has nothing left to do, within a minute if that is now, with the drive open: sudo /data/work/server-tools/releases/ID/card --dir /data/work/card-queue cancel-stop calls it off`; or that it was called off, or could not be; or that it is not known, where `card` gives no answer; one that was planned after another was called off is named too. So does a closing that stopped half way (`NOT locked yet`) or whose drive was pulled out, of a stop that may have been asked for; and one that ended before `card` was asked says `Whether a stop of the machine is planned was not looked at`. It is not called off quietly, as somebody planned it. Once the drive is closed only a stop that was asked for already can still come: `sudo shutdown -c`.
**A closing that was killed outright** leaves its mark, and with it no planned stop comes: `status` names it (3), also where the drive was locked already, `card status` says that the stop waits for it, and that it was cut off (the mark holds the number of its process), and `sudo ./cleanroom close` ends it.

**On a full drive** card can write none of its notes. That is said, and keeps no drive open: a job that waits is passed over, one that runs must be ended by hand before `--stop-now` (card cannot ask it to stop), and a reservation that could not be taken back is named. **What only tells** (which files the session changed, a file name that is no text) never keeps a drive open either; what cannot be shown in a name is written out, as `caf\udce9.txt`. **If card's queue cannot be read** (a `state.json` that is damaged, or none of card's), or **its `card.conf` cannot be used** (damaged, gone, a link, or on a bad place of the drive), or **another program keeps card's lock** (it is looked at for ten seconds), that is said, card is not asked, and the drive is closed: a job that still uses the drive, or whoever keeps the lock, keeps it open as any program does, and is named. Card's services were not stopped then, and may run on with what they read in memory, so the exit code is 1 and the last line says `Card's services may still run with what they read: restart the machine now, before anybody uses it`; so too if `/etc/cleanroom.conf` cannot be used, or has no `CARD` line (`open` notes that), and in a second `close`, after one that could not lock the drive. A job that was asked to stop, where card then gave no answer, is not called stopped: `whether job 7 (film) has ended is not known`. **Whatever keeps a drive open by a fault, or by a program that has to be ended,** is said with one way that always works: shut the machine down; once it is off, the drive is locked. **If `lsblk` fails,** the drive is closed as if it were still plugged in, and the last line says not to unplug anything before the restart.

Then, first of all, **what still waits in memory is written out to the drive**, the services and programs are stopped, the command log goes to memory, **it names the machine's own files that the session changed or deleted** (the drive's copy of a changed file hides a newer version of the machine's own, and a deleted one stays hidden, until it is taken off the drive: `the machine's own files that this session changed or deleted ... : film.txt (changed), gone.txt (deleted)`), what came meanwhile is written out too (the kernel is asked itself, with `syncfs`; if some of it did not get there, `NOT all that was written reached c07` is said, the drive is locked all the same, and the exit code is 1; so too for a drive that **the machine stopped writing on after a fault**, which `status` says during the session; and each later `close` says it again until the restart; the last line is then not "you can unplug it", but what to do: restart, then look at the drive's files again before any backup), the overlay and the lower layer are unmounted, the drive is unmounted, looked for once more, and locked, and it says whether anything was written to the machine's own disks while the drive
was open: each file, and each folder in which something was made, renamed or taken away, as a temporary file that is deleted again is not gone from an unencrypted disk (`docs/leak-check.md`, `written`, also for what it cannot see). `open` names the disks besides `/data/work` that can be written, before the passphrase (`to note`). Afterwards **restart the machine** before any other work: until then `/data/work` is read-only and what programs had in memory may still be there. The witness `/run/miao/open` is gone.

**A drive that was pulled out while it was open** is never called closed: `status` says so (3; what is written there from then on is lost, though the folder still seems to be there), and `close` finds it at its beginning, while it waits, and once more just before the lock: it lets go of all that is left, says `c07 was pulled out while it was open`, asks for a restart at once, and ends with 1. What could not be let go is named (`not all could be let go: ...`). **While it is still unlocked, as where a program has a file of it open, the marks of an open drive stay,** so that no everyday page starts beside that program; `close` run again takes them away once it can lock the drive. **That close is no "all is well" either, nor is any other until the restart** (27 December 2026): it says `NOT all that was written reached c07`, tells you to restart and look at its files before any backup, says that card's services may still run where they were not stopped, and ends with 1.

**If `close` cannot lock the drive** (4), it says what kept it and to run it again; and, for a fault that comes back each time, the lines that unmount and lock the drive by hand. Shutting the machine down does it too: once it is off, the drive is locked.

**What the drive hides of the machine's.** With a drive open, its version of a file or folder hides the machine's. So a tool that was once installed with the drive open, or whose folder was first made then, stays as it was in every later session, however often it is mended on the machine. `open` names each, before the overlay is mounted:

```
cleanroom: model-manager-tools: this drive has its own release eecf17ef0411, which hides the machine's d2ac4a5e5cd7
cleanroom: 1 folder of the drive hides the machine's whole folder of the same name:
cleanroom:   /data/work/model-manager-tools
```

The drive is opened all the same, with exit code 5, and **nothing is taken off it**: whether to, is for whoever answers for the drive. Card's own folder is hidden on purpose and is not named. So: install nothing while a private drive is open (`card install-release` refuses then).

**If the drive stops answering** (a bad cable, a failing disk): a program that reads it stands still, and so does `cleanroom`, for as long as it lasts; after a minute it says once that it waits (`backup` not while it counts, copies and writes the copy out, which may take hours). From the beginning of `close` until all that waited in memory is written out it says instead that **not all may be on the drive yet, and not to switch the machine off** nor unplug the drive: on a slow drive that takes minutes, and is well; whoever switched off then would lose the end of the work. It names how much waits in the machine's memory to be written (`Dirty` and `Writeback` in `/proc/meminfo`: for this drive or another), and says it again every 5 minutes with what it was the last time: **as long as it goes down, the drive takes it.** Tried with a pretend drive frozen on purpose, 25 December 2026: logins and `sudo` went on working, and when the drive answered again `close` ended by itself, "closed and locked". So: look at the cable without pulling it out, and wait a few minutes. If it does not come back, **switch the machine off and on again**, but not while the last line says not to (then only if what waits has not gone down for an hour, or, where no amount is said, if nothing has come for an hour); that is then as after a power cut: nothing of the session is on the machine, and the drive opens again as before. What was written last may be missing: a few lines if `close` had written all out, more if it had not. Once a throwaway machine whose drive had been hung for 48 minutes let nobody log in any more; the cause is not known, and the way out is the same.

**Nothing private on a command line,** least of all after `sudo`: `sudo` writes its whole command line into the sign-in log and the journal, where it stays until the machine is restarted, and the command log on the drive keeps it. Give a script and its words on standard input.

**Stopped by hand, killed, or its window closed:** Ctrl-C, Ctrl-\, a kill and a closed window are all heard as one stop, once, and Ctrl-Z does nothing. `open` and `backup` finish the step that they are at, put all back and lock the drives; a stop at the passphrase asks `cryptsetup` whether the drive was unlocked after all. What is said last agrees with what is so: `c07 is locked`, or `c07 is NOT locked`. `close` leaves the drive open as long as it waits or looks; once it has begun to lock, nothing cuts it off, a terminal that is gone neither, **to the end of the leak check**, which may take some minutes.

**One at a time.** While a `cleanroom open`, `close` or `backup`, or a `work-backup`, is at work, another is refused (3), also while the first waits at its passphrase: two at the same moment could show one drive's files in the other's session. `status` and `--dry-run` only look, so they are not kept waiting; `status` says that one is at work. The lock ends with the program that holds it, a killed one too; it is a file that only root can open (`/run/miao/lock`), so no other account can keep a drive from being closed by taking it.

**If it ends badly:** after a power cut, just start the machine: nothing of the session is on it, and the drive opens again as before. If the drive was pulled out, run `cleanroom close`, which lets it go (unmounted by force, as it is there no more), makes the leak check, and says whether it is still unlocked; then
restart. **Putting it back in does not mend that:** nothing written after the pull is on it, and `close` says so.

**For a private training: `open CODE --pages-stopped`.** The programs that start with the machine (`server-boot`'s, such as the pages) run as the account that trains, so they could read what is trained on. With
`--pages-stopped` they are stopped as always but not started again: `left stopped, as told: in-house-tools/page; to start one: sudo /data/work/server-tools/current/server-boot --here start --who WHO --name NAME`. One started by hand still keeps its output on the
drive, and a restart of the machine starts them all as usual. `cleanroom` does not keep anybody from starting a film or a page while the drive is open: that is yours to see to.

**What other accounts can reach at the top of the drive.** The top folder of a private drive is usually shut to every other account (mode 700), and then there is nothing to say. For a private training it lets the
training's account through to one folder, `add-ons/`, of that account's own (the top: `sudo chgrp miao /mnt/client/CODE`, `sudo chmod 710 /mnt/client/CODE`; the folder: `sudo install -d -o miao -g miao -m 700 /mnt/client/CODE/add-ons`). Whatever else
lies at the top is then kept shut only by its own mode, so `open` looks at it each time and names what another account could reach, and why: `notes.txt (mode 644)`, `papers (another account's)`, a link, or `add-ons` itself if its mode is not 700. The drive is open all
the same, and the exit code is 1. It looks at the top folder only, and at modes and owners, not at access rules (`setfacl`).

**`open` and a backup drive.** A drive that carries a backup's mark (below) is **not opened**: the drive is mounted read-only first, so a refusal leaves it byte for byte as it was, and it says to open the main drive
instead. `--the-main-drive-is-lost` opens a backup all the same, when its main drive is lost or broken: its name, which the copy took from the main drive, becomes its own, the mark is moved into the drive's own folder (`cleanroom/was-a-backup`), and the drive is the main drive from then on
and needs a backup of its own (`cleanroom backup CODE NEWCODE --adopt`). A drive that carries another pair's mark, or a mark that cannot be read, is never opened. An **empty** mark is what an older release could leave when a first backup was cut off at the wrong moment: `open` refuses the drive as a backup's (`--the-main-drive-is-lost` opens it), nothing is copied from it, and `backup --adopt` takes it as a drive with no mark.

**`backup MAIN BACKUP`** brings a backup drive up to date from its main drive, so that a private drive has a second copy that was made at the machine and left no trace on it. Both drives are plugged in and are asked for their
passphrases, the main one first. The backup carries a **mark**, `.cleanroom-pair` (`MAIN=c07 BACKUP=c08`), on the backup only, which says whose backup it is; the first time, `--adopt` takes a drive that has no mark as the
backup of MAIN (it asks for both codes, not only `yes`, and writes the mark only once the copy is made and compared). It never takes over a drive whose `cleanroom/code` names any other drive than MAIN: one that names itself was opened as a main drive, one that names a third is that one's backup without its mark (empty it first, by hand, if it is truly to become this backup). It refuses a backup with no mark, one that is another drive's, the pair the wrong way round (it says
which is which), the same drive twice, and a private drive that is open. It looks first, as `open` does (the system disk, the memory, the network, the command log, no drive opened since the start, both drives
in and encrypted, **no job of card, no program writing on `/data/work`, and no page that a `PAGE` line names**, which is looked at once more after the word is given; `--dry-run` stops there), and needs `/etc/cleanroom.conf` for the card's folder. Then:

1. Both drives are unlocked and **mounted read-only** (`/mnt/cleanroom-backup/main` and `/copy`), below a folder that only root can enter. The main drive is never written. A drive whose top folder another account than root could change, or a backup whose `.cleanroom-backup-log` (or anything in it) another account could, is refused, with the lines that mend it: root writes there, and a link could lead it elsewhere.
2. What would change is counted with a dry `rsync -aHAXnci --delete` and said: new, changed and deleted, each listed (the first 20; the record has all). It **stops, with nothing copied**, when 20 or more of the
   backup's files, and more than 5 in 100, would be deleted, or the backup holds a file newer than any on the main drive (work done on the backup that would be lost); `--allow-deletions` goes on all the same.
   It stops too when a file has **the same size and time on both drives, but other content**: one of the two is damaged, and it cannot tell which. All of these are named. Look at them on the main drive; if its files are right, `--the-main-drive-is-right` copies them. If they are the damaged ones, make no backup: the lines that it gives, one for each file, typed by hand as they stand, bring the good ones back from the backup. The same lines are given for a file that **the main drive cannot read** (it is named, and nothing of it is copied). If the `close` after them says `NOT all`, restart and begin them again, before any backup.
3. It asks for `yes` (or the two codes). Nothing has been written on a drive until it is typed.
4. **The machine is made quiet:** `server-boot`'s programs and the services that card has loaded are stopped (`stopped for now: ...`), the backup is made writable, the command log goes to the backup
   (`.cleanroom-backup-log/audit`) and the journal to memory, nothing may still write on `/data/work` or stand in it, and `/data/work` is made **read-only until the next start**. From this moment the leak check counts.
5. `rsync -aHAXc --delete` copies the main drive onto the backup, by content (`c`), so that a file which a failed write left wrong at the right size and time is mended; both drives are read whole for it, as for the count and the comparing (the mark and the record folder are not copied and not deleted). **All of it is written out to the backup** (`writing it out to c08: this may take some minutes`), and only if every byte got there, and the drive is still there, the kernel lets go of what it holds in memory and the same dry `rsync` compares the two **as they are on the drives** (it takes about as long as the copy). The mark is written (`--adopt`) only if
   they are the same, whole or not at all, and is on the drive before that is said; the record of the run, `backup-STAMP.txt` with every name, is kept on the backup, in `.cleanroom-backup-log`, and never over another.
6. The command log goes back to memory, the backup and then the main drive are unmounted and locked, and it says whether anything was written to the machine's own disks. **Restart the machine before any other
   work**: the programs stay stopped and `/data/work` read-only until then.

If a step fails before the copy, all is put back, last first, and both drives are locked; then the marks go, the programs are started again, and `/data/work` is writable again (where a drive cannot be locked the marks stay and nothing is started, as with `open`), **but a card service that was stopped stays stopped**, and it says so.
Stopped by hand (Ctrl-C) at the question, or by answering anything but `yes` (Ctrl-D too), it changes nothing. A copy that stops half way leaves the main drive unharmed and the backup holding some of it: it says so, makes the leak check, and asks for
a restart, and the run is done again after it. So does one whose copy did not all reach the backup, or whose backup was pulled out meanwhile: it is never called the same.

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
cleanroom: writing it out to c08: this may take some minutes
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
cleanroom: c07 is open at /mnt/client/c07. When you are done: sudo /data/work/server-tools/releases/ID/cleanroom close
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
| 1 | `open`: the drive is open, but a program did not start again, or another account can reach something at its top; `backup`: the two are not the same after the copy, or something was written to the machine; `close`: closed, but something was written to the machine's own disks, or the leak check could not be made, or not all that was written reached the drive, or the drive had been pulled out |
| 2 | bad arguments |
| 3 | refused, not opened, not closed, or not backed up: all is as it was; `status`: a drive is only half open (cleanroom was killed): close it, and restart; or it was pulled out; or a `cleanroom` is at work on it just now; or somebody opened it by hand under another name |
| 4 | stopped half way (`backup`: the copy stopped, or something could not be put back or locked; restart). `open`: restart the machine. `close`: the drive is **not locked yet**: run it again |
| 5 | `open`: the drive is open, but it hides something of the machine's, such as a newer release: look at what it says. If there is something else to look at as well (1), that is said too, and the code is 5 |
| 6 | a fault in `cleanroom` itself, which says neither that a drive is open nor that it is closed: do not unplug anything, and ask `cleanroom status`; if that fails too, shut the machine down: once it is off, every drive is locked |

## work-backup

`sudo ./work-backup --drive CODE [--new-drive] [--allow-deletions] [--dry-run]`, at the machine itself: once a month, what each project names in `backup.list` goes onto one encrypted drive, is read back and compared, and the drive is locked again. How
the drive is made, what is copied and what never is, reading the drive when the machine is dead, and the exit codes: [docs/work-backup.md](docs/work-backup.md).

## which-drive

`./which-drive [--list FILE]` says what each external drive that is plugged in is, **before anything is erased**. Two drives of one size look the same, a volume may have been given another's name, and Disk
Utility may still show the last drive's; a serial number does not change with what is on the drive. The command only reads: it writes, mounts and unmounts nothing, and needs no `sudo`.

**Whose number it is.** The serial number is the **USB device's**. For a stick or a portable SSD in one piece that is the drive's own; for a dock, a card reader or a case that opens it is the case's, and another disk may be in it each time.
No machine can tell the two apart for certain, a Mac least of all. So somebody who has looked at the drive says it in the list, and the machine can only say no.

```
$ ./which-drive --list drives.list
which-drive: 2 external drives are plugged in: before anything is erased, take out all but the one that is meant

sda: Samsung PSSD T7, 0.2 GB
  serial number of the USB device: S5TXNS0T00000A
  serial number of the disk itself: not known: Linux did not read it
  partitions: GUID; volumes: SSK
  NETAC: holds the recordings: do not erase

sdb: Samsung PSSD T7, 0.2 GB
  serial number of the USB device: S5TXNS0T22222B
  serial number of the disk itself: not known: Linux did not read it
  partitions: none; volumes: none that can be read here
  SSK: may be erased (the list says: one piece, 0.2 GB; Ana, 2026-12-24), once it is the only one plugged in
```

(Two pretend drives on a test machine. On a Mac the disks are named as Disk Utility names them, `disk4`, and the second number is not shown.)

**The list** is a plain file of yours, `~/.which-drive.list` or the one that `--list` names. A line for each drive, four parts with `|` between them, and two more for a drive that may be erased; a line that begins with `#` is a remark:

```
# serial number | short name | what it holds | may it be erased | size | one piece
S5TXNS0T00000A | NETAC | the recordings | no
S5TXNS0T22222B | SSK | nothing that is needed | yes, Ana, 2026-12-24 | 0.2 GB | one piece
```

To put a drive in the list, plug it in alone, run `which-drive`, and copy the serial number that it shows. **`one piece` means: not a dock, a card reader or a case that opens, however seldom it is opened**; look at the drive before you write it. The size is copied as the command shows it (`256.0 GB`). Once a drive has been erased and filled again, set its line back to `no`: a yes stays a yes until
somebody changes it.

**The last line for each drive is one of three:**

- `NAME: holds WHAT: do not erase`: it is in the list with `no`.
- `NAME: may be erased (the list says: one piece, SIZE; WHO, DATE)`: its serial number is in the list with a yes, this size and `one piece`. Nothing else ever leads to this line.
- `not known: do not erase (WHY)`: the list's yes lacks the size and `one piece`; the size is another; the drive calls itself a reader, a card, a dock, an enclosure, an adapter or a bridge; a volume on it has the name of a private drive
  or a backup (`c07`, `b01`); on Linux, the disk gives a serial number of its own that is not the USB device's, or anything on it is encrypted (LUKS, BitLocker) or has no kind that Linux can tell, or nothing is on it; on a Mac, a partition has no name that can be read there, or nothing is on it, as a private drive, encrypted as a whole, looks just like that; it is not in the list; it gives no serial number, or one that many cheap drives give (`000000000000`, `0123456789`); two drives give the same one; or the list is not there or
  has a faulty line, and then no line of it is used.

| Code | Means |
|---|---|
| 0 | every drive is known, or none is plugged in |
| 1 | a drive is not known, or the list cannot be used |
| 2 | bad arguments |
| 3 | the drives cannot be read (a program failed, or answered in another form): nothing is said of any drive |

**Limits.** On a Mac it looks at every external disk, but only USB gives a serial number here: a drive on Thunderbolt, or a card in a reader of the Mac's own, is "not known". On Linux it looks at USB drives only. A
disk image is no external drive. What it says was so when it looked: run it again after a drive has been changed. Tried for real on Linux with pretend USB drives (25 December 2026: each byte of the drive the same
before and after); **on a Mac with one real drive, a Samsung T7** (25 December 2026: its maker, size, serial number and volumes were right, and nothing on it was changed). If macOS names the serial number otherwise, every drive is "not known". **What it cannot find out:** a dock that somebody has listed as `one piece`, with another disk of the same size in it. On Linux the disk's own number
is known only where the kernel reads that page of the disk; for many cases and docks it does not, and the line says so. "None that can be read here" is also said of a volume that has no name.

## server-boot

```
server-boot --here add --who WHO --name NAME --user USER [--folder DIR] [--env KEY=VALUE]... [--stop-wait TIME] [--sandbox SET] [--log-group GROUP] [--only-if-exists PATH] [--not-if-exists PATH] [--dry-run] -- PROGRAM [ARG...]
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
  program exactly as given. It must stay in the foreground. It runs as `--user` (always to be given; give root only if it must be), in `--folder`
  (`/data/work/WHO` if not given), once `/data/work` is mounted. `--env` sets a variable, and may be given again. **No secret belongs there:** everyone on the machine
  can read the unit. `--dry-run` shows the unit and changes nothing. A name that is there already is refused: `remove` it first to change it.
- **If it ends,** however it ends, it is started again after 5 seconds. If it ends 5 times within a minute it is left stopped, and `status` says so.
- **`restart`** after a new release: the program is started anew, from wherever its path leads now (through a `current` link, say).
- **`stop`** lasts until the machine's next start, or `start`. It asks the program to end (SIGTERM), and kills it after `--stop-wait` (30s if not given; at most 10m).
  **`remove`** is for good; the output is kept.
- **Its output** goes to `/data/work/WHO/boot/NAME.log`, which is added to and never emptied: a program that says much fills the disk. `log` gives its last `--lines`
  (20). A Python program holds its output back when it goes to a file: give it `--env PYTHONUNBUFFERED=1`.
- **The log is opened by the program's own account, not by root.** The unit starts `/bin/sh`, which opens the log as `--user` and becomes the program; `add` gives the folder `boot` (or, on a memory disk, a log that is there already) to that account.
  **Root gives no other folder away (26 December 2026):** `add` refuses (247, `--dry-run` too, nothing changed), with the line to type: a `/data/work`, or a folder above it, that another account than root could change; a link in the place of `/data/work`, of `/data/work/WHO` or of `boot`; a `/data/work/WHO`
  that is neither root's nor `--user`'s; and a `boot` that is there already with something in it and is not `--user`'s, as after a `remove` and an `add` with another `--user`. **A `boot` of root's with nothing in it but logs of root's (`NAME.log`) is taken over with them:** releases before 25 December 2026 left it so.
  **Two programs whose logs are opened by two accounts cannot share one WHO:** `add` refuses (247) and says which is there, as whoever is given `boot` could lead the other's log elsewhere: give the second a `--who` of its own. One that an older release added, whose log systemd opens as root, is to be removed first, then both are added again. None of this is asked where the log is on a memory disk.
  **A program that runs as root itself** is refused (247), with the way out, where another account than root could change what it runs (the program; each file that its arguments name, after an `=` and in a word of several too, and each file or folder that an `--env` names, `TMPDIR` apart, by its whole path or from the folder that it runs in; that folder; and each folder above one of these, links followed), `/data/work/WHO` or `boot`. **A line given to a shell (`sh -c "cd FOLDER && ./run.sh"`) is refused for a program of root's, whatever it holds** (27 December 2026), as what it runs cannot all be told: put it in a file in which only root can write, and add that file. **Not looked at,** so look yourself: what a script or a line of another language (`python3 -c`) brings in from elsewhere, a folder that is run or worked in (`python3 FOLDER`, `make -C FOLDER`), a file joined to a short flag (`-fFILE`), and a shell under an unusual name. A program whose log cannot be opened is not started: `journalctl -u server-boot-WHO.NAME` says why. A unit
  that a release before 25 December 2026 added still has root open its log: `status` says so, and `remove` and `add` mend it.
  **`sudo server-boot --here status` looks again at a program that runs as root** (26 December 2026): one that was added before `add` asked, or whose folder was given away since, gets a line `NOT SAFE: PATH can be changed by another account than root ...` with the way out. The exit code stays what it says of running.
- **`status`** is ok (exit 0) when the program runs and starts with the machine. `add`, `start` and `restart` look again after 3 seconds, so a program that ends at
  once is said at once (250; it stays added). What `add` was given besides the account, the folder, the sandbox and the program is said as it is typed (`to add it again as it is, give it too: --env PYTHONUNBUFFERED=1
  --stop-wait 10s`): look at it before a `remove`, as the unit is gone after it.
- `add`, `stop`, `start`, `restart` and `remove` need root (`sudo` in front). `add` and `remove` are refused while the system disk is read-only
  (`server-setup read-only`), since they would be undone at the next start.
- WHO and NAME are 1 to 40 of `a-z`, `0-9` and `-`, beginning with a letter or digit. `/data/work/WHO` must be there.
- **`mount`: a memory disk** (21 December 2026; model-manager's Request 49). `mount add` writes a systemd mount unit `/etc/systemd/system/run-NAME.mount` (a tmpfs of
  `--size`, such as `512M` or `4G`, never more than half the machine's memory, `--mode` four octal digits, owned by `--owner`; `nosuid,nodev`, never `noexec`), made at each
  start of the machine before the programs that need it, and mounts it now. What is written in it is gone when the machine stops, or when `mount remove` runs; `mount
  remove` is refused while a program of `server-boot` still needs it. `mount list` and `mount status --path` say whether it is mounted and made at each start (`status`
  is 0 only then). The path is always `/run/NAME`, NAME of `a-z`, `0-9` and `_`; `/run/miao`, which is `cleanroom`'s, and any `/run/NAME` that is there already are refused (247), as something of the machine's may need it as it is (`/run/sshd`, say). `mount remove` takes its empty folder away. `mount add` and `mount remove` need root and are refused on a read-only system disk.
- **`mount add --group GROUP`** (21 December 2026; qiang's Request 22): the memory disk belongs to that group instead of the owner's own, so that a group may read what is written in it:
  give `--mode 2750` (setgid), and files made in it belong to the group too. The group must be on the machine (refused otherwise, nothing changed, as a missing owner is).
- **`add --log-group GROUP`** (same date): the program's log may be read by that group. The unit gets `UMask=0027`, and the program's log folder `/data/work/WHO/boot` is given the group and the mode
  2750, so a file of the log is made 0640. The group must be on the machine (refused, nothing changed, otherwise; a failure to give the folder takes the unit back). A sandboxed program's log is in its
  memory disk, so the group is given there, by `mount add --group`. Nothing here makes the group: that is `server-setup service-account`.
- **`add --only-if-exists PATH`** (same date): the unit starts only while that whole path is there (systemd's `ConditionPathExists=`). With the file missing systemd skips the start: no failure, no
  restarts, nothing left in a failed state. `add` then says `not started: PATH is not there: it is started once the file is there`, and `status` and `list` say the same, not "stopped" or
  "failed". The program is added all the same, and starts at once if the file is there. It is for a program that must run only while something is open: `cleanroom open` writes `/run/miao/open`,
  and starts such programs after it (see `cleanroom`). Not for a file that comes and goes while the program runs: the condition is tried at each start, not afterwards.
- **`add --not-if-exists PATH`** (25 December 2026): the reverse: the unit does not start while that file is there, and that is no failure. For a page that must not run while a private drive is open: `--not-if-exists /run/miao/open`. `cleanroom open` stops it and leaves it stopped (`left stopped while the drive is open: ...`); after the close and the restart it starts with the machine as before. A program added earlier has no such line: add it again once.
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
  tunnel yourself. Beside a private drive it shows nothing but that one is open (see "server-card").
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
server-run [--settings FILE] [--dry-run] [--beside-a-drive] [--timeout DURATION] (--server NAME | NAME) COMMAND
server-run [--settings FILE] [--dry-run] [--beside-a-drive] [--timeout DURATION] (--server NAME | NAME) --script FILE
server-run [--settings FILE] [--dry-run] [--beside-a-drive] [--timeout DURATION] [--stdin] [--server NAME | NAME] --args PROGRAM [ARG...]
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

**It asks for a private drive first, like every other call** (27 December 2026; see "Never beside a private drive"): beside one nothing is run, exit 223, with the line `a private drive (/run/miao/open is there, or cannot be looked at): nothing is done beside it`. While the command runs, a shell of it stands in `/data/work` on the server, so that
`cleanroom open` sees it and refuses. The command itself runs in the login's own shell and folder, as before; one that is killed there by a signal comes back as 128 + the signal's number. A dry run shows the command as you gave it, and says that it would ask. **`--beside-a-drive` leaves the question out:** for a person to type who knows that a drive is open, never
for a program or a script, as what the command shows of the drive comes to the Mac and into the log here. Its shell stands in `/data/work` all the same, so `cleanroom close` waits for it or names it; `cleanroom close` itself is typed at a terminal, not through it.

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
| 223 | a private drive is open on the server, or was since its last start, or that cannot be told: nothing was run |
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
server-copy [--settings FILE] [--server NAME] [--dry-run] home [--exclude PATTERN]... [--check] [--verbose] SERVER_PATH... LOCAL_FOLDER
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
folder on the server into LOCAL_FOLDER here. The folder copied into is made if missing. **Where the login is root, `put` works as the account whose the folder is** (or the first folder on the way that is an account's), so that no link of that account leads root elsewhere, and what it copies is that account's; in a folder of root's it is root's, never the number that its owner has on the Mac; a folder that a group or everybody may write in is refused (156, with the way: `--run-as`), and so is one whose owner the server does not know, as copies made before 26 December 2026 left them (156, with the line to type there: `sudo chown -R --from=501 miao: FOLDER`, which changes only what the old copy left; where a link of an account's is on the way, with one that only looks). With `--replace` the folder that is written over counts as well. It reads the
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

- **It replaces nothing unless asked.** Two paths of one command with the same last name (`run1/out run2/out`; large and small letters count as the same, as on a Mac) are refused (2) before anything connects; `after-job --copy` does so for two into one folder. Before copying, it looks whether any name it would make (the
  last part of each path) is already in the folder copied into; if so it copies nothing and names
  them all. With `--replace`, files of the same name are written over. Nothing is ever deleted.
- **It checks the copy.** Afterwards it lists every file copied, with its size, at both ends; a file
  missing or of another size is an error that names it. Then it says, on stdout:
  `server-copy: copied 3 files, 37 bytes to /data/in on gex`.
- **Nothing is brought to the Mac beside a private drive,** by `get` (the look before, the copy, the
  check after it, `--dry-run`), `home` or `ls`, nor by `after-job`'s `--copy`. While `cleanroom` has one
  open there, closes one or backs one up, and after that until the server's next start, it is refused
  (223; `after-job` ends 125, and the results stay on the server). And while one of them is under way a
  shell of it stands in `/data/work` on the server, wherever the files lie: `cleanroom open` and `backup`
  see it there, name it and do not go on. An account that may not enter `/data/work` can bring nothing.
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
  to); anything else (a file, a link, a pipe, a socket) with `os.remove`. One line each: `server-copy: removed /data/work/film/jobs/J1
  on gex (a folder: 2 files, 10 bytes)`. **Where the login is root and another account could put something else in the place of the project's folder** (the folder of the projects is its own), `rm` works as that account, and removes
  only what that account may (159, with a line that shows what lies there, where it may not); where a group or everybody could, it refuses (158: `--run-as`). `--dry-run` makes every check and says `would remove ...`,
  then `nothing was removed (a dry run)`. What is removed lies in the very folder that was looked at: whoever puts
  another, or a link, in a place on the way meanwhile leads it nowhere (158 if that is seen at the look). A removal failing part way is 159, naming what was removed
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
- It never starts or stops a server. **When the connection is lost part-way** (24 December 2026), `put`, `get` and `home` wait until the server answers again (tries after 5, 10, 20 and then
  every 30 seconds, for 30 minutes at most) and copy again, at most five times in all: `put` and `get` from the beginning, over what had arrived, `home` from where it was. Each is said on stderr
  (`server-copy: the connection to gex was lost: trying again in 5s.`, `... connected to gex again, after 5s.`, `... copying again (copy 2 of 5).`). With `put` and `get` a dead link is noticed after a minute.
  **When the server does not answer at the start**, `put`, `get`, `home` and `rm` try again after 5, 10, 20 and then every 30 seconds, for two minutes (`server-copy: gex does not
  answer: trying again for up to 2m.`, `... gex answers, after 35s.`), and then end with 153; the last try may itself take up to half a minute more. What can be refused on the Mac is refused before any
  waiting; `--dry-run` and `ls` ask once. A removal cut part-way is never made again (153): look with `ls`. Any other failure is said at once. When all five were cut, or the server stayed away, the exit is 153 and the copy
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
- **It says, for each path**, what came: `server-copy: home from gex: 3 files came (20.0 MB) of 5 files and folders
  in /data/work/trial/results, into /Users/me/results` (the size is that of the files that came, in thousands: 1 MB is
  1,000,000 bytes; an excluded file is not counted among the files and folders). With `--verbose`, a line before it for
  each file that came: `server-copy: came: results/a.txt` (with `--dry-run`, `would come:`). `--dry-run` says `would bring home from gex: 4 files of 6 files and
  folders in ...; nothing was copied`, and makes nothing here.
- Paths are copied one rsync each, in order, and the first that fails stops it: the rest are not tried.
- It takes a server lacking a line only other steps need, as a plain `get` does.

`get` stays as it was, for a checked one-off copy and for `get --remove`; `home` is for results copied home again and
again. Tried for real against a test machine (13 December 2026), with the commands below:

```
server-copy home --exclude '*.safetensors' "/tmp/home-try/it's a dir" ~/results      # 3 files came (20.0 MB)
server-copy home --exclude '*.safetensors' "/tmp/home-try/it's a dir" ~/results      # 0 files came (0 B)
server-copy home --check --exclude '*.safetensors' "/tmp/home-try/it's a dir" ~/results  # the changed a.txt came
server-copy home /tmp/home-try/nowhere ~/results                                     # exit 155: it is not on the server
```

Its own codes: a server path not given from `/` is 2; LOCAL_FOLDER that is a file, or a path
that is not on the server, 155; no rsync on this Mac 160; rsync exit 23 or 24 for another reason (a file that cannot be
read, or that vanished there while copying) 161; rsync exit 12 or ssh's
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
| 153 | the server cannot be reached (it may be stopped; `put`, `get`, `home` and `rm` try for two minutes first), or the connection was lost and five copies did not get through, or it was not back within half an hour |
| 154 | a name to be copied is already in the folder copied into, and `--replace` was not given |
| 155 | a path to copy or remove is missing, or is not a file or a folder |
| 156 | tar failed, here or on the server (the message says which), the server refused a `put` (the line above the last says why), or the check on the server failed |
| 157 | the copy is not complete: a file is missing or of another size at the far end |
| 158 | `rm`: not this project's to remove (outside its own folder, the folder itself, a link leading out, a `--who` that is not a project's name, or no `projects` line for the server) |
| 159 | `rm`: a removal failed part way (the message names what was removed and what was not) |
| 160 | `home`: there is no rsync on this Mac (`/usr/bin/rsync`) |
| 161 | `home`: the copy is not complete (rsync exit 23 or 24: a file that cannot be read, or that vanished there): run it again to carry on |
| 162 | `home`: rsync failed in another way (the message gives its last line) |
| 223 | `get`, `home`, `ls`: a private drive is open on the server, or was since its last start, or that cannot be told: nothing is brought to the Mac beside one. `put`, `rm` and `get --remove` too: what they did would lie on the drive, or be hidden by it, and be gone or back after the restart |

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
"waiting", "reserved", "idle_since", "idle_minutes"}`, with `"running_beside"`, the others, when several jobs run at once, or `{"problem"}`.

A planned stop (`card stop-after`), and one that failed or did not come, is told on a line of its own, in `card`'s words; in `--json` it is `card`'s `stop_line`, there only if there is something to tell. The dialog of `stop` has it too:

```
Server stop: FAILED at 23:01Z (SHUTDOWN exit 1), after job 5 (lab): the server is still running. It is tried again until 06:43Z.
```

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
| 180 | `stop-after`: card on the server refused it (its words are shown), or could not be asked, or its answer was lost (then the stop may be planned) | `server-card status`, if it says "not known" |
| 181 | `stop --unattended`: card has work on the server, or a `card hold` stands, or card cannot be asked, or the settings have no `card` line for it; the OK given ahead is kept | try later; put the line in |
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
refuses (181), keeping the OK, while `card` says a job runs or waits or the card is reserved, while a `card hold`
stands (it names it), or when `card` cannot be asked. (`stop` by hand names the hold in its dialog, and the answer decides.) It needs `TOTP_SEED` in the environment too, to check the signature. `--dry-run`
checks the OK without using it.

### stop-after: the server stops itself after a job

```
secrets run aws-example -- vmiao-server stop-after 257 --within 12h
```

asks for the OK ("Let the AWS server vmiao stop itself after job 257 ends and the card is empty,
until 20:00Z?", or `--code`), then has `card` on the server plan it (`card stop-after`, above), so
the Mac need not stay awake. It needs the server running, at the address in the settings, with a
`card` line, and `SHUTDOWN` in the server's `card.conf`. `card`'s own words are passed on; a
refusal by `card` is 180, and nothing is planned. If the connection is lost, or there is no answer in 2 minutes, that is 180 too, but `card` may have planned the stop already: it says that this is
not known, and `server-card status` tells; so too when `card` ends with an exit that is no refusal of its own. Before the OK it asks `card` what stands: the dialog names a hold or a reservation that the stop has to wait for, says so if that outlasts the plan
(the server would not stop), and says if the `card` there is of an older release, which forgets a stop that fails. `--dry-run` asks no OK and has `card` say what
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

## ning-server

```
ning-server [--settings FILE] [--server NAME] state [--json]
ning-server [--settings FILE] [--server NAME] start [--retry-minutes N] [--code CODE] [--dry-run]
ning-server [--settings FILE] [--server NAME] stop [--code CODE | --unattended] [--dry-run]
ning-server [--settings FILE] [--server NAME] allow-stop [--within DURATION] [--reason TEXT] [--code CODE]
ning-server [--settings FILE] [--server NAME] firewall [--json]
ning-server [--settings FILE] [--server NAME] let-me-in [--keep RANGE]... [--code CODE] [--dry-run]
```

`vmiao-server` for a machine on Nebius, with its own key and files. It is run on the Mac, through the secret set that
holds the key, so the key is in the environment and nowhere else:

```
secrets run ning-example -- ning-server state
ning: running at 203.0.113.20 since 2027-01-15T06:00Z (2 h 0 min, about 3.60 USD at 1.80 USD an hour)
card: idle since 2027-01-15T06:00Z (2 h 0 min)
```

(from the tests' stand-ins: it has not yet been run against Nebius.) The OK for a start or a stop, `--code`,
`allow-stop`, `stop --unattended` and the check of the host key after a start are as vmiao-server's (see there). What
differs:

- **The settings:** the server's section has `nebius_instance` (`computeinstance-…`), `nebius_project` (`project-…`),
  `nebius_secret` (the secret set's name, for messages) and `hourly_cost` (`1.80 USD`): all four or none. A server
  with `aws_` lines is vmiao-server's, and ning-server says so (170).
- **The key:** the secret set holds `NEBIUS_SERVICE_ACCOUNT_ID`, `NEBIUS_PUBLIC_KEY_ID`, `NEBIUS_PRIVATE_KEY` (the
  PEM text, or, since a secret set holds no value with a line break, the key file in base64 on one line:  `base64 < KEY.pem | tr -d '\n' | secrets set --stdin SET NEBIUS_PRIVATE_KEY`) and, for `--code`, `allow-stop` and `--unattended`, `TOTP_SEED`. For each run ning-server makes a
  folder of its own (mode 700, in the Mac's temporary folder) holding the key (`key.pem`, mode 600) and a settings
  file for `nebius` (`nebius -c FOLDER/config.yaml profile create ning-server … --skip-auth`), and gives every call
  `-c FOLDER/config.yaml -p ning-server`. `nebius` runs with that folder as its home and without the key or the seed in
  its environment, so it reads and writes nothing of your own `~/.nebius`. The folder is deleted when the run ends:
  done, refused, Ctrl-C, the Terminal window closed or a TERM signal (130). The key is never in an argument, a message,
  the record or the state file.
- **Since when:** Nebius does not say when a machine was started, so `state` and `stop` take it from ning-server's
  own record of its last start (`ning-server-state-NAME.json` beside the settings). Started any other way, it says
  "started outside ning-server: since when, not known", and gives no cost so far.
- **The states** are Nebius's, in lower case: starting, running, stopping, stopped, error and others. A start or a stop
  is asked with `--async`, then the machine looked at every 6 seconds until it is running (with a public address) or
  stopped, for 10 minutes at most (176).
- **A stop is asked of Nebius,** never made by shutting the machine down from inside (that only restarts it, and it goes
  on costing). So there is no `stop-after`, and card.conf on such a server has no `SHUTDOWN=` line.
- **`--dry-run`:** Nebius has no dry run, so ning-server looks at the machine, checks a `--code` if one is given, says
  what it would do and asks nothing more of Nebius.
- **Nebius's refusals:** not enough resources (the CLI's exit 25) is 175, and with `--retry-minutes N` it asks again
  every 3 minutes; a refused sign-in (7) names the secret set's three values; a refused permission (15) names what the
  service account needs; any other is 174 with `nebius`'s own `Error:` line, never its trace or request ids.
- **The firewall:** `firewall` reads the security groups on the machine's network card (`vpc security-group get`) and
  their rules (`vpc security-rule list --parent-id GROUP --all`). The network's default group lets everything in and is
  said to. Otherwise it lists the rules that allow TCP on the ssh port, or any port or protocol, by range and name, and
  says whether one lets this Mac's address in. A deny rule over that address keeps it out (182). `let-me-in` adds a rule
  of its own, named `ning-server-let-me-in-YYYYMMDDTHHMMZ` (Nebius's rules have names, not descriptions, and cannot be
  changed), to the first group that is not a default one. It then deletes its own older rules (that name's start),
  keeping any range given with `--keep`, and never another rule. With only the default group on the machine it refuses
  (170): put the machine in a group of its own first.
- **Its files:** `LOG/ning-server-YYYY-MM-DD.log` (the record), `LOG/ning-server-last-code`,
  `LOG/ning-server-stop-allowed.json`, and `ning-server-state-NAME.json` beside the settings. An OK given ahead to
  vmiao-server is not one for ning-server.

**What the service account needs** (made by its owner in Nebius's console): the role
`compute.instance-power-operator` on the one machine (state, start, stop), and, for `firewall` and `let-me-in`, the
right to see and change the rules of its security group (Nebius's `editor` role, on that group alone if Nebius allows
a grant on one group). Then make the secret set with the four values, and try `state` first.

Its exit codes are vmiao-server's numbers for the same meanings, but no 180 (there is no `stop-after`), and 130 for a
run stopped before its end; `ning-server --help` lists them.

## Errors and exit codes: card

| Code | Meaning | What to do |
|---|---|---|
| 0 | done; for `run`, the command's own exit code | |
| 2 | bad arguments (a duration that is not one, no command after `--`) | see `--help` |
| 120 | no folder given, the folder or its `card.conf` is missing, `card.conf` is wrong, the `SERVICES` folder is not there, or `state.json` cannot be read, or the queue cannot be written (a full disk; one that is read-only, as `/data/work` is until the restart after a private drive was open; one with a fault: the message says what to do for each). **`run` ends so, and with 131, only for a job that did not run:** once it ran, card ends as the job did, and says it if the end could not be noted | the message names the fix; a broken `state.json` can be moved aside, losing the queue |
| 121 | refused: `--no-wait` and the job cannot start now, or the server is being stopped (`run`), or the card is reserved for another name; `stop --who`: the job is another name's; `stop-after`: no `SHUTDOWN`, a stop already planned, a job not waiting or running; `cancel-stop --who`: another name's plan; `services --check`: no such service; `window`: no `LONG_WINDOW`, or not the owner; `free`: a job runs or waits, the card is reserved, or card.conf has no `SERVICES` (nothing was stopped) | wait, or ask for the reservation to be released; the message says which |
| 122 | the job was still running at its limit and was stopped | give a longer `--limit` |
| 123 | the command could not be started | check its name and path |
| 124 | `card` itself was stopped (Ctrl-C, SIGTERM); its job was stopped and taken off. A hang-up does not stop it | |
| 125 | `wait`, `stop`: no such job, or it ended too long ago to be remembered; `stop`: it has already ended | `card status` |
| 126 | `release --free`: the `FREE` command failed or could not start; `cancel-stop`: `SHUTDOWN_CANCEL` failed, or is missing once `SHUTDOWN` has run, or the command was stopped by hand while `SHUTDOWN` ran: the plan stays | check `card.conf`; call the shutdown off by hand (`shutdown -c`) |
| 127 | `wait`: the job's `card run` process had gone before it ended | run it again |
| 128 | the job was stopped with `card stop` (for `run` and `wait`) | |
| 129 | `services`: a service file is wrong or unsafe, or the `SERVICES` folder can be written by others than `card`'s user; `services --check`: that, or a command's program is not there | the message says which file and why; `chmod go-w` the folder or file |
| 130 | `run`: a loaded service the job does not use could not be stopped (its STOP failed, could not start, or did not end in 2m), or a service it uses would not start (START failed, could not start, or did not end in 2m) or did not answer within its WAIT; or the service that it would share does not answer while others share it (`--shares`: it is left alone); or `WORK_DISK` in card.conf is not a disk of its own (nothing is started, nothing queued if it is refused when taken; a job that waited is taken off); the job was not run | the message names the service, or the folder: stop the service by hand, or mend its STOP, or restart the machine so that the disk is mounted, and run the job again. Also `run`: `SCOPE=yes` and card is not root, or `SCOPE=user` and the user's user manager is not running (`loginctl enable-linger USER`, as root); `free`: a STOP failed, or more than 500 MiB of the card's memory are still in use after the stops (with `HOLDERS`, what holds it is listed) |
| 131 | the queue's folder, or a file in it (`card.conf`, `state.json`, `lock`, `usage.log`), cannot be read or written by card's user: `card: cannot write the queue in FOLDER (permission denied): run card as the queue's owner, or ask its owner` (or `cannot read`); `log`, `wait --output`: the job's kept output cannot be read. **Told to the queue's own owner,** it names the file that is another account's and the line that gives it back: `...: FOLDER/lock is root's, and the queue miao's: sudo chown -R miao FOLDER` | run card as the user that owns the queue folder, or ask that user; as that user, the line in the message |
| 132 | `install-release`: the release file is refused or cannot be read (damaged, cut short, of another format, a bad name, a member that could write outside its folder), it is older than the current one and `--allow-older` was not given, there is no release to go back to, or a private drive is open: nothing was changed |
| 133 | `install-release`: the release could not be put in its folder, or `current` could not be switched: `current` is as it was |
| 134 | `run`: refused, because root called card against a queue folder that belongs to another user (the account `miao`): a job started by root would run as root and leave root's files in that user's folders; nothing was queued (21 December 2026). Every verb: root called it, and the queue is root's but another account could change or replace it, or is an account's that this machine does not know, or `card.conf` is neither that account's nor root's; nothing was run | run card as that user: `sudo -n -u miao /data/work/server-tools/current/card --dir FOLDER run ...` (the message names the folder), or from the Mac `server-card --run-as miao run ...`; for the others do what the message says: most often give the queue to the account that uses it, `sudo chown -R miao FOLDER`, FOLDER being the real one that the message names: on a link, `chown -R` changes the link alone |
| 135 | `run`: the job was idle (its own `--idle-check` said so) and was stopped for a waiting job; it is not put back (23 December 2026) | nothing: what the job served starts it again when it is next wanted |
| 136 | `run --uses`, `run --keeps`, `services --check`: the service named is not offered on this machine: its file is right, but nothing is at its `ONLY_WHERE` path; nothing was queued, stopped or started (23 December 2026) | use a service that is offered (`card services`), or put what the path names on this machine |
| 138 | `cancel-stop`: the plan is gone, but `SHUTDOWN` may have been asked for already, and that could not be called off: the server may still stop (25 December 2026; it was 0 before) | on the server: `shutdown -c`, and look that it stays up |

Every message goes to stderr, starts with `card:` and says what happened and what to do.

## Testing

```bash
.venv/bin/pytest          # the whole suite: 6614 tests, about ten minutes, coverage 97%
.venv/bin/ruff check .    # lint
```

**Before a commit is called a release** it is tried once with the real thing, from a scratch folder on a server and with nothing installed: a run of `server-job` that ends, one that is stopped and one that meets its limit, with a `systemctl daemon-reload` meanwhile, through root and in an account's own systemd; `server-card install --dry-run` and whose the releases are; a program of `server-boot` added and removed. No stand-in of the suite can show that a real `systemd`, `find` or `cryptsetup` does what we believe. What could not be run is said, and never counts as passed.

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
- 27 December 2026, 18:04Z: **`server-copy get`, `put` and `home`, and `after-job --copy`, refuse two paths with the same last name for one folder** (exit 2, nothing copied): the second was written over the first, and `get --remove` then removed both on the server.
- 27 December 2026, 18:02Z: **`server-setup network status` no longer says "none" where it could not look:** where `ss`, the journal or `nft` cannot be asked, the line says `could not be looked at` and why, and the report does not pass; an address that NetworkManager took counts too. `cleanroom open` counts a page that is just being stopped as running, and refuses where systemd does not say.
- 27 December 2026, 17:56Z: **`card`: a service that does not answer is no longer called gone, unless its HEALTH ends with 3 (down):** it stays on the record as silent, and the next job that does not use it runs its STOP. If you keep a service file: HEALTH ends with 3 where the service is down for certain, STOP with 0 where there is nothing to stop. `card free` with nothing loaded ends with 130 where the card's memory is in use.
- 27 December 2026, 17:56Z: **`card run` stays with its job** when the queue's disk is full, when a look at the queue fails, when somebody sets the machine's clock, and at Ctrl-\\ (as Ctrl-C) and Ctrl-Z (nothing). A job with `--no-wait` is not passed over by a later one.
- 27 December 2026, 17:41Z: **privacy: `server-run` asks for a private drive first, like every other call, and ends with 223 beside one: nothing was run.** A program that runs it: take 223 as a refusal, never as the command's own answer, and never add `--beside-a-drive`, which is for a person to type. A command that is killed by a signal on the server comes back as 128 + N now, where it was 255.
- 27 December 2026, 17:26Z: **safety: after a private drive was pulled out, every `cleanroom close` until the restart ends with 1 and says that not all may have reached the drive;** the second one said "closed and locked: you can unplug it" with 0. The marks of a session also stay while another private drive is open by hand.
- 27 December 2026, 17:26Z: **privacy: `cleanroom close` and `leak-check written` name each place that they cannot look at (ZFS, a network folder, one shared by a virtual machine's host), and end with 1 where it can be written;** `cleanroom open` names it before.
- 27 December 2026, 17:26Z: **safety: `server-boot add` refuses `sh -c LINE` for a program that runs as root (247), and `status` says `NOT SAFE` of one that is there:** put the line in a file in which only root can write, and add that file. An account's own program is asked nothing.
- 27 December 2026, 17:26Z: **`server-setup block keep` goes on beside a private drive,** where it was refused since 16:25Z. `hold`, `update` and `driver install` no longer say that the server stopped answering where the read after a change was refused or failed there: `hold` and `update` end with 220 then, `driver install` with 210.
- 27 December 2026, 16:25Z: **privacy: every call from a Mac to a server asks for a private drive first, whichever command makes it;** `server-run`, `server-up` and the plain look whether a server answers alone do not. New among them are all verbs of `server-setup` that go to a server: `freeze` wrote names of the drive's folders and files into files on the Mac, `memlog report`, `network status`, `inspect`, `baseline` and `accept` showed traces of a session, and `log off` ended its command log. `card-view --here` asks at each look too. `log off` is refused under `read-only on` (244).
- 27 December 2026, 16:25Z: **privacy: the leak check of `cleanroom close`, and `leak-check written`, name each folder too in which something was made, renamed or taken away,** a file whose facts cannot be read, and that FAT (`/boot/efi`) keeps no time of a change. More lines than before are right: read them. `cleanroom open` names the other disks that can be written.
- 27 December 2026, 16:25Z: **safety: a drive that was pulled out while a program had a file of it open keeps the marks of an open drive until it is locked,** and what could not be let go is named. **With no `CARD` line in `/etc/cleanroom.conf`** `open` notes that card is not asked, and `close` ends 1; so does a second `close` after one in which card was not asked.
- 27 December 2026, 16:25Z: **safety: `server-boot add` and `status` look for an account's file in the whole line of a program that runs as root** (`sh -c '...'`, `--flag=FILE`) and in its `--env`. Run `sudo server-boot --here status` once: a `NOT SAFE` that was not there before is to be mended as it says.
- 27 December 2026, 12:45Z: **`server-setup accept --burn-in`: a disk that went away during the run, if only for a moment, is `NOT OK`,** and so is a scratch folder that was unmounted before its turn (nothing is written there), and an `lsblk` that does not answer. The report's folder is made at the start only (237 if it is gone at the end).
- 27 December 2026, 10:50Z: **privacy: every command that shows or touches what lies in `/data/work` is refused beside a private drive now (223): `server-card` with every verb, `card-pause`, `card-view`, `server-job`, `server-hours`, `server-copy put` and `rm`; `after-job` stops waiting (124) and stops no server.** Before, `server-card log` brought the words of a private job to the Mac, and `after-job --stop` could stop a server with a drive open. `server-run` alone does not ask. Every checkout on a Mac must be of this version: see "server-card".
- 27 December 2026, 10:50Z: **privacy: `cleanroom open` looks for a copy that began while the passphrase was typed before it mounts the drive, and where a drive cannot be locked again its marks stay, `/data/work` stays read-only, the logs stay in memory and nothing is started until the restart.** Where `card.conf` has no `SCOPE`, `open` and `backup` refuse whoever stands in `/data/work`, a loaded service too: `card free` stops it first. `close` names a program that was started from the drive wherever it stands; typed in a folder of the drive it says at once `cd /` and the line, or which shells to leave; an account's message bus gets the line that ends it.
- 27 December 2026, 08:50Z: **`card-try` has no `--no-card` any more,** before anybody has used it: a command without the card is `server-run`'s. Each of its steps now stands in `/data/work` on the server to its end, so that `cleanroom open` sees it. After a closed window whose stop card confirmed it ends 226, not 227.
- 27 December 2026, 08:24Z: **privacy: `server-copy home` and `ls`, `get --dry-run` and `after-job --copy` are refused beside a private drive too,** as `get` was (223; `after-job` ends 125 and stops nothing). Each stands in `/data/work` on the server until it has ended, also where it copies from elsewhere, so that `cleanroom open` sees it. **`cleanroom open` and `backup` now refuse somebody who stands in `/data/work` before the passphrase, not after it,** and no longer the shell that they were typed in: `./cleanroom` in the release's own folder works, for `close` too where it is the shell that the drive was opened in. An account's message bus, which stands in `/data/work` where its home is there, stops neither.
- 27 December 2026, 06:12Z: **safety: `server-setup accept --burn-in disks --blank-disk` (and `all`) looks at the disk again right before it writes,** and before each pass that it is still the same disk: one that was swapped or taken out is not written (`NOT OK`). `--out` is written after a stop by hand or a closed window too. A program that cannot be started, or a `smartctl` that hangs, is a line in the report and no longer a traceback or an endless wait. A card that says all but its temperature is told apart from one that does not answer. A stop that comes in the instant in which a load is being started ends that load too: before, it could run on, the card's unwatched for up to its whole time and a minute.
- 26 December 2026, 23:14Z: **privacy: a copy to the Mac and a private drive see each other.** `cleanroom open` and `backup` refuse (3) while a program stands in `/data/work` once the machine's own were stopped, as a `server-copy get` under way does (and a shell of somebody's: `cd /` first); the first look notes them. `server-copy get` is refused (223) while a private drive is open there, and until the server's next start.
- 26 December 2026, 22:59Z: **safety: `server-setup accept --burn-in card` (and `all`) never runs the card's load as root:** `--card-load-as root` is refused (237); name an account that may use the card. This takes the place of the note of 22:08Z. And the load ends a minute after its time even where the burn-in itself was killed or is held by a disk; Ctrl-Z no longer pauses the watch, Ctrl-\ stops it all, and a clock that somebody sets changes nothing. docs/server-setup.md, "accept --burn-in".
- 26 December 2026, 22:08Z: **`server-setup accept --card-load ... --card-load-as root` takes one whole path to a program that is root's alone,** with no arguments and no signs of the shell's; a line for the shell, allowed since this evening, is refused (237). Write what it needs into a small script of root's (`sudo install -m 755 burn.sh /root/`) and name that, or name an account. This takes the place of what the note of 21:01Z says of spellings. And in `all` a disk that hangs no longer keeps anybody from the card, and a card that stops answering as its load ends does not pass.
- 26 December 2026, 21:01Z: **safety: `server-setup accept --burn-in card` (and `all`) ends the card's load whatever else fails:** a scratch file that a failing disk does not let go, a program that the kernel holds, an `nvidia-smi` that hangs (10 seconds a look). What stays behind, a new program on the card too, is `NOT OK` by name. With `--card-load-as root` a path is seen in more spellings (`PATH=/a:/b`, `*`, `~`), and what is not there counts by the folders above it; a file named from the folder you stand in is refused for every account before anything starts (237). docs/server-setup.md, "accept --burn-in".
- 26 December 2026, 20:10Z: **safety: `cleanroom backup MAIN BACKUP --adopt` refuses the backup of another main drive that has lost its mark** (its `cleanroom/code` names that drive): it could be written over, and what MAIN does not have deleted from it, after the two codes were typed. The refusal names the line that brings it up to date from its own drive.
- 26 December 2026, 18:49Z: **safety: `server-setup accept --burn-in card` (and `all`) always wants `--card-load-as ACCOUNT` beside `--card-load`,** root by its name too; without it exit 2, nothing started. (The note of 18:35Z below still let root run the load unnamed.) `--dry-run` says as whom, root too.
- 26 December 2026, 18:36Z: **safety: `server-boot status`, asked by root, says of a program that runs as root whether another account could change what it runs** (`NOT SAFE: ...`), also of one added long ago. Its exit code is as before.
- 26 December 2026, 18:35Z: **safety: `server-setup accept --burn-in card` (and `all`) no longer runs an account's program as root.** Name whom the load runs as: `--card-load-as ACCOUNT`. Without it root runs it only where nobody but root could change what the command names; else 237, nothing started. The load runs in `/`: name files by their whole path. docs/server-setup.md, "accept --burn-in".
- 26 December 2026, 22:50Z: **`card-try` does less, before anybody has used it:** after the command each step is made once; whatever fails, the scratch folder stays, and one line, always the same, says where and how to take it away. At most 100 MB come home. A closed window ends the command and leaves the folder. With `--no-card` the command lives no longer than the connection.
- 26 December 2026, 18:13Z: **new: `card-try`** (model-manager-tools' Request 78): a commit tried on a server's card in one command, with nothing installed; its output and what `--keep` asks for come home before the scratch folder goes. "card-try" above says how. And **`server-card run` stopped with Ctrl-C** while the connection holds now says that the job goes on and how to collect or stop it (exit 130); before, it ended with a traceback.
- 26 December 2026, 17:53Z: **`cleanroom close` and `backup`, where a drive takes over a minute to be written out, say how much still waits in memory,** and again every 5 minutes: a number that goes down says to wait. **`server-card install` stops (144) where the server's card cannot be started (exit 127) though one has worked there** (its folder holds a `state.json`), or where that cannot be told: a hold may stand. Before, it said "there is no card there yet" and went on. `--although-held NAME` is the way past, as for every other doubt.
- 26 December 2026, 17:36Z: **safety: `cleanroom backup --adopt` refuses a drive that was opened as a main drive of its own** (its `cleanroom/code` names it): it could be written over after the two codes were typed. And `close --when-done` says a program once, not again for each file it opens.
- 26 December 2026, 17:21Z: **`leak-check search --since`, after gardener's reading:** it spares only the reading of old plain files on ext4, ten minutes before TIME; names, memory, swap files and other disks are read always; the last line is `search of what changed since TIME passed`. **For private material only on a machine without a swap file, with TIME taken on that machine** (gardener, on 60c231f); turn no swap off before the search. `leak-check watch` names the rings of a command that fails too.
- 26 December 2026, 16:36Z: **`card`: a short job for the service that is loaded goes before a short job that would stop it** (model-bench-tools' Request 60), for three jobs or five minutes at most for the one passed over; `card status` and its `--json` (`passed_over`) say it. Not on any server yet.
The notes of 6 to 25 December 2026 are in [docs/notes-for-users.md](docs/notes-for-users.md).
- 26 December 2026, 16:15Z: **new: `leak-check search --since TIME`** (model-manager-tools' wish): looks into what changed since then alone, by its ctime, and always says what it left out. Not where private material is searched for until gardener has read it. docs/leak-check.md says how.
- 26 December 2026, 16:13Z: **`leak-check watch` names each `io_uring` ring it saw, with its size and flags** (model-manager-tools' wish), after the words it said before: `...strace does not see: 2 rings of 256 entries, flags IORING_SETUP_NO_SQARRAY`. Still exit 3.
- 26 December 2026, 16:04Z: **every line that `card` and `cleanroom` tell a person to type now names our program by its whole path, with `sudo`:** (and since evening: card's two lines for `server-boot` when a sandboxed service cannot start, `install-release`'s way to install anew, and `sudo` before `shutdown -c` and `loginctl enable-linger`) `card hold`'s line that ends a hold, "there is no job N" and "there is no hold N" (`... card --dir FOLDER status`), root's refusal of another account's queue (`sudo -n -u miao .../card --dir FOLDER run ...`), `install-release`'s way back, and cleanroom's lines for `server-boot` and `server-setup`. They named `card` bare, or `./server-boot`, which no shell finds. Only the words changed: no exit code, no `--json`.
- 26 December 2026, 12:36Z: **for whoever writes service files:** a `STOP` ends with 0 where there is nothing to stop (a service that has died, too): one that fails keeps a private drive from being closed. `services --check` reads all of tmux's own options now: a `-S` or `-L` after `-f FILE` is seen.

## Contributing

Dev tools (pytest, pytest-cov, ruff, pylint, radon, vulture) go in a `.venv/` here:
`python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`.
