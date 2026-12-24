"""leak-check watch: a command run under strace, and every path that it, or a program it started, wrote, also what it deleted again. PLAN.md, "leak-check watch"; Settled 253."""


class Record:
    """What strace's lines say was written."""

    def take(self, line):
        raise NotImplementedError

    def written(self):
        raise NotImplementedError
