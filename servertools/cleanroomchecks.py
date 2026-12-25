"""What must be so before cleanroom opens a private drive, each looked at and judged; reads only. PLAN.md, Settled 183."""
import json
import os
import posixpath
import re
import stat
import subprocess
import time
from collections import namedtuple

from servertools import servernetwork, servernotraces, serverreadonly
from servertools.cardbase import CardError
from servertools.cardstate import Folder, looking
from servertools.serverplace import Place, last_line
from servertools.serverreadonly import Failed
from servertools.serverreport import Check

WORK = "/data/work"
SETTINGS = "/etc/cleanroom.conf"
AUDIT = "auditd"
OPENED = "/run/miao/opened"          # the code of the drive opened last, gone at the next start
CODE = re.compile(r"[a-z][0-9]{2,3}")
# What cleanroom moves or stops itself before the disk is made read-only: the command log, the journal and the programs of server-boot.
OWN_GROUPS = ("/system.slice/auditd.service", "/system.slice/systemd-journald.service", "/system.slice/server-boot-")

# card's folder, or None; every folder programs must write in, card's first; the folders that must hold nothing on the machine's own disk
Settings = namedtuple("Settings", "card folders empty", defaults=((),))
Drive = namedtuple("Drive", "device kind words")


def at(path):
    """Where a path of the machine is."""
    return serverreadonly.ROOT / path.lstrip("/")


def place_of(code):
    """Where a drive is mounted: one's own (i01, i02) or a client's."""
    return "/mnt/identity" if code.startswith("i") else f"/mnt/client/{code}"


def _under_work(value):
    """A path under /data/work, as the settings name it, there or not; a Failed if it is none."""
    if not value.startswith(f"{WORK}/") or posixpath.normpath(value) != value:
        raise Failed(f"{value} is not a folder under {WORK}")
    return value


def _folder(value):
    """A folder that is there under /data/work, as the settings name it; a Failed if it is none."""
    _under_work(value)
    if not at(value).is_dir():
        raise Failed(f"there is no folder {value}")
    return value


def read_settings():
    """The card's folder (CARD), the folders that must hold nothing on the machine's own disk (EMPTY) and the folders of older files (FOLDER, not used any more); a Failed that names a wrong line."""
    try:
        text = at(SETTINGS).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise Failed(f"there is no {SETTINGS}: it names the card's folder (CARD=/data/work/card-queue, say)") from None
    except (OSError, UnicodeDecodeError) as error:
        raise Failed(f"{SETTINGS} cannot be read: {getattr(error, 'strerror', None) or 'it is not text'}") from None
    card, folders, empty = None, [], []
    for number, line in enumerate(map(str.strip, text.splitlines()), 1):
        if not line or line.startswith("#"):
            continue
        key, equals, value = (part.strip() for part in line.partition("="))
        if not equals:
            raise Failed(f"{SETTINGS}: line {number}: not KEY=value: '{line}'")
        if key not in ("CARD", "EMPTY", "FOLDER"):
            raise Failed(f"{SETTINGS}: line {number}: '{key}' is no setting: the settings are CARD, EMPTY and FOLDER")
        try:
            folder = _under_work(value) if key == "EMPTY" else _folder(value)
        except Failed as failed:
            raise Failed(f"{SETTINGS}: line {number}: {key}: {failed}") from None
        if key == "EMPTY":
            empty.append(folder)
            continue
        for other in filter(None, [card, *folders]):
            if f"{folder}/".startswith(f"{other}/") or other.startswith(f"{folder}/"):
                inner, outer = (folder, other) if len(folder) >= len(other) else (other, folder)
                raise Failed(f"{SETTINGS}: line {number}: {key}: {inner} is in {outer}, which is named already")
        if key == "CARD":
            card = folder
        else:
            folders.append(folder)
    return Settings(card, ([card] if card else []) + folders, tuple(empty))


