"""card-try: a commit tried on a server's card, in one command that keeps what it saw. The commit's files go to a scratch folder there, one command runs in it as a job of card's (or without the card), its output and what was asked for come home, and only then is the folder taken away. Nothing is installed.
PLAN.md, "card-try" (model-manager-tools' Request 78). What is asked of the server is in cardtrythere.py."""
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
    reconnect,
    servercardlink,
    servercopy,
    servers,
)
from servertools.cardbase import CardError, clock_time, format_duration, parse_duration
from servertools.cardjobs import check_name
from servertools.serverplace import last_line

PROG = "card-try"
CHECKOUT = Path(__file__).resolve().parent.parent
# Cleanroom's marks of a private drive on the server, and what each says of it. All of them, as an opening writes `open` last and a backup never does
MARKS = {cleanroomsteps.OPEN: "a private drive is open on {}", cardstate.CLOSING: "a private drive is being closed on {}", cleanroomsteps.BACKING: "a private drive is being backed up on {}",
         cleanroomchecks.OPENED: "a private drive was opened on {} since its last start"}
CHAIN = 900          # seconds: another project's job that ended so lately may be one of a chain
FINDS = 3          # looks for a job whose number was not heard when it was stopped by hand: card may be about to queue it
LOOK_AGAIN = 10         # seconds between two looks at a command that goes on after a lost connection
SETTINGS, REFUSED, AWAY, NOT_NOW, NOT_SENT, NO_EXIT, STAYS, UNKNOWN, OURS, STOPPED = range(220, 230)
SERVER_CODES = {120: SETTINGS, 121: REFUSED, 122: REFUSED}
EXIT_CODES = """exit codes: the command's own, and these of card-try's:
  2    bad arguments: nothing was sent (a command's own 2 comes with the line "the command ended with exit 2")
  220  the settings, the commit or a file of --with cannot be used; nothing was sent
  221  the server is not in the settings file or not in known_hosts, or its key cannot be read
  222  the server cannot be reached; nothing was sent
  223  not now: a private drive is open there, a folder of an earlier try is there, another project is at the card
       (--join), or it cannot be told; nothing was sent
  224  the files could not be sent or unpacked; what had arrived is taken away, unless said otherwise
  225  the command has no exit of its own: card did not take the job, or it was stopped, or it met its limit, or it could
       not start (what there was is home all the same)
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
    """A private drive on the server: nothing is sent, begun, read or taken away there. words: what is known of it; until: until when that holds, to follow what is not done."""

    def __init__(self, found, name):
        super().__init__(found["mark"])
        if found["why"]:
            self.words, self.until = f"whether a private drive is open on {name} cannot be told ({found['mark']}: {found['why']})", ""
        else:
            self.words, self.until = MARKS[found["mark"]].format(name), f" before it is closed and {name} has been restarted"


def say(text):
    """One line on standard error, at once: standard output is the command's."""
    print(f"{PROG}: {text}", file=sys.stderr, flush=True)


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


def _add_own(tar, path, there):
    """Put a file of the person's own at the top of what is sent; never in the place of one of the commit's."""
    name = Path(path).name
    if name in there:
        raise Refused(f"--with {path}: is in the commit too. Nothing was sent", SETTINGS)
    if not Path(path).is_file():
        raise Refused(f"--with {path}: is not here, or is no plain file. Nothing was sent", SETTINGS)
    try:
        tar.add(os.path.realpath(path), arcname=name)
    except OSError as error:
        raise Refused(f"--with {path}: cannot be read ({error.strerror}). Nothing was sent", SETTINGS) from None
    there.add(name)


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
            for path in args.own:
                _add_own(tar, path, there)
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


