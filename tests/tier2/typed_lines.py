"""For the tests of the lines that card and cleanroom tell a person to type (PLAN.md, Settled 299): each is typed as lobster-tools'
typedline.py types it, from an empty folder, with the system's PATH alone, so that the shell must find the program, and its words
handed to the command's own parser, so that they must be understood. Nothing is run: a Parser only parses, and sudo is never run.
Lines of the system's own programs (chown, shutdown, reboot) are not typed: they are Linux's, not this Mac's."""
import os
import shlex

from typedline import Parser, past_sudo, type_line

from servertools import card, cleanroom, serverbootcli, serversetup

PARSERS = {"card": card.parse,
           "cleanroom": lambda words: cleanroom.build_parser().parse_args(words),
           "server-boot": lambda words: serverbootcli.build_parser().parse_args(words),
           "server-setup": lambda words: serversetup.build_parser().parse_args(words)}


def typed(line, folder, literal=()):
    """Type the line in an empty folder: the program must be found and the words understood by its own parser."""
    words = shlex.split(line)
    program = past_sudo(words[1:], line)[0] if words[0] == "sudo" else words[0]
    os.makedirs(folder, exist_ok=True)
    type_line(line, str(folder), Parser(PARSERS[os.path.basename(program)]), literal=literal)


def after(text, start, end=None):
    """The line in a message: what follows `start`, up to `end`."""
    rest = text.partition(start)[2]
    assert rest, f"{start!r} is not in {text!r}"
    return rest.partition(end)[0] if end else rest

