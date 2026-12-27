"""card: take a loaded service off the record when its process is gone at the end of a job (finding E of round 2 of Request 24;
plan: requests/plan-card-stale-loaded-2026-12-21.md). To be written by Miao (task 179)."""
from servertools.cardbase import say
from servertools.cardload import _ask_health_code
from servertools.cardservices import get_services_list

DOWN = 3          # HEALTH's word that the service is down for certain; any other code but 0 says only that it did not answer


def forget_gone_services(folder, job, clock):
    """At a job's end: for each service on the loaded record that the job used or kept, whose HEALTH says twice (2 s apart) that nothing answers, take it off the record and say so; the names taken off, in order. One that others share now stays: it may be too busy to answer."""
    if not folder.conf.get("SERVICES"):
        return []
    record = folder.load()
    in_use = _shared_by_others(record, job)
    names = [name for name in _names_to_check(job, record) if name not in in_use]
    return _forget(folder, job, clock, names)


def forget_silent_services(folder, job, clock):
    """When a job is queued: for every service on the loaded record, whether or not the job uses it, but one a running job is still starting or shares, if its HEALTH says twice (2 s apart) that nothing answers, take it off the record and say so; the names taken off, in order."""
    if not folder.conf.get("SERVICES"):
        return []
    record = folder.load()
    in_use = _being_started(record) | _shared_by_others(record, job)
    names = [name for name in record.get("loaded", {}) if name not in in_use]
    return _forget(folder, job, clock, names)


def _being_started(record):
    """The services a job running now is still starting (cardload marks the job): on the record, and not answering yet."""
    return {job["starting"] for job in record.get("jobs", []) if job.get("state") == "running" and job.get("starting")}


def _shared_by_others(record, job):
    """The services that jobs running now, other than this one, share."""
    return {other["shares"] for other in record.get("jobs", []) if other["id"] != job["id"] and other.get("state") == "running" and other.get("shares")}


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
        silent = _silent_with(svc, clock)
        if silent == DOWN:
            with folder.changing(clock.now()) as state:
                state.setdefault("loaded", {}).pop(name, None)
            say(f"job {job['id']}: {name} is gone (HEALTH says nothing answers): taken off the loaded record.")
            gone_names.append(name)
        elif _mark(folder, clock, name, silent is not None):
            say(f"job {job['id']}: {name} does not answer (HEALTH ended with {silent}, twice): it may still hold the card, so it stays on card's record, and the next job that does not use it runs its STOP.")
    return gone_names


def _mark(folder, clock, name, silent):
    """Keep on the record whether this service is silent; whether that is news. One that hangs holds the card still, and only its STOP frees it."""
    if bool(folder.load().get("loaded", {}).get(name, {}).get("silent")) == silent:
        return False
    with folder.changing(clock.now()) as state:
        entry = state.get("loaded", {}).get(name)
        if entry is None:
            return False
        entry.pop("silent", None)
        if silent:
            entry["silent"] = True
    return silent


def _silent_with(service, clock):
    """What HEALTH ended with the second time, 2 s after a first that was not 0 either; None if the service answers, or HEALTH does not end in its time."""
    ok, code = _ask_health_code(service)
    if not ok or code == 0:
        return None
    clock.sleep(2)
    ok, code = _ask_health_code(service)
    return code if ok and code != 0 else None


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
