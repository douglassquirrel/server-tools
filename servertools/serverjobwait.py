"""server-job wait: asks a run's status every so often until it has ended, waiting through a lost connection, and
exits with the run's own code. PLAN.md, "server-job", says what it does.
"""

import sys
import time

from servertools import serverjob

END_CODES = {"stopped": 124, "limit": 124, "signal": 124, "restarted": 243, "gone": 243}


def _handle_error(e, prefix, who, job, was_down, every, sleep):
    """Returns (continue_waiting, new_was_down, code_if_stop)."""
    if e.code != 203:
        print(e.message, file=sys.stderr)
        return False, was_down, e.code
    if not was_down:
        print(f"{prefix}not answering over ssh: still waiting for {who}/{job}", file=sys.stderr)
        was_down = True
    sleep(every)
    return True, was_down, None


def wait(settings, server, name, who, job, every=30, sleep=time.sleep):
    prefix = f"server-job: {name}: "
    running_said = False
    was_down = False
    while True:
        try:
            facts = serverjob.read_run(settings, server, name, who, job)
        except serverjob.JobError as e:
            go_on, was_down, code = _handle_error(e, prefix, who, job, was_down, every, sleep)
            if not go_on:
                return code
            continue
        if was_down:
            print(f"{prefix}answering again")
            was_down = False
        state, words = serverjob.describe(facts)
        if state in ("running", "unknown"):
            if not running_said:
                print(f"{prefix}{who}/{job}: {words}: waiting for it to end")
                running_said = True
            sleep(every)
            continue
        if state == "none":
            print(f"{prefix}{who}/{job}: {words}", file=sys.stderr)
            return 242
        print(f"{prefix}{who}/{job}: {words}")
        if state == "ended":
            return int(facts["status"])
        return END_CODES.get(state, 255)
