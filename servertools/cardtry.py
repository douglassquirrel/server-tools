"""card-try: a commit tried on a server's card, in one command that keeps what it saw. The commit's files go to a scratch folder there, one command runs in it as a job of card's (or without the card), its output and what was asked for come home, and only then is the folder taken away. Nothing is installed.
The one rule: Ctrl-C, a kill or a closed window ends the command, or takes its job off the queue; after the command each step is made once; whatever fails, nothing more is done, the folder stays, and one line, always the same, says where it is.
PLAN.md, "card-try" (model-manager-tools' Request 78; Settled 310). What is asked of the server is in cardtrythere.py."""
import argparse
import contextlib
import gzip
import io
import json
import os
import shlex
import signal
import subprocess
import sys
import tarfile
import time
from pathlib import Path

from servertools import (
    cardstate,
    cardtrythere,
    cleanroomchecks,
    cleanroomsteps,
    servercardlink,
    servercopy,
    servers,
)
from servertools.cardbase import CardError, clock_time, format_duration, parse_duration
from servertools.cardjobs import check_name
from servertools.copyhome import counted, size_words
from servertools.serverplace import last_line

PROG = "card-try"
CHECKOUT = Path(__file__).resolve().parent.parent
THERE = Path(cardtrythere.__file__).read_text(encoding="utf-8")
MARKS = [cleanroomsteps.OPEN, cardstate.CLOSING, cleanroomsteps.BACKING, cleanroomchecks.OPENED]          # cleanroom's, of a private drive on the server. All of them, as an opening writes `open` last and a backup never does
CHAIN = 900          # seconds: another project's job that ended so lately may be one of a chain
MOST = 100_000_000          # bytes: no more than this comes home
SETTINGS, REFUSED, AWAY, NOT_NOW, NOT_SENT, NO_EXIT, STAYS, UNKNOWN, OURS, STOPPED = range(220, 230)
SERVER_CODES = {120: SETTINGS, 121: REFUSED, 122: REFUSED}
BESIDE = "nothing is done beside a private drive (above)"
EXIT_CODES = """exit codes: the command's own, and these of card-try's:
  2    bad arguments: nothing was sent (a command's own 2 comes with the line "the command ended with exit 2")
  220  the settings, the commit or a file of --with cannot be used; nothing was sent
  221  the server is not in the settings file or not in known_hosts, or its key cannot be read
  222  the server cannot be reached; nothing was sent
  223  not now: a private drive is open, being closed or being backed up there, or was since its last start; a folder
       of an earlier try is there; another project is at the card (--join); or it cannot be told; nothing was sent
  224  the files could not be sent or unpacked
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


class Closed(KeyboardInterrupt):
    """The window was closed: the command is ended, and nobody is there for more."""


def say(text):
    """A line of card-try's own on standard error, at once: standard output is the command's. Where nobody can hear it any more, that is no failure."""
    try:
        print(f"{PROG}: {text}", file=sys.stderr, flush=True)
    except OSError:          # what Python still holds of it goes nowhere at the end, in place of failing there
        nowhere = os.open(os.devnull, os.O_WRONLY)
        os.dup2(nowhere, 2)
        os.close(nowhere)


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
    parser.add_argument("--keep", action="append", default=[], metavar="PATTERN", help="bring back the files that fit, such as '*.log', or all below a folder, such as out; again for more. At most 100 MB come home in all")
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


def why_not(seen, name, folder, way):
    """Why nothing is tried now, by what the look at the server saw; None if nothing stands against it. way: what of another project's is in the way, or None."""
    if seen["user"] == 0:
        return f"the login on {name} is root, and what is tried is an account's: give --run-as ACCOUNT"
    if not seen["project"]:
        return f"{os.path.dirname(folder)} is not on {name}: --who names the project, whose folder that is"
    if seen["folder"] is True:
        return f"{folder} is on {name} already, of an earlier try or of one that goes on now"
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

