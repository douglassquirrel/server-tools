"""How root asks card, where it must stay root. Card's folder is an account's, and cleanroom, say, is root with a private drive open: so it reads nothing there itself, and never takes the account's place, in which every process of the account could stop it or
freeze it. It starts a process that becomes the account before anything of card's begins (cardasked.py), gives it a limit of time, and ends it when that is over. What it answers is an account's word: it is looked at as data, whatever is in it.
Every end but a good one means that card cannot be asked: a CardUnusable. PLAN.md, Settled 280 and 281."""
import base64
import json
import os
import select
import signal
import subprocess
import sys
from collections import namedtuple
from pathlib import Path
from time import monotonic

from servertools import cardowner, serverreadonly
from servertools.cardbase import CardError
from servertools.serverreadonly import Failed
from servertools.typed import RELEASE

ANSWERS_WITHIN = 90                # seconds for a question, whatever is said meanwhile: more than card itself waits for a SHUTDOWN that is due
SERVICES_WITHIN = 300              # seconds from one service to the next: a HEALTH and a STOP have their own limits, which are less
AT_MOST = 1800                     # seconds for all the services, however many there are
CALLED_OFF_WITHIN = 180            # seconds for calling a planned stop off: card waits for a SHUTDOWN that runs (90), and gives SHUTDOWN_CANCEL its own time (65)
ENDS_WITHIN = 5                    # seconds that it has to be gone, once it has said all or was ended
SAID_AT_MOST = 1 << 22             # bytes of answer
WORDS_AT_MOST = 1000               # characters of a fault that are told
YEAR_10000 = 253402300800          # seconds: no clock of ours shows a moment from then on
SETPRIV = "/usr/bin/setpriv"       # by its whole path: root looks for it in no PATH
START = "import sys; sys.path.insert(0, sys.argv.pop(1)); from servertools import cardasked; cardasked.main(sys.argv[1:])"


Queue = namedtuple("Queue", "folder held account")          # card's folder, the real one; whose it was when that was looked at, once; and the account that card's process is to be, None for ourselves


class CardUnusable(Failed):
    """Card cannot be asked anything in its folder: its card.conf or its state.json is not there, or cannot be used, or it gave no answer."""


class Unwritten(Failed):
    """Card could not write its notes: why, in words."""


class ServicesUnlistable(Failed):
    """Card cannot list its services (its SERVICES folder is not there, or is not safe): none can be stopped."""


class ServicesLeft(Failed):
    """Card has a service loaded that it cannot stop, as its file has a fault or is gone: it may run on; the others are stopped."""


KINDS = {"unusable": CardUnusable, "fault": Failed, "unwritten": Unwritten, "unlistable": ServicesUnlistable, "left": ServicesLeft}


# What can be asked. The folder is named as the machine names it.

def jobs_of(card):
    """The jobs that run or wait in card's folder, each with its number, whose it is, its state and its name; a Failed if they cannot be told, in card's own words, which say the way out."""
    return [_job(found) for found in _the(list, _ask(card, "jobs"))]


def conf_of(card):
    """What is in card.conf, byte for byte, and its rights; and the facts of card's folder (its owner, group and rights) by which it was settled who reads it. A Failed if it is no plain file."""
    queue = _queue(card)
    try:
        text, rights = _the(list, _ask_there(queue, "conf"))
        return base64.b64decode(_the(str, text), validate=True), _the(int, rights), queue.held
    except ValueError:
        raise _no_answer() from None


def holds_of(card):
    """The pieces of work that go on beside the queue (card hold) and whose time is not over, each with its number, whose it is, what it is, since when and until when."""
    return [_hold(found) for found in _the(list, _ask(card, "holds"))]


def lock_is_free(card, tries=1):
    """Whether nobody keeps card's lock, at one of so many looks, a second apart: card itself holds it for a moment."""
    return _the(bool, _ask(card, "lock", str(tries)))


def reserve(card, how_long):
    """Keep card from starting anything new, once what runs has ended; whether it is reserved."""
    return _the(bool, _ask(card, "reserve", how_long))


def release(card):
    """Whether card's reservation is given back."""
    return _the(bool, _ask(card, "release"))


