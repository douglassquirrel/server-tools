"""card-try: a commit tried on a server's card, in one command that keeps what it saw. The commit's files go to a scratch folder there, one command runs in it as a job of card's (or without the card), its output and what was asked for come home, and only then is the folder taken away. Nothing is installed.
PLAN.md, "card-try" (model-manager-tools' Request 78). What is asked of the server is in cardtrythere.py."""
import argparse
import contextlib
import gzip
import io
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import time
from pathlib import Path

from servertools import (
    cardstate,
    cardtrylines,
    cardtrythere,
    cleanroomchecks,
    cleanroomsteps,
    reconnect,
    servercardlink,
    servercopy,
    servers,
)
from servertools.cardbase import CardError, clock_time, format_duration, parse_duration
from servertools.cardjobs import check_name
from servertools.copyhome import counted, size_words
from servertools.serverplace import last_line

PROG = "card-try"
# Cleanroom's marks of a private drive on the server, and what each says of it. All of them, as an opening writes `open` last and a backup never does
MARKS = {cleanroomsteps.OPEN: "a private drive is open on {}", cardstate.CLOSING: "a private drive is being closed on {}", cleanroomsteps.BACKING: "a private drive is being backed up on {}",
         cleanroomchecks.OPENED: "a private drive was opened on {} since its last start"}
CHAIN = 900          # seconds: another project's job that ended so lately may be one of a chain
MUCH = 100_000_000          # bytes: what comes home is said beforehand from here on
FINDS = 3         # looks for a job whose number was not heard when it was stopped by hand: card may be about to queue it
LOOK_AGAIN = 10         # seconds between two looks at a command that goes on after a lost connection
SETTINGS, REFUSED, AWAY, NOT_NOW, NOT_SENT, NO_EXIT, STAYS, UNKNOWN, OURS, STOPPED = range(220, 230)
SERVER_CODES = {120: SETTINGS, 121: REFUSED, 122: REFUSED}
NOT_THERE, TAR_FAILED = 155, 156          # server-copy's, of its own
EXIT_CODES = """exit codes: the command's own, and these of card-try's:
  2    bad arguments: nothing was sent (a command's own 2 comes with the line "the command ended with exit 2")
  220  the settings, the commit or a file of --with cannot be used; nothing was sent
  221  the server is not in the settings file or not in known_hosts, or its key cannot be read
  222  the server cannot be reached; nothing was sent
  223  not now: a private drive is open, being closed or being backed up there, or was since its last start; a folder
       of an earlier try is there; another project is at the card (--join); or it cannot be told; nothing was sent
  224  the files could not be sent or unpacked; what had arrived is taken away, unless said otherwise
  225  the command has no exit of its own: card did not take the job, a service of its own did not start, it could not
       start, it was stopped, or it met its limit (what there was is home all the same)
  226  something could not be brought home, or the scratch folder not taken away: it stays, and the last line says where
  227  how the command ended is not known, and it may go on: the scratch folder stays, and the last line says where
  228  the command's own exit is one of these from 220 to 229: the last line says which
  229  stopped by hand (Ctrl-C): the command was ended, and what it had said is home"""


