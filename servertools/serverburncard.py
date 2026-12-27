"""As whom accept's burn-in runs the card's load. The burn-in itself needs root, and the load is often an account's own program: as root it would be whatever that account puts there. So the account is always named, and it is never root: every machine has one that may use the card.
PLAN.md, Settled 302, 304 and 311 (finding 4 of the table of what runs as root)."""
import os
import pwd

from servertools import commandwords


def account_named(name):
    """(the account that the load is to run as; why it cannot, in words, or None)."""
    try:
        account = pwd.getpwnam(name)
    except KeyError:
        return None, "there is no such account on this machine"
    if account.pw_uid == 0:
        return None, "the card's load never runs as root: name an account that may use the card, such as the one whose program it is"
    return account, None


def why_not_from_here(command):
    """Why the load would not find a file that the command names, in words; None if it names none from the folder that the caller stands in."""
    for word in commandwords.within(command):
        if word and not word.startswith("/") and os.path.isfile(word):
            return f"{word}: name it by its whole path, as the load does not run in this folder"
    return None
