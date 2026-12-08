"""This project's own tests of server-run, for what the given suite does not check (8 December 2026).

Each case was a fault found in a model's attempt while server-run was being written: two streams sharing one
buffer for a line not yet ended, a broken pipe when the command ends before reading its script, and a secret
reaching the log unmasked when its line arrived in two reads. They use the given suite's world.
"""
import json
import os

from test_server_run import COMMAND, ServerRunTest, err, out, wait_file, wait_log


class OwnTests(ServerRunTest):

    def test_a_part_line_on_one_stream_is_never_joined_to_a_line_of_the_other(self):
        result = self.run_ok(steps=[out("ab"), err("err\n"), wait_log("| err"), out("cd\n")])
        self.assertEqual(result.code, 0, result.err)
        self.assert_entry(result, ["$ " + COMMAND, "| err", "| abcd"], ("exit", 0))

    def test_a_command_that_ends_before_reading_its_script_gives_its_own_code_and_no_error(self):
        self.in_process = False   # a traceback from the thread writing the script shows only in a process of its own
        script = self.write(os.path.join(self.root, "big.sh"), b"echo step\n" * 400000)
        plan = {"records": self.records, "logdir": self.log_dir, "steps": [], "exit": 3,
                "read_stdin": False}
        self.write(os.path.join(self.bin, "standin-plan.json"), json.dumps(plan))
        result = self.run_program(self.args("gex", "--script", script))
        self.assertEqual(result.code, 3, result.err)
        self.assertEqual(result.err, b"")
        self.assert_entry(result, ["$ bash -s"] + ["> echo step"] * 400000, ("exit", 3))

    def test_a_secret_whose_line_arrives_in_two_reads_is_still_masked_in_the_log(self):
        go = self.flag("go")
        self.plan(steps=[out("token hf_AbCdEfGhIj"), wait_file(go), out("KlMnOpQrSt done\n")])
        running = self.start(self.args("gex", COMMAND))
        self.assertTrue(running.wait_output("out", b"hf_AbCdEfGhIj"), "the first part did not pass through")
        with open(go, "w"):
            pass
        result = running.finish()
        self.assertEqual(result.out, b"token hf_AbCdEfGhIjKlMnOpQrSt done\n")
        self.assert_entry(result, ["$ " + COMMAND, "| token hf_*** done"], ("exit", 0))
