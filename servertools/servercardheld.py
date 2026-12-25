"""server-card install's question to the server's card, before anything is sent: is a piece of work going on there (PLAN.md, "card hold"; Request 28)?"""
import json
import subprocess
import sys

from servertools import cardhold, servers


class CannotReach(Exception):
    """ssh itself failed at the question (exit 255): nothing is known of the server."""


def ask(settings, server):
    """(the holds that stand, None); ([], why) where there can be none, as no card there knows of them; (None, why) where it cannot be told. A CannotReach if ssh itself failed."""
    words = server["card"] + ["status", "--json"]
    argv = servers.ssh_argv(settings, server, servers.remote(words))
    result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if result.returncode == 255:
        raise CannotReach()
    if result.returncode == 127:
        return ([], "there is no card there yet")
    if result.returncode != 0:
        return (None, f"card status there ended with exit {result.returncode}")
    try:
        data = json.loads(result.stdout)
    except ValueError:
        return (None, BAD_ANSWER)
    if not isinstance(data, dict):
        return (None, BAD_ANSWER)
    if "holds" not in data:
        return ([], "its card is older than holds")
    holds = data["holds"]
    if not _well_formed(holds):
        return (None, BAD_ANSWER)
    return (holds, None)


BAD_ANSWER = "card status there gave no answer that can be read"


def _well_formed(holds):
    if not isinstance(holds, list):
        return False
    for hold in holds:
        if not isinstance(hold, dict):
            return False
        if not all(k in hold for k in ("id", "who", "what", "since", "until")):
            return False
    return True


def _say_going_on(base, said_yes, dry_run, keep, why):
    """Say on stderr that the install would be refused (dry_run), or that it goes on as somebody said yes, once the server has kept that."""
    if dry_run:
        print(f"{base} An install would be refused without --although-held NAME.", file=sys.stderr)
        return
    path = keep(why)
    print(f"{base} Going on all the same: {said_yes} said yes (kept in {path} there).", file=sys.stderr)
    return


def look(settings, server, name, said_yes, dry_run, keep):
    """Say on stderr what is going on on the server; the words to refuse the install with, or None when it may go on. keep(why): has the server keep who said yes, and gives the record's file there; what it raises goes to the caller."""
    holds, why = ask(settings, server)
    if holds is None:
        base = f"server-card: whether work is going on on {name} cannot be told ({why})."
        if dry_run or said_yes is not None:
            reason = f"it could not be told ({why})"
            return _say_going_on(base, said_yes, dry_run, keep, reason)
        return f"{base} Ask whoever works there, and look with server-card status; {cardhold.WITH_A_YES}. Nothing was installed"
    if why is not None:
        msg = f"server-card: whether work is going on on {name} cannot be told ({why}): ask before you go on."
        print(msg, file=sys.stderr)
        return None
    if not holds:
        return None
    base = f"server-card: work is going on on {name}: {cardhold.going_on(holds)}."
    if dry_run or said_yes is not None:
        reason = cardhold.going_on(holds)
        return _say_going_on(base, said_yes, dry_run, keep, reason)
    return f"{base} {cardhold.what_to_do(holds)}. Nothing was installed"
