"""server-run's plain messages when ssh connects to nothing (film-director-tools' request 01; PLAN.md, "server-ssh").

When ssh exits 255 having said why it could not connect, one line of server-run's own follows ssh's, naming the likely
cause, and the log entry says it. A connection lost after it was made is logged as before. Written before the code, in
the given suite's world (test_server_run.py).
"""
import re

from test_server_run import ADDRESS, COMMAND, SECONDS, ServerRunTest, err


class ConnectMessageTests(ServerRunTest):

    def check_failed(self, ssh_line, message, reason):
        self.plan(steps=[err(ssh_line)], exit=255)
        result = self.run_program(self.args("gex", COMMAND))
        self.assertEqual(result.code, 255, f"stderr was {result.err!r}")
        said = result.err.decode("utf-8")
        self.assertIn(ssh_line, said)
        self.assertIn(message, said)
        self.assertLess(said.index(ssh_line.strip()), said.index(message), "server-run's line must follow ssh's")
        self.assertEqual(said.count("server-run: "), 1, said)
        entry, _, _, after = self.entry_of(result.pid)
        pattern = re.escape(f"[{entry} unfinished: {reason}, exit 255, ") + SECONDS
        self.assertIsNotNone(re.match(pattern, after[-1]), after[-1])

    def test_a_host_key_that_does_not_match_is_said_plainly(self):
        self.check_failed("Host key verification failed.\r\n",
                          "server-run: the host key of server gex does not match the one in known_hosts: the server "
                          "may have been replaced, or its address given to another machine. Check before trusting it; "
                          "server-run never changes known_hosts.",
                          "host key does not match")

    def test_a_server_that_cannot_be_reached_is_said_plainly(self):
        for ssh_line in (f"ssh: connect to host {ADDRESS} port 22: Operation timed out\r\n",
                         f"ssh: connect to host {ADDRESS} port 22: Connection timed out\r\n",
                         f"ssh: connect to host {ADDRESS} port 22: Connection refused\r\n",
                         f"ssh: connect to host {ADDRESS} port 22: No route to host\r\n",
                         "ssh: Could not resolve hostname gex.example.test: nodename nor servname provided\r\n"):
            with self.subTest(ssh_line=ssh_line):
                self.check_failed(ssh_line,
                                  f"server-run: cannot reach server gex ({ADDRESS}): it may be stopped, or its address "
                                  "in the settings file out of date. server-run never starts a server.",
                                  "cannot reach the server")

    def test_a_connection_lost_after_it_was_made_is_logged_as_before_with_no_line_of_its_own(self):
        self.plan(steps=[err("Connection to 203.0.113.7 closed by remote host.\r\n")], exit=255)
        result = self.run_program(self.args("gex", COMMAND))
        self.assertEqual(result.code, 255)
        self.assertNotIn(b"server-run: ", result.err)
        entry, _, _, after = self.entry_of(result.pid)
        self.assertIsNotNone(re.match(re.escape(f"[{entry} unfinished: connection failed or lost, exit 255, ") + SECONDS,
                                      after[-1]), after[-1])

    def test_a_commands_own_exit_255_with_such_words_in_its_output_is_left_alone(self):
        self.plan(steps=[{"do": "out", "data": "SG9zdCBrZXkgdmVyaWZpY2F0aW9uIGZhaWxlZC4K"}], exit=255)
        result = self.run_program(self.args("gex", COMMAND))
        self.assertEqual(result.code, 255)
        self.assertNotIn(b"server-run: ", result.err)

    def test_a_commands_own_connection_refused_on_stderr_is_not_taken_for_ssh(self):
        self.plan(steps=[err("curl: (7) Failed to connect to localhost port 8000: Connection refused\n")], exit=255)
        result = self.run_program(self.args("gex", COMMAND))
        self.assertEqual(result.code, 255)
        self.assertNotIn(b"server-run: ", result.err)
        entry, _, _, after = self.entry_of(result.pid)
        self.assertIsNotNone(re.match(re.escape(f"[{entry} unfinished: connection failed or lost, exit 255, ") + SECONDS,
                                      after[-1]), after[-1])

    def test_only_the_start_of_a_long_runs_stderr_is_kept_to_look_for_ssh_s_reason(self):
        long_output = "x" * 99 + "\n"
        self.plan(steps=[err(long_output * 200), err("Host key verification failed.\n")], exit=255)
        result = self.run_program(self.args("gex", COMMAND))
        self.assertEqual(result.code, 255)
        self.assertFalse(b"server-run: " in result.err, result.err[-300:])
