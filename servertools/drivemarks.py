"""Cleanroom's marks of a private drive on a server, and the question that a call to that server asks of them first, in the same command: a drive may have been opened since the last one.
PLAN.md, Settled 305, 307, 310 (card-try, every call) and 312 (server-copy get)."""
from servertools import cardstate, cleanroomchecks, cleanroomsteps, servers

MARKS = [cleanroomsteps.OPEN, cardstate.CLOSING, cleanroomsteps.BACKING, cleanroomchecks.OPENED]          # all of them, as an opening writes `open` last and a backup never does
# In a shell there, given MARK... -- and what comes after: it goes on to that only where no mark is, and ends with servers.NOT_FIRST where there is one, or where that cannot be told
ASK = """while [ "$1" != -- ]; do
  [ ! -e "$1" ] && [ ! -L "$1" ] && { [ ! -e "${1%/*}" ] || { [ -d "${1%/*}" ] && [ -x "${1%/*}" ]; }; } || {
    echo "a private drive ($1 is there, or cannot be looked at): nothing is done beside it" >&2; exit """ + str(servers.NOT_FIRST) + """
  }
  shift
done
shift; exec "$@"
"""          # no `cd .` in it: sudo leaves the account in the folder of the login, which may be closed to it
# The same, given FOLDER NAME and the question: it packs what has that name, and stands in it (or in its folder, where it is none to stand in) from before it asks until all is packed. `cleanroom open` writes its mark first and then looks who stands in the work
# disk: one of the two always sees the other. tar itself steps out into the folder above at once, so the shell stays
PACK = """unset CDPATH; folder=$1; name=$2; shift 2
cd -- "$folder" && folder=$(pwd) || exit
cd -- "./$name" 2> /dev/null
"$@" true || exit
tar -C "$folder" -cf - "$name"; exit $?"""


def asked_first():
    """The words that stand before a command there, for one that is run only where no private drive is."""
    return ["sh", "-c", ASK, "sh", *MARKS, "--"]


def packed(folder, name):
    """The command there that packs one file or folder onto its standard output, for a copy to the Mac."""
    return ["sh", "-c", PACK, "sh", str(folder), name, *asked_first()]
