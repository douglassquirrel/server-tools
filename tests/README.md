# The tests

- `conftest.py` here, for every tier: removes a `SERVER_TOOLS_SETTINGS` set in the user's shell, so no
  test reads the real settings file or writes its log.
- `tier1/`: pure functions (durations, `card.conf`, whose turn it is, the process helpers).
- `tier2/`: `card` against stand-in commands. `conftest.py` gives each test its own state folder
  with a `card.conf` (`OWNER=ana`, `GRACE=5s`), a fake clock that moves only when `card` waits
  (and runs a test's action at a given moment), and `card_main`, which calls `card`'s `main` in
  the test's own process. `test_card_program.py` starts the `card` file as a program, three times.
- `stubs/`: the stand-ins, `/bin/sh` scripts kept in the repository, never written by a test.
  - `record-args`: writes its arguments, each ended by a NUL, to `$CARD_TEST_RECORD`; exits with
    `$CARD_TEST_EXIT`.
  - `ignore-term`: ignores SIGTERM, writes `$CARD_TEST_READY`, then waits to be killed.
  - `long-first-time`: the first time, writes `$CARD_TEST_MARK` and runs until stopped; after
    that, ends at once.
- Another `card` process is stood in for by a real `sleep 300` process, whose number is put in
  the state as that job's process; ending it makes the job "gone".

Run one tier with `.venv/bin/pytest tests/tier1`.

For `after-job` (`test_afterjob_*.py`), `conftest.py`'s `site` fixture makes an invented project
(`servers.conf`, known_hosts, a key that is not one), an invented server's disk (a card queue and
results), and puts `tests/stubs/` first on PATH:

- `ssh`: records every call in `$AFTER_TEST_SSH_LOG`; fails as a lost connection (exit 255) while
  `$AFTER_TEST_SSH_FAILS` counts down (only for commands containing `$AFTER_TEST_SSH_FAIL_IF`, if
  set; with `$AFTER_TEST_SSH_CUT_BYTES`, after passing on that many bytes, as a link lost part-way
  would); otherwise runs the command for the server with sh, here, so the real `card` and `tar`
  answer it.
- `who`: prints `$AFTER_TEST_WHO`'s lines. `tmux`: `has-session` is true while
  `$AFTER_TEST_TMUX/NAME` exists; `$AFTER_TEST_TMUX_EXIT` makes it fail.
- `caffeinate`: writes its arguments to `$AFTER_TEST_CAFFEINATE` and exits.
- `stop-server` and `server-state`: the project's stop and state commands; the first records each
  stop in `$AFTER_TEST_STOPPED`.

For `server-run`, `server_run/`:

- `test_server_run.py` and `test_mending.py`: the suite `server-run` was written against (150 tests), fitted here to this
  project's rules (8 December 2026): what each test checks is unchanged. Each test makes a world of its own in a temporary
  folder, with only PATH and HOME (and coverage's own variables) in the program's environment, PATH holding only that
  test's folder: `ssh` there is a link to `standin-ssh`, a pretend ssh kept in the repository that connects to nothing,
  runs the steps of a plan the test writes, and records its arguments and input. Most tests call `server-run`'s `main` in
  the test's own process (`run_in_process`, which sets up the same environment, folder and umask, catches the output at
  the file descriptors and puts everything back). Those that need a process of their own start the program (through the
  link `server-run`, to the checkout's launcher): signals, a closed output, input of its own, a file size limit (set by a
  small wrapper that then starts the program), and runs whose log entries are told apart by process number. One test
  needs Python 3.10 and is skipped on 3.9.
