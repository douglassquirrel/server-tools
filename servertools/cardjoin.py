"""card: a job that joins others on the service they share (PLAN.md, "card run --shares SERVICE"; Settled 267). It starts nothing and stops nothing: the service is in use, and a model too busy to answer for a moment is not
one that is gone."""
from servertools import cardshare
from servertools.cardbase import CardError, say
from servertools.cardload import ask_health, keep_on_record, used_service
from servertools.cardstate import looking

TRIES = 3
PAUSE = 5


def join(folder, job, clock):
    """Join the jobs that run now on the same service, once it answers; False when there are none (any more), and the job is alone. A CardError when the service does not answer and others still share it."""
    for tries_left in reversed(range(TRIES)):
        others = cardshare.sharing_with(looking(folder, clock.now()), job)
        if not others:
            return False
        if ask_health(used_service(folder, job, job["shares"])):
            keep_on_record(folder, job["shares"], clock, answers=True)
            say(f"job {job['id']} shares {job['shares']} with {cardshare.job_numbers(others)}.")
            return True
        if tries_left:
            clock.sleep(PAUSE)
    others = cardshare.sharing_with(looking(folder, clock.now()), job)
    if not others:
        return False
    raise CardError(f"card: job {job['id']}: {job['shares']} does not answer, and {cardshare.job_numbers(others)} {'shares' if len(others) == 1 else 'share'} it: it was not started again: "
                    "the job is not run.", 130)
