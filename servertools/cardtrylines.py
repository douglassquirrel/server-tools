"""The lines that card-try tells a person to type about one try, each whole: no command of ours is on a PATH, and nothing need be set. The one rule: while the command may still run, the line that ends it comes first, and the folder is taken
from under nothing. PLAN.md, "card-try", Settled 305 and 307."""
import json
import shlex
from pathlib import Path

from servertools import cardtrythere

CHECKOUT = Path(__file__).resolve().parent.parent
ROOM = "FOLDER_WITH_ROOM"          # what a person puts a folder of their own in the place of


def _start(line):
    """A line, or several, at the beginning of a sentence."""
    return line[0].upper() + line[1:]


class Lines:
    """The lines of one try. given: the flags that lead another command of ours to the same server as the same account; out: the folder here that things are brought to; marks: cleanroom's, beside which nothing is done there."""

    def __init__(self, given, who, folder, out, marks):
        self.given, self.who, self.folder, self.out, self.marks = given, who, folder, out, marks

    def _line(self, command, *words):
        return shlex.join([str(CHECKOUT / command), *self.given, *words])

    def _there(self, what):
        """Has cardtrythere's own text, which lies in the scratch folder, do this there (its FOR_A_PERSON)."""
        ask = json.dumps({"do": what, "folder": self.folder, "marks": self.marks, "card": None})
        return self._line("server-run", "--args", "python3", "-I", f"{self.folder}/{cardtrythere.PROGRAM}", ask)

    def status(self):
        return self._line("server-card", "status")

    def wait(self, number):
        return self._line("server-card", "wait", str(number), "--output")

    def stop(self, number, who=None):
        return self._line("server-card", "stop", str(number), "--who", who or self.who)

    def end_runner(self):
        """Ends a command that runs without the card, as Ctrl-C does; a process is ended only where it is known to be the command's."""
        return self._there("end")

    def writable(self):
        return self._line("server-run", "--args", "chmod", "-R", "u+rwX", self.folder)

    def take_away(self):
        return self._line("server-copy", "--who", self.who, "rm", self.folder)

    def _home(self):
        return f"bring it home: {self._line('server-copy', 'get', self.folder, str(self.out))}"

    def _home_and_away(self):
        return f"{self._home()}, then take it away: {self.take_away()}"

    def of_an_ended(self, once=None):
        """What a person does with the folder of a command that has ended. once: what must have come first."""
        return f"Once {once}, {self._home_and_away()}" if once else _start(self._home_and_away())

    def of_one_that_may_go_on(self, number, with_card):
        """The same where the command may still run. number: its job's, or None."""
        if number:
            return f"Its job's end and output: {self.wait(number)} To stop it: {self.stop(number)} Once it has ended, {self._home_and_away()}"
        if with_card:
            return f"Whether card has a job of it: {self.status()} Once it has none, {self._home_and_away()}"
        return f"To end it: {self.end_runner()} Once it has ended, {self._home_and_away()}"

    # Why it stays, though the command has ended: each cause has a way on of its own, which does not undo what the refusal was for

    def of_too_much(self, home):
        """What was gathered does not fit on this disk. home: the folder in the scratch folder that it lies in."""
        return f"Bring what was asked for to a disk with room, its folder in place of {ROOM}: {self._line('server-copy', 'get', f'{self.folder}/{home}', ROOM)}, then take it away: {self.take_away()}"

    def of_an_unreadable(self):
        """A file in it cannot be read, or a folder not be looked into: a copy of it would stop there each time."""
        return f"Make all of it readable: {self.writable()}, then {self._home_and_away()}"

    def of_a_shut_folder(self):
        """Nothing could be made in it, and so nothing be taken out of it either."""
        return f"{_start(self._home())}, then make its folders writable: {self.writable()}, then take it away: {self.take_away()}"

    def of_an_output(self, number):
        """All came but the output, which card did not give."""
        return f"All else is home. Its job's output, once card gives it: {self.wait(number)}, then take it away: {self.take_away()}"

    def after_what_still_writes(self, then):
        """Something that the command started apart from itself goes on: it is looked for before all else. then: the way on after that."""
        return f"What still has it open: {self._there('open')} Once that names nothing: {then}"

    def of_a_folder_there(self, busy, name):
        """What is said of a folder that an earlier try left, by what goes on in it (cardtrythere.busy)."""
        there = f"{self.folder} is on {name} already, "
        if busy == cardtrythere.RUNNER:
            return f"{there}and a command runs in it (a try with --no-card): wait until it has ended, or end it: {self.end_runner()}"
        if busy == "not known":
            return f"{there}and whether a job still runs in it cannot be told, as card there does not answer: look first: {self.status()}"
        if busy and "home" in busy:
            return f"{there}and a try may be bringing it home just now ({busy['home']} lies in it): wait until that has ended; if none does, bring home what is wanted, then take it away: {self.take_away()}"
        if busy:
            return f"{there}and job {busy['job']} runs in it, or waits to: wait until it has ended, or stop it: {self.stop(busy['job'], busy['who'])}"
        return f"{there}left by an earlier try, or made by one that begins just now: look at it, bring home what is wanted, then take it away: {self.take_away()}"
