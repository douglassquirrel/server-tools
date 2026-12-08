"""server-run finds the shared settings file as server-card and after-job do (Settled 21): the file named by
--settings, else the one named by SERVER_TOOLS_SETTINGS, else servers.conf in the current folder.

These tests are this project's own; they use the given suite's world (test_server_run.py), whose program sees only
PATH and HOME in its environment, adding SERVER_TOOLS_SETTINGS where a test sets it. One starts the program as a
program, the rest call its main in this process.
"""
import os

from test_server_run import COMMAND, ServerRunTest, gex, out, settings_text


class SharedSettingsTest(ServerRunTest):

    def setUp(self):
        super().setUp()
        self.shared = None

    def extra_env(self):
        """SERVER_TOOLS_SETTINGS, when a test has set self.shared."""
        return {} if self.shared is None else {"SERVER_TOOLS_SETTINGS": self.shared}

    def test_the_program_itself_finds_the_file_named_by_SERVER_TOOLS_SETTINGS(self):
        self.in_process = False
        self.shared = self.settings
        result = self.run_program(["gex", COMMAND], cwd=self.folder("elsewhere"))
        self.assertEqual(result.code, 0, result.err)
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0))

    def test_uses_the_file_named_by_SERVER_TOOLS_SETTINGS_when_no_settings_flag_is_given(self):
        self.shared = self.settings
        result = self.run_program(["gex", COMMAND], cwd=self.folder("elsewhere"))
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args(COMMAND))
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0))

    def test_the_settings_flag_wins_over_SERVER_TOOLS_SETTINGS(self):
        self.shared = os.path.join(self.root, "absent.conf")
        result = self.run_program(self.args("gex", COMMAND))
        self.assertEqual(result.code, 0, result.err)
        self.assert_entry(result, ["$ " + COMMAND], ("exit", 0))

    def test_an_empty_SERVER_TOOLS_SETTINGS_means_servers_conf_in_the_current_folder(self):
        self.shared = ""
        result = self.run_program(["gex", COMMAND], cwd=self.site)
        self.assertEqual(result.code, 0, result.err)
        self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args(COMMAND), cwd=self.site)

    def test_refuses_with_121_naming_the_file_SERVER_TOOLS_SETTINGS_names_when_it_is_missing(self):
        self.shared = os.path.join(self.root, "absent.conf")
        self.write(os.path.join(self.root, "servers.conf"), settings_text())
        result = self.run_program(["gex", COMMAND], cwd=self.root)
        self.assert_refused(result, 121)
        self.assertIn(self.shared.encode("utf-8"), result.err)

    def test_a_missing_settings_file_is_refused_naming_both_ways_to_give_one(self):
        result = self.run_program(["gex", COMMAND], cwd=self.folder("empty"))
        self.assert_refused(result, 121)
        self.assertIn(b"--settings", result.err)
        self.assertIn(b"SERVER_TOOLS_SETTINGS", result.err)

    def test_help_names_SERVER_TOOLS_SETTINGS(self):
        result = self.run_program(["--help"], cwd=self.folder("empty"))
        self.assertEqual(result.code, 0)
        self.assertIn(b"SERVER_TOOLS_SETTINGS", result.out)


class SharedKeysTest(ServerRunTest):

    def test_a_server_section_with_a_processes_line_is_accepted(self):
        """card-view's processes line (Settled 44) is in the shared file; server-run reads past it."""
        self.use_settings(servers={"gex": gex(card="gpu-card-report",
                                              processes="nvidia-smi --query-compute-apps=pid,used_memory")})
        result = self.run_ok(steps=[out("GPU 0: Example\n")], exit=0)
        self.assertEqual(result.code, 0, f"stderr was {result.err!r}")
        self.assertEqual(result.out, b"GPU 0: Example\n")
