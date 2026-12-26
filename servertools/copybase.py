"""What server-copy's modules share: its failures, and the words for a server it cannot reach.

Moved from servercopy.py unchanged (10 December 2026), so copyremove.py can use them too.
"""

from servertools import servers


class Refused(Exception):
    """A failure of server-copy's own: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def unreachable(name):
    return Refused(f"server-copy: cannot reach server {name} (ssh exit 255): it may be stopped, or "
                   "this network not let in. server-copy never starts a server.", 153)


def check_first(name, code):
    """A Refused where the words that are run first on the server (servers.ssh_argv) did not go on to what was asked: no lost connection, so nothing tries it again."""
    if code == servers.NOT_FIRST:
        raise Refused(f"server-copy: that is not to be done on {name} now, as said above", servers.NOT_FIRST)