# In a shell on the server, given MARK... -- and what comes after: it goes on to that only where no mark is. Every call to the server goes through it, so that no step is made beside a drive that was opened since the last one
ASK_FIRST = """while [ "$1" != -- ]; do
  [ ! -e "$1" ] && [ ! -L "$1" ] && { [ ! -e "${1%/*}" ] || { [ -d "${1%/*}" ] && [ -x "${1%/*}" ]; }; } || {
    echo "card-try: a private drive ($1 is there, or cannot be looked at): nothing is done beside it" >&2; exit """ + str(servers.NOT_FIRST) + """
  }
  shift
done
shift; exec "$@"
"""          # no `cd .` in it: sudo leaves the account in the folder of the login, which may be closed to it
SEND = """set -e
mkdir -- "$1"
trap 'rm -rf -- "$1"' EXIT
mkdir -- "$1/files"
printf '%s\\n' "$2" > "$1/""" + cardtrythere.BEGIN + """"
tar -xzf - -C "$1/files"
trap - EXIT"""
# What the job runs, given the command: it lies in the scratch folder, so that card's record of the job is no other try's
BEGIN = """# card-try's: it begins the command in the commit's files, and notes that it did
at=${0%/*}
cd "$at/files" && case $1 in */*) [ -f "$1" ] && [ -x "$1" ] ;; *) command -v "$1" > /dev/null ;; esac || {
  echo "card-try: could not start $1: there is no such program, or it may not be run" >&2; exit 127
}
true > "$at/""" + cardtrythere.BEGUN + """" && exec "$@"
exit 126"""
# Python's first words there: it reads our program, whose length is given, and leaves standard input open, whose end is the connection's
READ_ON = 'import sys; exec(compile(sys.stdin.buffer.read(int(sys.argv.pop(1))), "card-try", "exec"))'