def check_card_services(settings):
    """Refuse a SERVICES= in the card's card.conf that a session would not hold: in a session the card's own folder is a new one, so a relative path, or one inside it, points at nothing there."""
    if not settings.card:
        return
    try:
        text = at(f"{settings.card}/card.conf").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return
    for line in map(str.strip, text.splitlines()):
        key, equals, value = (part.strip() for part in line.partition("="))
        if line.startswith("#") or not equals or key != "SERVICES":
            continue
        path = value.strip("\"'")
        if not path.startswith("/") or posixpath.normpath(path) == settings.card or f"{posixpath.normpath(path)}/".startswith(f"{settings.card}/"):
            raise Failed(f"{settings.card}/card.conf: SERVICES={value}: give a whole path of a folder outside {settings.card}: "
                         "in a session the card's own folder is a new one, so a relative path, or one inside it, points at nothing there")


def open_now(machine):
    """The private drive that is open, as (code, place); None if none is."""
    for device, place, _, _ in machine.mounts:
        code = device.rpartition("/")[2]
        if device.startswith("/dev/mapper/") and CODE.fullmatch(code):
            return code, place
    return None


def opened_before():
    """The code of the drive opened last since the start; None if none was."""
    try:
        return at(OPENED).read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def find_drives(code):
    """The drives, or parts of drives, that have this code as their label."""
    argv = ["lsblk", "-J", "-l", "-p", "-o", "PATH,FSTYPE,LABEL,MODEL,SERIAL"]
    try:
        done = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
        rows = json.loads(done.stdout)["blockdevices"] if done.returncode == 0 else None
    except OSError as error:
        raise Failed(f"lsblk: {error.strerror}") from None
    except (ValueError, KeyError):
        rows = None
    if rows is None:
        raise Failed(f"lsblk: {last_line(done.stderr)}")
    return [Drive(row["path"], row["fstype"], [word for word in (row["model"], row["serial"]) if word]) for row in rows if row["label"] == code]


def _check(looked, expected, found, well):
    return Check(looked, expected, found, "ok" if well else "not ok")


def _problems(checks):
    """What is not as it should be, in words; "" if all is."""
    return "; ".join(f"{check.looked}: {check.found}" for check in checks if check.verdict == "not ok")


def _system_disk(machine):
    wanted = "read-only, under a layer in memory"
    return _check("the system disk", wanted, wanted if machine.layered else "writable", machine.layered)


def _memory():
    wrong = _problems(servernotraces.look())
    return _check("what is in memory", "kept off the disks", wrong or "kept off the disks", not wrong)


def _network(may_be_open):
    root = str(serverreadonly.ROOT).rstrip("/")
    code, out, _ = Place("here").ask(servernetwork.READ, [root])
    facts = servernetwork.read_facts(out) if code == 0 else None
    if facts is None:
        return _check("the network", "closed", "cannot be read", False)
    wrong = _problems(servernetwork.closed_checks(facts))
    if wrong and may_be_open:
        return Check("the network", "", f"open, as told: {wrong}", "to note")
    return _check("the network", "closed", wrong or "closed", not wrong)


def is_active(unit):
    """Whether systemd says that a unit runs."""
    try:
        return subprocess.run(["systemctl", "is-active", unit], capture_output=True, stdin=subprocess.DEVNULL, check=False).returncode == 0
    except OSError as error:
        raise Failed(f"systemctl: {error.strerror}") from None


def _command_log():
    well = is_active(AUDIT)
    return _check("the command log", "kept", "kept" if well else "auditd does not run: server-setup log on sets it up", well)


def _work_disk(machine):
    return _check(WORK, "a disk of its own", "a disk of its own" if machine.work_disk else "a folder of the system disk", machine.work_disk)


def _before(code):
    last = opened_before()
    found = "none" if last is None else f"{last}, closed again" if last == code else f"{last}: restart the machine first"
    return _check("private drives since the start", f"none but {code}", found, last in (None, code))


def _drive(code):
    found = find_drives(code)
    if len(found) > 1:
        words, well = f"{len(found)} drives have this code: {', '.join(' '.join(drive.words[-1:]) or drive.device for drive in found)}: unplug one", False
    elif not found:
        words, well = "not there: is it plugged in?", False
    else:
        well = found[0].kind == "crypto_LUKS"
        words = ", ".join(["encrypted" if well else f"NOT encrypted ({found[0].kind or 'nothing on it'})", *found[0].words])
    return _check(f"the drive {code}", "one, encrypted", words, well)


