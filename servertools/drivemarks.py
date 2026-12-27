"""Cleanroom's marks of a private drive on a server, and the question that a call to that server asks of them first, in the same command: a drive may have been opened since the last one.
PLAN.md, Settled 305, 307, 310 (card-try, every call), 312 (server-copy get) and 314 (all that server-copy brings to the Mac)."""
from servertools import cardstate, cleanroomchecks, cleanroomsteps, servers

WORK = cleanroomchecks.WORK
MARKS = [cleanroomsteps.OPEN, cardstate.CLOSING, cleanroomsteps.BACKING, cleanroomchecks.OPENED]          # all of them, as an opening writes `open` last and a backup never does
BESIDE = "nothing is done beside it"
# In a shell there, given WORK MARK... -- COMMAND...: it steps into the work disk before it asks, wherever what is wanted lies. `cleanroom open` writes its mark first and then looks who stands in the work disk: one of the two always sees the other. It ends with servers.NOT_FIRST
# where there is a mark, or where one of these cannot be told
STAND = """away() { [ ! -e "$1" ] && [ ! -L "$1" ] && { [ ! -e "${1%/*}" ] || { [ -d "${1%/*}" ] && [ -x "${1%/*}" ]; }; }; }
from=$PWD
cd -- "$1" 2> /dev/null || away "$1" || {
  echo "$1 cannot be entered, so a private drive that is opened meanwhile would not wait for this: nothing is done" >&2; exit """ + str(servers.NOT_FIRST) + """
}
shift
while [ "$1" != -- ]; do
  away "$1" || { echo "a private drive ($1 is there, or cannot be looked at): """ + BESIDE + """" >&2; exit """ + str(servers.NOT_FIRST) + """; }
  shift
done
shift
"""
GO_ON = 'exec "$@"\n'          # the command itself stands in the work disk then, to its end
STAY = '(cd -- "$from" 2> /dev/null || cd /; exec "$@"); exit $?\n'          # for a command that steps elsewhere (tar, rsync), or is given paths from the login's folder: this shell stays


def asked_first():
    """The words that stand before a command there, for one that is run only where no private drive is, and in the work disk."""
    return ["sh", "-c", STAND + GO_ON, "sh", WORK, *MARKS, "--"]


def beside_none(*command):
    """This command for the server, run only where no private drive is, from the login's own folder, while a shell stands in the work disk until it has ended."""
    return ["sh", "-c", STAND + STAY, "sh", WORK, *MARKS, "--", *command]


def asking(server):
    """This server of the settings, each call to which (servers.ssh_argv) asks first: in a private session card's folder, the logs of the jobs and the projects' folders are the drive's, so that nothing of them is shown on the Mac, and nothing is done to them from there. The command runs from the login's own folder.
    The one command that does not ask is server-run: its words are the person's own."""
    return dict(server, first=beside_none())


def refusal(stderr):
    """What STAND said where it did not go on, out of all that came on stderr; None if it said nothing."""
    return next((line.strip() for line in stderr.splitlines() if line.rstrip().endswith((BESIDE, ": nothing is done"))), None)


def packed(folder, name):
    """The command there that packs one file or folder onto its standard output, for a copy to the Mac."""
    return beside_none("tar", "-C", str(folder), "-cf", "-", "--", name)
