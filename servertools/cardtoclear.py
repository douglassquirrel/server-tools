"""The note that `card run --free-after` leaves in the queue's state from the moment that its command starts: the card is to be cleared after this job, and while the note stands no other job starts. Only the note and its words; cardclear.py does the
clearing. PLAN.md, Settled 354."""
from servertools import typed

NOTE = "to_clear"          # {"job", "label", "since", "boot" where the machine has one; "by": the card process that clears it now; "failed": why it could not be cleared}
AFTER_IT = "the card is cleared after it"


def leave(state, job, label, now, boot):
    """The job's command starts now: from here on what it used may hold what it heard."""
    if job.get("free_after"):
        state[NOTE] = {"job": job["id"], "label": label, "since": now, **boot}


def drop(state, number):
    """The job's command never ran: there is nothing to clear for it."""
    if state.get(NOTE, {}).get("job") == number:
        del state[NOTE]


def drop_from_before(state, boot):
    """A restart of the machine has cleared the card."""
    was = state.get(NOTE, {}).get("boot")
    if was and boot and was != boot:
        del state[NOTE]


def pending(state):
    """The note, once its job runs no more; None without one. While the job runs, or its own card clears after it, the job itself keeps the others waiting."""
    note = state.get(NOTE)
    if note and any(job["id"] == note["job"] and job["state"] == "running" for job in state["jobs"]):
        return None
    return note


def why_waiting(state):
    """Why no job starts now, in words; None where nothing is to be cleared."""
    note = pending(state)
    if not note:
        return None
    if note.get("failed"):
        return f"the card could not be cleared after {note['label']}: {note['failed']}"
    return f"the card is being cleared after {note['label']}" if note.get("by") else f"the card is to be cleared first, after {note['label']}"


def status_line(state, folder):
    """The line of `card status` about it, for the queue in this folder; None where nothing is to be cleared."""
    note = pending(state)
    if not note:
        return None
    free = typed.card(folder, "free")
    if note.get("failed"):
        return f"NOT cleared: after {note['label']}: {note['failed']}. No job starts until it is ({free}), or until somebody lets it be (the same with --not-cleared --who NAME)."
    return f"To be cleared: after {note['label']}, before any other job starts: {'it is being done' if note.get('by') else f'the next job does it, or {free}'}."
