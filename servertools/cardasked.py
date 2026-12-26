"""What root asks of card where it must stay root (cleanroom, install-release), done by a process of its own (cardapart.py starts it, as the account whose queue it is). It answers in lines of JSON, one thing each:
{"at": NAME} a service is looked at now; {"stopping": NAME} its STOP begins; {"stopped": NAME} it was stopped; {"told": [KIND, WORDS]} it could not be done, and why; {"done": ANSWER} the end."""
import base64
import contextlib
import fcntl
import io
import json
import os
import signal
import stat
import sys
from pathlib import Path
from time import sleep, time

from servertools import card, cardjobs, cardload, cardowner
from servertools.cardbase import CardError
from servertools.cardhold import standing
from servertools.cardservices import get_services_list, loaded_and_faulty
from servertools.cardstate import Folder, looking, open_plain
from servertools.stops import STOPS

CONF_AT_MOST = 1 << 20             # bytes: no card.conf is as long
MAY_NOT_WRITE = 131                # card's exit where its user may not read or write the queue


class Told(Exception):
    """It could not be done: the kind of fault, by which cleanroom knows what to make of it, and the words."""


def main(argv):
    """The process: whom it works as is settled before anything of the queue is read, then what is asked is done."""
    folder = argv[0]
    signal.pthread_sigmask(signal.SIG_UNBLOCK, STOPS)          # cleanroom may hold them back while it asks, and what card starts is to hear them

    def settled_first():
        if os.geteuid() == 0:
            cardowner.settle(folder, cardjobs.queue_owner(folder)[0])
        else:
            cardowner.started_as_the_account()
    work(argv, _say, settled_first)


def _say(line):
    print(line, flush=True)


def work(argv, say, before=lambda: None):
    """Do what is asked of the queue in a folder, and say how it went, in lines; nothing is raised for a fault of card's, or of its files."""
    folder, asked, *more = argv

    def tell(**line):
        say(json.dumps(line))
    try:
        before()
        tell(done=ASKED[asked](Path(folder), tell, *more))
    except Told as told:
        tell(told=told.args)
    except CardError as error:
        tell(told=("unusable", words_of(error)))
    except Exception as error:  # noqa: BLE001 (a state with the wrong kinds in it may fail anywhere)
        tell(told=("odd", f"{type(error).__name__}: {error}"))


def words_of(error):
    """What card says of a fault, without its name before it."""
    return error.message.removeprefix("card: ")


def why_unwritten(error):
    """Why card's notes could not be written, in words: the drive is full, say."""
    return words_of(error) if isinstance(error, CardError) else error.strerror or str(error)


def _queue(folder):
    """Card's folder, as card reads it; a CardError in its own words if it cannot. A link in the place of card.conf is not followed."""
    conf = folder / "card.conf"
    try:
        if conf.is_symlink():
            raise CardError(f"{conf} is a link: put the file itself in its place")
    except OSError as error:
        raise CardError(f"{conf} cannot be read ({error.strerror})") from None
    return Folder(folder)


def _jobs(folder, _tell):
    return [{key: job.get(key) for key in ("id", "who", "state", "name")} for job in looking(_queue(folder), time())["jobs"]]


def _holds(folder, _tell):
    """The holds that stand, with what their words are made of."""
    return [{key: hold.get(key) for key in ("id", "who", "what", "since", "until")} for hold in standing(_queue(folder).load(), time())]


def _conf(folder, _tell):
    """card.conf, byte for byte, and its rights."""
    try:
        with open(open_plain(folder / "card.conf", os.O_RDONLY), "rb") as file:
            text, rights = file.read(CONF_AT_MOST + 1), stat.S_IMODE(os.fstat(file.fileno()).st_mode)
    except CardError:
        raise Told("fault", "it is not a plain file") from None
    except OSError as error:
        raise Told("fault", error.strerror) from None
    if len(text) > CONF_AT_MOST:
        raise Told("fault", "it is too long for one")
    return [base64.b64encode(text).decode("ascii"), rights]


def _lock_is_free(folder, _tell, tries):
    """Whether nobody keeps card's lock at one of so many looks, a second apart."""
    for _ in range(int(tries) - 1):
        if _nobody_keeps_the_lock(folder):
            return True
        sleep(1)
    return _nobody_keeps_the_lock(folder)


