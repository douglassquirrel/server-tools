"""server-run's --args and --stdin (film-director-tools' request 01; Settled 32): this project's own tests, written
before the code, for the task Miao is given.

    server-run [--settings FILE] [--dry-run] [--stdin] NAME --args PROGRAM [ARG...]

--args: every word after it is one argument of the command on the server, quoted for the server's shell, so that it
arrives exactly as given; the words are never read as server-run's own flags. --stdin: server-run's own standard input
is passed to the command, in place of /dev/null; it is not logged. They use the given suite's world.
"""
import base64
import shlex

from test_server_run import ServerRunTest

AWKWARD = ["it's", "a b", "$HOME `id`", "back\\slash", "new\nline", "Zoë", "", "-x", "--dry-run"]


def sent_as(words):
    """The command line the server's shell is given for these words."""
    return " ".join(shlex.quote(word) for word in words)


class ArgsTests(ServerRunTest):

    def test_args_sends_each_word_quoted_so_the_server_gets_it_exactly(self):
        result = self.run_program(self.args("gex", "--args", "printf", *AWKWARD))
        self.assertEqual(result.code, 0, result.err)
        sent = self.only_record()["argv"][-1]
        self.assertEqual(sent, sent_as(["printf"] + AWKWARD))
        self.assertEqual(shlex.split(sent), ["printf"] + AWKWARD)

    def test_words_after_args_are_never_read_as_server_runs_own_flags(self):
        result = self.run_program(self.args("gex", "--args", "ls", "-l", "--dry-run", "--settings", "x"))
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(self.only_record()["argv"][-1], "ls -l --dry-run --settings x")

    def test_args_logs_the_line_sent_masked(self):
        result = self.run_program(self.args("gex", "--args", "login", "--token", "s3cr3t", "two words"))
        self.assertEqual(result.code, 0, result.err)
        self.assert_entry(result, ["$ login --token *** 'two words'"], ("exit", 0))

    def test_a_dry_run_with_args_shows_the_line_it_would_send(self):
        result = self.run_program(self.args("--dry-run", "gex", "--args", "echo", "a b"))
        self.assertEqual(result.code, 0, result.err)
        first = result.out.decode("utf-8").split("\n")[0]
        self.assertTrue(first.startswith("would run: ssh "), first)
        self.assertEqual(shlex.split(first[len("would run: "):])[-1], "echo 'a b'")
        self.assertEqual(self.standin_records(), [])

    def test_args_without_a_program_is_refused(self):
        result = self.run_program(self.args("gex", "--args"))
        self.assert_refused(result, 120)
        self.assertIn(b"--args needs the program to run", result.err)

    def test_args_with_a_command_or_a_script_as_well_is_refused(self):
        script = self.write(self.root + "/job.sh", "echo hi\n")
        for words in (["gex", "uptime", "--args", "ls"], ["gex", "--script", script, "--args", "ls"]):
            with self.subTest(words):
                result = self.run_program(self.args(*words))
                self.assert_refused(result, 120)
                self.assertIn(b"give either a command, --script FILE or --args PROGRAM, not two of them", result.err)


class StdinTests(ServerRunTest):

    def test_stdin_passes_server_runs_own_input_to_the_command(self):
        job = b'{"scene": 3, "text": "caf\xc3\xa9"}\n'
        result = self.run_program(self.args("--stdin", "gex", "--args", "make-video"), stdin_data=job)
        self.assertEqual(result.code, 0, result.err)
        record = self.only_record()
        self.assertFalse(record["stdin_is_dev_null"])
        self.assertEqual(base64.b64decode(record["stdin"]), job)
        self.assert_entry(result, ["$ make-video"], ("exit", 0))

    def test_stdin_with_a_script_is_refused(self):
        script = self.write(self.root + "/job.sh", "echo hi\n")
        result = self.run_program(self.args("--stdin", "gex", "--script", script))
        self.assert_refused(result, 120)
        self.assertIn(b"--stdin cannot be given with --script", result.err)

    def test_a_dry_run_with_stdin_says_it_would_pass_input_on_and_reads_none(self):
        result = self.run_program(self.args("--dry-run", "--stdin", "gex", "--args", "cat"), stdin_data=b"not read\n")
        self.assertEqual(result.code, 0, result.err)
        lines = result.out.decode("utf-8").split("\n")
        self.assertEqual(lines[1], "would pass on: standard input")
        self.assertTrue(lines[2].startswith("would log to: "), lines)

    def test_help_names_args_and_stdin(self):
        result = self.run_program(["--help"], cwd=self.folder("empty"))
        self.assertEqual(result.code, 0)
        self.assertIn(b"--args PROGRAM", result.out)
        self.assertIn(b"--stdin", result.out)
