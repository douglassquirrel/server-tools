"""card-try's part on the server, sent there on standard input (`python3 -I - JSON`), so that nothing of server-tools need be installed there: it stands alone. It works as the account that the try is made as, in the scratch folder and nowhere else.
PLAN.md, "card-try"."""
import fnmatch
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time

FILES, OUTPUT, END, RUNNER = "files", "output.log", "end.json", "runner"          # in the scratch folder: the commit's files, the command's output, how it ended, and the processes that run it (the last three without the card only)
BEGIN, BEGUN = "begin", "begun"          # there too: the job's own shell script, whose path in card's record tells this try's job from any other; and what it makes just before the command begins
PROGRAM = "there.py"          # and this file itself, for the lines that a person types there
HOME = re.compile(r"-[0-9]{8}T[0-9]{6}Z$")          # how the name ends of the folder in it that is brought home
STILL_WRITES = "something that the command started apart from itself goes on, and may still write"
PATIENCE = 10         # seconds from the asking of a command to stop to its killing


def _is_there(path):
    """Whether something is at this path, or why that cannot be told."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return False
    except OSError as error:
        return error.strerror
    return True


def _card(words):
    """What card answers to these words."""
    try:
        done = subprocess.run(words, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", check=False)
    except OSError as error:
        return {"exit": 127, "said": "", "error": error.strerror}
    return {"exit": done.returncode, "said": done.stdout, "error": done.stderr}


def drive(ask):
    """The first of cleanroom's marks that is there or cannot be looked at; None if there is none. While a private drive is open, card's folder here is the drive's own, with jobs of the same numbers: so this is asked before everything else, each time anew."""
    for mark in ask["marks"]:
        there = _is_there(mark)
        if there:
            return {"mark": mark, "why": None if there is True else there}
    return None


def look(ask):
    """All that is asked of the server before anything is made there."""
    folder = _is_there(ask["folder"])
    return {"user": os.getuid(), "now": time.time(), "folder": folder, "busy": busy(ask) if folder is True else None, "project": os.path.isdir(os.path.dirname(ask["folder"])),
            "card": _card([*ask["card"], "status", "--json"]) if ask["card"] else None}


def busy(ask):
    """What still goes on in a try's folder: RUNNER for a command without the card, a job of card's (its number, and whose it is), "not known", the folder that a try may be bringing home, or None. Card is asked by a try without the card too: the folder may be another's."""
    if _runner(ask["folder"]) is not None or _left(ask["folder"]):
        return RUNNER
    status = _status(ask["queue"])
    if status is None:
        return "not known"
    job = next((job for job in _jobs(status)[0] if job["command"][1:2] == [os.path.join(ask["folder"], BEGIN)]), None)
    if job:
        return {"job": job["id"], "who": job["who"]}
    home = next((name for name in sorted(os.listdir(ask["folder"])) if HOME.search(name)), None) if os.path.isdir(ask["folder"]) else None
    return home and {"home": home}


# The command without the card

def _tell(group, number):
    """Send this signal to a command and all that it started; whether anything of it is left. group: the number of the command's own process, which leads it."""
    try:
        os.killpg(group, number)
    except (ProcessLookupError, PermissionError):          # the second: all that is left has ended, on a Mac
        return False
    return True


def _leave_nothing(group):
    """End what is left of a command and of what it started in its group: asked first, killed after PATIENCE."""
    last = time.monotonic() + PATIENCE
    left = _tell(group, signal.SIGTERM)
    while left and time.monotonic() < last:
        time.sleep(0.05)
        left = _tell(group, 0)
    _tell(group, signal.SIGKILL)