def _nobody_keeps_the_lock(folder):
    """Whether card's lock is free now. Where it is not the lock that is in the way (it is not there, or is no file) card says itself what is wrong."""
    try:
        with open(open_plain(folder / "lock", os.O_RDONLY), "rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    except (OSError, CardError):
        return True
    return True


def _card_said(folder, *argv):
    """Have card do something; its exit code, and its last words, without its name. Where it may not write the queue it is told in its words: files of root's, say, left there before the queue was the account's."""
    out, words = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(words):
            code = card.main(["--dir", str(folder), *argv], own_signals=False)
    except OSError as error:
        raise Told("unwritten", why_unwritten(error)) from None
    heard = words if code == MAY_NOT_WRITE or not out.getvalue().strip() else out
    said = heard.getvalue().strip().rpartition("\n")[2].removeprefix("card: ")
    if code == MAY_NOT_WRITE:
        raise Told("unwritten", said)
    return code, said


def _reserve(folder, _tell, how_long):
    return _card_said(folder, "reserve", how_long, "--after-current")[0] == 0


def _release(folder, _tell):
    return _card_said(folder, "release")[0] == 0


def _planned_stop(folder, _tell):
    """The planned stop of the machine: the number of the job that it comes after, and whose plan it is; None if none is planned."""
    plan = looking(_queue(folder), time()).get("stop_after")
    return [plan["job"], plan["who"]] if plan else None


def _call_stop_off(folder, tell):
    """The same, and why it could not be called off, "" if it was. Where none is planned nothing is written."""
    planned = _planned_stop(folder, tell)
    if planned is None:
        return None
    code, said = _card_said(folder, "cancel-stop")
    return [*planned, "" if code == 0 else said]


def _stop(folder, _tell, number):
    """Have card stop a job, or take it off its queue, without waiting for that."""
    try:
        cardjobs.ask_stop(Folder(folder), int(number), time())
    except (OSError, CardError) as error:
        raise Told("unwritten", why_unwritten(error)) from None


def _loaded(folder, _tell):
    """Whether card.conf has SCOPE; and the name of each service that runs, as its HEALTH answers, or that may run, as it is on card's record and its file has a fault or is gone. One on the record that does not answer has died unseen."""
    queue = _queue(folder)
    usable, _unusable, _wrong = get_services_list(queue)
    unknown = set(looking(queue, time()).get("loaded", {})) - {service["name"] for service in usable}
    answers = {service["name"] for service in usable if cardload.ask_health(service)}
    return [bool(queue.conf.get("SCOPE")), sorted(answers | unknown)]


def _without_groups(folder, _tell):
    """The name of each service that card would start in no group of its own: it has no sandbox, and card.conf no SCOPE."""
    queue = _queue(folder)
    return [] if queue.conf.get("SCOPE") else sorted(service["name"] for service in get_services_list(queue)[0] if "sandbox" not in service)


def _services(folder, tell):
    """Stop each service that card has loaded, and note it in card's state."""
    queue = _queue(folder)
    usable, unusable, wrong = get_services_list(queue)
    if wrong:
        raise Told("unlistable", words_of(wrong))
    loaded, unwritten = looking(queue, time()).get("loaded", {}), []
    try:
        for service in usable:
            tell(at=service["name"])
            if cardload.is_loaded(service["name"], loaded, service):
                unwritten += _stop_service(queue, service, tell)
    except CardError as error:
        raise Told("fault", words_of(error)) from None
    left = loaded_and_faulty(loaded, usable, unusable)
    if left or unwritten:
        raise Told("left" if left else "unwritten", "; ".join([*left, *unwritten]))


def _stop_service(queue, service, tell):
    """Stop one service; in a list what could not be noted of it, in words."""
    name = service["name"]
    tell(stopping=name)
    cardload.stop_service(service)
    tell(stopped=name)
    try:
        with queue.changing(time()) as state:
            state.setdefault("loaded", {}).pop(name, None)
    except (OSError, CardError) as error:
        return [f"{name} was stopped, but card's notes could not be written ({why_unwritten(error)})"]
    return []


ASKED = {"jobs": _jobs, "holds": _holds, "conf": _conf, "lock": _lock_is_free, "reserve": _reserve, "release": _release, "stop": _stop, "services": _services,
         "planned": _planned_stop, "call off": _call_stop_off, "loaded": _loaded, "without groups": _without_groups}

if __name__ == "__main__":
    main(sys.argv[1:])
