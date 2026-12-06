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

No test is marked slow. Run one tier with `.venv/bin/pytest tests/tier1`.
