"""server-run reads the time only from the clock it is given (Settled 31; PLAN.md, "server-ssh", the injectable clock).

main(argv, clock=None): clock.utc() is the UTC time now (the log entry's start time, the day's log, the days whose
unfinished entries are marked, the log a dry run names); clock.monotonic() is seconds for measuring (the run's start
is its first reading, the seconds taken, the --timeout limit). These tests are this project's own, written before the
code, in the given suite's world (test_server_run.py); each run is in this process, its main handed a fake clock.
"""
import datetime
import os
import re

from test_server_run import COMMAND, HEADER_RE, ServerRunTest, dead_pid, hang, out

FAKE_NOW = datetime.datetime(2031, 2, 3, 4, 5, 6, 700000, tzinfo=datetime.timezone.utc)
FAKE_DAY = "2031-02-03"


class FakeClock:
    """A fixed UTC time; monotonic gives `first` at its first reading and `later` at every reading after."""

    def __init__(self, first=1000.0, later=1000.0):
        self.first, self.later, self.read = first, later, 0

    def utc(self):
        return FAKE_NOW

    def monotonic(self):
        self.read += 1
        return self.first if self.read == 1 else self.later


class ClockTests(ServerRunTest):

    clock = None

    def main_options(self):
        return {"clock": self.clock}

    def the_log(self, day=FAKE_DAY):
        return os.path.join(self.log_dir, f"{day}.log")

    def test_the_entry_s_start_time_and_the_day_s_log_come_from_the_clock(self):
        self.clock = FakeClock()
        self.plan(steps=[out("ok\n")])
        result = self.run_program(self.args("gex", COMMAND))
        self.assertEqual(result.code, 0, f"stderr was {result.err!r}")
        self.assertEqual(self.log_files(), [self.the_log()])
        header = HEADER_RE.match(self.read_lines(self.the_log())[0])
        self.assertEqual(header.group(1), "2031-02-03T04:05:06Z")

    def test_the_seconds_taken_come_from_the_clock(self):
        self.clock = FakeClock(first=1000.0, later=1042.5)
        self.plan(steps=[out("ok\n")])
        result = self.run_program(self.args("gex", COMMAND))
        self.assertEqual(result.code, 0, f"stderr was {result.err!r}")
        entry, _, _, after = self.entry_of(result.pid)
        self.assertEqual(after[-1], f"[{entry} exit 0, 42.5 s]")

    def test_the_time_limit_is_judged_by_the_clock(self):
        self.clock = FakeClock(first=1000.0, later=1031.0)
        self.plan(steps=[hang()])
        result = self.run_program(self.args("--timeout", "30s", "gex", COMMAND))
        self.assertEqual(result.code, 126, f"stderr was {result.err!r}")
        entry, _, _, after = self.entry_of(result.pid)
        self.assertEqual(after[-1], f"[{entry} unfinished: time limit 30s, 31.0 s]")
        self.assertLess(result.seconds, 10, "the limit was judged by the real clock")

    def test_a_dry_run_names_the_log_of_the_clock_s_day(self):
        self.clock = FakeClock()
        result = self.run_program(self.args("--dry-run", "gex", COMMAND))
        self.assertEqual(result.code, 0, f"stderr was {result.err!r}")
        self.assertIn(f"would log to: {self.the_log()}", result.out.decode("utf-8"))

    def test_unfinished_entries_are_marked_in_the_clock_s_day_and_the_day_before(self):
        self.clock = FakeClock()
        os.mkdir(self.log_dir, 0o700)
        olds = {}
        for day, entry in ((FAKE_DAY, "0a0a0a"), ("2031-02-02", "0b0b0b")):
            olds[day] = [f"[{day}T00:00:01Z {entry} pid {dead_pid()}] gex (root@203.0.113.7:22)", f"{entry}$ train"]
            self.write(self.the_log(day), "".join(line + "\n" for line in olds[day]), 0o600)
        self.plan(steps=[out("ok\n")])
        result = self.run_program(self.args("gex", COMMAND))
        self.assertEqual(result.code, 0, f"stderr was {result.err!r}")
        for day, entry in ((FAKE_DAY, "0a0a0a"), ("2031-02-02", "0b0b0b")):
            lines = self.read_lines(self.the_log(day))
            self.assertEqual(lines[:3], olds[day] + [f"[{entry} unfinished: no end was recorded]"], day)
        self.assertTrue(re.match(r"\[2031-02-03T04:05:06Z ", self.read_lines(self.the_log())[3]))


class HarnessClockTests(ServerRunTest):
    """The harness gives every in-process run its own clock: a fixed day, so no test depends on the real date."""

    def test_an_in_process_run_logs_in_the_harness_clock_s_day_whatever_the_real_date(self):
        result = self.run_ok()
        self.assertEqual(result.code, 0, f"stderr was {result.err!r}")
        self.assertEqual([os.path.basename(path) for path in self.log_files()], ["2031-02-03.log"])
