"""A job whose own `card run` was killed outright (kill -9), while the command of the job runs on: whether it does, and its end, by card stop or at its limit, which its own card can no longer see to. It goes by the job's process group, as card does
for a job's end: what a job starts holds none of its open files where Python started it, so a lock that the job holds would miss that, and would count a daemon that has left the group on purpose. PLAN.md, Settled 360."""
import os
import signal
import subprocess
import time
from pathlib import Path

from servertools.cardbase import CardError

PROC = Path("/proc")
PS_WITHIN = 5            # seconds that ps is given to answer: a look at every process of a busy machine takes a moment
KILL_WITHIN = 5          # seconds of the kernel's own time in which what was killed is gone, unless it waits for a driver or a disk


def began(pid):
    """When the process with this number began, in the kernel's own count, which tells it from a later one with the same number; None where the machine does not say (a Mac), or it is not there."""
    try:
        text = (PROC / str(pid) / "stat").read_text(encoding="utf-8", errors="replace")
        return int(text.rpartition(")")[2].split()[19])
    except (OSError, ValueError, IndexError):
        return None


def members(group):
    """The processes in this group, as [(number, whether it has ended and only waits to be cleared away)]; None if that cannot be told."""
    try:
        done = subprocess.run(["ps", "-A", "-o", "pid=", "-o", "pgid=", "-o", "stat="], capture_output=True, text=True, check=False, timeout=PS_WITHIN)
        if done.returncode != 0:
            return None
        lines = [line.split() for line in done.stdout.splitlines()]
        return [(int(parts[0]), parts[2].startswith("Z")) for parts in lines if len(parts) >= 3 and int(parts[1]) == group]
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def kernel_has(group):
    """Whether the kernel knows of any process in the group, one that has ended and waits to be cleared away too."""
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def group_alive(group):
    """Whether any process is in the group, those that have ended left out. A ps that does not answer, or does not show what the kernel has, says nothing against it."""
    if not kernel_has(group):
        return False
    found = members(group)
    return not found or any(not over for _, over in found)


def ends_after_kill(group):
    """Whether the group is gone soon after it was killed: a process that waits for the card's driver does not hear a kill, and keeps what it holds."""
    until = time.monotonic() + KILL_WITHIN
    while group_alive(group):
        if time.monotonic() >= until:
            return False
        time.sleep(0.05)
    return True


def note(job, group, steady):
    """The job's command runs, in this group, since this moment of the steady clock."""
    first = began(group)
    job["group"] = {"id": group, "steady": steady, **({} if first is None else {"began": first})}


def runs_on(job):
    """Whether a job of this start of the machine still runs, by its group; where that cannot be told, it does. A number is given to no new process while a group has it, so only a first process that began at another time shows that it is somebody
    else's by now."""
    group = job.get("group")
    if job["state"] != "running" or not group:
        return False
    if not kernel_has(group["id"]):
        return False
    found = members(group["id"])
    if not found:                        # the kernel says that it is there, and ps cannot, or may not, show it
        return True
    first = began(group["id"])
    if first is not None and "began" in group and first != group["began"]:
        return False
    return any(not over for _, over in found)


def ask_to_end(job, steady, how):
    """Ask what is left of the job to end, and keep how its end will be told. A CardError where this account may not."""
    group = job["group"]["id"]
    try:
        os.killpg(group, signal.SIGTERM)
    except ProcessLookupError:
        pass
    except PermissionError:
        raise CardError(f"card: job {job['id']} ({job['who']}) runs on without its card, and this account may not end it: run card as {job.get('user') or 'the account that queued it'}, or as root end its group: kill -- -{group}", 131) from None
    job["ends_as"], job["asked"] = how, steady


def see_to_ends(state, grace, steady):
    """For every job left so: ask it to end once card stop asked for that or its limit is over, and kill it where it has not ended within grace of being asked. For a card that changes the state anyway, and may be there for a while."""
    for job in state["jobs"]:
        if not job.get("card_gone"):
            continue
        try:
            if "asked" not in job:
                if job.get("stop"):              # asked of its card, which was killed before it saw to that
                    ask_to_end(job, steady, "stopped by card stop")
                elif steady - job["group"]["steady"] >= job["limit"]:
                    ask_to_end(job, steady, "stopped at limit")
            elif steady - job["asked"] >= grace:
                os.killpg(job["group"]["id"], signal.SIGKILL)
        except (CardError, ProcessLookupError, PermissionError):          # over already, or another account's: it goes on having the card, and status says so
            continue


def any_left(state):
    """Whether a job was left so."""
    return any(job.get("card_gone") for job in state["jobs"])
