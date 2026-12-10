"""card's loading around a job: the services a job neither uses nor keeps stopped (and, next, those it uses
started), with card's record of what is loaded."""
import subprocess

from servertools.cardbase import CardError, format_duration, say
from servertools.cardservices import get_services_list

HEALTH_LIMIT = 10
STOP_LIMIT = 120
START_LIMIT = 120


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


def ask_health(service):
    """Ask HEALTH once; True if it answers within HEALTH_LIMIT."""
    cmd = service["health"]
    try:
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, timeout=HEALTH_LIMIT, check=False)
        return res.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def is_loaded(name, record, service):
    """True if the service is on the record or its HEALTH answers within limit."""
    if name in record:
        return True
    return ask_health(service)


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


def start_used(folder, job, clock):
    """Start services used by the job that are not up. Returns names started, sorted."""
    uses = job.get("uses", [])
    if not uses or not folder.conf.get("SERVICES"):
        return []

    usable, unusable, err = get_services_list(folder)
    if err:
        why = err.message.replace("card: ", "", 1)
        raise CardError(f"card: job {job['id']}: {why}: the job is not run.", 130)

    usable_names = {s["name"]: s for s in usable}
    unusable_map = {u["name"]: u for u in unusable}

    started = []
    for name in sorted(uses):
        if name not in usable_names:
            reason = unusable_map.get(name, {}).get("why", "it is not there")
            raise CardError(f"card: job {job['id']}: service {name} cannot be used: {reason}: the job is not run.", 130)

        service = usable_names[name]
        if ask_health(service):
            keep_on_record(folder, name, clock)
            continue

        _start_one_service(folder, job, service, name, clock)
        started.append(name)

    return started


def _start_one_service(folder, job, service, name, clock):
    """Start one service and wait for it to answer. Raises CardError on failure."""
    now = clock.now()
    with folder.changing(now) as state:
        loaded = state.setdefault("loaded", {})
        loaded[name] = {"since": now, "job": job["id"]}

    say(f"job {job['id']}: starting {name}.")
    start_time = clock.now()

    why = _run_start(service, name)
    if why:
        _handle_start_failure(folder, job, service, name, clock, why)

    _wait_for_health(folder, job, service, name, clock, start_time)


def _run_start(service, name):
    """Run START; return why it failed, or None."""
    try:
        res = subprocess.run(service["start"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, timeout=START_LIMIT, check=False,
                             start_new_session=True)
    except subprocess.TimeoutExpired:
        return f"{name}'s START did not end within {format_duration(START_LIMIT)}"
    except OSError as exc:
        return f"{name}'s START could not be started ({exc.strerror})"

    if res.returncode != 0:
        return f"{name}'s START failed (exit {res.returncode})"
    return None


def _wait_for_health(folder, job, service, name, clock, start_time):
    """Wait for HEALTH to answer; raise CardError if it does not."""
    wait_limit = service.get("wait", 600)
    while True:
        elapsed = clock.now() - start_time
        if ask_health(service):
            say(f"job {job['id']}: {name} answers, after {format_duration(elapsed)}.")
            return
        if elapsed >= wait_limit:
            _handle_start_failure(folder, job, service, name, clock, f"{name} did not answer within {format_duration(wait_limit)}")
        clock.sleep(2)


def _handle_start_failure(folder, job, service, name, clock, why):
    """Stop a failed service and raise CardError."""
    try:
        res = subprocess.run(service["stop"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, timeout=STOP_LIMIT, check=False)
        if res.returncode == 0:
            with folder.changing(clock.now()) as state:
                state.setdefault("loaded", {}).pop(name, None)
    except (subprocess.TimeoutExpired, OSError):
        pass

    raise CardError(f"card: job {job['id']}: {why}: the job is not run.", 130)
