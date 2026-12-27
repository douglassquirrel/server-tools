"""The words of a command in which a file may be named, those of a command within it (sh -c '...') too. For whoever looks which of them are files: accept's card load (serverburncard), and a program of root's (serverbootroots; PLAN.md, Settled 324)."""
import re
import shlex

APART = re.compile(r"[\s;&|()<>`$={},:'\"]+")


def within(command, pieces=False):
    """Each such word of a command for sh, and what stands after an = in one. pieces: also what stands between the signs of a shell, commas and colons, and in any word of several: too many rather than too few, where a file that is passed over would be run by root."""
    try:
        words = shlex.split(command)
    except ValueError:          # sh will say what is wrong with it
        words = command.split()
    holds_another = pieces or " -c " in f" {command}"
    for word in words:
        yield word
        yield word.partition("=")[2]
        if holds_another and len(word.split()) > 1 and word != command:
            yield from within(word, pieces)
        if pieces:
            yield from APART.split(word)
