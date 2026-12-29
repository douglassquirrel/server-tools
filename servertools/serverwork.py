"""What goes on on a server that a restart would cut off (work on the card, a `card hold`, a reservation, a run of server-job), and whether the machine is about to go down itself, in the midst of what is to be installed: for the verbs of server-setup that install.
PLAN.md, Settled 347 and 352."""
import json
import shlex
import subprocess

from servertools import (
    awsserver,
    cardapart,
    cleanroomchecks,
    servercardheld,
    serverjobruns,
    servers,
    typed,
)
from servertools.serverreadonly import Failed

TIME_LIMIT = 60
NOTHING_THERE = {"running": None, "waiting": 0, "reserved": None, "idle_since": None, "idle_unknown": True}          # as awsserver.read_card gives it
SCHEDULED = "/run/systemd/shutdown/scheduled"          # systemd's, from the moment that `shutdown` was asked for until it is called off
MARK = "@@shutdown@@"
OR_WAIT = "or wait until it has been"
GOES_DOWN = 212          # the exit code of each verb that stops at it
NOT_TOLD = "whether a stop of {} is planned cannot be told ({})"


def look(settings, server):
    """(what a restart would cut off, in words, "" for nothing that is known; what cannot be told, each in words; that the server is to go down by itself, in words, "" if that is not known)."""
    card, (runs, due) = _card(settings, server), _runs(settings, server)
    card["runs"] = runs
    return awsserver.cut_off(card), awsserver.not_told(card), _going_down(server, card, due)


def stop_coming(settings, server):
    """The last of `look` alone, and why that cannot be told, "" if it can. A server without a card line in the settings has no plan of card's."""
    card, (_, due) = _card(settings, server), _runs(settings, server)
    why = card.get("problem") if server["card"] else None
    return _going_down(server, card, due), why or ("no answer" if due is None else "")


def stop_coming_here():
    """That this machine is to go down by itself, in words with the way out, "" if that is not known; and why card cannot be asked for its plan, "" if it can."""
    try:
        with open(SCHEDULED, encoding="utf-8", errors="replace") as file:
            return _due_in_words("this machine", _what(file.read()), ""), ""
    except OSError:
        pass
    card = card_here()
    try:
        planned = cardapart.planned_stop(card) if card else None
    except Failed as failed:
        return "", str(failed)
    if planned is None:
        return "", ""
    return f"this machine is to be switched off after job {planned[0]} ({planned[1]}), as card has planned: call that off first ({typed.card(card, 'cancel-stop')}), {OR_WAIT}", ""


def card_here():
    """The folder of this machine's card, as cleanroom's settings name it; None without them."""
    try:
        return cleanroomchecks.read_settings().card
    except Failed:
        return None


def _going_down(server, card, due):
    if card.get("plan"):
        return f'the server is to be switched off, as card there says ("{card["plan"]}"): call that off first ({shlex.join([*server["card"], "cancel-stop"])} there), {OR_WAIT}'
    return _due_in_words("the server", due, " there") if due else ""


def _due_in_words(machine, what, there):
    return f"{machine} is to be {what} soon, as was asked of it (shutdown): call that off first (sudo shutdown -c{there}), {OR_WAIT}"


def _what(scheduled):
    """What systemd's file says that comes."""
    return "restarted" if any(f"MODE={mode}" in scheduled for mode in ("reboot", "kexec", "soft-reboot")) else "switched off"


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
        return dict(NOTHING_THERE)
    try:
        card = awsserver.read_card(json.dumps(answer), None, "server-setup")
    except ValueError as error:
        return {"problem": str(error)}
    if answer.get("stop_after"):          # stop_line may also tell of a stop that is over
        card["plan"] = card.get("stop_line", "a stop is planned")
    return card


def question():
    """The command that asks for the runs of server-job, and in front of them whether a shutdown was asked for: one call for both."""
    script = f'[ ! -e "$1" ] || echo "{MARK} $(tr "\\n" " " < "$1")"; shift; exec "$@"'
    return ["sh", "-c", script, "sh", SCHEDULED, *serverjobruns.question()]


def apart(output):
    """What `question` said, apart: what is to happen to the server soon ("" for nothing), and the runs' own answer."""
    first, _, rest = output.partition("\n")
    return (_what(first), rest) if first.startswith(MARK) else ("", output)


def _runs(settings, server):
    """The runs of server-job that go there, None if that is not known; and what is to happen to the server soon, None where it gave no answer."""
    try:
        done = servers.run_ssh(servers.ssh_argv(settings, server, servers.remote(question())), TIME_LIMIT, stdin=subprocess.DEVNULL)
    except servers.SshNotStarted:
        done = None
    if done is None or done.returncode == 255:
        return None, None
    due, runs = apart(done.stdout)
    return serverjobruns.told(done.returncode, runs), due
