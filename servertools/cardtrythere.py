"""card-try's part on the server, sent there on standard input, so that nothing of server-tools need be installed there: it stands alone. It works as the account that the try is made as, in the scratch folder and nowhere else.
PLAN.md, "card-try"."""
import fnmatch
import json
import os
import shutil
import stat
import subprocess
import sys
import time

FILES, OUTPUT = "files", "output.log"          # the commit's files, in the scratch folder; the command's output, in what is brought home
BEGIN, BEGUN = "begin", "begun"          # there too: the shell script that begins the command, whose path in card's record tells this try's job from any other; and what it makes just before the command begins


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


def look(ask):
    """All that is asked of the server before anything is made there."""
    return {"user": os.getuid(), "now": time.time(), "folder": _is_there(ask["folder"]), "project": os.path.isdir(os.path.dirname(ask["folder"])), "card": _card([*ask["card"], "status", "--json"])}


# The job of card

def _jobs(ask):
    """This try's jobs by what card says: (those that have not ended, those that have), each by its number; None if card says nothing that can be read. Never one of an earlier try that was the same."""
    try:
        status = json.loads(_card([*ask["card"], "status", "--json"])["said"])
    except ValueError:
        return None
    going = [*filter(None, [status.get("running")]), *status.get("running_beside", []), *status["waiting"]]
    ours = lambda jobs: {job["id"]: job for job in jobs if all(job.get(key) == ask[key] for key in ("who", "name", "command")) and job.get("ended", ask["since"]) >= ask["since"]}
    return ours(going), ours(status["ended"])


def stop(ask):
    """Have card stop this try's job, or take it off the queue, and wait for its end: why that is not done, or None. The number that was heard is not enough, as it may be another's by now."""
    jobs = _jobs(ask)
    if jobs is None:
        return {"why": "card there does not say"}
    going, ended = jobs
    if not going:
        return {"why": None if ended or ask["number"] is not None else "card there has no job of it, and may be about to queue one"}
    number = max(going)
    code = subprocess.run([*ask["card"], "stop", str(number), "--who", ask["who"]], stdin=subprocess.DEVNULL, stdout=2, check=False).returncode          # its words are for the person: standard output is our answer
    return {"why": None if code in (0, 125) else f"card did not stop job {number}: exit {code}"}          # 125: it had ended just before


def _end_by_card(ask):
    jobs = _jobs(ask)
    if jobs is None:
        return {"how": "not known", "exit": None}
    going, ended = jobs
    if not going and not ended and ask["number"] is None:
        return {"how": "no job", "exit": None}
    number = ask["number"] or max([*going, *ended])
    record = ended.get(number)
    if record is None:          # it goes on, was pushed out of card's list by later ones, or the number is another job's now
        return {"how": "not known", "exit": None}
    return {"how": record["how"], "exit": record["exit"], "number": number, "started": record.get("started")}


def _how(end, folder):
    """How a command ended. Card writes "ended" also where a service did not start and the command never ran, and our own shell ends with 127 where there is no such program: so the shell's mark is looked at, and that it is of the job's last
    start, as a job that was put back has begun before."""
    if end["how"] != "ended":
        return end["how"]
    try:
        begun = os.stat(os.path.join(folder, BEGUN)).st_mtime
    except FileNotFoundError:
        return "could not start" if end["exit"] == 127 else "not begun"
    return "ended" if begun > end.get("started", 0) - 1 else "not begun"          # 1: a file's time may lie a little behind the clock's


# What is brought home

def fits(path, pattern):
    """Whether a file, named from the scratch folder on, is one that a --keep asks for: * stands for anything, a / too, and a folder's name for all below it."""
    pattern = pattern.rstrip("/")
    return path == pattern or path.startswith(pattern + "/") or fnmatch.fnmatchcase(path, pattern)


def _walk(top):
    """All that is below a folder: (the plain files, named from it on; what is none, in words, by its name; the folders that cannot be looked into, with why). No link is followed."""
    files, others, unseen = [], {}, []
    for where, folders, names in os.walk(top, onerror=lambda error: unseen.append(f"{os.path.relpath(error.filename, top)} ({error.strerror})")):
        for path in (os.path.join(where, name) for name in [*folders, *names]):
            mode, name = os.lstat(path).st_mode, os.path.relpath(path, top)
            if stat.S_ISREG(mode):
                files.append(name)
            elif not stat.S_ISDIR(mode):
                others[name] = "a link" if stat.S_ISLNK(mode) else "no plain file"
    return sorted(files), others, sorted(unseen)


def _second_name(path, there):
    """Put a file in the folder that is brought home: a second name, which costs no room, or a copy where Linux refuses that (another account's file that we may not write)."""
    os.makedirs(os.path.dirname(there), exist_ok=True)
    try:
        os.link(path, there, follow_symlinks=False)
    except OSError:
        shutil.copy2(path, there, follow_symlinks=False)


def _keep(ask, home):
    """Put what the patterns ask for in the folder that is brought home; how much, what was left there on purpose, and what was missed."""
    top = os.path.join(ask["folder"], FILES)
    files, others, unseen = _walk(top)
    asked = lambda paths: [path for path in paths if any(fits(path, pattern) for pattern in ask["keep"])]
    size, missed = 0, unseen if ask["keep"] else []
    came = 0
    for path in asked(files):
        there = os.path.join(home, FILES, path)
        try:
            os.close(os.open(os.path.join(top, path), os.O_RDONLY | os.O_NOFOLLOW))          # a second name can be had of a file that cannot be read
            _second_name(os.path.join(top, path), there)
        except OSError as error:
            missed.append(f"{path} ({error.strerror})")
        else:
            came, size = came + 1, size + os.lstat(there).st_size
    return {"files": came, "bytes": size, "left": [f"{path} ({others[path]})" for path in asked(sorted(others))], "missed": missed,
            "nothing_fits": [pattern for pattern in ask["keep"] if not any(fits(path, pattern) for path in [*files, *others])]}


def _keep_output(ask, end, there):
    """The output of the command, by card's own record of the job; why it is not the whole of it, or None."""
    with open(there, "wb") as file:
        code = subprocess.run([*ask["card"], "log", str(end["number"])], stdin=subprocess.DEVNULL, stdout=file, stderr=subprocess.STDOUT, check=False).returncode
    return None if code == 0 else f"card did not give all of it: exit {code}"


def gather(ask):
    """How the command ended; and, if that is known, what is in the folder to be brought home, or why there is none."""
    end = _end_by_card(ask)
    if end["how"] in ("no job", "not known"):
        return end
    known = {"how": _how(end, ask["folder"]), "exit": end["exit"], "number": end.get("number")}
    home = os.path.join(ask["folder"], ask["out"])
    try:
        os.mkdir(home)
        output = os.path.join(home, OUTPUT)
        why = _keep_output(ask, end, output)
        found = _keep(ask, home)
        found["bytes"] += os.path.getsize(output)
    except OSError as error:
        return {**known, "not_gathered": f"{error.filename or home}: {error.strerror}"}
    if why:
        found["missed"].insert(0, f"{OUTPUT} ({why})")
    return {**known, **found}


def main(argv):
    """Do what the one argument asks, and print the answer as JSON; the exit code."""
    ask = json.loads(argv[0])
    try:
        answer = {"look": look, "stop": stop, "gather": gather}[ask["do"]](ask)
    except OSError as error:
        print(f"card-try: {error.filename or ask['folder']}: {error.strerror}", file=sys.stderr)
        return 1
    print(json.dumps(answer))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
