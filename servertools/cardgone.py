"""card: take a loaded service off the record when its process is gone at the end of a job (finding E of round 2 of Request 24;
plan: requests/plan-card-stale-loaded-2026-12-21.md). To be written by Miao (task 179)."""
from servertools.cardbase import say
from servertools.cardload import _ask_health_code
from servertools.cardservices import get_services_list


def forget_gone_services(folder, job, clock):
    """At a job's end: for each service on the loaded record that the job used or kept, whose HEALTH says twice (2 s apart) that nothing answers, take it off the record and say so; the names taken off, in order."""
    if not folder.conf.get("SERVICES"):
        return []
    names = _names_to_check(job, folder.load())
    return _forget(folder, job, clock, names)


def forget_silent_services(folder, job, clock):
    """When a job is queued: for every service on the loaded record, whether or not the job uses it, but one a running job is still starting, if its HEALTH says twice (2 s apart) that nothing answers, take it off the record and say so; the names taken off, in order."""
    if not folder.conf.get("SERVICES"):
        return []
    record = folder.load()
    starting = _being_started(record)
    names = [name for name in record.get("loaded", {}) if name not in starting]
    return _forget(folder, job, clock, names)


def _being_started(record):
    """The services a job running now is still starting (cardload marks the job): on the record, and not answering yet."""
    return {job["starting"] for job in record.get("jobs", []) if job.get("state") == "running" and job.get("starting")}


def _forget(folder, job, clock, names):
    """Check the given names against usable services; remove those gone from the record and say so; return the removed names."""
    usable, _, error = get_services_list(folder)
    if error:
        return []
    gone_names = []
    for name in names:
        svc = next((s for s in usable if s["name"] == name), None)
        if svc is None:
            continue
        if _is_gone(svc, clock):
            with folder.changing(clock.now()) as state:
                state.setdefault("loaded", {}).pop(name, None)
            say(f"job {job['id']}: {name} is gone (HEALTH says nothing answers): taken off the loaded record.")
            gone_names.append(name)
    return gone_names


def _is_gone(service, clock):
    """Check if service is gone by asking HEALTH twice with 2s wait between non-zero exits."""
    ok, code = _ask_health_code(service)
    if not ok or code == 0:
        return False
    clock.sleep(2)
    ok, code = _ask_health_code(service)
    return ok and code != 0


def _names_to_check(job, record):
    """Return unique names from job uses/keeps that are keys in the loaded record."""
    loaded_keys = set(record.get("loaded", {}))
    seen = set()
    result = []
    for source in (job.get("uses", []), job.get("keeps", [])):
        for name in source:
            if name in loaded_keys and name not in seen:
                seen.add(name)
                result.append(name)
    return result
