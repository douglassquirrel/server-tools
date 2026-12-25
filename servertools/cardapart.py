"""How root asks card, where it must stay root. Card's folder is an account's, and cleanroom, say, is root with a private drive open: so it reads nothing there itself, and never takes the account's place, in which every process of the account could stop it or
freeze it. It starts a process that is the account from its first instruction (cardasked.py), gives it a limit of time, and ends it when that is over. What it answers is an account's word: it is looked at as data, whatever is in it.
Every end but a good one means that card cannot be asked: a CardUnusable. PLAN.md, Settled 279."""
import base64
import json
import os
import select
import signal
import subprocess
import sys
from pathlib import Path
from time import monotonic

from servertools import cardowner, serverreadonly
from servertools.cardbase import CardError
from servertools.serverreadonly import Failed

ANSWERS_WITHIN = 90                # seconds: more than card itself waits for a SHUTDOWN that is due
SERVICES_WITHIN = 300              # seconds from one service to the next: a HEALTH and a STOP have their own limits, which are less
AT_MOST = 1800                     # seconds for all that is asked at once, however many signs of life there are
ENDS_WITHIN = 5                    # seconds that it has to be gone, once it has said all or was ended
SAID_AT_MOST = 1 << 22             # bytes of answer
WORDS_AT_MOST = 1000               # characters of a fault that are told
RELEASE = Path(__file__).resolve().parents[1]
START = "import sys; sys.path.insert(0, sys.argv.pop(1)); from servertools import cardasked; cardasked.main(sys.argv[1:])"


class CardUnusable(Failed):
    """Card cannot be asked anything in its folder: its card.conf is not there, or cannot be used, or it gave no answer."""


class Unwritten(Failed):
    """Card could not write its notes: why, in words."""


class ServicesUnlistable(Failed):
    """Card cannot list its services (its SERVICES folder is not there, or is not safe): none can be stopped."""


class ServicesLeft(Failed):
    """Card has a service loaded that it cannot stop, as its file has a fault or is gone, or it could not write down that one was stopped; the others are stopped."""


KINDS = {"unusable": CardUnusable, "fault": Failed, "unwritten": Unwritten, "unlistable": ServicesUnlistable, "left": ServicesLeft}


# What can be asked. The folder is named as the machine names it.

def jobs_of(card):
    """The jobs that run or wait in card's folder, each with its number, whose it is, its state and its name; a Failed if they cannot be told, in card's own words, which say the way out."""
    return [_job(found) for found in _the(list, _ask(card, "jobs"))]


def conf_of(card):
    """What is in card.conf, byte for byte, and its rights; a Failed if it is no plain file."""
    try:
        text, rights = _the(list, _ask(card, "conf"))
        return base64.b64decode(_the(str, text), validate=True), _the(int, rights)
    except ValueError:
        raise _no_answer() from None


def holds_of(card):
    """The pieces of work that go on beside the queue (card hold) and whose time is not over, each with its number, whose it is, what it is, since when and until when."""
    return [_hold(found) for found in _the(list, _ask(card, "holds"))]


def lock_is_free(card):
    """Whether nobody keeps card's lock now."""
    return _the(bool, _ask(card, "lock"))


def reserve(card, how_long):
    """Keep card from starting anything new, once what runs has ended; whether it is reserved."""
    return _the(bool, _ask(card, "reserve", how_long))


def release(card):
    """Whether card's reservation is given back."""
    return _the(bool, _ask(card, "release"))


def ask_stop(card, number):
    """Have card stop a job, or take it off its queue, without waiting for that; an Unwritten if it could not be noted."""
    _ask(card, "stop", str(number))


def stop_services(card, stopped):
    """Stop every service that card has loaded, and put the name of each in stopped as it stops, whatever comes after. A ServicesLeft if one is loaded that card cannot stop."""
    _ask(card, "services", within=SERVICES_WITHIN, stopped=stopped.append)


# What it answered

def _no_answer():
    return CardUnusable("card cannot be asked: what it answered is no answer")


def _the(kind, found):
    """What was answered, if it is of this kind."""
    if type(found) is not kind:
        raise _no_answer()
    return found


def _job(found):
    held = {key: _the(dict, found).get(key) for key in ("id", "who", "state", "name")}
    if held["state"] not in ("running", "waiting"):
        raise _no_answer()
    return {"id": _the(int, held["id"]), "who": _clean(_the(str, held["who"])), "state": held["state"], "name": held["name"] and _clean(_the(str, held["name"]))}


def _hold(found):
    held = {key: _the(dict, found).get(key) for key in ("id", "who", "what", "since", "until")}
    if type(held["since"]) not in (int, float) or type(held["until"]) not in (int, float):
        raise _no_answer()
    return {"id": _the(int, held["id"]), "who": _clean(_the(str, held["who"])), "what": _clean(_the(str, held["what"])), "since": held["since"], "until": held["until"]}


def _clean(words):
    """An account's words, fit for the screen: nothing that moves the cursor or hides what stands there."""
    return "".join(one if one.isprintable() else "?" for one in words)[:WORDS_AT_MOST]


