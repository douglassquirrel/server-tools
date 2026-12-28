"""server-card install's question to the server's card, before anything is sent: is a piece of work going on there (PLAN.md, "card hold"; Request 28)?"""
import json
import subprocess
import sys

from servertools import cardhold, drivemarks, servers

TIME_LIMIT = 60


class CannotReach(Exception):
    """ssh itself failed at the question (exit 255, or it cannot be started), or no answer came in time: nothing is known of the server."""


def _asked(settings, server, words):
    """What the server answered to this command. A CannotReach if ssh itself failed, or gave no answer in time."""
    argv = servers.ssh_argv(settings, server, servers.remote(words))
    try:
        result = servers.run_ssh(argv, TIME_LIMIT, stdin=subprocess.DEVNULL)
    except servers.SshNotStarted:
        result = None
    if result is None or result.returncode == 255:
        raise CannotReach()
    return result


def _not_started(settings, server):
    """status's answer where card's command was not found (exit 127). Card's own python3 or the path in the settings may be what is missing, so no hold can stand only where no card has ever kept its state."""
    cannot = "card there cannot be started (exit 127), "
    folder = servers.card_folder(server["card"])
    if folder is None:
        return (None, f"{cannot}and whether one has worked there cannot be told: the settings' card line names no --dir")
    state = folder + "/state.json"
    result = _asked(settings, server, ["env", "LC_ALL=C", "ls", "-d", "--", state])
    if result.returncode == 0:
        return (None, f"{cannot}but one has worked there: {state} is there")
    said = (result.stderr.strip().splitlines() or [f"ls ended with exit {result.returncode}"])[-1]
    if said.startswith("ls: ") and said.endswith(": No such file or directory"):
        return ({}, "there is no card there yet")
    return (None, f"{cannot}and whether one has worked there cannot be told: {said}")


def status(settings, server):
    """(what `card status --json` says there, None); ({}, why) where no card has ever worked; (None, why) where it cannot be told. A CannotReach if ssh itself failed."""
    result = _asked(settings, server, server["card"] + ["status", "--json"])
    if result.returncode == 127:
        return _not_started(settings, server)
    if result.returncode == servers.NOT_FIRST:
        return (None, drivemarks.refusal(result.stderr) or "nothing is to be done there now")
    if result.returncode != 0:
        return (None, f"card status there ended with exit {result.returncode}")
    try:
        data = json.loads(result.stdout)
    except ValueError:
        return (None, BAD_ANSWER)
    return (data, None) if isinstance(data, dict) else (None, BAD_ANSWER)


def ask(settings, server):
    """(the holds that stand, None); ([], why) where there can be none, as no card there knows of them; (None, why) where it cannot be told. A CannotReach if ssh itself failed."""
    data, why = status(settings, server)
    if why is not None:
        return (None if data is None else [], why)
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