class Refused(Exception):
    """What ends a try before its command's own end: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message, self.code = message, code


class Away(Exception):
    """The server does not answer (ssh's exit 255)."""


class Drive(Exception):
    """A private drive on the server: nothing is sent, begun, read or taken away there. words: what is known of it; until: until when that holds, to follow what is not done; once: what must have come first, for what is done then."""

    def __init__(self, found, name):
        """found: the mark that is there, and why it cannot be looked at (cardtrythere.drive); None where the server said no, and then no more."""
        super().__init__(name)
        if found and found["why"]:
            self.words, self.until, self.once = f"whether a private drive is open on {name} cannot be told ({found['mark']}: {found['why']})", "", "it can be told and there is none"
        else:
            self.words = MARKS[found["mark"]].format(name) if found else f"a private drive is open on {name}, or was just now"
            self.until, self.once = f" before it is closed and {name} has been restarted", f"the drive is closed and {name} has been restarted"


def _to_nowhere(number):
    """What is written to this output from now on, by us or by a program we start, goes nowhere and fails for nobody."""
    nowhere = os.open(os.devnull, os.O_WRONLY)
    os.dup2(nowhere, number)
    os.close(nowhere)


def tell(text):
    """One line on standard error, at once: standard output is the command's. Where nobody can hear it any more, a try is cleared up all the same."""
    try:
        print(text, file=sys.stderr, flush=True)
    except OSError:
        _to_nowhere(2)


def say(text):
    """A line of card-try's own."""
    tell(f"{PROG}: {text}")


# The arguments

def build_parser():
    parser = argparse.ArgumentParser(prog=PROG, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter, epilog=EXIT_CODES,
                                     usage=f"{PROG} [--settings FILE] [--server NAME] [--run-as USER] --who WHO --name TEXT --limit TIME --out FOLDER [--expect TIME] [--uses SERVICE]... [--join] [--no-card] [--only PATH]... "
                                           "[--with FILE]... [--keep PATTERN]... [--dry-run] COMMIT -- COMMAND [ARG...]",
                                     description="Tries a commit of the checkout you stand in on a server's card, with nothing installed: its files go to a new scratch folder there, COMMAND runs in it as one stoppable job of card's, and its output "
                                                 "and what --keep asks for come back, also after a failure, a stop or the limit; only then is the folder taken away. For invented material only: all that is kept comes to this Mac.")
    parser.add_argument("--settings", help="the settings file (default: SERVER_TOOLS_SETTINGS, else servers.conf here)")
    parser.add_argument("--server", metavar="NAME", help="the server (default: the settings file's)")
    parser.add_argument("--run-as", metavar="USER", help="do all of it there as this account, through sudo -n (such as miao)")
    parser.add_argument("--who", required=True, help="the project: the job's --who, and whose folder there the scratch folder is made in")
    parser.add_argument("--name", required=True, metavar="TEXT", help="a short name for the job, as card run takes it")
    parser.add_argument("--limit", required=True, metavar="TIME", help="the longest that COMMAND may run (90s, 45m, 2h)")
    parser.add_argument("--out", required=True, metavar="FOLDER", help="the folder on this Mac in which each try gets a new folder of its own")
    parser.add_argument("--expect", metavar="TIME", help="how long it should take, as card run takes it")
    parser.add_argument("--uses", action="append", default=[], metavar="SERVICE", help="a service of card's that it uses; again for more")
    parser.add_argument("--join", action="store_true", help="queue the job although another project is at the card, or was in the last 15 minutes")
    parser.add_argument("--no-card", action="store_true", help="no job: COMMAND runs at the lowest priority with the card hidden (CUDA_VISIBLE_DEVICES empty)")
    parser.add_argument("--only", action="append", default=[], metavar="PATH", help="send only this file or folder of the commit; again for more")
    parser.add_argument("--with", action="append", default=[], metavar="FILE", dest="own", help="send this file of yours too, to the top of the scratch folder; again for more")
    parser.add_argument("--keep", action="append", default=[], metavar="PATTERN", help="bring back the files that fit, such as '*.log', or all below a folder, such as out; again for more")
    parser.add_argument("--dry-run", action="store_true", help="look at the commit and at the server, say what would be done, and send nothing")
    parser.add_argument("commit", metavar="COMMIT")
    return parser


def _check_pattern(pattern):
    if not pattern or pattern.startswith("/") or ".." in pattern.split("/"):
        raise Refused(f"--keep '{pattern}': give a file or a folder inside the scratch folder, such as '*.log' or out: no '..', and no / at its beginning", 2)


def parse(argv):
    """The arguments, checked before anything is asked of git or of the server; a SystemExit if they are not what the usage says."""
    at = argv.index("--") if "--" in argv else len(argv)
    parser = build_parser()
    args = parser.parse_args(argv[:at])
    args.command = argv[at + 1:]
    if not args.command:
        parser.error("no COMMAND: give it after --, such as: HEAD -- ./trial.sh")
    try:
        check_name(args.name)
        args.limit_seconds = parse_duration(args.limit)
        if args.expect and parse_duration(args.expect) > args.limit_seconds:
            raise Refused(f"--expect {args.expect} is more than --limit {args.limit}", 2)
    except CardError as error:
        raise Refused(str(error).replace("card: ", "", 1), 2) from None
    if not servers.NAME.fullmatch(args.who):
        raise Refused(f"--who '{args.who}' is not a project's name: letters, digits, '.', '_' and '-', beginning with a letter or digit", 2)
    problem = args.run_as is not None and servers.run_as_problem(args.run_as)
    if problem:
        raise Refused(f"--run-as {args.run_as}: {problem}", 2)
    for path in args.only:
        if not path or path[0] in "-:":
            raise Refused(f"--only '{path}': give a file or a folder of the commit", 2)
    for pattern in args.keep:
        _check_pattern(pattern)
    for flag, given in (("--uses", args.uses), ("--expect", args.expect), ("--join", args.join)):
        if args.no_card and given:
            raise Refused(f"{flag} is for a job on the card: leave it out with --no-card", 2)
    return args


# What is sent

def _git(what, *words):
    """What git says to these words, asked in the folder that we stand in; what: what it is, for a refusal."""
    done = subprocess.run(["git", "-C", ".", *words], stdin=subprocess.DEVNULL, capture_output=True, check=False)
    if done.returncode != 0:
        raise Refused(f"{what} (git exit {done.returncode}): {last_line(done.stderr.decode('utf-8', 'replace'))}. Nothing was sent", SETTINGS)
    return done.stdout


def not_committed(only):
    """What git says is changed here and in no commit, in words; None if nothing: the try is of the commit, and a person may believe that it is of what they see."""
    changed = len(_git("git could not say what is not committed", "status", "--porcelain", "--", *only).splitlines())
    return f"{counted(changed, 'file here has', 'files here have')} changes that are in no commit: they are not sent" if changed else None


def _add_own(tar, path, there, own):
    """Put a file of the person's own at the top of what is sent; never in the place of one of the commit's, or of another of theirs."""
    name = Path(path).name
    if name in own:
        raise Refused(f"--with {path}: another --with has that name. Nothing was sent", SETTINGS)
    if name in there:
        raise Refused(f"--with {path}: is in the commit too. Nothing was sent", SETTINGS)
    if not Path(path).is_file():
        raise Refused(f"--with {path}: is not here, or is no plain file. Nothing was sent", SETTINGS)
    try:
        tar.add(os.path.realpath(path), arcname=name)
    except OSError as error:
        raise Refused(f"--with {path}: cannot be read ({error.strerror}). Nothing was sent", SETTINGS) from None
    own.add(name)


def pack(args):
    """(the whole commit; how many files; the files in one packed archive): of the commit as git has it, never of the folder."""
    prefix = _git("this folder is no git checkout", "rev-parse", "--show-prefix").decode("utf-8", "replace").strip()
    if prefix:
        raise Refused(f"this is {prefix} in a checkout: run it from the checkout's own folder. Nothing was sent", SETTINGS)
    commit = _git(f"no commit {args.commit} here", "rev-parse", "--verify", args.commit + "^{commit}").decode().strip()
    data = io.BytesIO(_git("git could not make the archive", "archive", "--format=tar", commit, *args.only))
    try:
        with tarfile.open(fileobj=data, mode="a") as tar:
            members = tar.getmembers()
            there = {os.path.normpath(member.name).split("/")[0] for member in members}
            own = set()
            for path in args.own:
                _add_own(tar, path, there, own)
    except tarfile.TarError as error:
        raise Refused(f"git's archive cannot be read ({error}). Nothing was sent", SETTINGS) from None
    return commit, sum(member.isfile() for member in members) + len(args.own), gzip.compress(data.getvalue())


# What is in the way

def in_the_way(status, who, now):
    """What another project does at the card, by its `status --json`, in words; None if nothing."""
    others = lambda entries: [entry for entry in entries if entry["who"] != who]
    going = [*filter(None, [status.get("running")]), *status.get("running_beside", [])]
    said = [f"{job['who']}'s job {job['id']} runs" for job in others(going)] + [f"{job['who']}'s job {job['id']} waits" for job in others(status["waiting"])]
    said += [f"the card is reserved for {one['who']} until {clock_time(one['until'])}" for one in others(filter(None, [status.get("reservation")]))]
    said += [f"{one['who']} waits for a reservation of the card" for one in others(status.get("reservations_waiting", []))]
    said += [f"{one['who']} says until {clock_time(one['until'])} that a piece of work is going on (hold {one['id']}: {one['what']})" for one in others(status.get("holds", []))]
    lately = {job["who"]: job for job in others(status["ended"]) if now - job["ended"] < CHAIN}          # the last of each project
    said += [f"{job['who']}'s job {job['id']} ended at {clock_time(job['ended'])}, less than {CHAIN // 60} minutes ago: it may be one of a chain" for job in lately.values()]
    return "; ".join(said) or None


def why_not(seen, name, folder, way, there):
    """Why nothing is tried now, by what the look at the server saw; None if nothing stands against it. way: what of another project's is in the way, or None; there: what is said of the folder if it is there already."""
    if seen["user"] == 0:
        return f"the login on {name} is root, and what is tried is an account's: give --run-as ACCOUNT"
    if not seen["project"]:
        return f"{os.path.dirname(folder)} is not on {name}: --who names the project, whose folder that is"
    if seen["folder"] is True:
        return there
    if seen["folder"]:
        return f"{folder} on {name} cannot be looked at ({seen['folder']})"
    return way and f"{way}. To queue the job all the same: --join"


def read_status(answer, name):
    """What card's status says; a Refused if it says nothing that can be read."""
    try:
        status = json.loads(answer["said"]) if answer["exit"] == 0 else None
    except ValueError:
        status = None
    if not isinstance(status, dict):
        raise Refused(f"card on {name} does not say what runs and waits (exit {answer['exit']}): {last_line(answer['error']) or 'no answer that can be read'}. Nothing was sent", NOT_NOW)
    return status


# The try

NO_DRIVE = """no_drive() {
  [ ! -e "$1" ] && [ ! -L "$1" ] && { [ ! -e "${1%/*}" ] || { [ -d "${1%/*}" ] && [ -x "${1%/*}" ]; }; } && return
  echo "card-try: a private drive ($1 is there, or cannot be looked at): nothing is done beside it" >&2; exit """ + str(servers.NOT_FIRST) + """
}
at=$1; shift
while [ "$1" != -- ]; do no_drive "$1"; shift; done
shift
"""          # in a shell there, given FOLDER MARK... -- and what comes after: it goes on only where no mark is
SEND = NO_DRIVE + """set -e
mkdir -- "$at"
trap 'rm -rf -- "$at"' EXIT
mkdir -- "$at/files"
printf '%s\\n' "$1" > "$at/""" + cardtrythere.BEGIN + """"
printf '%s\\n' "$2" > "$at/""" + cardtrythere.PROGRAM + """"
tar -xzf - -C "$at/files"
trap - EXIT"""
ASK_FIRST = NO_DRIVE + 'exec "$@"'          # not `cd .` before it: sudo leaves the account in the folder of the login, which may be closed to it
ASK_CARD = NO_DRIVE + 'cd "$at" && exec "$@"'
# What the job runs, given the command: it lies in the scratch folder, so that card's record of the job is no other try's
BEGIN = """# card-try's: it begins the command in the commit's files, and notes that it did
at=${0%/*}
cd "$at/files" && case $1 in */*) [ -f "$1" ] && [ -x "$1" ] ;; *) command -v "$1" > /dev/null ;; esac || {
  echo "card-try: could not start $1: there is no such program, or it may not be run" >&2; exit 127
}
true > "$at/""" + cardtrythere.BEGUN + """" && exec "$@"
exit 126"""


class Trial:
    """One try: the server, the scratch folder there and the new folder here."""

    def __init__(self, args, settings, name, server, commit, clock, stops):
        self.args, self.settings, self.name, self.server, self.commit, self.clock, self.stops = args, settings, name, server, commit, clock, stops
        self.card = None if args.no_card else server["card"]
        self.folder = f"{server['projects']}/{args.who}/{PROG}-{commit[:12]}"
        self.home = Path(args.out).absolute() / f"{commit[:12]}-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
        given = ["--settings", os.path.abspath(settings["path"]), "--server", name, *(["--run-as", args.run_as] if args.run_as else [])]
        self.given, self.lines = given, cardtrylines.Lines(given, args.who, self.folder, self.home.parent, list(MARKS))
        self.command = args.command if args.no_card else ["sh", f"{self.folder}/{cardtrythere.BEGIN}", *args.command]
        self.number = None          # the job's, once card has said it
        self.over = None          # how the command ended, once that is known
        self.is_home = False          # whether all that it left has come home
        self.way_on = None          # what a person does where it has not, if its cause has a way of its own
        self.answered = False          # whether the command's run came to its end over a connection that held: else card may be about to queue the job
        self.gave_up = False          # whether half an hour was waited already for the connection to come back
        self.since = 0         # the server's time at the look: what ended before is an earlier try's
        self.link = reconnect.Link(PROG, name, clock, tell)

    def _asking(self, what, **words):
        """ssh's arguments for one question to cardtrythere, which comes on standard input."""
        ask = {"do": what, "folder": self.folder, "marks": list(MARKS), "card": self.card, "who": self.args.who, "name": self.args.name, "command": self.command, "since": self.since, **words}
        return servers.ssh_argv(self.settings, self.server, servers.remote(["python3", "-I", "-", json.dumps(ask)]))

    def there(self, what, **words):
        """What cardtrythere answers on the server; an Away if the server does not, a Drive if a private drive is open there, a Refused if there is no answer to go by."""
        argv = self._asking(what, **words)
        done = subprocess.run(argv, input=Path(cardtrythere.__file__).read_bytes(), stdout=subprocess.PIPE, check=False)
        if done.returncode == 255 or done.returncode < 0:          # below 0: a signal ended ssh here
            raise Away
        try:
            answer = json.loads(done.stdout)
        except ValueError:
            raise Refused(f"python3 on {self.name} gave no answer (exit {done.returncode}, its words are above)", NOT_NOW) from None
        if isinstance(answer, dict) and "drive" in answer:
            raise Drive(answer["drive"], self.name)
        if isinstance(answer, dict) and "failed" in answer:
            raise Refused(f"on {self.name}: {answer['failed']}", NOT_NOW)
        return answer

    def patiently(self, what, **words):
        """What `there` answers, waiting for the connection to come back; an Away if it does not."""
        while True:
            try:
                answer = self.there(what, **words)
            except Away:
                if not self.stops.once_more() and (self.gave_up or not self.link.lost()):
                    raise
            else:
                self.link.back()
                return answer

    def look(self):
        """Refuse, before anything is sent, what stands against the try."""
        try:
            seen = self.there("look", queue=self.server["card"])
        except Away:
            raise Refused(f"cannot reach server {self.name} (ssh exit 255): it may be stopped, or this network not let in. Nothing was sent. {PROG} never starts a server.", AWAY) from None
        except Refused as refused:
            raise Refused(f"{refused.message}. Nothing was sent", refused.code) from None
        self.since = seen["now"]
        status = read_status(seen["card"], self.name) if self.card else None
        way = in_the_way(status, self.args.who, seen["now"]) if status and not self.args.join else None
        why = why_not(seen, self.name, self.folder, way, self.lines.of_a_folder_there(seen["busy"], self.name))
        if why:
            raise Refused(f"{why}. Nothing was sent", NOT_NOW)

    def send(self, packed):
        try:
            self._send(packed)
        except KeyboardInterrupt:
            raise Refused(f"stopped by hand while the files were sent: the server takes away what had arrived. If {self.folder} is there all the same: {self.lines.take_away()}", STOPPED) from None

    def _send(self, packed):
        argv = servers.ssh_argv(self.settings, self.server, servers.remote(["sh", "-c", SEND, "sh", self.folder, *MARKS, "--", BEGIN, Path(cardtrythere.__file__).read_text(encoding="utf-8")]))
        code = subprocess.run(argv, input=packed, stdout=subprocess.DEVNULL, check=False).returncode
        if code == 255 or code < 0:
            raise Refused(f"the connection to {self.name} was lost while the files were sent. If {self.folder} is there: {self.lines.take_away()}", NOT_SENT)
        if code == servers.NOT_FIRST:          # a private drive was opened since the look
            raise self._drive_there()
        if code != 0:
            raise Refused(f"the commit could not be unpacked on {self.name} (exit {code}, its words are above); nothing of it is left there", NOT_SENT)

    def _drive_there(self):
        """The Drive for which the server's shell did not go on (NO_DRIVE): which mark it is, is asked anew."""
        try:
            self.there("drive")
        except Drive as drive:
            return drive
        except (Away, Refused):
            pass
        return Drive(None, self.name)

    # The command

    def _as_a_job(self):
        flags = [word for flag, values in (("--expect", [self.args.expect] if self.args.expect else []), ("--uses", self.args.uses)) for value in values for word in (flag, value)]
        words = ["sh", "-c", ASK_CARD, "sh", self.folder + "/files", *MARKS, "--", *self.card, "run", "--who", self.args.who, "--name", self.args.name, "--limit", self.args.limit, "--stoppable", *flags, "--", *self.command]

        def heard(number):
            self.number = number
        code = servercardlink.follow(self.settings, self.name, self.server, words, f"{PROG}: the connection to {self.name} was lost before card had said the job's number.", self.clock, heard, self.lines.wait)
        self.answered = code is not None
        self.gave_up = code is None and self.number is not None

    def _without_the_card(self):
        say(f"the command runs on {self.name} without the card, for at most {format_duration(self.args.limit_seconds)}")
        sys.stdout.flush()
        ssh = subprocess.Popen(self._asking("run", limit=self.args.limit_seconds), stdin=subprocess.PIPE)
        ssh.communicate(Path(cardtrythere.__file__).read_bytes())          # not run(), which kills ssh at a Ctrl-C: so what the command still says is heard
        self.answered = 0 <= ssh.returncode < 255

    def run(self):
        """Run the command there, its output passed on as it comes. How it ended is asked afterwards: an exit code of ssh's or of card's could be the command's own."""
        try:
            if self.card:
                self._as_a_job()
            else:
                self._without_the_card()
        except OSError as error:          # nobody hears us any more, say: the command goes on, and what it leaves is worth having
            say(f"what the command says is not passed on from here ({error.strerror})")

    def stop(self):
        """Have the command end there, or its job taken off the queue: once the server answers. What did not work is said; `end` asks again."""
        for _ in range(FINDS):          # card may be about to queue a job whose number was not heard
            try:
                answer = self.there("stop", number=self.number)
            except Away:
                say(f"{self.name} does not answer: the command goes on there until it does, and is ended then")
                answer = self.patiently("stop", number=self.number)
            self.number = answer["number"]
            if self.number is not None or not self.card or self.answered:
                break
            self.clock.sleep(1)
        if answer["why"]:
            say(f"the command is not ended yet ({answer['why']}): it is asked again")

    def end(self, by_hand):
        """Wait for the command's end, and for the connection: how it ended, and what is gathered to be brought home; an Away if the server does not come back. by_hand: have it end, as often as it takes."""
        finds, asks = 1 if self.answered or by_hand else FINDS, FINDS
        while True:
            if by_hand:
                self.stop()
            end = self.patiently("gather", out=self.home.name, keep=self.args.keep, number=self.number)
            if end["how"] == "no job" and finds > 1:
                finds -= 1
                self.clock.sleep(1)
            elif end["how"] == "not known" and asks > 1:          # card may be kept from answering for a moment
                asks -= 1
                self.clock.sleep(LOOK_AGAIN)
            elif end["how"] == "goes on":
                self.number = end["number"]
                self.clock.sleep(LOOK_AGAIN)
            else:
                return end

    # What comes home, and the folder's end

    def _copy(self, *words, again=()):
        """server-copy, whose own checks and new tries these are; its exit code. What goes wrong it says itself; what goes well is said here, in fewer words. A Drive if one is there by then: each of its calls looks for the marks itself, as it may come
        long after our last question. again: the flags with which it is made once more, where a closed window took its ssh."""
        with contextlib.redirect_stdout(io.StringIO()):
            code = servercopy.main([*self.given, *words], first=["sh", "-c", ASK_FIRST, "sh", ".", *MARKS, "--"])
        if code == servers.NOT_FIRST:
            raise self._drive_there()
        return self._copy(*again, *words) if code and self.stops.once_more() else code

    def after_writers(self, way):
        """The way on for a person, once the command's end is known: where something that it started still writes, that comes before it."""
        return self.lines.after_what_still_writes(way) if self.over.get("not_whole") == cardtrythere.STILL_WRITES else way

    def bring_home(self, end):
        """Bring home what was gathered; whether all of it came. What did not is said, and way_on is what a person does then."""
        if "not_gathered" in end:
            say(f"nothing could be gathered on {self.name}: {end['not_gathered']}")
            self.way_on = self.lines.of_a_shut_folder()
            return False
        size, free = end["bytes"], shutil.disk_usage(self.home.parent).free
        if size > free:
            say(f"what is to come home is {size_words(size)}, and the disk of {self.home.parent} has {size_words(free)} free: nothing was brought")
            self.way_on = self.lines.of_too_much(self.home.name)
            return False
        files = f"output.log and {counted(end['files'], 'file', 'files')}"
        if size >= MUCH:
            say(f"{size_words(size)} come home ({files})")
        code = self._bring()
        if code:
            self.way_on = self.lines.of_an_unreadable() if code == TAR_FAILED else None
            return False
        say(f"brought home: {self.home} ({files})")
        self._say_what_did_not_come(end)
        if end["unseen"] or end["not_kept"]:
            self.way_on = self.lines.of_an_unreadable()
        elif end["not_whole"] and self.card:
            self.way_on = self.lines.of_an_output(end["number"])
        return not (end["unseen"] or end["not_kept"] or end["not_whole"])

    def _bring(self):
        """Copy what was gathered here; server-copy's exit code. Where it is broken off, by a Drive or a Ctrl-C too, a part that came is named as one: tar gives a file its full size at once."""
        whole = False
        try:
            code = self._copy("get", f"{self.folder}/{self.home.name}", str(self.home.parent), again=["--replace"])
            whole = code == 0
            return code
        finally:
            if not whole and self.home.exists():
                say(f"what lies in {self.home} is a part of it only: some of its files are not whole")

    def _say_what_did_not_come(self, end):
        for words, names in (("not brought home, as links are not followed", end["links"]), ("not brought home, as they are no plain files", end["others"]), ("could not be brought home", end["not_kept"]),
                             ("could not be looked into", end["unseen"])):
            if names:
                say(f"{words}: {', '.join(names)}")
        if end["not_whole"]:
            say(f"output.log is not whole: {end['not_whole']}")
        for pattern in end["nothing_fits"]:
            say(f"nothing fits --keep '{pattern}'")

    def take_away(self):
        """Take the scratch folder away; whether it is gone. A Drive if one was opened since: it would be gone in the drive's layer only, and there again after the restart."""
        try:
            self.patiently("drive")
        except (Away, Refused) as error:
            say(getattr(error, "message", f"{self.name} does not answer"))
            return False
        code = self._copy("--who", self.args.who, "rm", self.folder)
        if code not in (0, NOT_THERE):          # not there: by a removal whose answer was lost with the window
            return False
        say(f"{self.folder} on {self.name} is taken away")
        return True


# How it ends

def _ended(end, by_hand=False):
    """(the exit code; the words) of a command's end."""
    if by_hand:
        became = {"no job": "was not run", "not begun": "was not run", "ended": f"had ended with exit {end['exit']}"}.get(end["how"], f"was ended before its end: {end['how']}")
        return STOPPED, f"stopped by hand: the command {became}"
    if end["how"] == "no job":
        return NO_EXIT, f"{'card did not take the job (its words are above)' if end['with_card'] else 'the server did not begin it (its words are above)'}: the command was not run"
    if end["how"] == "not begun":
        return NO_EXIT, "card did not begin the command: a service did not start or stop, say (its words are above). It was not run"
    if end["how"] != "ended":
        return NO_EXIT, f"the command did not end by itself: {end['how']}"
    code = end["exit"]
    words = f"the command ended with exit {code}"
    return (OURS, f"{words}, which is one of card-try's own codes: so this ends with {OURS}") if SETTINGS <= code <= STOPPED else (code, words)


def _wait_for_the_end(trial, by_hand):
    """How the command ended (trial.over); None if that cannot be known, which is said, with what stays there."""
    why = "how the command ended is not known, and it may go on"
    try:
        end = {**trial.end(by_hand), "with_card": bool(trial.card)}
    except Drive as drive:
        goes_on = "The command was not ended from here. " if by_hand else ""          # an opening that finds it at work is undone, and it goes on
        say(f"{drive.words}: what the command left there is neither read nor taken away{drive.until}. How it ended is not known. All of it stays in {trial.folder} there. {goes_on}Once {drive.once}: "
            f"{trial.lines.of_one_that_may_go_on(trial.number, trial.card)}")
        return None
    except Away:
        end, why = {"how": "not known"}, f"{trial.name} does not answer: {why}"
    except Refused as refused:
        end, why = {"how": "not known"}, f"{refused.message}: {why}"
    if end["how"] == "gone":
        _say_gone(trial, end["left"])
        return None
    if end["how"] == "not known":
        say(f"{why}. All of it stays in {trial.folder} there. {trial.lines.of_one_that_may_go_on(trial.number, trial.card)}")
        return None
    trial.over, trial.stops.clearing = end, True
    return end


def _say_gone(trial, left):
    """Without the card: what ran the command is there no more. left: what goes on all the same, by the server's list of processes."""
    known, way = (f"Of the command there still runs: {'; '.join(left)}", trial.lines.of_one_that_may_go_on(None, None)) if left else ("Nothing of it runs there any more", trial.lines.of_an_ended())
    say(f"what ran the command on {trial.name} is gone (it was killed, or {trial.name} was restarted), so how the command ended is not known. {known}. All of it stays in {trial.folder} there. {way}")


def finish(trial, by_hand):
    """After the command: what it left comes home, then the folder goes. The exit code."""
    end = _wait_for_the_end(trial, by_hand)
    if end is None:
        return UNKNOWN
    code, words = _ended(end, by_hand)
    try:
        came = end["how"] == "no job" or trial.bring_home(end)
    except Drive as drive:
        say(f"{words}, but {drive.words}: what it left is neither brought home nor taken away. It stays in {trial.folder} there. {trial.lines.of_an_ended(drive.once)}")
        return STAYS
    if not came:
        say(f"{words}, but what it left could not be brought home (above): it stays in {trial.folder} on {trial.name}. {trial.after_writers(trial.way_on or trial.lines.of_an_ended())}")
        return STAYS
    trial.is_home = True
    try:
        gone = trial.take_away()
    except Drive as drive:
        say(f"{words}, but {drive.words}: {trial.folder} there is not taken away{drive.until}. Then: {trial.lines.take_away()}")
        return STAYS
    if not gone:
        say(f"{words}, but {trial.folder} on {trial.name} could not be taken away (above). If a folder in it is read-only, make its folders writable: {trial.lines.writable()}, then: {trial.lines.take_away()}")
        return STAYS
    say(words)
    return code


def _left(trial, why):
    """Say what stays where a try is broken off, and how a person goes on; the exit code. why: what broke it off."""
    where = f"{trial.folder} on {trial.name}"
    if trial.over is None:
        say(f"{why} before the command had ended, and it may go on: all of it stays in {where}. {trial.lines.of_one_that_may_go_on(trial.number, trial.card)}")
        return UNKNOWN
    words = _ended(trial.over)[1]
    if trial.is_home:
        say(f"{why} when all was home: {words}, but {where} may still be there: {trial.lines.take_away()}")
    else:
        say(f"{why} before all was home: what there is stays in {where}; {words}. {trial.after_writers(trial.lines.of_an_ended())}")
    return STAYS


def _run_and_finish(trial):
    """The exit code. The first Ctrl-C ends the command, at whatever moment it comes before its end; one after that, or once it has ended, breaks off here, and what stays is said."""
    by_hand = False
    while True:
        try:
            if by_hand:
                say("stopped by hand: the command is being ended")
            else:
                trial.run()
            return finish(trial, by_hand)
        except KeyboardInterrupt:
            if by_hand or trial.over:
                return _left(trial, "stopped by hand")
            by_hand = True
        except OSError as error:          # ssh cannot be started, say
            return _left(trial, f"broken off here ({error.strerror or error})")


def server_for(args):
    """The settings, the server's name and the server, checked (L1); no connection yet."""
    try:
        settings = servers.read_settings(servers.settings_path(args.settings), PROG)
        name = servers.pick_server(settings, args.server, PROG, lambda message, code: Refused(message.replace(f"{PROG}: ", "", 1), code), SETTINGS)
        return settings, name, dict(servers.check_server(settings, name, PROG), name=name, run_as=args.run_as)
    except servers.ServerError as error:
        raise Refused(error.message.replace(f"{PROG}: ", "", 1), SERVER_CODES[error.code]) from None


def _size(data):
    return f"{max(1, round(len(data) / 1000))} KB packed"


def try_it(args, clock, stops):
    settings, name, server = server_for(args)
    commit, files, packed = pack(args)
    trial = Trial(args, settings, name, server, commit, clock, stops)
    trial.look()
    changes = not_committed(args.only)
    if changes:
        say(changes)
    what = f"commit {commit}: {files} files ({_size(packed)}) to {trial.folder} on {name}"
    if args.dry_run:
        print(f"{PROG}: would send {what}, and run there {'without the card' if args.no_card else 'as a job of card'}: {shlex.join(args.command)}. Nothing was sent")
        return 0
    try:
        trial.home.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise Refused(f"--out {args.out}: the folder cannot be made ({error.strerror}). Nothing was sent", SETTINGS) from None
    say(what)
    trial.send(packed)
    return _run_and_finish(trial)


class Stops:
    """What was heard of Ctrl-C, a kill and a closed window. Each ends the command; a second Ctrl-C or kill breaks the clearing up off. A closed window never does: nobody is there any more to go on by hand."""

    def __init__(self):
        self.terminals = [number for number in (1, 2) if os.isatty(number)]
        self.clearing = False          # whether the clearing up has begun: a stop was heard, or the command has ended
        self.took = False          # whether a window was closed since then, and may have ended the ssh of that moment

    def hear(self, number, _frame):
        begun, self.clearing = self.clearing, True
        if number == signal.SIGHUP:          # the window is gone, and its terminal with it: the kernel and a shell may both say so, and neither we nor what we start from now on may end of the second
            signal.signal(signal.SIGHUP, signal.SIG_IGN)
            for output in self.terminals:
                _to_nowhere(output)          # also where it still says that it is there: the signal comes a moment before it goes
            if begun:
                self.took = True
                return
        raise KeyboardInterrupt

    def once_more(self):
        """Whether a step that failed is to be made once more, as a closed window may have taken its ssh."""
        took, self.took = self.took, False
        return took


@contextlib.contextmanager
def _hearing_stops():
    """Ctrl-C, a kill and a closed window all stop the try, and so that its job does not go on: also where whoever started us had us not hear Ctrl-C, as a shell does with what it runs in the background."""
    stops = Stops()
    before = {number: signal.signal(number, stops.hear) for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        yield stops
    finally:
        for number, old in before.items():
            signal.signal(number, old)


def main(argv, clock=None):
    """Run card-try with these arguments; the exit code."""
    try:
        with _hearing_stops() as stops:
            return try_it(parse(argv), clock or servercardlink.Clock, stops)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    except Refused as refused:
        say(refused.message)
        return refused.code
    except Drive as drive:          # at the look or the sending: `finish` says what comes later
        say(f"{drive.words}: nothing is tried there{drive.until}. Nothing was sent")
        return NOT_NOW
    except KeyboardInterrupt:
        say("stopped by hand")
        return STOPPED
