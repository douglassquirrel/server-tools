"""model-bench's points on M (its message of 8 December 2026; PLAN.md, "server-ssh"): the log failure once a run has
started is said as what it is, not as the 124 refusal; the message for a server missing a key names every key a
server may have. These tests are this project's own, written before the code, in the given suite's world.
"""

import os
import unittest

from test_mending import MendingTest
from test_server_run import COMMAND, ServerRunTest, err, gex, out

AFTER_REASON = ("); the run went on, and its exit code is the command's own, but its log entry is incomplete. Make the "
                "log folder writable, or name another log folder with log in the settings file\n")


class LogFailureMessageTests(MendingTest):

    def test_a_log_that_stops_taking_lines_once_the_run_has_started_says_the_run_went_on(self):
        _, path, size = self.fill_todays_log()
        self.file_size_limit = size + 1024   # room for the entry's first lines, not for the output
        flood = "".join(f"output line {number:04d} {'y' * 50}\n" for number in range(2000)).encode("ascii")
        remote_err = b"remote: all done\n"
        self.plan(steps=[out(flood), err(remote_err)], exit=7, logdir=self.folder("no-logs"))
        result = self.run_program(self.args("gex", COMMAND))
        self.assertEqual(result.code, 7, f"stderr was {result.err[:500]!r}")
        ours = result.err.replace(remote_err, b"", 1).decode("utf-8")
        start = f"server-run: the log {path} stopped taking lines once the run had started ("
        self.assertTrue(ours.startswith(start), f"stderr was {ours[:500]!r}")
        self.assertTrue(ours.endswith(AFTER_REASON), f"stderr was {ours[:500]!r}")
        self.assertEqual(ours.count("server-run: "), 1, ours)
        self.assertNotIn("cannot be written", ours)


class SettingsMessageTests(ServerRunTest):

    @unittest.skipUnless(os.environ.get("LMT_MIAO_TESTS") == "1", "waiting for Miao (task 37: the projects setting)")
    def test_a_server_missing_a_key_is_told_every_key_a_server_may_have(self):
        self.use_settings(servers={"gex": gex(user=None)})
        result = self.run_program(self.args("gex", COMMAND))
        self.assert_refused(result, 121)
        # The shared settings reader's words (servers.py), naming the file, since server-run reads its settings there.
        self.assertIn(f"server-run: {self.settings}: [server gex] needs address, user and key, and may have port, card, "
                      f"stop, state, processes, aws_instance, aws_region, aws_secret, hourly_cost, install and "
                      f"projects\n".encode(),
                      result.err)
