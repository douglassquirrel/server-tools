"""card: a running job that is stoppable and says it is idle is ended as soon as another job that may start is waiting (PLAN.md, "card: an idle
job gives way to a waiting one"; Settled 224). The job names the check itself, with `card run --idle-check COMMAND`: card knows nothing of what
the job serves. The check is run without a shell, only while such a job waits; exit 0 is idle, and anything else, a check that cannot be
started or one that does not end in time, is not: a job is never stopped on a doubt."""
import shlex
import subprocess

from servertools.cardbase import CardError, say
from servertools.cardshare import once_ready
from servertools.cardstate import whose_turn

LIMIT = 10


def parse_check(text, stoppable):
    """The words of --idle-check, a program and its arguments; None when the flag was not given."""
    if text is None:
        return None
    if not stoppable:
        raise CardError("card: --idle-check is for a job that may be stopped: add --stoppable", 2)
    try:
        words = shlex.split(text)
    except ValueError as error:
        raise CardError(f"card: --idle-check cannot be read as a command ({error}): close its quotes", 2) from None
    if not words:
        raise CardError("card: --idle-check needs the check's command, a program and its arguments, as one argument", 2)
    return words


def waits_behind(state, conf, job, now):
    """The number of the job that cannot start while this one runs, and could if it did not; None when there is none."""
    if whose_turn({**state, "jobs": once_ready(state["jobs"])}, conf, now) is not None:
        return None     # it can start beside those that run: now, or once they have the service ready
    others = [other for other in state["jobs"] if other["id"] != job["id"]]
    new_state = {**state, "jobs": others}
    if "give_way" not in job:
        new_state["unmarked"] = {"id": job["id"], "ended": now}
    return whose_turn(new_state, conf, now)


def says_idle(job):
    """Whether the job's own check says that it is idle. A check that cannot be run says nothing: that is told, once for the job."""
    try:
        done = subprocess.run(job["idle_check"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=LIMIT, check=False)
    except subprocess.TimeoutExpired:
        why = f"it did not end within {LIMIT:g} seconds"
    except OSError as error:
        why = f"{job['idle_check'][0]}: {error.strerror}"
    else:
        return done.returncode == 0
    if not job.get("idle_check_told"):
        job["idle_check_told"] = True
        say(f"job {job['id']}: its idle check cannot be run ({why}): the job is taken as not idle.")
    return False


def gives_card_to(folder, state, job, clock):
    """The number of the waiting job that an idle running job gives the card to; None if it goes on. Asked again once the check has answered: it may take LIMIT seconds, and the queue may have changed."""
    if not job["stoppable"] or not job.get("idle_check"):
        return None
    if waits_behind(state, folder.conf, job, clock.now()) is None or not says_idle(job):
        return None
    return waits_behind(folder.load(), folder.conf, job, clock.now())
