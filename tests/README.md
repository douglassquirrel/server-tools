# The tests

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

- `test_server_run.py` and `test_mending.py`: the suite `server-run` was written against (150 tests), kept as it was given,
  so that it can be run again unchanged. Each test makes a world of its own in a temporary folder and starts the program
  (through the link `server-run`, to the checkout's own) with only PATH and HOME in its environment, PATH holding only that
  test's folder: `ssh` there is a copy of `standin-ssh`, a pretend ssh that connects to nothing, runs the steps of a plan
  the test writes, and records its arguments and input. **Marked slow** (`conftest.py`), because every test starts the
  program as a process and waits on real pipes and signals: about a minute in all. One test needs Python 3.10 and is
  skipped on 3.9.
- `test_shared_settings.py`: this project's own, for what was changed here: `SERVER_TOOLS_SETTINGS`.

`server-run`'s lines are not counted in the coverage figure: it is one file started as a program, not imported.

`test_server_copy.py` (in `tier2/`) uses the same `site`: the stand-in `ssh` runs the command for the server here, so
the real `tar` and `python3` answer it, and the server's disk is a folder of the test's own. Most tests call
`server-copy`'s `main` in the test's own process; one starts the `server-copy` file as a program.