def jobs_of(card):
    """The jobs that run or wait in card's folder; a Failed if it cannot be read."""
    try:
        return looking(Folder(at(card)), time.time())["jobs"]
    except CardError as error:
        words = error.message[len("card: "):].replace(str(at("/")).rstrip("/"), "")
        raise Failed(words.partition(":")[0]) from None


def _jobs(card):
    try:
        number = len(jobs_of(card)) if card else 0
    except Failed as failed:
        return _check("the card's jobs", "none", str(failed), False)
    found = f"{number} {'runs or waits' if number == 1 else 'run or wait'}: card status says which" if number else "none"
    return _check("the card's jobs", "none", found, not number)


def _read_proc(folder, name):
    try:
        return (folder / name).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def holders(top, writing=True):
    """The programs that have a file open under a folder, as (number, name, path, control group): those that may write to it, or, if told so, all, and those that stand in it."""
    found = []
    for folder in sorted((path for path in at("/proc").iterdir() if path.name.isdigit()), key=lambda path: int(path.name)):
        try:
            links = sorted((folder / "fd").iterdir())
        except OSError:
            continue                         # it has ended
        for link in links if writing else [folder / "cwd", *links]:
            try:
                path = os.readlink(link)
            except OSError:
                continue
            if path != top and not path.startswith(f"{top}/"):
                continue
            flags = re.search(r"^flags:\s*([0-7]+)$", _read_proc(folder, f"fdinfo/{link.name}"), re.MULTILINE)
            if not writing or (flags and int(flags[1], 8) & 3):
                found.append((int(folder.name), _read_proc(folder, "comm").strip(), path, _read_proc(folder, "cgroup").strip().rpartition("::")[2]))
    return found


def in_words(held):
    """Programs and what they hold open."""
    return "; ".join(f"{name} ({number}): {path}" for number, name, path, _ in held)


def _writers():
    held = [holder for holder in holders(WORK) if not holder[3].startswith(OWN_GROUPS)]
    return _check(f"programs writing on {WORK}", "none", in_words(held) or "none", not held)


def _held_in(folder):
    """What is wrong with a folder that must hold nothing, without a name of what is in it; None if it is empty or not there."""
    try:
        mode = at(folder).lstat().st_mode
        if stat.S_ISLNK(mode):
            return "is a link"
        if not stat.S_ISDIR(mode):
            return "is not a folder"
        with os.scandir(at(folder)) as entries:
            return "holds something" if any(entries) else None
    except FileNotFoundError:
        return None
    except OSError as error:
        return f"cannot be read: {error.strerror}"


def not_empty(folders):
    """The folders that must hold nothing on the machine's own disk and do, or may, in words; "" if all are right."""
    return "; ".join(f"{folder} {wrong}" for folder, wrong in ((folder, _held_in(folder)) for folder in folders) if wrong)


def _must_be_empty(folders):
    """The look at the folders that the settings name with EMPTY; none if they name none."""
    if not folders:
        return []
    wrong = not_empty(folders)
    return [_check("folders that must be empty", "empty, or not there", wrong or "empty, or not there", not wrong)]


def look(code, settings, machine, network_may_be_open):
    """All that must be so before this drive is opened."""
    return [_system_disk(machine), _memory(), _network(network_may_be_open), _command_log(), _work_disk(machine), _before(code), _drive(code), _jobs(settings.card), _writers(),
            *_must_be_empty(settings.empty)]


def _no_drive_before():
    last = opened_before()
    return _check("private drives since the start", "none", "none" if last is None else f"{last}: restart the machine first", last is None)


def look_for_backup(main, backup, machine, network_may_be_open, settings):
    """All that must be so before a backup drive is brought up to date from its main drive."""
    return [_system_disk(machine), _memory(), _network(network_may_be_open), _command_log(), _no_drive_before(), _drive(main), _drive(backup), _jobs(settings.card), _writers()]
