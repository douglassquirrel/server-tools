"""server-run finds the shared settings file as server-card and after-job do (Settled 21): the file named by
--settings, else the one named by SERVER_TOOLS_SETTINGS, else servers.conf in the current folder.

These tests are this project's own; they use the given suite's world (test_server_run.py), whose program starts
with only PATH and HOME in its environment, adding SERVER_TOOLS_SETTINGS where a test sets it.
"""
import os
import subprocess
import sys
import time

from test_server_run import COMMAND, PROGRAM, Running, ServerRunTest, settings_text, utc_now


class SharedSettingsTest(ServerRunTest):

    def setUp(self):
        super().setUp()
        self.shared = None

    def start(self, args, cwd=None, bin_dir=None, stdin=subprocess.DEVNULL, close_stdout=False,
              close_stderr=False):
        """Start the program as the given suite does, with SERVER_TOOLS_SETTINGS when self.shared is set."""
        env = {"PATH": bin_dir or self.bin, "HOME": self.home}
        if self.shared is not None:
            env["SERVER_TOOLS_SETTINGS"] = self.shared
        started, clock = utc_now().replace(microsecond=0), time.monotonic()
        proc = subprocess.Popen([sys.executable, PROGRAM] + list(args), cwd=cwd or self.root, env=env,
                                stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        running = Running(proc, started, clock, close_stdout, close_stderr)
        self.runs.append(running)
        return running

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

    def test_help_names_SERVER_TOOLS_SETTINGS(self):
        result = self.run_program(["--help"], cwd=self.folder("empty"))
        self.assertEqual(result.code, 0)
        self.assertIn(b"SERVER_TOOLS_SETTINGS", result.out)