def planned_stop(card):
    """The stop of the machine that is planned in card's folder (card stop-after), asked for already or not: the number of the job that it comes after, and whose plan it is; None if none is."""
    found = _ask(card, "planned")
    return None if found is None else _in_order(found, int, str)


def call_stop_off(card):
    """Have card call the planned stop of the machine off: the number of the job that it was to come after, whose plan it was, and why it could not be called off, "" if it was; None if none was planned. An Unwritten if that could not be noted: the plan
    stands then."""
    found = _ask_there(_queue(card), "call off", within=CALLED_OFF_WITHIN)
    return None if found is None else _in_order(found, int, str, str)


def running_services(card):
    """Whether card.conf has SCOPE, by which card gives each service a group of its own; and the names of the services that run, or may. Each is asked for its health."""
    scoped, names = _in_order(_ask_there(_queue(card), "loaded", within=SERVICES_WITHIN), bool, list)
    return scoped, [_clean(_the(str, name)) for name in names]


def without_groups(card):
    """The names of the services that card would start in no group of their own, so that nobody could tell their programs from others."""
    return [_clean(_the(str, name)) for name in _the(list, _ask(card, "without groups"))]


def ask_stop(card, number):
    """Have card stop a job, or take it off its queue, without waiting for that; an Unwritten if it could not be noted."""
    _ask(card, "stop", str(number))


def stop_services(card, stopped, stopping=None):
    """Stop every service that card has loaded, and put the name of each in stopped as it stops, whatever comes after. A ServicesLeft if one is loaded that card cannot stop.
    stopping: a list that holds, whenever this ends early, the service whose STOP had begun: a STOP has a session of its own, and goes on."""
    under_way = [] if stopping is None else stopping

    def told(found):
        under_way.clear()
        if "stopping" in found:
            under_way.append(_clean(_the(str, found["stopping"])))
        elif "stopped" in found:
            stopped.append(_clean(_the(str, found["stopped"])))
        return True                      # a line gives the next service its own time
    _ask_there(_queue(card), "services", within=SERVICES_WITHIN, told=told)


# What it answered

def _no_answer():
    return CardUnusable("card cannot be asked: what it answered is no answer")


def _the(kind, found):
    """What was answered, if it is of this kind."""
    if type(found) is not kind:
        raise _no_answer()
    return found


def _in_order(found, *kinds):
    """The values of a list, if they are of these kinds in this order; its words fit for the screen."""
    if len(_the(list, found)) != len(kinds):
        raise _no_answer()
    return tuple(_clean(_the(kind, one)) if kind is str else _the(kind, one) for kind, one in zip(kinds, found))


def _job(found):
    held = {key: _the(dict, found).get(key) for key in ("id", "who", "state", "name")}
    if held["state"] not in ("running", "waiting"):
        raise _no_answer()
    return {"id": _the(int, held["id"]), "who": _clean(_the(str, held["who"])), "state": held["state"], "name": held["name"] and _clean(_the(str, held["name"]))}


def _hold(found):
    held = {key: _the(dict, found).get(key) for key in ("id", "who", "what", "since", "until")}
    if not all(type(held[key]) in (int, float) and 0 <= held[key] < YEAR_10000 for key in ("since", "until")):          # JSON as Python reads it has Infinity and NaN
        raise _no_answer()
    return {"id": _the(int, held["id"]), "who": _clean(_the(str, held["who"])), "what": _clean(_the(str, held["what"])), "since": held["since"], "until": held["until"]}


def _clean(words):
    """An account's words, fit for the screen: nothing that moves the cursor or hides what stands there."""
    return "".join(one if one.isprintable() else "?" for one in words)[:WORDS_AT_MOST]


def _ask(card, *words):
    return _ask_there(_queue(card), *words)


def _ask_there(queue, *words, within=None, told=lambda found: False):
    """What card's process says at its end. A Failed of the kind that it told, or a CardUnusable. told: given each line; whether the process has its time again."""
    last = {}

    def hear(line):
        found = _read(line)
        last.update({key: found[key] for key in ("told", "done") if key in found})
        return told(found)
    converse(queue, words, within or ANSWERS_WITHIN, hear)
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

