"""server-settings: check the settings file every program of server-tools reads, contacting nothing.

`server-settings check` reads the file as every program does and checks each server (or the one named) as they all
check it before contacting it: in the file, with card and projects, the AWS lines all or none, in known_hosts, its key
readable. It contacts no server and writes nothing. PLAN.md, "The whole settings file checked at every start, and
server-settings check", says what it does.
"""


def main(argv):
    """Run server-settings with these arguments; returns the exit code."""
    raise NotImplementedError("server-settings is not built yet (Miao task 51)")
