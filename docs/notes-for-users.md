# Notes for users: 6 to 24 December 2026

What changed for those who use the commands, moved here from the README word for word. The newer notes are in the [README](../README.md#notes-for-users).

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

Those of 19 December 2026, the newest first:

- 19 December 2026: `accept` and `network status` end with six more lines, read only: ssh logins with a password (a fault only after a login with a key is shown), ssh login as root, what listens on the network (ssh only), what listens on this machine only, the firewall, and the time in UTC with the time zone and network time (to note). Miao's tasks 125 to 129, tests first. `first-boot` has the firewall step (ufw, ssh from the home network only; Miao's task 130), not yet tried on a machine. Squirrel's yes, 10:35Z.
- 19 December 2026: `server-card bundle` and `card install-release` are new (qiang's Request 14): a project's committed files as one checked release file for the T7 and, at the box, by hand, its install with the old release kept, `--allow-older` and `--back NAME`; they work with the read-only root on (only `/data/work` is written) and need no card folder. Written by Miao through `lmt-code` (tasks 119 to 124, tests first; one mending round). Tried on a throwaway Ubuntu machine with a second disk as the stick, across two restarts with the read-only root on (`kept-scripts/try-install-release.sh`); not yet on the real box or a real stick. `server-card install` is unchanged.
- 19 December 2026: `server-setup folder-links` is new: folders on `/data/work` and links to them (`/data/hf`, `/data/card-queue`), so that what is written there is kept under the read-only root. `read-only on` is refused where `/data/work` is not a disk of its own (`--work-on-the-system-disk` for a test machine). Written by Miao through `lmt-code` (tasks 116 to 118; 116 in three rounds, the others in one), tried across two restarts on a throwaway Ubuntu machine.
- 19 December 2026: `server-setup network open` run again on a window that is open now moves its limit (counted from now; the start stays), and takes 1 to 365 days (it was 1 to 14); it used to refuse with 241. Written by Miao through `lmt-code` (tasks 114 and 115, one round each, adopted as they were); tried on a throwaway Ubuntu machine.
- 19 December 2026: `server-card install` carries `server-boot` too, with `card`, `server-job` and `servertools/` (Miao's task 113, one round).
- 19 December 2026: `server-boot` is new: a program of a project's kept running from the machine's start (`add`, `list`, `status`, `stop`, `start`, `restart`, `log`, `remove`), asked for by
  in-house-tools for its page on Miao. The flags were written by Miao through `lmt-code` (task 112, two rounds) and its module begun the same way (task 111, three rounds) and finished by hand
  (Squirrel, question 105: "finish it"). Tried across a restart on a throwaway Ubuntu 26.04 machine; not yet on Miao.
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
- 20 December 2026: `server-setup first-boot`'s firewall step now refuses a session that comes from outside the home network, as it was meant to: its read ran under `sudo`, which drops `SSH_CLIENT`, so the guard had never seen an address. A session whose address sshd cannot tell (a Lima machine's tunnel says `UNKNOWN`) leaves the firewall off, with a note. The step itself was tried on a clone of the Lima machine: on, one rule, ssh answers, a restart keeps it, a second run changes nothing; `sudo ufw disable` at the keyboard turns it off.
- 21 December 2026: **`server-setup service-account --home FOLDER`** (qiang's guidance, Squirrel: a real home for `miao`; written by Miao, tasks 182 and 183): the account's home is a folder that is root's and that the account cannot write in, so `~/.NAME.conf` files can be found there; refused when its parent is not root's or others can write it (the sticky bit does not help an owner). See docs/server-setup.md, "service-account". Built, tried on Lima, and applied on virtual Miao on 22 December 2026 (`/data/work` root's again; the home `/data/work/miao-home`; `usermod` refuses an account with running processes, so the two units that run as miao were stopped and started again for it).
- 21 December 2026: **card runs a service's START, STOP and HEALTH with `SHELL=/bin/sh` when its own `SHELL` cannot sign in** (`/usr/sbin/nologin`, `/sbin/nologin`, `/bin/false`, `/usr/bin/false`; qiang's ask at Squirrel's word, after film-director-tools' job 2352 failed): through `sudo -n -u miao` a job's `SHELL` is miao's login shell, and `tmux new-session -d -s NAME "command"` runs its one string through `$SHELL -c`, which for `nologin` ends at once, so nothing started, tmux still said 0 and card waited five minutes for a port that never opened. Now card hands the service's lines `SHELL=/bin/sh`: no service file changes, and `miao`'s login shell stays `nologin`. A real shell, and every other variable, are left as they are; card's own environment is not changed. Written by Miao (task 184).
- 21 December 2026: **`card run` refuses root against a queue owned by another user (exit 134), and `server-card --run-as USER`** (qiang's ask, Squirrel: refuse; the blizzard film's jobs had run as root): on virtual Miao the login is root, so a film's card jobs ran as root and left root's files and a root-owned ComfyUI behind. Now `card run` called by root against a queue folder owned by someone else (`miao`) says so and queues nothing; run card as that user: from the Mac `server-card --run-as miao run ...`. `status`, `usage`, `reserve`, `release` and the other verbs, and a dry run, are as they were for root. A project that calls card through `server-card` or `server-run` as the login adds `--run-as miao`. Written by Miao (tasks 180 and 181).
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
- 21 December 2026: **a casual sandbox (model-manager's Request 49), written by Miao and tested here, tried on a Lima machine on 21 December 2026 (not yet on virtual Miao):** `server-boot --here mount add|remove|list|status` (a memory disk), `server-boot --here add --sandbox SET` (the program's unit sandboxed, its output in the memory disk), a service file's `SANDBOX=SET` line in card (START in a transient unit, STOP of the unit first), and `card run --no-output`. The set is `/etc/card-sandbox/SET.conf` (`MEMORY=` and `ALLOW=` lines only). Nothing changes for a program or a service without them.
- 22 December 2026: **A settings file may name a default server**: `default = NAME` under `[project]`. With several servers in the file, a command given no `--server` uses that one, where it asked which before. It must name a server of the file. See "The settings file". `vmiao-server` also refuses a shortened flag now (exit 2), as every other command does.
- 22 December 2026: **`server-setup read-only on` now also turns off a start without an initramfs**, and `status` says when one happened
  (found on virtual Miao: AWS's Ubuntu cloud image sets `GRUB_FORCE_PARTUUID` in `/etc/default/grub.d/40-force-partuuid.cfg`, so GRUB's first entry
  loads no initramfs, and dracut never reads `rd.overlay`: the disk stayed writable after the restart). Our file now also holds `GRUB_FORCE_PARTUUID=`
  (the image's file is not touched). If GRUB's settings still start without an initramfs after `update-grub`, `on` refuses (245) and puts back what was
  there. An earlier setting of ours is written anew rather than "nothing to do". `status`: "the next start: read-only, but GRUB starts the machine
  without an initramfs first ..." (not ok). A new check, "the last start", appears when `rd.overlay` was on the running kernel's line but no layer
  was made: "without an initramfs, so rd.overlay was not read" (from systemd's `InitRDTimestampMonotonic`). Written by Miao (task 193), with one
  fix here. An ordinary Ubuntu install has no such file: `ls /etc/default/grub.d/` shows it.
- 22 December 2026: **`card free`** (film-director-tools' Request 29; written by Miao, tasks 190 to 192, with two one-line fixes here):
  stops every loaded service so that the card is empty. It refuses while a job runs or waits or the card is reserved (121), and takes
  `--dry-run` and `--reserve DURATION --who NAME`. A new optional card.conf line, `HOLDERS=`, names what still holds the card's memory.
  From the Mac it is `server-card SERVER free`. See "card free".
- 22 December 2026: **`SCOPE=user` in card.conf** (qiang's ask, Squirrel: "Do both"; written by Miao, tasks 188 and 189): when card runs as
  an ordinary user (the account `miao`), each service's START runs in a scope of that user's own user manager. A service then outlives the
  `server-job` or ssh session whose card job started it, and only its STOP ends it. This mends the shared model that died with the film's
  `server-job` on virtual Miao. It needs linger on for the user (`loginctl enable-linger miao`, as root). Without linger card refuses the
  job plainly (130). Tried on a Lima machine (all of qiang's checks passed), then on virtual Miao with a real shared model (in use there since 14:16Z). **And card takes a silent service
  off its record when a job is queued** (tasks 186 and 187, with its import added here), not only at a job's end, so `card status` stops listing a service killed from
  outside. Nothing changes for a card.conf without `SCOPE=user`, but for that record.
- 23 December 2026: **`card usage` counts the time a job ran before it was stopped and put back in the queue** (for a reservation, or for a short job by day); that time was left out before. `usage.log` has a line for each time such a job ran, with the same `id`, and `card usage` counts the job once. Time lost before the server has this release stays lost.
- 23 December 2026: **`server-card log JOB` is new**: card's own `log` on the server, so a job's kept output is read from the Mac at once, whether the job waits, runs or has ended.
- 23 December 2026: **`server-copy put` of a folder that holds a read-only folder (mode 555, say) now works for a user on the server who is not root** (`--run-as miao`): it ended in exit 156 before, part of the files copied, because the Mac's `tar` packs a folder's files some way after the folder and the server's had by then set its mode. The server's `tar` is now told to set folders' modes last (`--delay-directory-restore`, GNU tar's own option).
- 23 December 2026: **`card log JOB` and `card wait JOB --output` say the same plain line and exit 131 also where card's user may not enter the folder `output/` at all**. Before, on a server with a recent Python (Ubuntu 26.04's), it said that the job "kept no output", exit 0, **which was not so**; with an older Python it ended in a traceback. So with `server-card`, give `--run-as` the queue's owner to read a job's output.
- 23 December 2026: **which server a command uses is now decided in one place for all nine commands that reach one**: the rule, the words and the exit codes are as they were, but for `server-job` with a settings file that names no server, which now says `server-job: FILE names no server` as the others do (exit 200, as before).
- 23 December 2026: **card gives a service's START, STOP and HEALTH `SHELL=/bin/sh` also when card itself was given no `SHELL`, or an empty one** (model-manager-tools' Request 53): a job started by systemd, as `server-job` starts one, has none, and `tmux new-session -d -s NAME "command"` then takes the user's login shell; for a user who cannot sign in the command never ran, and card waited until the service's time was up (exit 130). A real shell is left as it is, and so is the environment of the job's own command: a job that uses tmux itself sets `SHELL` itself.
- 23 December 2026: **card no longer says "before it started" of a job that had run**: a job stopped and put back in the queue (for a reservation, or for a short job by day) and then taken off while it waits to run again is said to be "taken off ... while it waited to run again", in `card status`, `card wait`, `card stop` and its own `card run`'s last line. Exit codes are as they were (124, 128). `state.json` gains a key `ran` on such a job, and on the record of such an end; a program that reads the file need do nothing.
- 23 December 2026: **`card log JOB` and `card wait JOB --output` say one plain line and exit 131 when the job's kept output cannot be read** (a file left by another user, say), where they ended in a Python traceback before. `card wait JOB` without `--output` is as it was: it never opens the file, and gives the job's own code. **And the help of `server-setup` names every command behind exits 210 and 244** (`driver list` too gives 210 when `ubuntu-drivers list` fails; `log on` too gives 244 under the read-only layer): words only, no code changed its meaning.
- 23 December 2026: **`server-setup log on` is refused (exit 244) while the server's system disk is read-only under `read-only on`**, as `update`, `driver install` and `first-boot` are: what it writes would be gone at the next start, and the command log with it. It refuses before a folder of `--packages` is looked at and before the OK is asked, in a dry run too; run `read-only off --here` at the machine and restart it first. A log already complete is still said to be (exit 0), and `log status` and `log off` are as before.
- 23 December 2026: **`server-setup driver list` and `driver install` now say why when `ubuntu-drivers list` itself fails on the server**, with its exit code and the last line it said, and end with exit 210 (`driver list` ended 0 before, saying only that no driver is offered). A list that works is said as before.
- 23 December 2026: **what `server-setup` says as it goes is written at once**, so in a log made with `COMMAND >> LOG 2>&1` a refusal no longer comes before the lines said earlier. And `server-card install`'s message for an argument it does not take now names `--sudo`.
- 23 December 2026: **`server-setup accept` says Secure Boot's state, in one more line at its end**, and the file of expected values takes `SECURE_BOOT=on` or `SECURE_BOOT=off` (`docs/server-setup.md`, "accept"). The state is read from the firmware's own variable, with nothing to install; on a machine started by BIOS the line says it cannot be read. With the key in the file, a state that differs or cannot be read is `NOT OK` (exit 234); without the key the line is only noted, so a file that passed before still passes. A report now has one line more.
- 23 December 2026: **`server-setup update --here --packages FOLDER` now works out what the upgrade would leave before it changes anything**, and refuses (new **exit 184**, in a dry run too) an upgrade after which the kernel booted next would not have the NVIDIA module of the driver's version: a new kernel whose modules are not in the folder, or a driver apt would keep back while it brings the kernel. When they agree it says so in one line before it asks for the word. Nothing else of the command changed; `update` over ssh is as before. Going back to a previous driver at the machine is not built. See docs/server-setup.md, "update".
- 23 December 2026: **a card service file may say `ONLY_WHERE=/whole/path`** (model-manager-tools' Request 52): the service is then offered only on a machine where something is at that path. Where it is not, `card services` names it apart (`NAME: not offered on this machine: PATH is not there`) with no exit 129, and `services --check`, `run --uses` and `run --keeps` refuse it with the new **exit 136**. **For whoever reads `card services --json`:** it has a third list now, `not_offered`, always there; `services` and `unusable` are as before. **For whoever writes service files:** a card older than this one calls a file with the line unusable, so add the line only once every machine's card knows it. Files without the line are as before. See "card services".
- 23 December 2026: **`card run --stoppable --idle-check COMMAND` is new**: a job that holds the card while what it serves is doing nothing (a chat model nobody is using) no longer keeps other jobs waiting. While another job waits that could start, card runs the job's own check (a program and its arguments, as one argument; no shell); when it exits 0 the job is stopped and ended, not put back (new exit code 135), and the waiting job starts. Anything but exit 0 leaves the job running. A job without the flag is as before; so are reservations and the long-jobs window. For those who queue jobs behind such a job: nothing to change.
- 23 December 2026: **`server-setup update --here --packages FOLDER` is new**: the deliberate update of a machine with no network, run at its own keyboard as root, from a folder of packages on a drive (made by `packages fetch`) and from nowhere else (`docs/server-setup.md`, "update"). The folder is checked first (exit 188); the OK is the typed word `update`; the hold is let go and put back; **it does not restart the machine: it says to.** Under the read-only layer it is refused (exit 244) with the order to follow. New exit code 185: refused before anything was changed (it needs root, or the read failed). `update` over ssh is as before.
- 23 December 2026: **`server-setup driver install --packages FOLDER` is new**: the NVIDIA driver and its utilities come from a folder of packages on the server (made by `packages fetch`) and from nowhere else, with no network (`docs/server-setup.md`, "driver"). `ubuntu-drivers` is asked with the folder as apt's only source, so the driver chosen is one the folder offers; the folder is checked on the server first (exit 188) and a package of the driver that is not in it is named (exit 189), before the OK is asked. **A folder for the driver must hold the driver's own package, `nvidia-driver-NAME`, as well as the three that are installed**: name it to `packages fetch` too. Without the flag `driver install` is as before.
- 23 December 2026: **`server-setup first-boot --packages FOLDER` is new**: the full upgrade, the packages named with `--package` and `ufw` come from a folder of packages on the server (made by `packages fetch`) and from nowhere else, with no network (`docs/server-setup.md`, "first-boot"). The folder is checked on the server first (exit 188) and a package that is not in it is named (exit 189), before the OK is asked; the number of upgrades it plans with is counted from the folder. Without the flag first-boot is unchanged. Mind the two flags: `--package NAME` names a package, `--packages FOLDER` the folder.
- 23 December 2026: **`server-setup log on --packages FOLDER` is new**: tlog and auditd are installed from a folder of packages on the server (made by `packages fetch`, on a drive plugged into the server) and from nowhere else, with no network (`docs/server-setup.md`, "log"). The folder is checked on the server first (exit 188 when it is not as listed) and a package that is not in it is named (exit 189), before anything is installed and before the OK is asked. Without the flag `log on` is unchanged. The same flag on `first-boot`, `driver install` and `update` is not built yet.
- 23 December 2026: **`server-setup packages fetch` is new**: it makes the folder of Ubuntu packages that `packages check` checks and that a machine with no network will install from (`docs/server-setup.md`, "packages"). It runs on an Ubuntu machine that has a network (on a Mac, a Lima machine), asks apt for the names you give and all they depend on, for one release and one architecture, with an empty record of what is installed, and writes the index, `MANIFEST` and `SHA256SUMS`. `--dry-run` says how many packages and how many MB would come. Exit 186 when it refuses (nothing downloaded), 187 when the download or the writing fails. The flag that installs from such a folder is not built yet.
- 23 December 2026: **`server-setup packages check --packages FOLDER` is new**, the first part of installing Ubuntu packages from a drive on a machine with no network (`docs/server-setup.md`, "packages"). It checks a folder of `.deb` files beside its `SHA256SUMS`, its index and its `MANIFEST`, reads only, and ends with exit 188 when anything is not as listed. The command that makes such a folder and the flag that installs from it are not built yet.
- 23 December 2026: **card no longer takes a service off its record while another job is still starting it.** A job queued while a running job's service was starting (a big model takes minutes) got no answer from that service's HEALTH and said "is gone (HEALTH says nothing answers): taken off the loaded record"; `card status` then showed the service as "not started by card", without the job that started it or since when. Now card marks the running job while it starts a service (`starting` in the job's entry of `state.json`, there only during the start), and the check made when a job is queued passes over that service. Nothing to change in how card is called; a program that reads `state.json` may see the new key.
- 23 December 2026: **`server-job --here` run by a service account with linger (such as `miao`) runs in that account's own systemd manager**, with no sudo. A program running as `miao`, such as a page, can now start and stop its own runs. Root, accounts without linger and `--run-as` are as before. Runs started before this are read as before. See "server-job".
- 23 December 2026: **New command `ning-server`**, which starts, stops and looks at a server on Nebius, as `vmiao-server` does on AWS. It works through Nebius's own `nebius` tool and a service account's key held in a secret set. A stop is always asked of Nebius. See "ning-server". It has not yet been run against Nebius: the service account and the secret set come first.
- 24 December 2026: **`leak-check watch --only-in FOLDER -- COMMAND` is new**: it runs a command and names every path that it wrote outside the folders given, also what it deleted again, which `search` cannot see. See [docs/leak-check.md](docs/leak-check.md).
- 24 December 2026: **Ctrl-Z does nothing to `work-backup` while it runs**, so the drive is never left open by a paused run. **With an older release:** "Stopped" or "suspended" after Ctrl-Z means paused, and the drive is still open: type `fg` and let it end.
- 24 December 2026: **`work-backup --allow-deletions` can make room on a full drive**: it lists the files and asks first, and looks at the room after. If there is still too little, it ends with 4, as files were taken off. With `--dry-run` it counts the room that the deletions would make.
- 24 December 2026: **`work-backup` says "gone from the machine" and "this file is lost" only after a look at the machine.** A file that is no longer in a list, whose list has a wrong line, or that `NEVER=` bars now is "not among what is copied now". The question before a deletion says how many of the files are gone from the machine; it no longer says "They are nowhere else".
- 24 December 2026: **`work-backup` ends in words, and with 4, when the drive goes while the files are compared**, and writes out odd characters in every name it says; both could end in a traceback.
- 24 December 2026: **`work-backup` says "is locked: you can unplug it" only when it has locked the drive itself.** Until now, a run stopped (Ctrl-C, a closed window, a kill) just after the passphrase was typed could leave the drive unlocked and still say that it was locked; so could one stopped as the locking began; and Ctrl-\ at any moment left it unlocked and said nothing. Now the drive is locked however the run is stopped, and if that fails, or cannot be known, it says "NOT locked" and ends with 4. The first stop is the only one heard: another Ctrl-C does not cut the locking off. No real case is known. **With an older release:** do not stop work-backup just after typing the passphrase; if it is stopped there, do not believe "is locked", restart the machine before unplugging the drive. And do not press Ctrl-\ while work-backup runs; if you did, restart the machine before unplugging the drive.
- 24 December 2026: **`server-setup update` says that the hold was put back only when it was.** If putting it back fails, it now says that the hold may be off, and how to look and mend it. The exit codes are as before.
- 24 December 2026: **`server-setup accept` no longer says 0 errors for a card that did not answer.** The count of the card's errors is "not known", to note, when the kernel's log cannot be read.
- 24 December 2026: **`server-setup inspect`, `check` and `baseline` refuse a read that failed on the server** (exit 220, with its last error line); `baseline` then writes no file.
- 24 December 2026: **`cleanroom open --pages-stopped`**, for a private training: the programs that start with the machine stay stopped while the drive is open. Without it `open` starts them again, as before.
- 24 December 2026: **`cleanroom open` says what other accounts can reach at the top of the drive**, if the top folder lets any through: the drive is open, and the exit code is 1. A drive whose top folder is mode 700 has nothing said of it.
- 24 December 2026: **`cleanroom open` keeps a new drive's name on the drive itself before it goes on.** Until now a drive pulled out within seconds of its very first opening could keep an empty name, and was then refused from that day on ("this drive says that it is , not c07"). Such a drive opens again now: its name is written anew, and `cleanroom` says so and asks you to look whether all the files of that session are there.
- 24 December 2026: **New command `work-backup`**, for a machine with no network: once a month it copies what each project names in `backup.list`, at the top of its release, onto an encrypted drive, and checks it. See "work-backup".
- 24 December 2026: **`server-copy put`, `get`, `home` and `rm` keep trying for two minutes when the server does not answer at the start** (film-director's ask), then end with 153 and the same message as before. So a stopped server is said after two minutes, not at once: ask `server-up` first if you only want to know. `--dry-run` and `ls` still ask once.
- 24 December 2026: **`card status --json` shows the user that ran each job**: `user`, the login name `card run` ran under, on the running job, the waiting ones and the ended ones (and so in `state.json`). The plain `card status` and `usage.log` are as they were. A job queued before the server has this release has no `user`; a program that reads the JSON should pass over keys it does not know.
- 24 December 2026: **`server-setup block on` lets the server renew its own address** (DHCP, udp from port 68 to port 67). Until now a block stopped the renewal, so a long one could have cost a server its address, and ssh with it. Every other new outgoing connection is blocked and logged as before. A block already on keeps the old rules until it is ended and put on again.
- 24 December 2026: **`server-copy put`, `get` and `home` go on by themselves after a lost connection** (film-director's Request 17): once the server answers again the copy is made again, at most five copies in all, `home` carrying on from where it was. Exit 153 now comes only after that, or at once when the server never answered. `put --replace` and `home` first ask the server once whether it answers. `ls`, `rm` and dry runs are as they were.
- 24 December 2026: **`server-card run` and `server-card wait` survive a lost connection** (film-director's Request 17): they connect again and go on waiting for the same job, and end with the job's own exit code. After a cut the job's whole output is printed again from its beginning, so some lines come twice on stdout. Exit 143 now comes after half an hour without a connection, or at once when the server never answered. A dead link is noticed after 1 minute, not 3. Nothing is needed on the server.
- 24 December 2026: **New command `server-hours`**: how many hours a server was up, what its card did in them (busy, loading, idle) and what each cost, by day, by project and by service; it reads only. See "server-hours".
- 24 December 2026: **a job's line in card's `usage.log` has three more facts**: `name`, `uses` (its services) and `taken` (when card took it off the queue, before its services loaded). `from`, `to` and `card usage` are as they were; lines written before the server has this release stay without them, so `server-hours` can say the loading and the services only from then on. A program that reads the log should pass over keys it does not know.