class Trial:
    """One try: the server, the scratch folder there and the new folder here."""

    def __init__(self, args, settings, name, server, commit, clock):
        self.args, self.settings, self.name, self.clock = args, settings, name, clock
        self.first = ["sh", "-c", ASK_FIRST, "sh", *MARKS, "--"]
        self.server = dict(server, first=self.first)
        self.card = None if args.no_card else server["card"]
        self.folder = f"{server['projects']}/{args.who}/{PROG}-{commit[:12]}"
        self.home = Path(args.out).absolute() / f"{commit[:12]}-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
        self.given = ["--settings", os.path.abspath(settings["path"]), "--server", name, *(["--run-as", args.run_as] if args.run_as else [])]
        self.command = ["sh", f"{self.folder}/{cardtrythere.BEGIN}", *args.command]
        self.number = None          # the job's, once card has said it
        self.ssh = None          # the one that a command without the card lives by
        self.ended = None          # how the command ended, in words, once that is known
        self.is_whole = False          # whether what lies in the folder here is all that was gathered
        self.since = 0         # the server's time at the look: what ended before is an earlier try's

    # What stays, and the way on

    def _line(self, command, *words):
        """A line for a person to type, whole: no command of ours is on a PATH, and nothing need be set."""
        return shlex.join([str(CHECKOUT / command), *self.given, *words])

    def stays(self, why, code):
        """The Refused of a try that breaks off once something may be on the server: the same line for every cause."""
        return Refused(f"{why}. What there is of it stays in {self.folder} on {self.name}. Once nothing of it runs there ({self._line('server-card', 'status')} shows its job) and no private drive is open there, nor was since its last start: "
                       f"bring home what is wanted: {self._line('server-copy', 'get', self.folder, str(self.home.parent))}, then take it away: {self._line('server-copy', '--who', self.args.who, 'rm', self.folder)}", code)

    def not_known(self, why):
        return self.stays(f"how the command ended is not known, and it may go on: {why}", UNKNOWN)

    def but(self, why):
        """The same once the command's end is known."""
        return self.stays(f"{self.ended}, but {why}", STAYS)

    def _part(self):
        """What is said of the folder here where a copy was broken off: tar gives a file its full size at once."""
        return "" if self.is_whole or not self.home.exists() else f"; {self.home} holds a part of it only"

    def broken_off(self, why):
        return self.but(f"{why} before all was done{self._part()}") if self.ended else self.not_known(why)

    # What is asked of the server

    def _asking(self, what, **words):
        """(ssh's arguments for one question to cardtrythere; what it is to be sent)."""
        ask = {"do": what, "folder": self.folder, "card": self.card, "who": self.args.who, "name": self.args.name, "command": self.command, "since": self.since, **words}
        program = THERE.encode()
        return servers.ssh_argv(self.settings, self.server, servers.remote(["python3", "-I", "-c", READ_ON, str(len(program)), json.dumps(ask)])), program

    def there(self, what, **words):
        """What cardtrythere answers on the server; a Refused if there is no answer to go by. Its ssh is out of the window's reach: a stop that was asked for arrives, whatever becomes of the window."""
        argv, program = self._asking(what, **words)
        ssh = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True)
        said, _ = ssh.communicate(program)
        if ssh.returncode == 255 or ssh.returncode < 0:          # below 0: a signal ended ssh here
            raise Refused(f"cannot reach server {self.name} (ssh exit 255)", AWAY)
        if ssh.returncode == servers.NOT_FIRST:
            raise Refused(BESIDE, NOT_NOW)
        try:
            return json.loads(said)
        except ValueError:
            raise Refused(f"python3 on {self.name} gave no answer (exit {ssh.returncode}, its words are above)", NOT_NOW) from None

    def look(self):
        """Refuse, before anything is sent, what stands against the try."""
        try:
            seen = self.there("look")
        except Refused as refused:
            more = f": it may be stopped, or this network not let in. Nothing was sent. {PROG} never starts a server." if refused.code == AWAY else ". Nothing was sent"
            raise Refused(refused.message + more, refused.code) from None
        self.since = seen["now"]
        status = read_status(seen["card"], self.name) if self.card else None
        way = in_the_way(status, self.args.who, seen["now"]) if status and not self.args.join else None
        why = why_not(seen, self.name, self.folder, way)
        if why and seen["folder"] is True:
            raise self.stays(f"{why}. Nothing was sent", NOT_NOW)
        if why:
            raise Refused(f"{why}. Nothing was sent", NOT_NOW)

    def send(self, packed):
        argv = servers.ssh_argv(self.settings, self.server, servers.remote(["sh", "-c", SEND, "sh", self.folder, BEGIN]))
        try:
            code = subprocess.run(argv, input=packed, stdout=subprocess.DEVNULL, check=False).returncode
        except KeyboardInterrupt:
            raise self.stays("stopped by hand while the files were sent", STOPPED) from None
        if code == 255 or code < 0:
            raise self.stays(f"the connection to {self.name} was lost while the files were sent", NOT_SENT)
        if code == servers.NOT_FIRST:          # a private drive was opened since the look
            raise Refused(f"{BESIDE}. Nothing was sent", NOT_NOW)
        if code != 0:
            raise Refused(f"the commit could not be unpacked on {self.name} (exit {code}, its words are above); nothing of it is left there", NOT_SENT)

    # The command

    def _as_a_job(self):
        """Whether it came to its end, over new connections where one was lost."""
        flags = [word for flag, values in (("--expect", [self.args.expect] if self.args.expect else []), ("--uses", self.args.uses)) for value in values for word in (flag, value)]
        words = ["sh", "-c", 'cd "$0" && exec "$@"', self.folder, *self.card, "run", "--who", self.args.who, "--name", self.args.name, "--limit", self.args.limit, "--stoppable", *flags, "--", *self.command]

        def heard(number):
            self.number = number
        return servercardlink.follow(self.settings, self.name, self.server, words, f"{PROG}: the connection to {self.name} was lost before card had said the job's number.", self.clock, heard,
                                     lambda number: self._line("server-card", "wait", str(number), "--output")) is not None

    def _without_the_card(self):
        """Whether it came to its end: it lives no longer than this ssh, which hears no Ctrl-C itself, so that what the command still says is heard."""
        say(f"the command runs on {self.name} without the card, for at most {format_duration(self.args.limit_seconds)}")
        argv, program = self._asking("run", limit=self.args.limit_seconds)
        self.ssh = subprocess.Popen(argv, stdin=subprocess.PIPE, start_new_session=True)
        with contextlib.suppress(BrokenPipeError):          # ssh has ended already, and its exit code says why
            self.ssh.stdin.write(program)
            self.ssh.stdin.flush()
        return 0 <= self.ssh.wait() < 255

    def run(self):
        """Run the command there, its output passed on as it comes. How it ended is asked afterwards: an exit code of ssh's or of card's could be the command's own."""
        if not (self._as_a_job() if self.card else self._without_the_card()):
            raise self.not_known(f"the connection to {self.name} was lost")

    def stop(self):
        """Have the command end there, or its job taken off the queue."""
        if self.ssh:
            with contextlib.suppress(BrokenPipeError):
                self.ssh.stdin.close()
            self.ssh.wait()
        elif self.card:
            why = self._ask("stop", number=self.number)["why"]
            if why:
                raise self.not_known(why)

    def _ask(self, what, **words):
        try:
            return self.there(what, **words)
        except Refused as refused:
            raise self.not_known(refused.message) from None

    # What comes home, and the folder's end

    def _copy(self, *words):
        """server-copy, whose own checks these are; its exit code. What goes wrong it says itself; what goes well is said here, in fewer words."""
        with contextlib.redirect_stdout(io.StringIO()):
            return servercopy.main([*self.given, *words], first=self.first, once=True)

    def bring_home(self, end):
        """Bring home what was gathered, and say what was not."""
        if "not_gathered" in end:
            raise self.but(f"what it left could not be gathered: {end['not_gathered']}")
        if end["bytes"] > MOST:
            raise self.but(f"what it left is {size_words(end['bytes'])}, and at most {size_words(MOST)} come home")
        if self._copy("get", f"{self.folder}/{self.home.name}", str(self.home.parent)) != 0:
            raise self.but(f"what it left could not be brought home (above){self._part()}")
        self.is_whole = True
        say(f"brought home: {self.home} (output.log and {counted(end['files'], 'file', 'files')})")
        if end["left"]:
            say(f"not brought home: {', '.join(end['left'])}")
        for pattern in end["nothing_fits"]:
            say(f"nothing fits --keep '{pattern}'")
        if end["missed"]:
            raise self.but(f"it could not all be brought home: {', '.join(end['missed'])}")

    def take_away(self):
        if self._copy("--who", self.args.who, "rm", self.folder) != 0:          # also where it was not seen there: its disk may not be mounted
            raise self.but("the folder could not be taken away (above)")
        say(f"{self.folder} on {self.name} is taken away")

    def finish(self, by_hand):
        """After the command: what it left comes home, then the folder goes. The exit code."""
        end = self._ask("gather", out=self.home.name, keep=self.args.keep, number=self.number)
        if end["how"] == "not known":
            raise self.not_known("card there does not say" if self.card else f"nothing is noted of it on {self.name}")
        code, self.ended = how_it_ended(end, by_hand)
        if end["how"] != "no job":
            self.bring_home(end)
        self.take_away()
        say(self.ended)
        return code

    def run_and_finish(self):
        """The exit code. The first Ctrl-C while the command runs ends it; one after that breaks off here, as does a closed window once the command was ended."""
        try:
            by_hand = False
            try:
                self.run()
            except (KeyboardInterrupt, OSError) as stopped:          # the second: nobody hears us any more, or ssh cannot be started
                by_hand = type(stopped) is KeyboardInterrupt
                say("stopped by hand: the command is being ended" if by_hand else f"broken off ({stopped or 'the window was closed'}): the command is being ended")
                self.stop()
                if not by_hand:
                    raise
            return self.finish(by_hand)
        except KeyboardInterrupt:
            raise self.broken_off("stopped by hand") from None
        except OSError as error:
            raise self.broken_off(f"broken off here ({error.strerror or error})") from None


