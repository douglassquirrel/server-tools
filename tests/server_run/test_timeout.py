"""server-run --timeout DURATION (film-director-tools' request 01; PLAN.md, "server-ssh"): a run still going at its
time limit is stopped, with exit 126 and an `unfinished: time limit` line in the log.

These tests are this project's own, written before the code; they use the given suite's world (test_server_run.py):
its stand-in ssh, its log checks, and the real clock with short limits, as its own tests of stops do.
"""
import os
import re

from test_server_run import COMMAND, SECONDS, ServerRunTest, alive, hang, out, touch, wait_until


class TimeoutTests(ServerRunTest):

    def test_a_run_still_going_at_its_limit_is_stopped_with_126_and_logged_unfinished(self):
        started = self.flag("started")
        self.plan(steps=[out("seen\n"), touch(started), hang()])
        result = self.run_program(self.args("--timeout", "1s", "gex", COMMAND))
        self.assertEqual(result.code, 126, f"stderr was {result.err!r}")
        self.assertEqual(result.out, b"seen\n")
        self.assertIn(b"server-run: the run was stopped at its time limit of 1s; the command may still be running "
                      b"on the server", result.err)
        entry, _, _, after = self.entry_of(result.pid)
        self.assertEqual(after[:-1], [entry + "$ " + COMMAND, entry + "| seen"])
        self.assertIsNotNone(re.match(re.escape(f"[{entry} unfinished: time limit 1s, ") + SECONDS, after[-1]),
                             after[-1])
        standin = self.only_record()["pid"]
        self.assertTrue(wait_until(lambda: not alive(standin)), "ssh was not stopped")
        self.assertLess(result.seconds, 10)

    def test_the_limit_counts_for_the_args_and_script_forms_too(self):
        script = os.path.join(self.root, "job.sh")
        self.write(script, "echo hi\n")
        for words in (["--timeout", "1s", "gex", "--args", "make", "video"],
                      ["--timeout", "1s", "gex", "--script", script]):
            with self.subTest(words=words):
                self.plan(steps=[hang()])
                result = self.run_program(self.args(*words))
                self.assertEqual(result.code, 126, f"stderr was {result.err!r}")

    def test_a_run_that_ends_within_its_limit_gives_the_commands_own_code(self):
        self.plan(steps=[out("done\n")], exit=4)
        result = self.run_program(self.args("--timeout", "1h", "gex", COMMAND))
        self.assertEqual(result.code, 4, f"stderr was {result.err!r}")
        self.assertEqual(result.out, b"done\n")
        self.assert_entry(result, ["$ " + COMMAND, "| done"], ("exit", 4))

    def test_a_limit_may_be_given_in_seconds_minutes_or_hours(self):
        for limit in ("90s", "45m", "2h", "1.5h"):
            with self.subTest(limit=limit):
                self.plan(steps=[out("ok\n")])
                result = self.run_program(self.args("--timeout", limit, "gex", COMMAND))
                self.assertEqual(result.code, 0, f"stderr was {result.err!r}")

    def test_refuses_a_limit_that_is_not_a_duration(self):
        for limit in ("soon", "10", "0s", "-5m", "5d", ""):
            with self.subTest(limit=limit):
                result = self.run_program(self.args("--timeout", limit, "gex", COMMAND))
                self.assert_refused(result, 120)
                self.assertIn(b"--timeout", result.err)
                self.assertIn(b"90s, 45m or 2h", result.err)

    def test_refuses_timeout_with_nothing_after_it(self):
        result = self.run_program(self.args("gex", COMMAND, "--timeout"))
        self.assert_refused(result, 120)
        self.assertIn(b"--timeout needs a duration after it", result.err)

    def test_a_dry_run_says_the_limit_and_starts_nothing(self):
        result = self.run_program(self.args("--dry-run", "--timeout", "45m", "gex", COMMAND))
        self.assertEqual(result.code, 0, f"stderr was {result.err!r}")
        lines = result.out.decode("utf-8").splitlines()
        self.assertEqual(lines[-1], "would stop it after: 45m")
        self.assertEqual(self.standin_records(), [])

    def test_help_names_timeout_and_its_exit_code(self):
        result = self.run_program(["--help"], cwd=self.folder("empty"))
        self.assertEqual(result.code, 0)
        self.assertIn(b"--timeout DURATION", result.out)
        self.assertRegex(result.out.decode("utf-8"), r"\n  126 +the run was stopped at its time limit")

    def test_a_command_that_writes_all_the_time_is_stopped_at_its_limit_too(self):
        self.plan(steps=[{"do": "lines", "count": 2000000, "template": "line {i} of a command that never pauses"},
                         hang()])
        result = self.run_program(self.args("--timeout", "1s", "gex", COMMAND))
        self.assertEqual(result.code, 126, f"stderr was {result.err[-300:]!r}")
        self.assertLess(result.seconds, 5, "the limit was not kept while output kept coming")

    def test_a_commands_own_exit_126_without_a_limit_is_its_own_code(self):
        self.plan(steps=[out("cannot execute\n")], exit=126)
        result = self.run_program(self.args("gex", COMMAND))
        self.assertEqual(result.code, 126, f"stderr was {result.err!r}")
        self.assertNotIn(b"time limit", result.err)
        self.assert_entry(result, ["$ " + COMMAND, "| cannot execute"], ("exit", 126))