- `test_shared_settings.py`: this project's own, for what was changed here: `SERVER_TOOLS_SETTINGS`.
- `test_own.py`: this project's own, for three faults found in models' attempts that the given suite does not check:
  two streams sharing one buffer for a line not yet ended, a broken pipe when the command ends before reading its
  script (the stand-in's `"read_stdin": false`), and a secret whose line arrives in two reads.

`servertools/serverrun*.py` (five modules) are counted in the coverage figure, the runs started as programs included (coverage's
`patch = ["subprocess"]`; the run under a file size limit is left out, as coverage could not write its data). They stand
at 96%: the lines not reached are the answers to failures of the operating system that these tests do not cause (a log
that stops taking lines part-way, an output that cannot be read, ssh that cannot be started though it is on PATH, a
settings file that is not UTF-8, a key path left empty) and two narrow timings of a stop.

The clock (Settled 31): `serverrun.main` takes one (`utc()`, `monotonic()`), and every run in the test's own process
is given the harness's `HarnessClock`: UTC time from a fixed start, 2031-02-03T04:05:06Z, moving on with real time, so
no such test depends on the real date or is skipped when the UTC day changes; seconds are real, as these tests time
real processes. `test_clock.py` gives `main` fake clocks of its own. Runs started as programs (signals, closed
outputs, a file size limit, two runs told apart by process number) keep the real clock, and a test of one is still
skipped if the UTC day changes during it. Still as given: waiting on the program and the stand-in by polling every
hundredth of a second, as it is a real process they wait on.

`test_card_leftovers.py` (in `tier2/`) runs real jobs that leave a real `sleep` behind, and looks that it is gone.
card's modules (`card.py` and the `card*.py` beside it, split by concern on 10 December 2026) stand at 99 to 100%: not reached
are a group that empties between card's last look and its SIGKILL (cardjobs.py); in cardservices.py, a service
folder or file owned by another user (a test cannot make one without root); a service file gone between the folder's
listing and its `lstat`; and parse_service's last `elif`, which every key reaches true. In cardjobs.py's
`set_job_start`, the loop's branches for a job not in the state, which cannot happen while it loads.

`test_card_pause.py` (in `tier2/`) runs `card-pause` against the same `site` as server-card's tests: the stand-in ssh
runs the real `card` here, on the real clock. `cardpause.py` stands at 99%: not reached is the picture's line for a
hold waiting on no job (`until` null with no `after_job`), which card never writes. The tests for its later paths
(`--server`, several servers, `--more --dry-run`, card refusing a change, through a small refusing card the test
writes) were written after the code; `kept-scripts/break-cardpause-edges.sh`, outside the checkout, broke two in copies.

`test_server_copy.py` (in `tier2/`) uses the same `site`: the stand-in `ssh` runs the command for the server here, so
the real `tar` and `python3` answer it, and the server's disk is a folder of the test's own. Most tests call
`server-copy`'s `main` in the test's own process; one starts the `server-copy` file as a program.
`test_server_copy_progress.py` gives `main` a clock that moves on a set step each time it is read, so a line is due
after every chunk (a step of 10 s) or never (0.001 s). `tier1/test_tar_count.py` counts tar streams made by Python's
`tarfile` in each format, and hand-made headers for the odd cases (`TarCount`, in `copyprogress.py` since 10 December
2026). `servercopy.py` and `copyprogress.py` stand at 99%: not reached are an
unpacking tar that ends while its last bytes wait in the pipe's buffer (its `close` then fails, and is let pass) and
one branch of a chunk that ends exactly where a header does (in `copyprogress.py`).

`server-copy home`'s tests (`test_copy_home.py`, `test_copy_home_bring.py`) use the stand-in `rsync`, which copies
nothing: call N writes its arguments to `N.args` and where the two links its `-e` names lead, and answers from
`N.out`, `N.err` and `N.code`, in the folder `COPY_TEST_RSYNC` names. `test_server_copy_home.py` puts a recorder in
`copyhome.home`'s place. after-job's copies are real: the `site` sets `copyhome.RSYNC` to the stand-in
`rsync-over-ssh`, which sends the call through the stand-in `ssh` (recorded, and failing as it is told to) to the Mac's
own `/usr/bin/rsync` on the folder that stands for the server's disk (`--rsync-path` names it, since the Mac's rsync
starts a second one by name, and the stand-in `rsync` is first on PATH). They pass with GNU rsync too, as `lmt-code check`
runs them on the server: copyhome reads both rsyncs' totals (`20 B`, `20 bytes`, with commas) since task 75
(13 December 2026; `test_copy_home_gnu.py`).

`test_card_view.py` (in `tier2/`) uses the same `site` for `card-view`: each look's command goes through the stand-in
`ssh`, so the real `card` answers it (`/proc/uptime` is not on the Mac, so the up time is left unknown here; reading it is
tested in `tier1/test_cardview_page.py`). Two more stand-ins: `card-processes`, for a server's `processes` line, prints
one process, the one numbered `$CARD_VIEW_TEST_PID`, with 34000 MiB; `open`, for macOS's, writes its arguments to
`$CARD_VIEW_TEST_OPENED` and fails when `$CARD_VIEW_TEST_OPEN_FAILS` is set. The page is asked over the loopback
(127.0.0.1) while `main` serves it in a thread; one test starts `card-view` as a program and stops it with SIGINT.

