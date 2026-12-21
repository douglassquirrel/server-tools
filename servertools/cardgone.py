"""card: take a loaded service off the record when its process is gone at the end of a job (finding E of round 2 of Request 24;
plan: requests/plan-card-stale-loaded-2026-12-21.md). To be written by Miao (task 179)."""


def forget_gone_services(folder, job, clock):
    """At a job's end: for each service on the loaded record that the job used or kept, whose HEALTH says twice (2 s apart) that nothing answers,
    take it off the record and say so; the names taken off, in order."""
    return []
