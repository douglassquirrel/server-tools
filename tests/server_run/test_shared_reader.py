"""server-run reads its settings through the shared reader, servertools.servers, as server-card, server-copy and
after-job do (Squirrel, 9 December 2026: "do the merge to tidy up, go ahead and change the messages and codes";
PLAN.md, "server-ssh"). Its refusals are the shared reader's words, and its codes the shared reader's plus one, so
server-run's own codes are as before: 121 settings, 122 server refused, 123 key.
These tests are this project's own, written before the code, in the given suite's world (test_server_run.py).
"""
import os

from test_server_run import ADDRESS, COMMAND, ServerRunTest, gex, settings_text


class SharedReaderTests(ServerRunTest):

    def refused_with(self, args, code, message):
        result = self.run_program(args)
        self.assert_refused(result, code)
        self.assertEqual(result.err.decode("utf-8"), f"server-run: {message}\n")

    def test_a_settings_file_that_is_not_there(self):
        missing = os.path.join(self.root, "nowhere.conf")
        self.refused_with(["--settings", missing, "gex", COMMAND], 121,
                          f"there is no settings file {missing}: give --settings FILE, or set SERVER_TOOLS_SETTINGS "
                          "to the file; to write one, see the README")

    def test_an_empty_path_in_the_settings(self):
        self.write(self.settings, settings_text(project={"log": "", "known_hosts": "known_hosts"}))
        self.refused_with(self.args("gex", COMMAND), 121, f"{self.settings}: [project] log is empty: write a path "
                                                          "after it")

    def test_a_server_not_in_the_settings(self):
        self.refused_with(self.args("nope", COMMAND), 122,
                          "there is no server 'nope' in the settings file: it has gex")

    def test_a_server_not_in_known_hosts(self):
        self.use_known_hosts("198.51.100.9 ssh-ed25519 AAAAinvented\n")
        self.refused_with(self.args("gex", COMMAND), 122,
                          f"server gex ({ADDRESS}) has no line in {self.known_hosts}: add its host key there first; "
                          "server-run never adds one")

    def test_a_key_that_cannot_be_read(self):
        missing = os.path.join(self.site, "keys", "id_gone")
        self.use_settings(servers={"gex": gex(key=missing)})
        self.refused_with(self.args("gex", COMMAND), 123,
                          f"the key {missing} for server gex cannot be read: check the path in the settings file")