def facts_of(folder):
    """Whose a folder is, and its rights."""
    return os.stat(folder)


def _queue(card):
    """Card's folder, the real one: worked out once, and looked at once, as a link may lead elsewhere the next time, and another folder lie there. A CardUnusable where it cannot be told whose it is, or that root alone could change root's own:
    root does not go on as root then."""
    folder = Path(os.path.realpath(serverreadonly.ROOT / card.lstrip("/")))
    try:
        held = facts_of(folder)
        return Queue(folder, held, cardowner.account_of(str(folder), held.st_uid) if os.geteuid() == 0 else None)
    except CardError as error:
        words = error.message.removeprefix("card: ")
    except OSError as error:
        words = f"whose {folder} is cannot be told ({error.strerror})"
    raise CardUnusable(f"card cannot be asked: {words.replace(str(serverreadonly.ROOT).rstrip('/'), '')}")


def _becomes(account):
    """The program of root's that becomes the account and then begins what comes after it. Not Popen's user=: that makes a copy of ourselves the account's before anything begins, where the account can freeze it, and Popen waits for it without any limit."""
    groups = os.getgrouplist(account.pw_name, account.pw_gid)
    return [SETPRIV, "--reuid", str(account.pw_uid), "--regid", str(account.pw_gid), "--groups", ",".join(map(str, groups)), "--"]


def _started(queue, words):
    """Card's process, and the name of its account: the account's in all things before anything of card's begins, in a session of its own, with nothing of ours but the pipe for its answer."""
    ours = queue.account or cardowner.pwd.getpwuid(os.getuid())
    argv = [*(_becomes(queue.account) if queue.account else []), sys.executable, "-I", "-c", START, str(RELEASE), str(queue.folder), *words]
    try:
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True, cwd="/", umask=0o022, env=cardowner.environment(ours))
    except (OSError, subprocess.SubprocessError) as error:
        why = getattr(error, "strerror", None) or error
        program = getattr(error, "filename", None)               # what could not be begun, where that is known
        raise CardUnusable(f"card cannot be asked: no process of {ours.pw_name}'s could be started ({f'{program}: ' if program else ''}{why})") from None
    return child, ours.pw_name


def _why_ended(code, said, name, became):
    """Why an end that is not a good one means that card cannot be asked. became: whether the process had to become the account first."""
    if code is None:
        return "its process did not end"
    if code < 0:
        return f"its process was ended by signal {-code}"
    if said:
        return f"its process ended with {code}"
    return f"its process ended with {code} before it said anything: may {name} read {RELEASE}{f', and can {SETPRIV} become {name}' if became else ''}?"


def converse(queue, words, within, hear):
    """Ask card's process something, and hear each line of its answer as it comes; a CardUnusable if it has not ended within so many seconds, counted anew after each line for which hear says so. It is ended then, and when we are stopped by hand."""
    child, name = _started(queue, words)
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
            raise CardUnusable(f"card cannot be asked: {_why_ended(code, said, name, bool(queue.account))}")


def _hear_all(pipe, within, hear):
    """Hear each line until the pipe is closed; how many bytes it said."""
    begun = monotonic()
    until, said, rest = begun + within, 0, b""
    while True:
        left = min(until, begun + AT_MOST) - monotonic()
        if left <= 0 or not select.select([pipe], [], [], left)[0]:
            raise CardUnusable(f"card cannot be asked: it gave no answer within {min(within, AT_MOST):g} seconds, and was ended")
        piece = os.read(pipe, 1 << 16)
        if not piece:
            break
        said += len(piece)
        if said > SAID_AT_MOST:
            raise CardUnusable("card cannot be asked: its answer has no end")
        *lines, rest = (rest + piece).split(b"\n")
        for line in lines:
            if hear(line):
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
    """End the process, and whatever it started in its own session, also where the process itself has ended and one of those is still at the pipe; it may be frozen, which does not keep a kill off. (Its number is nobody else's until we have
    waited for it: so poll, which waits, is not asked first.) One that the kernel does not let go is left behind: whatever it has open is found as any program is."""
    if child.returncode is None:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            child.wait(ENDS_WITHIN)
        except subprocess.TimeoutExpired:
            pass