def _ask(card, *words, within=None, stopped=lambda name: None):
    """What card's process says at its end. A Failed of the kind that it told, or a CardUnusable."""
    folder, last = Path(os.path.realpath(serverreadonly.ROOT / card.lstrip("/"))), {}          # the real one, worked out once: a link may lead elsewhere the next time

    def hear(line):
        found = _read(line)
        if "stopped" in found:
            stopped(_clean(_the(str, found["stopped"])))
        elif "at" not in found:
            last.update(found)
    converse(folder, words, within or ANSWERS_WITHIN, hear)
    if "told" in last:
        raise _fault(last["told"])
    if "done" not in last:
        raise CardUnusable("card cannot be asked: it ended without an answer")
    return last["done"]


def _read(line):
    try:
        return _the(dict, json.loads(line))
    except (ValueError, RecursionError):
        raise _no_answer() from None


def _fault(told):
    """The error for what it told: its kind, and its words with the machine's own paths."""
    if type(told) is not list or [type(one) for one in told] != [str, str]:
        return _no_answer()
    words = _clean(told[1].replace(str(serverreadonly.ROOT).rstrip("/"), ""))
    return KINDS[told[0]](words) if told[0] in KINDS else CardUnusable(f"card cannot be asked: {words}")


# The process

def owner_of(folder):
    """The number of the account that a folder is of."""
    return os.stat(folder).st_uid


def _whose(folder):
    """The account that card's process is to be, None where we are not root, or the queue is root's alone; a CardUnusable where that cannot be told: root does not go on as root then."""
    if os.geteuid() != 0:
        return None
    try:
        return cardowner.account_of(str(folder), owner_of(folder))
    except CardError as error:
        words = error.message.removeprefix("card: ")
    except OSError as error:
        words = f"whose {folder} is cannot be told ({error.strerror})"
    raise CardUnusable(f"card cannot be asked: {words.replace(str(serverreadonly.ROOT).rstrip('/'), '')}")


def _started(folder, words):
    """Card's process, and the name of its account: the account's in all things, in a session of its own, with nothing of ours but the pipe for its answer."""
    account, how = _whose(folder), {}
    if account:
        how = {"user": account.pw_uid, "group": account.pw_gid, "extra_groups": os.getgrouplist(account.pw_name, account.pw_gid)}
    ours = account or cardowner.pwd.getpwuid(os.getuid())
    try:
        child = subprocess.Popen([sys.executable, "-I", "-c", START, str(RELEASE), str(folder), *words], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 start_new_session=True, cwd="/", umask=0o022, env=cardowner.environment(ours), **how)
    except (OSError, subprocess.SubprocessError) as error:
        raise CardUnusable(f"card cannot be asked: no process of {ours.pw_name}'s could be started ({getattr(error, 'strerror', None) or error})") from None
    return child, ours.pw_name


def converse(folder, words, within, hear):
    """Ask card's process something, and hear each line of its answer as it comes; a CardUnusable if it says nothing for so many seconds. It is ended then, and when we are stopped by hand."""
    child, name = _started(folder, words)
    with child.stdout:
        try:
            said = _hear_all(child.stdout.fileno(), within, hear)
        except BaseException:
            _end(child)
            _hear_the_rest(child.stdout.fileno(), hear)
            raise
        try:
            code = child.wait(ENDS_WITHIN)
        except subprocess.TimeoutExpired:
            code = None
        if code != 0:
            _end(child)
            if code is None:
                raise CardUnusable("card cannot be asked: its process did not end")
            begun = "" if said else f" before it said anything: may {name} read {RELEASE}?"
            raise CardUnusable(f"card cannot be asked: its process ended with {code}{begun}")


def _hear_all(pipe, within, hear):
    """Hear each line until the pipe is closed; how many bytes it said."""
    begun = monotonic()
    until, said, rest = begun + within, 0, b""
    while True:
        if not select.select([pipe], [], [], max(0, min(until, begun + AT_MOST) - monotonic()))[0]:
            raise CardUnusable(f"card cannot be asked: it gave no answer within {min(within, AT_MOST):g} seconds, and was ended")
        piece = os.read(pipe, 1 << 16)
        if not piece:
            break
        said += len(piece)
        if said > SAID_AT_MOST:
            raise CardUnusable("card cannot be asked: its answer has no end")
        *lines, rest = (rest + piece).split(b"\n")
        for line in lines:
            hear(line)
            until = monotonic() + within
    if rest:
        hear(rest)
    return said


def _hear_the_rest(pipe, hear):
    """What it had said before it was ended: which services it stopped, say. Whoever else keeps the pipe is not waited for."""
    os.set_blocking(pipe, False)
    try:
        for line in os.read(pipe, 1 << 16).split(b"\n")[:-1]:
            hear(line)
    except (OSError, Failed):
        pass


def _end(child):
    """End the process, and whatever it started in its own session; it may be frozen, which does not keep a kill off. One that the kernel does not let go is left behind: whatever it has open is found as any program is."""
    if child.poll() is None:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            child.wait(ENDS_WITHIN)
        except subprocess.TimeoutExpired:
            pass
