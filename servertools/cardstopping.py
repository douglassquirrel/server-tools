"""What card says once a planned server stop has been asked for: in the minutes that SHUTDOWN gives (`shutdown -h +10`), new work would be cut off."""
from servertools.cardbase import clock_time, say


def being_stopped(state):
    """That the server is being stopped, in words, once SHUTDOWN has run for the plan; None if it is not."""
    plan = state.get("stop_after")
    if not plan or plan["shutdown_at"] is None:
        return None
    return f"the server is being stopped, asked at {clock_time(plan['shutdown_at'])} after job {plan['job']} ({plan['who']}): card cancel-stop calls it off"


def say_if_stopping(state):
    """Say it to whoever makes a plan for later on it: a reservation or a hold does not keep the server up any more."""
    stopping = being_stopped(state)
    if stopping:
        say(stopping)
