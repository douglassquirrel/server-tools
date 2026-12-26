"""As whom accept's burn-in runs the card's load. The burn-in itself needs root, and the load is often an account's own program: as root it would be whatever that account puts there. So the account is always named, and it is never root: every machine has one that may use the card.
PLAN.md, Settled 302, 304 and 311 (finding 4 of the table of what runs as root)."""
import os
import pwd
import shlex


def account_named(name):
    """(the account that the load is to run as; why it cannot, in words, or None)."""
    try:
        account = pwd.getpwnam(name)
    except KeyError:
        return None, "there is no such account on this machine"
    if account.pw_uid == 0:
        return None, "the card's load never runs as root: name an account that may use the card, such as the one whose program it is"
    return account, None


def _words(command):
    """The words of a command for sh, with those of a command within it (sh -c '...') and what stands after an = in one."""
    try:
        words = shlex.split(command)
    except ValueError:          # sh will say what is wrong with it
        words = command.split()
    for word in words:
        yield word
        yield word.partition("=")[2]
        if " -c " in f" {command}" and word != command and len(word.split()) > 1:
            yield from _words(word)


def why_not_from_here(command):
    """Why the load would not find a file that the command names, in words; None if it names none from the folder that the caller stands in."""
    for word in _words(command):
        if word and not word.startswith("/") and os.path.isfile(word):
            return f"{word}: name it by its whole path, as the load does not run in this folder"
    return None
