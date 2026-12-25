"""Whom card works as when root calls it. A queue's folder is its account's to write: card.conf names commands that card runs, state.json files that card deletes, and SERVICES more commands. Root that did what they say would be that account's.

So card called by root on an account's queue becomes that account, for good, before it reads anything of it; and root stays root only on a queue that nobody else could change. (cleanroom, which must be root again after each call, sees to it itself.)
"""
import os
import pwd

from servertools.cardbase import CardError
from servertools.rootsown import not_roots

REFUSED = 134
KEPT_THERE = ("card.conf", "state.json", "lock", "usage.log", "output")          # what card itself goes by in a queue's folder
SETTLED = {"account": None, "root": False}          # whose words this process believes, since root called it; neither: it was not root who called
PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


def forget():
    """A new command: nothing is settled yet."""
    SETTLED.update(account=None, root=False)


def settle(where, uid):
    """As root: become the account of this number, whose queue the folder is, or stay root on a queue of root's own. A CardError if neither can be."""
    if uid == 0:
        stay_root(where)
        return
    try:
        account = pwd.getpwuid(uid)
    except KeyError:
        raise CardError(f"card: the queue in {where} belongs to user {uid}, whom this machine does not know, and root does not use it as root: give it to an account", REFUSED) from None
    become(where, account)


def become(where, account):
    """Become this account: its groups first, as only root can take them; then there is no way back."""
    try:
        os.setgroups(os.getgrouplist(account.pw_name, account.pw_gid))
        os.setgid(account.pw_gid)
        os.setuid(account.pw_uid)
    except OSError as error:
        raise CardError(f"card: root could not become {account.pw_name}, whose queue {where} is ({error.strerror}): nothing of it was read", REFUSED) from None
    leave_roots_things(account)
    SETTLED["account"] = account


def leave_roots_things(account):
    """Nothing of root's goes with it: neither its environment, for the programs that card starts, nor the folder that it stood in."""
    kept = {key: value for key, value in os.environ.items() if key in ("LANG", "TERM") or key.startswith("LC_")}
    os.environ.clear()
    os.environ.update(PATH=PATH, SHELL="/bin/sh", HOME=account.pw_dir, USER=account.pw_name, LOGNAME=account.pw_name, **kept)
    os.chdir("/")


def stay_root(where):
    """Go on as root: only where nobody else could change the queue or what card keeps in it, nor any folder on the way to it, and so put another in its place. `where` is a whole path with no link in it: it is asked about as it is,
    from / down, so that once a folder is found to be root's alone nobody can change what lies in it."""
    changeable = not_roots([*_down_to(where), *(os.path.join(where, name) for name in KEPT_THERE)])
    if changeable:
        raise CardError(f"card: the queue in {where} is root's, but another account could change it, or put another in its place ({changeable}): root runs nothing from it: give the queue to "
                        f"the account that uses it (sudo chown -R NAME {where}), or make it, all in it and each folder above it root's alone", REFUSED)
    SETTLED["root"] = True


def _down_to(path):
    """The folders from / down to this one."""
    parts = path.strip("/").split("/")
    return ["/", *("/" + "/".join(parts[:count]) for count in range(1, len(parts) + 1))]


def owner_of_open(file):
    """The number of the account that an open file is of."""
    return os.fstat(file.fileno()).st_uid


def read_believed(path):
    """The text of card.conf. Whose it is, is asked of the open file itself: an account can put another in the place of a name between two looks, and would have its words run as somebody else."""
    with path.open(encoding="utf-8") as file:
        account, owner = SETTLED["account"], owner_of_open(file)
        if account and owner not in (account.pw_uid, 0):
            raise CardError(f"card: {path} is neither {account.pw_name}'s, whose queue this is, nor root's: nothing in it is run", REFUSED)
        if SETTLED["root"] and owner != 0:
            raise CardError(f"card: {path} is not root's: root runs nothing from it", REFUSED)
        return file.read()
