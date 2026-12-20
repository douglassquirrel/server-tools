"""Where server-setup's box verbs run their scripts: on a server over ssh, or on this machine itself (--here: no ssh, no settings file), with
the same script and the same answer. PLAN.md, "server-setup at the box".
"""
import os
import subprocess
import sys

from servertools import servers

TIME_LIMIT = 120


def last_line(text):
    """The last line that says anything."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else "it said nothing"


class Place:
    """A server by its name and settings, or, with no settings, this machine ("here")."""

    def __init__(self, name, settings=None, server=None):
        self.name, self.settings, self.server = name, settings, server
        self.here = server is None

    def ask(self, script, words=(), limit=TIME_LIMIT, keep_ssh_client=False):
        """Run a script as root with these arguments: (exit code, stdout, stderr); the code is None past the limit. sudo drops SSH_CLIENT, the
        address this ssh session comes from: with keep_ssh_client the script still sees it (the remote shell fills it in before sudo runs env)."""
        program = ["sh", "-s", "--", *words]
        if self.here:
            keep = ["env", f"SSH_CLIENT={os.environ.get('SSH_CLIENT', '')}"] if keep_ssh_client else []
            argv = program if os.geteuid() == 0 else ["sudo", "-n", *keep, *program]
        else:
            command = servers.remote(program)
            keep = 'env "SSH_CLIENT=$SSH_CLIENT" ' if keep_ssh_client else ""
            argv = servers.ssh_argv(self.settings, self.server, command if self.server["user"] == "root" else f"sudo -n {keep}{command}")
        try:
            done = subprocess.run(argv, input=script, capture_output=True, text=True, timeout=limit, check=False)
        except subprocess.TimeoutExpired:
            return None, "", ""
        return done.returncode, done.stdout, done.stderr

    def say(self, line):
        print(f"server-setup: {self.name}: {line}")

    def fail(self, line, code):
        """Say a failure; gives its exit code back."""
        print(f"server-setup: {self.name}: {line}", file=sys.stderr)
        return code

    def read_failed(self, verb, code, err, own_code, limit=TIME_LIMIT, after=""):
        """Say why a read gave nothing; the exit code: 203 when there was no answer, else the verb's own."""
        if code is None:
            print(f"server-setup: {self.name} did not answer within {limit:g} seconds: nothing was read.", file=sys.stderr)
            return 203
        if code == 255 and not self.here:
            print(f"server-setup: {self.name} is not answering over ssh: it may be stopped, starting, or unreachable from here; nothing "
                  "was read.", file=sys.stderr)
            return 203
        if self.here and "password is required" in err:
            return self.fail(f"{verb}: this needs root: run it with sudo in front{after}", own_code)
        return self.fail(f"{verb}: the read failed (exit {code}): {last_line(err)}{after}", own_code)
