"""Cleanroom's marks of a private drive on a server, and the question that a call to that server asks of them first, in the same command: a drive may have been opened since the last one.
servers.ssh_argv puts it before every command: asking is the rule, and a call that need not ask says so there. PLAN.md, Settled 305, 307, 310, 312, 314 and 320."""

WORK = "/data/work"
OPEN = "/run/miao/open"          # exists only while a private drive is open: for programs that must start only then
CLOSING = "/run/miao/closing"          # while one is being closed: programs that know of it start nothing new, and a planned stop does not come
BACKING = "/run/miao/backup"          # from the beginning of a backup until its leak check is made
OPENED = "/run/miao/opened"          # the code of the drive opened last, gone at the next start
LOG_SINCE = "/run/miao/log-since"          # when the command log was moved onto the drive, the start of the auditd that writes it there, and how many lines the kernel had dropped by then: no mark, only for the look at the end
LOG_WORD = "/run/miao/log-word"          # what was wrong with it, or that nobody looked yet, for a closing that has to be made again; empty where all was well
MARKS = [OPEN, CLOSING, BACKING, OPENED]          # all of them, as an opening writes `open` last and a backup never does
NOT_FIRST = 223          # what the question ends with where the rest is not to be done now: no program that we start on a server ends so
BESIDE = "nothing is done beside it"
# In a shell there, given WORK MARK... -- COMMAND...: it steps into the work disk before it asks, wherever what is wanted lies. `cleanroom open` writes its mark first and then looks who stands in the work disk: one of the two always sees the other. It ends with NOT_FIRST
# where there is a mark, or where one of these cannot be told
STAND = """away() { [ ! -e "$1" ] && [ ! -L "$1" ] && { [ ! -e "${1%/*}" ] || { [ -d "${1%/*}" ] && [ -x "${1%/*}" ]; }; }; }
from=$PWD
cd -- "$1" 2> /dev/null || away "$1" || {
  echo "$1 cannot be entered (to see why: server-run --beside-a-drive NAME 'ls -ld $1'), so a private drive that is opened meanwhile would not wait for this: nothing is done" >&2; exit """ + str(NOT_FIRST) + """
}
shift
while [ "$1" != -- ]; do
  away "$1" || { echo "a private drive ($1 is there, or cannot be looked at): """ + BESIDE + """" >&2; exit """ + str(NOT_FIRST) + """; }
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
    """This command for the server, run only where no private drive is, from the login's own folder, while a shell stands in the work disk until it has ended. In a private session card's folder, the logs of the jobs and the projects' folders are the drive's: nothing of them is shown on the Mac, and nothing is done to them from there."""
    return ["sh", "-c", STAND + STAY, "sh", WORK, *MARKS, "--", *command]


def standing_there():
    """The words that stand before a command which a person wants to be run whether or not a private drive is open (server-run --beside-a-drive): nothing is asked, but a shell stands in the work disk until it has ended, where there is one, so that `cleanroom open` sees it."""
    return ["sh", "-c", 'from=$PWD\ncd -- "$1" 2> /dev/null || cd -- "$from"\nshift 2\n' + STAY, "sh", WORK, "--"]


def in_own_shell(before):
    """These words, with the login's own shell for a command that servers.ssh_argv would give to sh: what a person or a program gives to server-run went to that shell before anything was asked, and may be written for bash."""
    return [*before, "sh", "-c", 'shift 2; exec "${SHELL:-/bin/sh}" -c "$1"', "sh"]


def refusal(stderr):
    """What STAND said where it did not go on, out of all that came on stderr; None if it said nothing."""
    return next((line.strip() for line in stderr.splitlines() if line.rstrip().endswith((BESIDE, ": nothing is done"))), None)
