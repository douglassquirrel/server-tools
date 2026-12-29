"""Where server-setup's box verbs run their scripts: on a server over ssh, or on this machine itself (--here: no ssh, no settings file), with
the same script and the same answer. PLAN.md, "server-setup at the box".
"""
import os
import sys
from pathlib import Path

from servertools import servers, typed

ROOT = Path("/")
TIME_LIMIT = 120
# What a read asks: whether the system disk is under a layer in memory (server-setup read-only on).
LAYER_READ = 'echo "@@layer@@ $(findmnt -no FSTYPE / 2>/dev/null)"'


def layered(name, why="what is installed now is gone at the next start, but a new kernel stays on /boot without its modules"):
    """What is said where a change must not be made under server-setup read-only on, of this machine ("here") or of a server that a Mac asked."""
    line = (typed.line if name == "here" else typed.there)("server-setup", "read-only", "off", "--here")
    return f"the system disk is read-only under a layer in memory: {why}: at the machine, run {line} and restart it first; nothing was changed"


def says_layered(answer):
    """Whether LAYER_READ's answer says that the system disk is under its layer."""
    return "@@layer@@ overlay" in answer.splitlines()


def is_layered(root=None):
    """The same of this machine. An OSError if it cannot be read."""
    text = ((root or ROOT) / "proc/mounts").read_text(encoding="utf-8", errors="surrogateescape")          # the kernel gives a name's bytes as they are
    return any(words[1:3] == ["/", "overlay"] for words in map(str.split, text.splitlines()))


NO_CAUSE = "dmesg(1) may have more information"          # how mount ends since util-linux 2.40, after the line that says why it failed


def last_line(text):
    """The last line that says anything, and is not mount's word on where more may be found, unless there is no other."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return next((line for line in reversed(lines) if not line.startswith(NO_CAUSE)), lines[-1] if lines else "it said nothing")


def refused_under_layer(name, verb, answer):
    """Whether the read's answer says that the system disk is under its layer in memory, which is then said."""
    if not says_layered(answer):
        return False
    print(f"server-setup: {name}: {verb}: {layered(name)}", file=sys.stderr)
    return True


class Place:
    """A server by its name and settings, or, with no settings, this machine ("here")."""

    def __init__(self, name, settings=None, server=None):
        self.name, self.settings, self.server = name, settings, server
        self.here = server is None
        self.apart = False          # whether what ask runs has a session of its own, which the terminal's Ctrl-C does not reach (stops.to_its_end)

    def ask(self, script, words=(), limit=TIME_LIMIT, keep_ssh_client=False):
        """Run a script as root with these arguments: (exit code, stdout, stderr); the code is None past the limit. sudo drops SSH_CLIENT, the
        address this ssh session comes from: with keep_ssh_client the script still sees it (the remote shell fills it in before sudo runs env).
        A servers.SshNotStarted if ssh cannot be started."""
        program = ["sh", "-s", "--", *words]
        if self.here:
            keep = ["env", f"SSH_CLIENT={os.environ.get('SSH_CLIENT', '')}"] if keep_ssh_client else []
            argv = program if os.geteuid() == 0 else ["sudo", "-n", *keep, *program]
        else:
            command = servers.remote(program)
            keep = 'env "SSH_CLIENT=$SSH_CLIENT" ' if keep_ssh_client else ""
            argv = servers.ssh_argv(self.settings, self.server, command if self.server["user"] == "root" else f"sudo -n {keep}{command}")
        try:
            done = servers.run_ssh(argv, limit, input=script, **({"start_new_session": True} if self.apart else {}))
        except servers.SshNotStarted as failed:
            if self.here:
                return 127, "", str(failed)          # as a shell says it: each step here tells of any exit code, and what was done before it
            raise
        return (None, "", "") if done is None else (done.returncode, done.stdout, done.stderr)

    def say(self, line):
        print(f"server-setup: {self.name}: {line}", flush=True)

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
