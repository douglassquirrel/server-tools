"""What a restart of a server would cut off, for server-setup update, which asks before the OK and again before the restart: work on the card, a `card hold`, a reservation, a run of server-job. PLAN.md, Settled 347."""
import json
import subprocess

from servertools import awsserver, servercardheld, serverjobruns, servers

TIME_LIMIT = 60
NOTHING_THERE = {"running": None, "waiting": 0, "reserved": None, "idle_since": None, "idle_unknown": True}          # as awsserver.read_card gives it


def look(settings, server):
    """(what a restart would cut off, in words, "" for nothing that is known; what cannot be told, "" where all is known)."""
    card = {**_card(settings, server), "runs": _runs(settings, server)}
    return awsserver.cut_off(card), awsserver.cannot_tell(card)


def _card(settings, server):
    if server["card"] is None:
        return {"problem": "the settings have no card line for it"}
    try:
        answer, why = servercardheld.status(settings, server)
    except servercardheld.CannotReach:
        return {"problem": "no answer"}
    if answer is None:
        return {"problem": why}
    if why is not None:          # no card has ever worked there
        return NOTHING_THERE
    try:
        return awsserver.read_card(json.dumps(answer), None, "server-setup")
    except ValueError as error:
        return {"problem": str(error)}


def _runs(settings, server):
    """The runs of server-job that go there; None if that is not known."""
    try:
        done = servers.run_ssh(servers.ssh_argv(settings, server, servers.remote(serverjobruns.question())), TIME_LIMIT, stdin=subprocess.DEVNULL)
    except servers.SshNotStarted:
        return None
    return serverjobruns.told(done.returncode, done.stdout) if done else None