For `vmiao-server` (`test_aws_server_*.py`), `conftest.py`'s `aws_site` fixture makes an invented project (a
`servers.conf` whose server has the four aws lines, a known_hosts line for its old address, a key that is not one), puts
invented AWS keys and RFC 6238's test seed in the environment, and sets PATH to `tests/stubs/` and `/bin` only, so the
real `aws` (Homebrew's) and `osascript` (`/usr/bin`) cannot be reached. Four more stand-ins, each finding its canned
answers and writing its calls in `$AWS_SERVER_TEST_DIR`:

- `aws`: writes each call's arguments (and whether `AWS_PAGER` was set); answers the Kth call of a verb
  (`describe-instances`, `start-instances`, `stop-instances`) from `answers/VERB.K.exit`, `.out` and `.err`, the last
  one written repeating.
- `osascript`: opens no dialog; writes its arguments, prints `answers/osascript.out` and `.err`, exits with
  `osascript.exit`.
- `ssh-keyscan`: connects to nothing; the Kth call prints `answers/ssh-keyscan.K.out`, the last repeating.
- `aws-card`: the server's card, for a section with a `card` line (`with_card` in `conftest.py`), reached through the
  stand-in `ssh`, which runs it here: writes its arguments, prints `answers/card.out`, exits with `card.exit`.

`main` is called in the test's own process with the fake clock, so the ten-minute waits and the three-minute capacity
retries take no real time; one test starts the `vmiao-server` file as a program (with `/usr/bin` on PATH for `python3`;
`state` opens no dialog). The fixture checks after every test that `terminate-instances` was never asked for.
`test_aws_server_edges.py` was written after the code, for the paths coverage showed unreached, and each of its tests was
seen to fail on a copy with that path broken (`kept-scripts/break-awsserver-edges.sh`, outside the checkout).
`awsserver.py` stands at 99%: not reached are known_hosts or the settings file becoming unreadable between the start-up
check, which reads both, and the writing of the new address.

`curl`, a stand-in for vmiao-server's `firewall`: writes its arguments, prints `answers/curl.out`, exits with
`curl.exit`; it reaches nothing. `test_card_stop_after.py` (in `tier2/`) gives `card.conf` a `SHUTDOWN` and
`SHUTDOWN_CANCEL` that are the stand-in `stop-server`, which records each call in `$AFTER_TEST_STOPPED`; one test runs
a real `card run` whose job plans the stop on itself, on the real clock. `test_aws_server_allow.py`,
`test_aws_server_stop_after.py` and `test_aws_server_firewall.py` use `aws_site`. `kept-scripts/break-card-stop-edges.sh`
shows the four tests of card's rarer stop-after failures, written after the code, each fail on a copy with that path
broken.

`server-setup`'s tests (`tier1/test_server_setup_check.py`, `tier1/test_server_hold_parts.py`,
`tier2/test_server_setup.py`, `tier2/test_server_hold.py`, `tier2/test_server_setup_hold.py`) answer from the stand-in
`ssh`: phase 1's with one file for every call (`AFTER_TEST_SSH_ANSWER`), hold's with a folder of answers, one for each
call in turn (`AFTER_TEST_SSH_ANSWERS`: `N`, `N.err`, `N.code`, `N.hang`, and what call N was sent kept in `N.in`).
`hold`'s changing script is itself run under `sh` with `record-args` linked in as `apt-mark`, so the names and lines
it is given reach apt-mark and the file exactly, however awkward. `serverhold.py` stands at 96%: not reached are a read
failing after a change that failed (it says the server is not answering), the lost connection during `hold off`'s
change (the same path as `on`'s, which is tested), the after-change words for a file "not as it should be" (status's
are tested) and an action argparse cannot give; `serversetup.py` at 96%, its rarer failures of the operating system.

`server-setup driver`'s tests (`tier1/test_server_driver_parts.py`, `tier2/test_server_driver.py`,
`tier2/test_server_setup_driver.py`) answer from the same folder of ssh answers, and the OK's dialog is vmiao-server's
stand-in `osascript` (`AWS_SERVER_TEST_DIR`), which opens nothing. `serverdriver.py` stands at 97%: not reached are a
`-server-open` driver whose name has no branch number, a dialog that cannot be started at all (an OSError, not a
non-zero exit), the read after an install passing its time limit (its lost connection is tested), and an action
argparse cannot give.

`server-boot`'s tests (`tier2/test_server_boot.py`, `tier2/test_server_boot_cli.py`) run on an invented `/etc`, `/proc`, `/data` and `/opt` under a folder (`serverboot.ROOT`), with the stand-in
`stubs/boot/systemctl` on PATH: it records each call in `$BOOT_TEST_DIR/calls`, answers `show` from a file for each unit (or the answer of a unit that does not run), and changes that answer on start,
restart, stop and enable. The answers are as Ubuntu 26.04 gave them on 19 December 2026. `serverboot.py` stands at 97%: not reached are a stop whose answer `systemctl show` cannot give a number for, a
timestamp that is not a number, and the unit's first line unreadable after it was found (rare failures of the operating system); `serverbootcli.py` at 100%.