def why_not(seen, name, folder, way, take_away):
    """Why nothing is tried now, by what the look at the server saw; None if nothing stands against it. way: what of another project's is in the way, or None; take_away: the line that takes an old folder away."""
    if seen["user"] == 0:
        return f"the login on {name} is root, and what is tried is an account's: give --run-as ACCOUNT"
    if not seen["project"]:
        return f"{os.path.dirname(folder)} is not on {name}: --who names the project, whose folder that is"
    if seen["folder"] is True:
        return f"{folder} is on {name} already, left by an earlier try or made by one that goes on: look at it, bring home what is wanted, then take it away: {take_away}"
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
  echo "card-try: a private drive ($1 is there, or cannot be looked at): nothing is done beside it" >&2; exit 223
}
at=$1; shift
while [ "$1" != -- ]; do no_drive "$1"; shift; done
shift
"""          # in a shell there, given FOLDER MARK... -- and what comes after: it goes on only where no mark is
SEND = NO_DRIVE + """set -e
mkdir -- "$at"
trap 'rm -rf -- "$at"' EXIT
mkdir -- "$at/files"
tar -xzf - -C "$at/files"
trap - EXIT"""
ASK_CARD = NO_DRIVE + 'cd "$at" && exec "$@"'
# The job's own command: the folder is a part of it, so that card's record of it is no other try's
BEGIN = """cd "$0" && case $1 in */*) [ -f "$1" ] && [ -x "$1" ] ;; *) command -v "$1" > /dev/null ;; esac || {
echo "card-try: could not start $1: there is no such program, or it may not be run" >&2; exit 127; }
true > "${0%/*}/""" + cardtrythere.BEGUN + """" && exec "$@"
exit 126"""


class Trial:
    """One try: the server, the scratch folder there and the new folder here."""

    def __init__(self, args, settings, name, server, commit, clock):
        self.args, self.settings, self.name, self.server, self.commit, self.clock = args, settings, name, server, commit, clock
        self.card = None if args.no_card else server["card"]
        self.folder = f"{server['projects']}/{args.who}/{PROG}-{commit[:12]}"
        self.home = Path(args.out).absolute() / f"{commit[:12]}-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
        self.command = args.command if args.no_card else ["sh", "-c", BEGIN, self.folder + "/files", *args.command]
        self.number = None          # the job's, once card has said it
        self.answered = False          # whether the command's run came to its end over a connection that held: else card may be about to queue the job
        self.gave_up = False          # whether half an hour was waited already for the connection to come back
        self.since = 0         # the server's time at the look: what ended before is an earlier try's
        self.link = reconnect.Link(PROG, name, clock, lambda text: print(text, file=sys.stderr, flush=True))

    def _asking(self, what, **words):
        """ssh's arguments for one question to cardtrythere, which comes on standard input."""
        ask = {"do": what, "folder": self.folder, "marks": list(MARKS), "card": self.card, "who": self.args.who, "name": self.args.name, "command": self.command, "since": self.since, **words}
        return servers.ssh_argv(self.settings, self.server, servers.remote(["python3", "-I", "-", json.dumps(ask)]))

    def there(self, what, **words):
        """What cardtrythere answers on the server; an Away if the server does not, a Drive if a private drive is open there, a Refused if there is no answer to go by."""
        argv = self._asking(what, **words)
        done = subprocess.run(argv, input=Path(cardtrythere.__file__).read_bytes(), stdout=subprocess.PIPE, check=False)
        if done.returncode == 255:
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
                if self.gave_up or not self.link.lost():
                    raise
            else:
                self.link.back()
                return answer

    def look(self):
        """Refuse, before anything is sent, what stands against the try."""
        try:
            seen = self.there("look")
        except Away:
            raise Refused(f"cannot reach server {self.name} (ssh exit 255): it may be stopped, or this network not let in. Nothing was sent. {PROG} never starts a server.", AWAY) from None
        except Refused as refused:
            raise Refused(f"{refused.message}. Nothing was sent", refused.code) from None
        self.since = seen["now"]
        status = read_status(seen["card"], self.name) if self.card else None
        way = in_the_way(status, self.args.who, seen["now"]) if status and not self.args.join else None
        why = why_not(seen, self.name, self.folder, way, self.take_away_line())
        if why:
            raise Refused(f"{why}. Nothing was sent", NOT_NOW)

    def send(self, packed):
        argv = servers.ssh_argv(self.settings, self.server, servers.remote(["sh", "-c", SEND, "sh", self.folder, *MARKS, "--"]))
        try:
            code = subprocess.run(argv, input=packed, stdout=subprocess.DEVNULL, check=False).returncode
        except KeyboardInterrupt:
            raise Refused(f"stopped by hand while the files were sent: the server takes away what had arrived. If {self.folder} is there all the same: {self.take_away_line()}", STOPPED) from None
        if code == 255:
            raise Refused(f"the connection to {self.name} was lost while the files were sent. If {self.folder} is there: {self.take_away_line()}", NOT_SENT)
        if code == NOT_NOW:          # a private drive was opened since the look: which mark it is, this says
            self.there("drive")
        if code != 0:
            raise Refused(f"the commit could not be unpacked on {self.name} (exit {code}, its words are above); nothing of it is left there", NOT_SENT)

    def _given(self):
        """The flags that lead another command of ours to the same server as the same account."""
        return ["--settings", os.path.abspath(self.settings["path"]), "--server", self.name, *(["--run-as", self.args.run_as] if self.args.run_as else [])]

    def line(self, command, *words):
        """A line for a person to type here, whole: no command of ours is on a PATH."""
        return shlex.join([str(CHECKOUT / command), *self._given(), *words])

    def take_away_line(self):
        return self.line("server-copy", "--who", self.args.who, "rm", self.folder)

    def job_line(self):
        """How a person hears the end of the job, if there is one."""
        return f" Its job's end and output: {self.line('server-card', 'wait', str(self.number), '--output')}" if self.number else ""

    def way_on(self):
        """What a person does with a folder that stays."""
        return f"Bring it home: {self.line('server-copy', 'get', self.folder, str(self.home.parent))}, then take it away: {self.take_away_line()}"

    # The command

    def _as_a_job(self):
        flags = [word for flag, values in (("--expect", [self.args.expect] if self.args.expect else []), ("--uses", self.args.uses)) for value in values for word in (flag, value)]
        words = ["sh", "-c", ASK_CARD, "sh", self.folder + "/files", *MARKS, "--", *self.card, "run", "--who", self.args.who, "--name", self.args.name, "--limit", self.args.limit, "--stoppable", *flags, "--", *self.command]

        def heard(number):
            self.number = number
        code = servercardlink.follow(self.settings, self.name, self.server, words, f"{PROG}: the connection to {self.name} was lost before card had said the job's number.", self.clock, heard)
        self.answered = code is not None
        self.gave_up = code is None and self.number is not None

    def _without_the_card(self):
        say(f"the command runs on {self.name} without the card, for at most {format_duration(self.args.limit_seconds)}")
        sys.stdout.flush()
        subprocess.Popen(self._asking("run", limit=self.args.limit_seconds), stdin=subprocess.PIPE).communicate(Path(cardtrythere.__file__).read_bytes())          # not run(), which kills ssh at a Ctrl-C: so what the command still says is heard

    def run(self):
        """Run the command there, its output passed on as it comes. How it ended is asked afterwards: an exit code of ssh's or of card's could be the command's own."""
        if self.card:
            self._as_a_job()
        else:
            self._without_the_card()

    def stop(self):
        """Stopped by hand: the command ends there too, or its job is taken off the queue."""
        if not self.card:
            self.there("stop")
            return
        for _ in range(FINDS):
            if self.number is None:
                self.clock.sleep(1)
                self.number = self.there("find")
        if self.number is not None:
            words = [*self.card, "stop", str(self.number), "--who", self.args.who]
            subprocess.run(servers.ssh_argv(self.settings, self.server, servers.remote(words)), stdin=subprocess.DEVNULL, stdout=sys.stderr, check=False)

    def end(self):
        """How the command ended, and what is gathered to be brought home, waiting for its end and for the connection; an Away if that does not come back."""
        finds = 1 if self.answered or not self.card else FINDS
        while True:
            end = self.patiently("gather", out=self.home.name, keep=self.args.keep, number=self.number)
            if end["how"] == "no job" and finds > 1:
                finds -= 1
                self.clock.sleep(1)
            elif end["how"] == "goes on":
                self.clock.sleep(LOOK_AGAIN)
            else:
                return end

    # What comes home, and the folder's end

    def _copy(self, *words):
        """server-copy, whose own checks and new tries these are; whether it did it. What goes wrong it says itself; what goes well is said here, in fewer words."""
        with contextlib.redirect_stdout(io.StringIO()):
            return servercopy.main([*self._given(), *words]) == 0

    def bring_home(self, end):
        """Bring home what was gathered; whether all of it came."""
        if not self._copy("get", f"{self.folder}/{self.home.name}", str(self.home.parent)):
            return False
        files = "1 file" if end["files"] == 1 else f"{end['files']} files"
        say(f"brought home: {self.home} (output.log and {files})")
        for words, names in (("not brought home, as links are not followed", end["links"]), ("could not be looked into", end["unseen"])):
            if names:
                say(f"{words}: {', '.join(names)}")
        for pattern in end["nothing_fits"]:
            say(f"nothing fits --keep '{pattern}'")
        return not end["unseen"]

    def take_away(self):
        """Take the scratch folder away; whether it is gone. A Drive if one was opened since: it would be gone in the drive's layer only, and there again after the restart."""
        try:
            self.patiently("drive")
        except (Away, Refused) as error:
            say(getattr(error, "message", f"{self.name} does not answer"))
            return False
        if not self._copy("--who", self.args.who, "rm", self.folder):
            return False
        say(f"{self.folder} on {self.name} is taken away")
        return True


# How it ends

def _ended(end, by_hand):
    """(the exit code; the words) of a command's end."""
    if by_hand:
        became = {"no job": "was not run", "not begun": "was not run", "ended": f"had ended with exit {end['exit']}"}.get(end["how"], f"was ended before its end: {end['how']}")
        return STOPPED, f"stopped by hand: the command {became}"
    if end["how"] == "no job":
        return NO_EXIT, "card did not take the job (its words are above): the command was not run"
    if end["how"] == "not begun":
        return NO_EXIT, "card did not begin the command: a service did not start or stop, say (its words are above). It was not run"
    if end["how"] != "ended":
        return NO_EXIT, f"the command did not end by itself: {end['how']}"
    code = end["exit"]
    words = f"the command ended with exit {code}"
    return (OURS, f"{words}, which is one of card-try's own codes: so this ends with {OURS}") if SETTINGS <= code <= STOPPED else (code, words)


def finish(trial, by_hand):
    """After the command: what it left comes home, then the folder goes. The exit code."""
    why = "how the command ended is not known, and it may go on"
    try:
        end = trial.end()
    except Drive as drive:
        say(f"{drive.words}: what the command left there is neither read nor taken away{drive.until}. How it ended is not known. All of it stays in {trial.folder} there.{trial.job_line()} {trial.way_on()}")
        return UNKNOWN
    except Away:
        end, why = {"how": "not known"}, f"{trial.name} does not answer: {why}"
    except Refused as refused:
        end, why = {"how": "not known"}, f"{refused.message}: {why}"
    if end["how"] in ("not known", "gone"):
        say(f"{why}. All of it stays in {trial.folder} there.{trial.job_line()} {trial.way_on()}")
        return UNKNOWN
    code, words = _ended(end, by_hand)
    if end["how"] != "no job" and not trial.bring_home(end):
        say(f"{words}, but what it left could not be brought home (above): it stays in {trial.folder} on {trial.name}. {trial.way_on()}")
        return STAYS
    try:
        gone = trial.take_away()
    except Drive as drive:
        say(f"{words}, but {drive.words}: {trial.folder} there is not taken away{drive.until}. Then: {trial.take_away_line()}")
        return STAYS
    if not gone:
        say(f"{words}, but {trial.folder} on {trial.name} could not be taken away (above): {trial.take_away_line()}")
        return STAYS
    say(words)
    return code


def _run_and_finish(trial):
    try:
        trial.run()
    except KeyboardInterrupt:
        by_hand = True
    else:
        by_hand = False
    try:
        if by_hand:
            say("stopped by hand: the command is being ended")
            with contextlib.suppress(Away, Refused, Drive):          # finish says it
                trial.stop()
        return finish(trial, by_hand)
    except KeyboardInterrupt:
        say(f"stopped by hand before all was home: what there is stays in {trial.folder} on {trial.name}, and the command may go on. {trial.way_on()}")
        return STAYS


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


def try_it(args, clock):
    settings, name, server = server_for(args)
    commit, files, packed = pack(args)
    trial = Trial(args, settings, name, server, commit, clock)
    trial.look()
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


def _stopped(_number, _frame):
    raise KeyboardInterrupt


@contextlib.contextmanager
def _hearing_stops():
    """Ctrl-C, a kill and a closed window all stop the try, and so that its job does not go on: also where whoever started us had us not hear Ctrl-C, as a shell does with what it runs in the background."""
    before = {number: signal.signal(number, _stopped) for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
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
    except Drive as drive:          # at the look or the sending: `finish` says what comes later
        say(f"{drive.words}: nothing is tried there{drive.until}. Nothing was sent")
        return NOT_NOW
    except KeyboardInterrupt:
        say("stopped by hand")
        return STOPPED