def how_it_ended(end, by_hand):
    """(the exit code; the words) of a command's end."""
    code, how = end["exit"], end["how"]
    if by_hand:
        became = {"no job": "was not run", "not begun": "was not run", "ended": f"had ended with exit {code}"}.get(how, f"was ended before its end: {how}")
        return STOPPED, f"stopped by hand: the command {became}"
    if how == "no job":
        return NO_EXIT, "card did not take the job (its words are above): the command was not run"
    if how == "not begun":
        return NO_EXIT, "card did not begin the command: a service did not start or stop, say (its words are above). It was not run"
    if how != "ended":
        return NO_EXIT, f"the command did not end by itself: {how}"
    words = f"the command ended with exit {code}"
    return (OURS, f"{words}, which is one of card-try's own codes: so this ends with {OURS}") if SETTINGS <= code <= STOPPED else (code, words)


def server_for(args):
    """The settings, the server's name and the server, checked (L1); no connection yet."""
    try:
        settings = servers.read_settings(servers.settings_path(args.settings), PROG)
        name = servers.pick_server(settings, args.server, PROG, lambda message, code: Refused(message.replace(f"{PROG}: ", "", 1), code), SETTINGS)
        return settings, name, dict(servers.check_server(settings, name, PROG), name=name, run_as=args.run_as)
    except servers.ServerError as error:
        raise Refused(error.message.replace(f"{PROG}: ", "", 1), SERVER_CODES[error.code]) from None


def try_it(args, clock):
    settings, name, server = server_for(args)
    commit, files, packed = pack(args)
    trial = Trial(args, settings, name, server, commit, clock)
    trial.look()
    changes = not_committed(args.only)
    if changes:
        say(changes)
    what = f"commit {commit}: {files} files ({max(1, round(len(packed) / 1000))} KB packed) to {trial.folder} on {name}"
    if args.dry_run:
        print(f"{PROG}: would send {what}, and run there {'without the card' if args.no_card else 'as a job of card'}: {shlex.join(args.command)}. Nothing was sent")
        return 0
    try:
        trial.home.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise Refused(f"--out {args.out}: the folder cannot be made ({error.strerror}). Nothing was sent", SETTINGS) from None
    say(what)
    trial.send(packed)
    return trial.run_and_finish()


@contextlib.contextmanager
def _hearing_stops():
    """Ctrl-C, a kill and a closed window all stop the try, and so its command: also where whoever started us had us not hear Ctrl-C, as a shell does with what it runs in the background."""
    def hear(number, _frame):
        if number != signal.SIGHUP:
            raise KeyboardInterrupt
        signal.signal(signal.SIGHUP, signal.SIG_IGN)          # the kernel and a shell may both say so
        raise Closed
    before = {number: signal.signal(number, hear) for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        yield
    finally:
        for number, old in before.items():
            signal.signal(number, old)


def main(argv, clock=None):
    """Run card-try with these arguments; the exit code."""
    try:
        with _hearing_stops():
            return try_it(parse(argv), clock or servercardlink.Clock)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    except Refused as refused:
        say(refused.message)
        return refused.code
    except KeyboardInterrupt:
        say("stopped by hand")
        return STOPPED
