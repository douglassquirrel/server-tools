"""What card says once a planned server stop has been asked for: in the minutes that SHUTDOWN gives (`shutdown -h +10`), new work would be cut off."""
from servertools import typed
from servertools.cardbase import clock_time, say


def being_stopped(folder, state):
    """That the server is being stopped, in words, once SHUTDOWN has run for the plan of this queue, or was begun, as it may have worked then, whoever began it; None if it is not."""
    plan = state.get("stop_after")
    if not plan or (plan["shutdown_at"] is None and not plan.get("asking")):
        return None
    asked = plan["shutdown_at"] if plan["shutdown_at"] is not None else plan["asking"]["at"]
    return f"the server is being stopped, asked at {clock_time(asked)} after job {plan['job']} ({plan['who']}): {typed.card(folder.path, 'cancel-stop')} calls it off"


def say_if_stopping(folder, state):
    """Say it to whoever makes a plan for later on it: a reservation or a hold does not keep the server up any more."""
    stopping = being_stopped(folder, state)
    if stopping:
        say(stopping)
