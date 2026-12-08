"""server-run's --server, and the name left out with --args when the settings file has one server
(film-director-tools' request 03; Settled 35): this project's own tests, written before the code.

    server-run [--settings FILE] [--dry-run] [--stdin] [--server NAME] [NAME] --args PROGRAM [ARG...]
    server-run [--settings FILE] [--dry-run] --server NAME COMMAND

With --server, every argument that is not a flag belongs to the command; without it, the first is NAME, as before.
With --args and no name, the only server in the settings file is used. They use the given suite's world.
"""
from test_server_run import ADDRESS, COMMAND, ServerRunTest, gex

LAB = "203.0.113.9"


class ServerFlagTests(ServerRunTest):

    def two_servers(self):
        self.use_settings(servers={"gex": gex(), "lab": gex(address=LAB)})
        self.use_known_hosts(f"{ADDRESS} key-gex\n{LAB} key-lab\n")

    def test_args_without_a_name_runs_on_the_only_server(self):
        result = self.run_program(self.args("--args", "uptime"))
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(self.only_record()["argv"][-2:], [f"root@{ADDRESS}", "uptime"])

    def test_args_without_a_name_is_refused_naming_the_servers_when_there_are_several(self):
        self.two_servers()
        result = self.run_program(self.args("--args", "uptime"))
        self.assert_refused(result, 122)
        self.assertIn(b"gex", result.err)
        self.assertIn(b"lab", result.err)
        self.assertIn(b"--server", result.err)

    def test_args_without_a_name_is_refused_when_the_file_has_no_server(self):
        self.use_settings(servers={})
        result = self.run_program(self.args("--args", "uptime"))
        self.assert_refused(result, 122)
        self.assertIn(b"no server", result.err)

    def test_server_picks_the_server_with_args(self):
        self.two_servers()
        result = self.run_program(self.args("--server", "lab", "--args", "uptime"))
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(self.only_record()["argv"][-2:], [f"root@{LAB}", "uptime"])

    def test_server_picks_the_server_with_a_command_and_the_word_after_is_the_command(self):
        self.two_servers()
        result = self.run_program(self.args("--server", "lab", COMMAND))
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(self.only_record()["argv"][-2:], [f"root@{LAB}", COMMAND])
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0), where=f"lab (root@{LAB}:22)")

    def test_server_with_a_name_as_well_is_refused(self):
        result = self.run_program(self.args("--server", "gex", "gex", COMMAND))
        self.assert_refused(result, 120)
        self.assertIn(b"give the server either with --server or as NAME, not both", result.err)

    def test_an_unknown_server_is_refused_naming_those_there_are(self):
        self.two_servers()
        result = self.run_program(self.args("--server", "nope", "--args", "uptime"))
        self.assert_refused(result, 122)
        self.assertIn(b"gex", result.err)
        self.assertIn(b"lab", result.err)

    def test_server_without_its_name_is_refused(self):
        result = self.run_program(self.args("--server"))
        self.assert_refused(result, 120)

    def test_server_after_args_is_a_word_of_the_command(self):
        result = self.run_program(self.args("--args", "uptime", "--server"))
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(self.only_record()["argv"][-1], "uptime --server")

    def test_the_name_as_first_argument_still_works(self):
        self.two_servers()
        result = self.run_program(self.args("lab", COMMAND))
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(self.only_record()["argv"][-2:], [f"root@{LAB}", COMMAND])

    def test_help_names_server(self):
        result = self.run_program(["--help"], cwd=self.folder("empty"))
        self.assertEqual(result.code, 0)
        self.assertIn(b"--server NAME", result.out)
