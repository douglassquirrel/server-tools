"""The words of a command in which a file may be named, those of a command within it (sh -c '...') too. For whoever looks which of them are files: accept's card load (serverburncard), and a program of root's (serverbootroots; PLAN.md, Settled 324)."""
import re
import shlex

APART = re.compile(r"[\s;&|()<>`$={},:'\"]+")
SHELLS = ("sh", "bash", "dash", "ash", "zsh", "ksh", "mksh", "fish")
TAKE_A_WORD = ("-o", "+o", "-O", "+O", "--rcfile", "--init-file")          # a shell's own options that are followed by a word of theirs


def gives_a_shell_a_line(argv):
    """Whether a shell among these words is given a line of its own to run (sh -c LINE, bash -o pipefail -ec LINE), and not a file: by the shells' usual names, in a word of several too (env -S "sh -c LINE")."""
    for number, word in enumerate(argv):
        if word.rpartition("/")[2] in SHELLS and _is_given_a_line(argv[number + 1:]):
            return True
        apart = _apart(word)
        if len(apart) > 1 and gives_a_shell_a_line(apart):
            return True
    return False


def _is_given_a_line(options):
    """Whether these words, which follow a shell's name, have a -c before the first that is no option."""
    rest = iter(options)
    for word in rest:
        if word in TAKE_A_WORD:
            next(rest, None)
        elif not word.startswith(("-", "+")):
            return False
        elif not word.startswith("--") and "c" in word:
            return True
    return False


def _apart(command):
    """A command's words, as sh takes them apart; where it cannot, as with a quote that is not closed, it will say so itself, and they are what stands between the spaces."""
    try:
        return shlex.split(command)
    except ValueError:
        return command.split()


def within(command, pieces=False):
    """Each such word of a command for sh, and what stands after an = in one. pieces: also what stands between the signs of a shell, commas and colons, and in any word of several: too many rather than too few, where a file that is passed over would be run by root."""
    holds_another = pieces or " -c " in f" {command}"
    for word in _apart(command):
        yield word
        yield word.partition("=")[2]
        if holds_another and len(word.split()) > 1 and word != command:
            yield from within(word, pieces)
        if pieces:
            yield from APART.split(word)
