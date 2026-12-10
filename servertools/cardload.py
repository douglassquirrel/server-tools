"""card's loading around a job: the services a job neither uses nor keeps stopped (and, next, those it uses
started), with card's record of what is loaded."""
import subprocess

from servertools.cardbase import CardError, format_duration, say
from servertools.cardservices import get_services_list

HEALTH_LIMIT = 10
STOP_LIMIT = 120


def stop_unused(folder, job, clock):
    """Stop every loaded service the job neither uses nor keeps. Returns names stopped, in order."""
    if not folder.conf.get("SERVICES"):
        return []

    usable, _, err = get_services_list(folder)
    if err:
        why = err.message.replace("card: ", "", 1)
        say(f"job {job['id']}: {why}, so nothing was stopped.")
        return []

    state = folder.load()
    loaded_record = state.get("loaded", {})
    used_names = set(job.get("uses", [])) | set(job.get("keeps", []))
    stopped_names = []

    for service in sorted(usable, key=lambda s: s["name"]):
        name = service["name"]
        if name in used_names:
            continue
        if is_loaded(name, loaded_record, service):
            run_stop(folder, job, service, name, clock)
            stopped_names.append(name)

    return stopped_names


def is_loaded(name, record, service):
    """True if the service is on the record or its HEALTH answers within limit."""
    if name in record:
        return True
    cmd = service["health"]
    try:
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, timeout=HEALTH_LIMIT, check=False)
        return res.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def run_stop(folder, job, service, name, clock):
    """Run STOP for service; raise CardError if it fails; update state if it succeeds."""
    say(f"job {job['id']}: stopping {name} (not used by this job).")
    cmd = service["stop"]
    try:
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, timeout=STOP_LIMIT, check=False)
    except subprocess.TimeoutExpired:
        limit_str = format_duration(STOP_LIMIT)
        msg = f"card: job {job['id']}: {name}'s STOP did not end within {limit_str}: the card may not be empty, so the job is not run."
        keep_on_record(folder, name, clock)
        raise CardError(msg, 130)
    except OSError as exc:
        msg = f"card: job {job['id']}: {name}'s STOP could not be started ({exc.strerror}): the card may not be empty, so the job is not run."
        keep_on_record(folder, name, clock)
        raise CardError(msg, 130)

    if res.returncode != 0:
        msg = f"card: job {job['id']}: {name}'s STOP failed (exit {res.returncode}): the card may not be empty, so the job is not run."
        keep_on_record(folder, name, clock)
        raise CardError(msg, 130)

    with folder.changing(clock.now()) as state:
        state.setdefault("loaded", {}).pop(name, None)


def keep_on_record(folder, name, clock):
    """Ensure the service is on the loaded record, adding it if missing."""
    now = clock.now()
    with folder.changing(now) as state:
        loaded = state.setdefault("loaded", {})
        if name not in loaded:
            loaded[name] = {"since": now, "job": None}