class _Run:
    """One command in a group of its own, at the lowest priority and with the card hidden. Its output is kept in the scratch folder and passed on for as long as anybody is there to hear it."""

    def __init__(self, ask):
        self.ask, self.folder, self.how, self.child = ask, ask["folder"], "ended", None
        self.not_kept = None          # why not all of the output is in its file
        self.more = threading.Event()          # there is more in that file, or its end has come

    def _write(self, name, text):
        with open(os.path.join(self.folder, name), "w", encoding="utf-8") as file:
            file.write(text)

    def _note(self, number):
        """Add a process to RUNNER, which is never written anew: somebody may read it just now."""
        with open(os.path.join(self.folder, RUNNER), "a", encoding="utf-8") as file:
            file.write(f"{number}\n{_identity(number)}\n")

    def _end(self, how):
        """Ask the command and all that it started to stop, and kill what has not after PATIENCE."""
        if self.how == "ended":
            self.how = how
        if self.child is None:          # asked before it was started: `go` looks once it is
            return
        _tell(self.child.pid, signal.SIGTERM)
        killer = threading.Timer(PATIENCE, _tell, (self.child.pid, signal.SIGKILL))
        killer.daemon = True
        killer.start()

    def _keep(self):
        """The command's output into its file, all of it: whoever passes it on may stand still, and the command must never wait for that."""
        with open(os.path.join(self.folder, OUTPUT), "ab", buffering=0) as kept:
            while True:
                piece = self.child.stdout.read1(65536)
                if not piece:
                    return
                try:
                    kept.write(piece)
                except OSError as error:          # a full disk: the command is not made to wait for it
                    self.not_kept = f"it could not be written there ({error.strerror})"
                self.more.set()

    def _pass_on(self, keeping):
        """What is kept, to whoever listens, as it comes, for as long as anybody does."""
        with open(os.path.join(self.folder, OUTPUT), "rb") as kept:
            while True:
                last = not keeping.is_alive()          # asked before the reading: what comes after it is read the next time round
                piece = kept.read(65536)
                if not piece and last:
                    return
                if not piece:
                    self.more.wait(0.5)
                    self.more.clear()
                try:
                    while piece:
                        piece = piece[os.write(1, piece):]
                except OSError:          # the connection is gone: the command goes on, and its output is kept
                    return

    def go(self):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, lambda *_: self._end("stopped by hand"))
        self._note(os.getpid())
        self._write(OUTPUT, "")
        os.nice(19)
        try:
            self.child = subprocess.Popen(self.ask["command"], cwd=os.path.join(self.folder, FILES), env={**os.environ, "CUDA_VISIBLE_DEVICES": ""}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                          start_new_session=True)
        except OSError as error:
            self._write(END, json.dumps({"how": f"could not start ({error.strerror})", "exit": None, "not_whole": None}))
            return
        self._note(self.child.pid)
        if self.how != "ended":
            self._end(self.how)
        limit = threading.Timer(self.ask["limit"], self._end, ("stopped at limit",))
        limit.daemon = True
        limit.start()
        keeping = threading.Thread(target=self._keep, daemon=True)
        keeping.start()
        passing = threading.Thread(target=self._pass_on, args=(keeping,), daemon=True)
        passing.start()
        code = self.child.wait()
        limit.cancel()
        _leave_nothing(self.child.pid)
        keeping.join(PATIENCE)
        if keeping.is_alive():
            self.not_kept = STILL_WRITES
        self._write(END, json.dumps({"how": self.how, "exit": code if code >= 0 else 128 - code, "not_whole": self.not_kept}))
        passing.join(PATIENCE)          # after the end is written: whoever listens may never go on


def stop(ask):
    """End the command, and wait until it has ended: (as JSON) the job's number, if it has one; why it goes on all the same, or None."""
    return _stop_job(ask) if ask["card"] else {"number": None, "why": _stop_runner(ask["folder"])}


def _stop_runner(folder):
    """Have the runner end its command, and wait until it has; why not, or None."""
    begun, told = time.monotonic(), None
    while _end_written(folder) is None and time.monotonic() < begun + 3 * PATIENCE:
        number = _runner(folder)
        if number is None and (_noted(folder)[0][0] or time.monotonic() > begun + PATIENCE):          # else it may be about to begin
            break
        if number is not None and told is None:
            told = number
            os.kill(number, signal.SIGTERM)
        time.sleep(0.1)
    if _end_written(folder):
        return None
    return _stop_what_is_left(folder) if _runner(folder) is None else "it was asked to stop and has not"


def _stop_what_is_left(folder):
    """End the command whose runner is gone; why not, or None. Only where the process that leads its group is still the one that was noted."""
    left = _left(folder)
    if not left:
        return None
    number, identity = _noted(folder)[1]
    if not _is_still(number, identity):
        return f"{'; '.join(left)} may be of the command, whose first program has ended: look at it, and end it by its number"
    _leave_nothing(number)
    return None


