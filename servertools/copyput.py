"""The server's side of server-copy put: the program that makes the folder there and unpacks what comes on its standard input. A login that is root writes in no account's folder as root: a link that the account puts on the way would lead it elsewhere, and what it unpacked would carry the
number that its owner has on the Mac. So it becomes the account whose the place is. PLAN.md, "What runs as root", finding 12."""
import os
import sys
from pathlib import Path

from servertools import whoseplace

REFUSED = 4                    # tar itself ends with 0, 1 or 2
NOT_UNPACKED = "nothing was unpacked"


def command(folder):
    """The words that start it on a server: the texts of the two modules, as nothing of ours need be there."""
    text = Path(whoseplace.__file__).read_text(encoding="utf-8") + "\n" + Path(__file__).read_text(encoding="utf-8").replace("from servertools import whoseplace\n", "whoseplace = sys.modules[__name__]\n")
    return ["python3", "-I", "-c", text + "\nsys.exit(unpack(sys.argv[1]))\n", folder]


def unpack(folder):
    """Make the folder, and become the tar that unpacks in it; the exit code if it does not come to that."""
    folder = os.path.abspath(folder)
    root = os.geteuid() == 0
    try:
        whose = whoseplace.account_of(folder) if root else None
        if whose is not None:
            whoseplace.become(whose)
        os.makedirs(folder, exist_ok=True)
        if root and whose is None and whoseplace.account_of(folder) is not None:          # now that all of it is there, only root could change it: or somebody was quicker, in a folder like /tmp
            return _refused(f"{folder} is another account's now")
        os.chdir(folder)
    except whoseplace.Shared as shared:
        return _refused(f"{shared}: give --run-as ACCOUNT, or another folder")
    except OSError as error:
        return _refused(f"{folder} cannot be made: {error.strerror}", 1)          # as tar ends
    # The Mac's tar does not pack a folder's files straight after the folder; without --delay-directory-restore, a read-only folder's mode is set before its files are in.
    return os.execvp("tar", ["tar", "--delay-directory-restore", "--no-same-owner", "-xf", "-"])


def _refused(words, code=REFUSED):
    print(f"server-copy: {words}; {NOT_UNPACKED}", file=sys.stderr)
    return code
