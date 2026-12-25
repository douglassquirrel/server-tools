"""The two commands of card.conf that stop the server and call that off, SHUTDOWN and SHUTDOWN_CANCEL, and for how long they may run at most. Whom they run as is settled for all of card: cardowner.py."""
import os
import signal
import subprocess

LIMIT = 60          # seconds: SHUTDOWN_CANCEL runs under card's lock, and everybody waits for it; SHUTDOWN is waited for by whoever calls the stop off
ENDS_WITHIN = 5     # seconds that it has to be gone once it is ended


def run_stop_command(folder, key):
    """Run SHUTDOWN or SHUTDOWN_CANCEL of card.conf, without a shell; (why it failed or None, its lines of output)."""
    if not folder.conf.get(key):
        return f"card.conf has no {key}", []
    try:          # a session of its own, so that all of it can be ended together
        child = subprocess.Popen(folder.conf[key], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return "could not start", []
    with child.stdout:
        try:
            code = child.wait(LIMIT)
        except subprocess.TimeoutExpired:
            ended = _end_all_of(child)
            return f"did not end within {LIMIT:g} seconds{'' if ended else ', and could not be ended'}", []
        return (f"exit {code}" if code else None), _said(child.stdout)


def _end_all_of(child):
    """End the command's whole session; whether it is gone. An account may not end a `sudo`, which is root's: that is left behind, and not waited for."""
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        child.wait(ENDS_WITHIN)
    except subprocess.TimeoutExpired:
        return False
    return True


def _said(output):
    """The lines that the ended command wrote. A program that it left behind may hold its output open, and is not waited for."""
    os.set_blocking(output.fileno(), False)
    return [line for line in (output.read() or b"").decode("utf-8", "replace").splitlines() if line.strip()]