def _identity(number, proc="/proc"):
    """What tells a process from any other that has its number later: this boot's id and the process's start, as card has it (cardstate.boot_id); "" where that is not said."""
    try:
        with open(f"{proc}/sys/kernel/random/boot_id", encoding="utf-8") as file:
            boot = file.read().strip()
        with open(f"{proc}/{number}/stat", encoding="utf-8") as file:
            return f"{boot} {file.read().rpartition(')')[2].split()[19]}"          # after the last bracket, as a program's name may hold one
    except (OSError, IndexError):
        return ""


def _noted(folder):
    """What is noted in RUNNER of the process that runs the command, and of the command's own: each (its number, its identity), or (None, "")."""
    try:
        with open(os.path.join(folder, RUNNER), encoding="utf-8") as file:
            lines = [*file.read().splitlines(), "", "", "", ""]
    except (OSError, ValueError):
        lines = [""] * 4
    return [(int(number), identity) if number.isdigit() else (None, "") for number, identity in (lines[0:2], lines[2:4])]


def _is_still(number, identity):
    """Whether the process that was noted so still runs: another that has its number now is not it."""
    try:
        os.kill(number, 0)
    except OSError:
        return False
    return identity in ("", _identity(number))


def _runner(folder):
    """The number of the process that runs the command, while there is one."""
    number, identity = _noted(folder)[0]
    return number if number is not None and _is_still(number, identity) else None


