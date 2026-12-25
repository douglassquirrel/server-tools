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


def look(settings, server, name, although_held, dry_run):
    """Say on stderr what is going on on the server; the words to refuse the install with, or None when it may go on."""
    holds, why = ask(settings, server)
    if holds is None:
        base = f"server-card: whether work is going on on {name} cannot be told ({why})."
        if dry_run:
            print(f"{base} An install would be refused without --although-held.", file=sys.stderr)
            return None
        if although_held:
            print(f"{base} Going on all the same, as told.", file=sys.stderr)
            return None
        return f"{base} Ask whoever works there, and look with server-card status; to install all the same: --although-held. Nothing was installed"
    if why is not None:
        print(f"server-card: whether work is going on on {name} cannot be told ({why}): ask before you go on.", file=sys.stderr)
        return None
    if not holds:
        return None
    going_on = cardhold.going_on(holds)
    if dry_run:
        print(f"server-card: work is going on on {name}: {going_on}. An install would be refused without --although-held.", file=sys.stderr)
        return None
    if although_held:
        print(f"server-card: work is going on on {name}: {going_on}. Going on all the same, as told.", file=sys.stderr)
        return None
    what_to_do = cardhold.what_to_do(holds)
    return f"server-card: work is going on on {name}: {going_on}. {what_to_do}. Nothing was installed"
