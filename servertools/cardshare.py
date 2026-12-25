"""card: several jobs at once on one service, by consent (PLAN.md, "card run --shares SERVICE"; Settled 267). A service file allows it with SHARE=N, and each job asks for it with --shares; every other job is alone on
the card. The job keeps the service's name (`shares`) and N as it was then (`share_most`); `preparing` marks it from the moment that it has the card until its command starts. Pure: from the jobs alone."""
from servertools.cardbase import format_name_list


def running_jobs(state):
    """The jobs that have the card now."""
    return [job for job in state["jobs"] if job["state"] == "running"]


def all_share(jobs):
    """Whether these jobs all share one and the same service."""
    return bool(jobs) and jobs[0].get("shares") is not None and len({job.get("shares") for job in jobs}) == 1


def job_numbers(jobs):
    """How a sentence names them: 'job 1', 'jobs 1 and 2'."""
    return f"job{'' if len(jobs) == 1 else 's'} {format_name_list([str(job['id']) for job in jobs])}"


def once_ready(jobs):
    """These jobs as they will be when each has its service ready."""
    return [{key: fact for key, fact in job.items() if key != "preparing"} for job in jobs]


def why_not_yet(job, running):
    """Why a job may not join these, with which it shares a service, just now, in words; None when it may."""
    preparing = [other for other in running if other.get("preparing")]
    if preparing:
        return f"job {preparing[0]['id']} is still getting {job['shares']} ready"
    most = min(other["share_most"] for other in [job, *running])
    if len(running) >= most:
        return f"{job['shares']} is shared by {len(running)} job{'' if len(running) == 1 else 's'}, the most that its file allows (SHARE={most})"
    return None


def sharing_with(state, job):
    """The other jobs that run now and share this job's service."""
    if not job.get("shares"):
        return []
    return [other for other in running_jobs(state) if other["id"] != job["id"] and other.get("shares") == job["shares"]]
