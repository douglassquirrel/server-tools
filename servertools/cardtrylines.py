"""The lines that card-try tells a person to type about one try, each whole: no command of ours is on a PATH, and nothing need be set. The one rule: while the command may still run, the line that ends it comes first, and the folder is taken
from under nothing. PLAN.md, "card-try", Settled 305."""
import shlex
from pathlib import Path

from servertools import cardtrythere

CHECKOUT = Path(__file__).resolve().parent.parent


class Lines:
    """The lines of one try. given: the flags that lead another command of ours to the same server as the same account; out: the folder here that things are brought to."""

    def __init__(self, given, who, folder, out):
        self.given, self.who, self.folder, self.out = given, who, folder, out

    def _line(self, command, *words):
        return shlex.join([str(CHECKOUT / command), *self.given, *words])

    def status(self):
        return self._line("server-card", "status")

    def wait(self, number):
        return self._line("server-card", "wait", str(number), "--output")

    def stop(self, number, who=None):
        return self._line("server-card", "stop", str(number), "--who", who or self.who)

    def end_runner(self):
        """Ends a command that runs without the card, as Ctrl-C does."""
        return self._line("server-run", "--args", "sh", "-c", 'kill "$(head -n 1 "$0")"', f"{self.folder}/{cardtrythere.RUNNER}")

    def writable(self):
        return self._line("server-run", "--args", "chmod", "-R", "u+rwX", self.folder)

    def take_away(self):
        return self._line("server-copy", "--who", self.who, "rm", self.folder)

    def _home_and_away(self):
        return f"ring it home: {self._line('server-copy', 'get', self.folder, str(self.out))}, then take it away: {self.take_away()}"

    def of_an_ended(self, once=None):
        """What a person does with the folder of a command that has ended. once: what must have come first."""
        return f"Once {once}, b{self._home_and_away()}" if once else "B" + self._home_and_away()

    def of_one_that_may_go_on(self, number, with_card):
        """The same where the command may still run. number: its job's, or None."""
        if number:
            return f"Its job's end and output: {self.wait(number)} To stop it: {self.stop(number)} Once it has ended, b{self._home_and_away()}"
        if with_card:
            return f"Whether card has a job of it: {self.status()} Once it has none, b{self._home_and_away()}"
        return f"To end it: {self.end_runner()} Once it has ended, b{self._home_and_away()}"

    def of_a_folder_there(self, busy, name):
        """What is said of a folder that an earlier try left, by what goes on in it (cardtrythere.busy)."""
        there = f"{self.folder} is on {name} already, "
        if busy == cardtrythere.RUNNER:
            return f"{there}and a command runs in it (a try with --no-card): wait until it has ended, or end it: {self.end_runner()}"
        if busy == "not known":
            return f"{there}and whether a job still runs in it cannot be told, as card there does not answer: look first: {self.status()}"
        if busy:
            return f"{there}and job {busy['job']} runs in it, or waits to: wait until it has ended, or stop it: {self.stop(busy['job'], busy['who'])}"
        return f"{there}left by an earlier try, or made by one that begins just now: look at it, bring home what is wanted, then take it away: {self.take_away()}"