def _processes():
    """All processes that run: by its number, (its group, its command in one line)."""
    said = subprocess.run(["ps", "-A", "-o", "pid=,pgid=,stat=,args="], stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", check=False).stdout
    rows = [line.split(None, 3) for line in said.splitlines()]
    return {int(row[0]): (int(row[1]), row[3]) for row in rows if len(row) == 4 and row[0].isdigit() and row[1].isdigit() and not row[2].startswith("Z")}


def _left(folder):
    """What still runs in the command's group, for one whose runner is gone: each as its number and its command. Nothing where the server was restarted since, or the number is another's by now."""
    number, identity = _noted(folder)[1]
    if number is None or _identity(number) not in ("", identity) or _identity(os.getpid()).split(" ")[0] != identity.split(" ")[0]:
        return []
    return [f"{one} {command}" for one, (group, command) in sorted(_processes().items()) if group == number]


def _end_written(folder):
    try:
        with open(os.path.join(folder, END), encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return None


def _end_without_card(folder):
    alive = _runner(folder)          # first: one that ends now has written its end by the time that this is read
    written = _end_written(folder)
    if written or alive is not None:
        return written or {"how": "goes on", "exit": None}
    return {"how": "gone", "exit": None, "left": _left(folder)} if os.path.lexists(os.path.join(folder, RUNNER)) else {"how": "no job", "exit": None}


# The job of card

def _jobs(status):
    """Card's jobs that have not ended, and those that have."""
    return [*filter(None, [status.get("running")]), *status.get("running_beside", []), *status["waiting"]], status["ended"]


def _status(card):
    """What card says of its jobs; None if it says nothing that can be read."""
    try:
        return json.loads(_card([*card, "status", "--json"])["said"])
    except ValueError:
        return None


def _is_ours(job, ask):
    """Whether a job is this try's, and not one of an earlier try that was the same."""
    return all(job.get(key) == ask[key] for key in ("who", "name", "command")) and job.get("ended", ask["since"]) >= ask["since"]


def _stop_job(ask):
    """Have card stop this try's job, if one goes on: the number that was heard is not enough, as it may be another's by now."""
    status = _status(ask["card"])
    if status is None:
        return {"number": ask["number"], "why": "card does not say what runs"}
    number = max((job["id"] for job in _jobs(status)[0] if _is_ours(job, ask)), default=None)
    if number is None:
        return {"number": ask["number"], "why": None}
    code = subprocess.run([*ask["card"], "stop", str(number), "--who", ask["who"]], stdin=subprocess.DEVNULL, stdout=2, check=False).returncode          # its words are for the person: standard output is our answer
    return {"number": number, "why": None if code in (0, 125) else f"card did not stop job {number}: exit {code}"}          # 125: it had ended just before


def _end_by_card(ask):
    status = _status(ask["card"])
    if status is None:
        return {"how": "not known", "exit": None}
    going, ended = _jobs(status)
    ours = [job for job in [*going, *ended] if _is_ours(job, ask)]
    number = ask["number"]
    if number is None and not ours:
        return {"how": "no job", "exit": None}
    if number is None:
        number = max(job["id"] for job in ours)
    record = next((job for job in ours if job["id"] == number), None)
    if record is None:          # pushed out of card's list by later ones, or the number is another's job now
        return {"how": "not known", "exit": None, "number": number}
    if record in going:
        return {"how": "goes on", "exit": None, "number": number}
    return {"how": _how(record, ask["folder"]), "exit": record["exit"], "number": number}


def _how(record, folder):
    """How a job ended. Card writes "ended" also where a service did not start and the command never ran, and our own shell ends with 127 where there is no such program: so the shell's mark is looked at, and that it is of the job's last start,
    as a job that was put back has begun before."""
    if record["how"] != "ended":
        return record["how"]
    try:
        begun = os.stat(os.path.join(folder, BEGUN)).st_mtime
    except FileNotFoundError:
        return "could not start" if record["exit"] == 127 else "not begun"
    return "ended" if begun > record["started"] - 1 else "not begun"          # 1: a file's time may lie a little behind the clock's


# What is brought home

def fits(path, pattern):
    """Whether a file, named from the scratch folder on, is one that a --keep asks for: * stands for anything, a / too, and a folder's name for all below it."""
    pattern = pattern.rstrip("/")
    return path == pattern or path.startswith(pattern + "/") or fnmatch.fnmatchcase(path, pattern)


def _walk(top):
    """All that is below a folder, named from it on: (the plain files; the links; what is neither, such as a pipe; the folders that cannot be looked into). No link is followed."""
    files, links, others, unseen = [], [], [], []
    for where, folders, names in os.walk(top, onerror=lambda error: unseen.append(os.path.relpath(error.filename, top))):
        for name in [*folders, *names]:
            path = os.path.join(where, name)
            mode = os.lstat(path).st_mode
            kind = links if stat.S_ISLNK(mode) else files if stat.S_ISREG(mode) else others
            if not stat.S_ISDIR(mode):
                kind.append(os.path.relpath(path, top))
    return sorted(files), sorted(links), sorted(others), sorted(unseen)


def _second_name(path, there):
    """Put a file in the folder that is brought home: a second name, which costs no room, or a copy where Linux refuses that (another account's file that we may not write)."""
    try:
        os.link(path, there, follow_symlinks=False)
    except OSError:
        shutil.copy2(path, there, follow_symlinks=False)


def _keep(ask, home):
    """Put what the patterns ask for in the folder that is brought home. A file that cannot be put there is named, and the rest is brought all the same."""
    top = os.path.join(ask["folder"], FILES)
    files, links, others, unseen = _walk(top)
    asked = lambda paths: [path for path in paths if any(fits(path, pattern) for pattern in ask["keep"])]
    size, not_kept = 0, []
    for path in asked(files):
        there = os.path.join(home, FILES, path)
        os.makedirs(os.path.dirname(there), exist_ok=True)
        try:
            _second_name(os.path.join(top, path), there)
            size += os.lstat(there).st_size
        except OSError as error:
            not_kept.append(f"{path} ({error.strerror})")
    reaches = lambda pattern, folder: fits(folder, pattern) or fits(pattern, folder) or any(sign in pattern for sign in "*?[")          # * stands for a / too: what it asks for may lie anywhere
    return {"files": len(asked(files)) - len(not_kept), "bytes": size, "links": asked(links), "others": asked(others), "not_kept": not_kept,
            "unseen": [path for path in unseen if any(reaches(pattern, path) for pattern in ask["keep"])],
            "nothing_fits": [pattern for pattern in ask["keep"] if not any(fits(path, pattern) for path in [*files, *links, *others])]}


def _keep_output(ask, home, number):
    """The output of the command, by card's own record of the job, or as the runner kept it; why it is not the whole of it, or None."""
    there = os.path.join(home, OUTPUT)
    if ask["card"]:
        with open(there, "wb") as file:
            code = subprocess.run([*ask["card"], "log", str(number)], stdin=subprocess.DEVNULL, stdout=file, stderr=subprocess.STDOUT, check=False).returncode
        return None if code == 0 else f"card did not give the output of job {number}: exit {code}"
    kept = os.path.join(ask["folder"], OUTPUT)
    if os.path.exists(kept):
        _second_name(kept, there)
    return (_end_written(ask["folder"]) or {}).get("not_whole")


def gather(ask):
    """How the command ended; and, if it has, what is in the folder to be brought home, or why there is none: the end is known all the same."""
    end = _end_by_card(ask) if ask["card"] else _end_without_card(ask["folder"])
    end.setdefault("number", None)
    if end["how"] in ("goes on", "gone", "no job", "not known"):
        return end
    home = os.path.join(ask["folder"], ask["out"])
    try:
        if os.path.lexists(home):          # from a gathering whose answer did not arrive
            shutil.rmtree(home)
        os.mkdir(home)
        found = {"not_whole": _keep_output(ask, home, end["number"]), **_keep(ask, home)}
        output = os.path.join(home, OUTPUT)
        found["bytes"] += os.path.getsize(output) if os.path.exists(output) else 0
    except OSError as error:
        not_whole = None if ask["card"] else (_end_written(ask["folder"]) or {}).get("not_whole")
        return {"how": end["how"], "exit": end["exit"], "number": end["number"], "not_gathered": f"{error.filename or home}: {error.strerror}", **({"not_whole": not_whole} if not_whole else {})}
    return {**end, **found}


# What a person types there (cardtrylines): this file lies in the scratch folder for it, as PROGRAM

def _to(place):
    """Where a link leads, or "" where it cannot be read or is not there."""
    try:
        return os.readlink(place)
    except OSError:
        return ""


def _has_open(folder, proc="/proc"):
    """The processes that work in a folder, were started from a file in it or have one open, of those that this account may look at: each as its number and its command; None where the system does not say."""
    if not os.path.isdir(os.path.join(proc, "self")):
        return None
    top, commands, found = os.path.realpath(folder), _processes(), []
    for number in sorted(int(name) for name in os.listdir(proc) if name.isdigit()):
        place = os.path.join(proc, str(number))
        try:
            files = [os.path.join("fd", name) for name in os.listdir(os.path.join(place, "fd"))]
        except OSError:          # another account's, or it has ended
            files = []
        if any((_to(os.path.join(place, name)) + "/").startswith(top + "/") for name in ("cwd", "exe", *files)):
            found.append(f"{number} {commands.get(number, (None, '(its command is not known)'))[1]}")
    return found


def _end_it(ask):
    why = _stop_runner(ask["folder"])
    return f"card-try: {why}" if why else "card-try: nothing of the command runs here any more", why is None


def _say_what_is_open(ask):
    found = _has_open(ask["folder"])
    if found is None:
        return f"card-try: what has {ask['folder']} open cannot be told on this system", False
    return "\n".join(found) or f"card-try: nothing that this account may look at has {ask['folder']} open", not found


FOR_A_PERSON = {"end": _end_it, "open": _say_what_is_open}          # each: (its words; whether all is well)


def main(argv):
    """Do what the one argument asks, and print the answer as JSON (`run` prints the command's output instead, and FOR_A_PERSON words); the exit code."""
    ask = json.loads(argv[0])
    beside = drive(ask)
    if beside and (ask["do"] == "run" or ask["do"] in FOR_A_PERSON):
        print(f"card-try: a private drive ({beside['mark']} is there, or cannot be looked at): nothing is done beside it", file=sys.stderr if ask["do"] == "run" else sys.stdout)
        return 1
    if ask["do"] == "run":
        _Run(ask).go()
        return 0
    if ask["do"] in FOR_A_PERSON:
        words, well = FOR_A_PERSON[ask["do"]](ask)
        print(words)
        return 0 if well else 1
    try:
        answer = {"drive": beside} if beside else {"look": look, "stop": stop, "gather": gather, "drive": lambda _ask: {}}[ask["do"]](ask)
    except OSError as error:
        answer = {"failed": f"{error.filename or ask['folder']}: {error.strerror}"}
    print(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
