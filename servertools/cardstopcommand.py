"""The two commands of card.conf that stop the server and call that off, SHUTDOWN and SHUTDOWN_CANCEL: whom they run as, and for how long at most.

Root runs no line of a file that an account may write, as root: whoever writes the file would be root. So root runs it as the account that the file is of; and from a file of root's own only where nobody else could change it.
"""
import os
import pwd
import signal
import subprocess

from servertools.cardbase import CardError
from servertools.rootsown import not_roots

LIMIT = 60          # seconds: they run under card's lock, and everybody waits for it


def owner_of(path):
    """The number of the account that a file is of."""
    return os.stat(path).st_uid


def runs_as(folder):
    """The account that these commands run as where root must not run them itself: its entry in the accounts; None: as whoever we are. A CardError (134) if nobody can say whose they are."""
    if os.geteuid() == 0 and folder.conf_fault:
        raise CardError(f"card: card.conf cannot be used now ({folder.conf_fault}), so SHUTDOWN is not run from what root read of it before", 134)
    changeable = not_roots([folder.path, folder.conf_path])
    if changeable is None:
        return None
    owner = owner_of(folder.conf_path)
    if owner == 0:
        raise CardError(f"card: card.conf is root's, but another account could change it or put another in its place ({changeable}), so SHUTDOWN is not run from it: give the file to the "
                        "account that the queue is of, or make the file and its folder root's alone", 134)
    try:
        return pwd.getpwuid(owner)
    except KeyError:
        raise CardError(f"card: card.conf is of the account {owner}, which this machine does not know, so SHUTDOWN is not run from it", 134) from None


def _started_as(account):
    """What Popen is given to start a program as this account: with its groups and its home, in no folder of root's and with nothing of root's environment."""
    if account is None:
        return {}
    env = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "SHELL": "/bin/sh", "HOME": account.pw_dir, "USER": account.pw_name, "LOGNAME": account.pw_name}
    return {"user": account.pw_uid, "group": account.pw_gid, "extra_groups": os.getgrouplist(account.pw_name, account.pw_gid), "cwd": "/", "env": env}


def run_stop_command(folder, key):
    """Run SHUTDOWN or SHUTDOWN_CANCEL of card.conf, without a shell; (why it failed or None, its lines of output)."""
    if not folder.conf.get(key):
        return f"card.conf has no {key}", []
    try:
        account = runs_as(folder)
    except CardError as error:
        return error.message.removeprefix("card: "), []
    try:
        # a session of its own: no terminal of root's, and all of it can be ended together
        child = subprocess.Popen(folder.conf[key], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True, **_started_as(account))
    except (OSError, subprocess.SubprocessError):
        return "could not start", []
    with child.stdout:
        try:
            code = child.wait(LIMIT)
        except subprocess.TimeoutExpired:
            _end_all_of(child)
            return f"did not end within {LIMIT:g} seconds", []
        return (f"exit {code}" if code else None), _said(child.stdout)


def _end_all_of(child):
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    child.wait()


def _said(output):
    """The lines that the ended command wrote. A program that it left behind may hold its output open, and is not waited for."""
    os.set_blocking(output.fileno(), False)
    return [line for line in (output.read() or b"").decode("utf-8", "replace").splitlines() if line.strip()]
