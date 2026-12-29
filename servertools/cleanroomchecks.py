"""What must be so before cleanroom opens a private drive, each looked at and judged; reads only. PLAN.md, Settled 183."""
import json
import os
import posixpath
import pwd
import re
import shlex
import stat
import subprocess
from collections import namedtuple

from servertools import (
    cardapart,
    leakcheck,
    plainfile,
    serverlog,
    servernotraces,
    serverreadonly,
    typed,
)
from servertools.cardbase import format_name_list
from servertools.cardhold import going_on
from servertools.drivemarks import CLOSING, OPENED, WORK
from servertools.serverplace import last_line
from servertools.serverreadonly import Failed
from servertools.serverreport import Check

SETTINGS = "/etc/cleanroom.conf"
NO_CARD = f"no CARD line of {SETTINGS} names card's folder"
AUDIT = "auditd"
NO_COMMAND_LOG = f"auditd does not run: sudo systemctl restart auditd starts it, and systemctl status auditd says why it ended; {serverlog.NEVER_SET_UP}"
LOWER = "/run/cleanroom-lower"          # the machine's own /data/work, bound read-only, while a drive's layer lies over it
CODE = re.compile(r"[a-z][0-9]{2,3}")
BESIDE = "work that goes on beside the card's queue"
# What cleanroom moves or stops itself before the disk is made read-only: the command log, the journal and the programs of server-boot.
BOOT_GROUPS = "/system.slice/server-boot-"
OWN_GROUPS = ("/system.slice/auditd.service", "/system.slice/systemd-journald.service", BOOT_GROUPS)
# The message bus of an account, which systemd starts in its home and keeps for as long as the account lingers: seen on a real server, where that home is on the work disk. It copies nothing.
BUS = re.compile(r"^/user\.slice/user-\d+\.slice/user@(\d+)\.service/session\.slice/dbus\.service$")
SHELLS = ("bash", "dash", "fish", "ksh", "rbash", "sh", "zsh")          # /etc/shells names tmux and screen too
LEAVES = "somebody's shell leaves it with cd /"

# card's folder, or None; every folder programs must write in, card's first; the folders that must hold nothing on the machine's own disk; the pages that must not run
Settings = namedtuple("Settings", "card folders empty pages", defaults=((), ()))
Page = namedtuple("Page", "file words unit", defaults=(None,))      # the file with its process number, and words that its command line holds; or the unit of a program of server-boot's
UNIT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*/[A-Za-z0-9][A-Za-z0-9_-]*")          # WHO/NAME
FIRST, NONE_STARTED, LAST = "before anything is stopped", "before, and open will start nothing again", "after all was stopped"      # when it is looked whether a page runs
Drive = namedtuple("Drive", "device kind words")


def at(path):
    """Where a path of the machine is."""
    return serverreadonly.ROOT / path.lstrip("/")


def place_of(code):
    """Where a drive is mounted: one's own (i01, i02) or a client's."""
    return "/mnt/identity" if code.startswith("i") else f"/mnt/client/{code}"


def _page(value):
    """A page as the settings name it: WHO/NAME, a program of server-boot's, or a file's whole path, there or not, then words; a Failed if it is neither."""
    if UNIT_NAME.fullmatch(value):
        return Page(None, [], f"server-boot-{value.replace('/', '.')}.service")
    file, *words = value.split() or [""]
    if not file.startswith("/") or file == "/" or posixpath.normpath(file) != file:
        raise Failed(f"{file} is not a whole path")
    return Page(file, words)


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


def _card_folder(value):
    """Card's folder; a Failed if it is not directly in /data/work: the drive's layer has the folders on the way to it made anew, root's, and the account could write nothing beside its queue in a session."""
    folder = _folder(value)
    parent = posixpath.dirname(folder)
    if parent != WORK:
        raise Failed(f"{folder} is not directly in {WORK}: in a session {parent} would be root's, and nobody else could write in it: give card a folder such as {WORK}/card-queue")
    return folder


def _setting(key, value):
    """What a line of the settings names; a Failed if it cannot be that."""
    return {"PAGE": _page, "EMPTY": _under_work, "CARD": _card_folder, "FOLDER": _folder}[key](value)


def read_settings():
    """The card's folder (CARD), the folders that must hold nothing on the machine's own disk (EMPTY), the files with the process number of a page that must not run (PAGE) and the folders of older files (FOLDER, not used any more); a Failed that names a wrong line."""
    try:
        text = at(SETTINGS).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise Failed(f"there is no {SETTINGS}: it names the card's folder (CARD=/data/work/card-queue, say)") from None
    except (OSError, UnicodeDecodeError) as error:
        raise Failed(f"{SETTINGS} cannot be read: {getattr(error, 'strerror', None) or 'it is not text'}") from None
    card, folders, empty, pages = None, [], [], []
    for number, line in enumerate(map(str.strip, text.splitlines()), 1):
        if not line or line.startswith("#"):
            continue
        key, equals, value = (part.strip() for part in line.partition("="))
        if not equals:
            raise Failed(f"{SETTINGS}: line {number}: not KEY=value: '{line}'")
        if key not in ("CARD", "EMPTY", "FOLDER", "PAGE"):
            raise Failed(f"{SETTINGS}: line {number}: '{key}' is no setting: the settings are CARD, EMPTY, FOLDER and PAGE")
        try:
            folder = _setting(key, value)
        except Failed as failed:
            raise Failed(f"{SETTINGS}: line {number}: {key}: {failed}") from None
        if key in ("EMPTY", "PAGE"):
            (empty if key == "EMPTY" else pages).append(folder)
            continue
        for other in filter(None, [card, *folders]):
            if f"{folder}/".startswith(f"{other}/") or other.startswith(f"{folder}/"):
                inner, outer = (folder, other) if len(folder) >= len(other) else (other, folder)
                raise Failed(f"{SETTINGS}: line {number}: {key}: {inner} is in {outer}, which is named already")
        if key == "CARD":
            card = folder
        else:
            folders.append(folder)
    return Settings(card, ([card] if card else []) + folders, tuple(empty), tuple(pages))


def check_card_services(settings):
    """Refuse a SERVICES= in the card's card.conf that a session would not hold: in a session the card's own folder is a new one, so a relative path, or one inside it, points at nothing there."""
    if not settings.card:
        return
    try:
        text = cardapart.conf_of(settings.card)[0].decode("utf-8")
    except (Failed, UnicodeDecodeError):
        return                               # the look at card's jobs says it
    for line in map(str.strip, text.splitlines()):
        key, equals, value = (part.strip() for part in line.partition("="))
        if line.startswith("#") or not equals or key != "SERVICES":
            continue
        path = value.strip("\"'")
        if not path.startswith("/") or posixpath.normpath(path) == settings.card or f"{posixpath.normpath(path)}/".startswith(f"{settings.card}/"):
            raise Failed(f"{settings.card}/card.conf: SERVICES={value}: give a whole path of a folder outside {settings.card}: "
                         "in a session the card's own folder is a new one, so a relative path, or one inside it, points at nothing there")


def only_unlocked(machine):
    """The codes of the private drives that are unlocked and mounted nowhere: a program that was stopped half way leaves one so."""
    mounted = {device for device, _, _, _ in machine.mounts}
    try:
        names = sorted(os.listdir(at("/dev/mapper")))
    except OSError:
        return []
    return [name for name in names if CODE.fullmatch(name) and f"/dev/mapper/{name}" not in mounted]


def all_open(machine):
    """Every private drive that is open, as (code, place), the place None for one that is only unlocked."""
    mounted = {}
    for device, place, _, _ in machine.mounts:
        code = device.rpartition("/")[2]
        if device.startswith("/dev/mapper/") and CODE.fullmatch(code):
            mounted.setdefault(code, place)
    return [*mounted.items(), *((code, None) for code in only_unlocked(machine))]


def open_in_words(drives):
    """These drives, in words: 'c07 is open at /mnt/client/c07'."""
    return "; ".join(f"{code} is open at {place}" if place else f"{code} is unlocked, though it is mounted nowhere" for code, place in drives)


SINCE_WHEN = " since ?"          # after the code of a drive that cleanroom did not open: nobody knows since when it was open, and the mark's own time is no word on it


def opened_marks():
    """The lines of the mark for the drives that were open since the start: a code each, with SINCE_WHEN after it or not."""
    try:
        return at(OPENED).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []


def opened_before():
    """The drives that were open since the start, in words, which are the code where it was one; None if none was. Of two not even one of them may be opened again before the restart."""
    codes = [line.removesuffix(SINCE_WHEN) for line in opened_marks() if line.strip()]
    return format_name_list(codes) if codes else None


def has_overlay(machine, place):
    """Whether the overlay on /data/work is there, with its layer on the drive mounted at place."""
    return any(where == WORK and found == "overlay" and any(option.startswith(f"upperdir={place}/") for option in options) for found, where, _, options in machine.mounts)


def _listed():
    """What lsblk lists: every disk, part of a disk and mapping, each as a dict with the disk below it as pkname. A Failed if it cannot be asked."""
    argv = ["lsblk", "-J", "-l", "-p", "-o", "PATH,TYPE,PKNAME,FSTYPE,LABEL,MODEL,SERIAL"]
    try:
        done = subprocess.run(argv, capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, check=False)      # a stick's label may be no text
    except OSError as error:
        raise Failed(f"lsblk: {error.strerror}") from None
    if done.returncode != 0:
        raise Failed(f"lsblk: {last_line(done.stderr).removeprefix('lsblk: ')}")
    try:
        return json.loads(done.stdout)["blockdevices"]
    except (ValueError, KeyError):
        raise Failed("lsblk: its answer cannot be read") from None


def find_drives(code):
    """The drives, or parts of drives, that have this code as their label."""
    return [Drive(row["path"], row["fstype"], [word for word in (row["model"], row["serial"]) if word]) for row in _listed() if row["label"] == code]


def device_of(code):
    """Where the drive with this label is, looked at just before it is used; a Failed if it is there no more."""
    found = find_drives(code)
    if not found:
        raise Failed(f"{code} is not there any more: was it pulled out?")
    return found[0].device


def is_there(code):
    """Whether the disk below an unlocked drive is still there. Its label says nothing of it: a drive that was pulled out and put back in has its label again, and lsblk lists its old mapping no more."""
    return any(row["path"] == f"/dev/mapper/{code}" and row["pkname"] for row in _listed())


def by_hand(name, places):
    """The lines that unmount what was mounted at these places, the last first, and lock the mapping of that name."""
    return "; ".join([*(f"sudo umount {shlex.quote(place)}" for place in reversed(places)), f"sudo cryptsetup close {shlex.quote(name)}"])


def opened_by_hand(machine):
    """Each private drive that is unlocked under another name than its code, in words with how to lock it; "" if there is none. cleanroom opens none so, and does not know what else was done with it."""
    rows, said = _listed(), []
    labels = {row["path"]: row["label"] or "" for row in rows}
    for row in rows:
        code, name = labels.get(row["pkname"], ""), row["path"].rpartition("/")[2]
        if row["type"] != "crypt" or not CODE.fullmatch(code) or name == code:
            continue
        places = [place for device, place, _, _ in machine.mounts if device == row["path"]]
        said.append(f"{code} is open{' at ' if places else ''}{', '.join(places)} under another name, {name}, not by cleanroom: lock it by hand ({by_hand(name, places)}), do not unplug it before, and restart the machine then: sudo reboot")
    return "; ".join(said)


def _check(looked, expected, found, well):
    return Check(looked, expected, found, "ok" if well else "not ok")


def _problems(checks):
    """What is not as it should be, in words; "" if all is."""
    return "; ".join(f"{check.looked}: {check.found}" for check in checks if check.verdict == "not ok")


def _system_disk(machine):
    if not machine.layered:
        return _check("the system disk", serverreadonly.LAYERED, "writable", False)
    found = machine.found()
    return _check("the system disk", serverreadonly.LAYERED, found, found == serverreadonly.LAYERED)


def _memory():
    wrong = _problems(servernotraces.look())
    return _check("what is in memory", "kept off the disks", wrong or "kept off the disks", not wrong)


def _network(may_be_open):
    wrong = serverreadonly.what_is_open()
    if wrong == serverreadonly.NOT_READ:
        return _check("the network", "closed", "cannot be read", False)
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
    if not is_active(AUDIT):
        return _check("the command log", "kept", NO_COMMAND_LOG, False)
    why = serverlog.why_no_rule()
    return _check("the command log", "kept", f"auditd runs, but {why}" if why else "kept", not why)


def _work_disk(machine):
    return _check(WORK, "a disk of its own", "a disk of its own" if machine.work_disk else "a folder of the system disk", machine.work_disk)


def _other_disks(machine):
    """The disks besides the work disk that programs can write on in the session, and the places that the leak check does not look at, each named only where there is one: what is written there outlives the session, temporary files and those that are deleted again too."""
    others = [place for place in machine.writable if place != WORK]
    beyond = sorted(f"{place} ({kind})" for device, place, kind, options in machine.mounts if "rw" in options and leakcheck.is_elsewhere(device, kind))
    return [*([Check("other disks that can be written", "", f"{', '.join(others)}: what a program writes there in the session stays on this machine, and the leak check at the close names it", "to note")] if others else []),
            *([Check("places that can be written and that the leak check cannot look at", "", f"{', '.join(beyond)}: what a program writes there in the session is not known at the close, which then ends with 1", "to note")] if beyond else [])]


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


def _card(card):
    """The looks at card: its jobs, and what else it knows of, which is named only where it is there. A card that is not asked is not one with no jobs."""
    looked = "the card's jobs"
    if not card:
        return [Check(looked, "", f"{NO_CARD}, so card was not asked, and none of its services is stopped: one that runs goes on beside the drive", "to note")]
    try:
        number = len(cardapart.jobs_of(card))
    except Failed as failed:
        return [_check(looked, "none", str(failed), False)]
    found = f"{number} {'runs or waits' if number == 1 else 'run or wait'}: {typed.card(card, 'status')} says which" if number else "none"
    return [_check(looked, "none", found, not number), *_besides_its_jobs(card)]


def _cut_off():
    """What a closing leaves that was cut off before the end of its leak check, named only where it is there: an opening would begin the time anew from which that check counts, and what the session before left on the machine's own disks would never be told."""
    if not at(CLOSING).exists():
        return []
    return [_check("a closing that was cut off", "none", f"its leak check is not made: {typed.line('cleanroom', 'close')} makes it", False)]


def _besides_its_jobs(card):
    """The work that goes on beside the queue (card hold), whose own programs may stand still just now; and a planned stop of the machine (card stop-after): with no job left it comes as soon as nothing else stands in its way."""
    try:
        holds, stop = cardapart.holds_of(card), cardapart.planned_stop(card)
    except Failed as failed:
        return [_check(BESIDE, "", str(failed), False)]
    held = Check(BESIDE, "", f"{going_on(holds)}: nothing of it reaches the disk of {WORK} from now until the restart: ask first", "to note")
    planned = stop and _check("a planned stop of the machine", "none", f"after job {stop[0]} ({stop[1]}): it would come in the midst of this: {typed.card(card, 'cancel-stop')} calls it off", False)
    return [*([held] if holds else []), *([planned] if stop else [])]


def _no_scope(card):
    """A note where a plain close could not tell the services that card starts from other programs (cleanroomservices.py). It is told now, as it can be mended: this card.conf is brought along at each opening. Where card cannot be asked, the look at its jobs says it."""
    try:
        names = cardapart.without_groups(card) if card else []
    except Failed:
        return []
    one = len(names) == 1
    words = (f"{format_name_list(names)} would run in no group of {'its' if one else 'their'} own, as card.conf has no SCOPE: "
             f"a plain close cannot tell {'it' if one else 'them'} from other programs then, and may end a film and leave the drive open all the same: "
             f"add the line SCOPE=user (SCOPE=yes where card runs as root) to {card}/card.conf, and once, for the account that card runs as: sudo loginctl enable-linger NAME") if names else ""
    return [Check("the card's services", "", words, "to note")] if names else []


def _read_proc(folder, name):
    try:
        return (folder / name).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def group_of(folder):
    """The control group of a program, from its folder in /proc; "" if it has ended."""
    return _read_proc(folder, "cgroup").strip().rpartition("::")[2]


def parent_of(folder):
    """The number of the program that started it, or that it was given to when that one ended; 0 if there is none, or it has ended itself."""
    found = re.search(r"^PPid:\s*(\d+)$", _read_proc(folder, "status"), re.MULTILINE)
    return int(found[1]) if found else 0


def _device(folder):
    """The number of the filesystem that a folder is on; None if it cannot be told."""
    try:
        return os.stat(folder).st_dev
    except OSError:
        return None


def _programs():
    """The folder in /proc of each program that runs, in the order of their numbers."""
    return sorted((path for path in at("/proc").iterdir() if path.name.isdigit()), key=lambda path: int(path.name))


def _leads(link, top):
    """Where a link of /proc leads, if that is top or under it; else None."""
    try:
        path = os.readlink(link)
    except OSError:
        return None                          # it has ended, or has none
    return path if path == top or path.startswith(f"{top}/") else None


def _told(folder, path):
    """A program and what it holds, as (number, name, path, control group)."""
    return int(folder.name), _read_proc(folder, "comm").strip(), path, group_of(folder)


def with_files_open(top, writing=True):
    """The programs that have a file open under a folder, a line for each file: those that may write to it, or all if writing is not asked for."""
    found = []
    for folder in _programs():
        try:
            links = sorted((folder / "fd").iterdir())
        except OSError:
            continue                         # it has ended, or its files cannot be told
        for link, path in ((link, _leads(link, top)) for link in links):
            flags = re.search(r"^flags:\s*([0-7]+)$", _read_proc(folder, f"fdinfo/{link.name}"), re.MULTILINE) if path and writing else None
            if path and (not writing or (flags and int(flags[1], 8) & 3)):
                found.append(_told(folder, path))
    return found


def standing(top):
    """The programs whose own folder is this one or under it. A copy to the Mac only reads, and stands there for as long as it goes on (drivemarks.STAND)."""
    return [_told(folder, path) for folder, path in ((folder, _leads(folder / "cwd", top)) for folder in _programs()) if path]


def _on_the_lower_disk(link):
    """Whether what a link of /proc leads to is on the machine's own disk as it lies below the drive's layer, though its path is the same: it was entered, or opened, before the layer was laid over it. By that disk's own number: whatever cannot be told, or is on anything else, is not."""
    where = _device(link)
    return where is not None and where == _device(at(LOWER))


def stands_below(holder):
    """Whether a program that stands in the work disk stands below the drive's layer."""
    return _on_the_lower_disk(at("/proc") / str(holder[0]) / "cwd")


def running_from(top):
    """The programs that were started from the drive's layer, or have a library of it mapped, wherever they stand and with no file open: a folder cannot be unmounted then. One line for each."""
    found = []
    for folder in _programs():
        areas = [line.split(maxsplit=5)[0] for line in _read_proc(folder, "maps").splitlines() if f" {top}/" in line]
        links = [folder / "exe", *(folder / "map_files" / area for area in areas)]
        path = next((path for link, path in ((link, _leads(link, top)) for link in links) if path and not _on_the_lower_disk(link)), None)
        if path:
            found.append(_told(folder, path))
    return found


def in_words(held):
    """Programs and what they hold open."""
    return "; ".join(f"{name} ({number}): {path}" for number, name, path, _ in held)


def is_a_bus(holder):
    """Whether a program is the message bus of an account, or was started by it."""
    return bool(BUS.search(holder[3]))


def way_out(holder):
    """How a program that only stands somewhere leaves it, for the end of its name; "" where it has to be ended. The bus is named by its account and its own name: by the time that the line is typed its number may be another's."""
    if holder[1] in SHELLS:
        return " (cd / leaves it)"
    if is_a_bus(holder) and holder[1].startswith("dbus-"):
        return f" (an account's message bus: sudo pkill -x -u {_account(int(BUS.search(holder[3])[1]))} {shlex.quote(holder[1])} ends it alone)"
    return ""


def _account(number):
    """An account as a command takes it: by its name, or by its number where it has none."""
    try:
        return shlex.quote(pwd.getpwuid(number).pw_name)
    except KeyError:
        return str(number)


def own_line():
    """Our own number, then those of the programs that we were begun by, one by the other (sudo, and the shell that it was typed in): each waits for us, and copies nothing meanwhile. A copy over ssh is never among them."""
    line, number = [], os.getpid()
    while number > 0 and number not in line:
        line.append(number)
        number = parent_of(at("/proc") / str(number))
    return line


def moved_by_cd(line):
    """Those of our own line that stand elsewhere once `cd /` and our line are typed anew: we ourselves, our sudo, and the shell that they were typed in, if it is one."""
    moved = set(line[:1])
    for number in line[1:]:
        name = _read_proc(at("/proc") / str(number), "comm").strip()
        if name != "sudo":
            return moved | ({number} if name in SHELLS else set())
        moved.add(number)
    return moved


def _standing_in_the_way():
    """The programs that stand in the work disk and may not while it is made read-only: all but our own line and each account's message bus."""
    ours = own_line()
    return [holder for holder in standing(WORK) if holder[0] not in ours and not is_a_bus(holder)]


def refuse_who_is_left():
    """A Failed where a program may still write on the work disk, or stands in it, once all that cleanroom stops was stopped and its mark is there."""
    writing, stand = with_files_open(WORK), _standing_in_the_way()
    if writing or stand:
        said = [in_words([holder]) for holder in writing] + [in_words([holder]) + (way_out(holder) or " (end it)") for holder in stand]
        raise Failed(f"still writing on {WORK}, or standing in it: {'; '.join(said)}")


def _stopped_later(stand):
    """Those of these programs that are the card's services, which are stopped before the look that counts."""
    from servertools import cleanroomservices  # here, as it reads /proc by this module

    others = {holder[0] for holder in cleanroomservices.none_of_cards(stand)}
    return [holder for holder in stand if holder[0] not in others]


def _may_be_cards(card):
    """What follows for who is refused though it may be a service of card's that cannot be told from others, with the way on, in words; "" if each can be told."""
    try:
        names = cardapart.without_groups(card) if card else []
    except Failed as failed:
        return f"; whether it is a service of card's cannot be told: {failed}"
    one = len(names) == 1
    return (f"; if it is {'the card' if one else 'one of the card'}'s service{'' if one else 's'} {format_name_list(names)}, which {'runs in no group of its' if one else 'run in no group of their'} own and so cannot be told from others: "
            f"{typed.card(card, 'free')} stops {'it' if one else 'them'}, and the line SCOPE=user in {card}/card.conf gives {'it' if one else 'each'} a group when it is started again") if names else ""


def _writers(card):
    """The first look at the work disk. Who only stands there is refused now, before the passphrase, but for the card's services, which may and are noted; the programs of server-boot are passed over."""
    held = [holder for holder in with_files_open(WORK) if not holder[3].startswith(OWN_GROUPS)]
    writing = {holder[0] for holder in held}
    stand = [holder for holder in _standing_in_the_way() if holder[0] not in writing and not holder[3].startswith(OWN_GROUPS)]
    found = [_check(f"programs writing on {WORK}", "none", in_words(held) or "none", not held)]
    later = _stopped_later(stand)
    others = [holder for holder in stand if holder not in later]
    if others:
        found.append(_check(f"programs standing in {WORK}", "none but those that are stopped for the drive", f"{in_words(others)}: {LEAVES}, a copy to the Mac ends by itself, and anything else has to be ended{_may_be_cards(card)}", False))
    if later:
        found.append(Check(f"programs standing in {WORK}", "", f"{in_words(later)}: nothing is opened while one stands there once the machine's own programs are stopped ({LEAVES})", "to note"))
    return found


def came_meanwhile(card):
    """A Failed's words where somebody writes or stands in the work disk by the rule of the first look, looked at once more before a drive is mounted: a copy to the Mac may have begun since the first look, before there was a mark, and would read the drive as soon as it is mounted; "" if nobody does."""
    return _problems(_writers(card))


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


def _would_start(unit):
    from servertools.cleanroomsteps import OPEN, program_name  # cleanroomsteps imports this module

    who, _, name = program_name(unit).partition("/")
    its = ("--who", who, "--name", name)
    return (f"{who}/{name} was added without --not-if-exists {OPEN}, so open would start it again beside the drive. For now: open with --pages-stopped, which starts no program of server-boot's again. "
            f"For good: {typed.line('server-setup', 'read-only', 'off', '--here')}; restart; {typed.line('server-boot', '--here', 'status', *its)} says what it was added with; "
            f"{typed.line('server-boot', '--here', 'remove', *its)}; add it again as it was and with --not-if-exists {OPEN}; {typed.line('server-setup', 'read-only', 'on', '--here')}; restart")


def _unit_is_wrong(unit, when):
    """Why a program of server-boot's that must not run beside the drive is wrong, in words; None if it is right. It is judged by its unit, whether it runs just now or not."""
    from servertools import cleanroomsteps  # it imports this module

    if when == LAST:
        return cleanroomsteps.program_name(unit) if cleanroomsteps.runs_or_will(unit) else None
    if when == NONE_STARTED or not at(f"{cleanroomsteps.UNITS}/{unit}").exists() or unit in cleanroomsteps.programs_to_leave():
        return None
    return _would_start(unit)


ENDED = ("Z", "X")          # the states of a process that has ended, and that nobody has waited for yet


def _has_ended(program):
    """Whether a process, by its folder in /proc, has ended: one that nobody has waited for is there still, with an empty command line."""
    if not program.exists():
        return True
    try:
        return (program / "stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].lstrip().startswith(ENDED)
    except (FileNotFoundError, ProcessLookupError):
        return True           # it has ended since
    except OSError:
        return False          # then its other files say what it is, or that they cannot be read


def _left_of(first):
    """What still runs of a page whose first process, with this number, has ended: the processes that have it as their group or their session, as [(number, name)]. A Failed where that cannot be told: a vLLM's engine holds what was said, and
    has a number that no file names. (The number is given to no new process while one of these is there.)"""
    left = []
    for folder in _programs():
        try:
            state, _, group, session = (folder / "stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()[:4]
        except (FileNotFoundError, ProcessLookupError):
            continue                          # it has ended since
        except OSError:
            raise Failed(f"/proc/{folder.name}/stat cannot be read") from None
        except ValueError:
            raise Failed(f"/proc/{folder.name}/stat is not as the kernel writes it") from None
        if first in (group, session) and state not in ENDED:
            left.append((folder.name, _read_proc(folder, "comm").strip()))
    return left


def _what_is_left(first, file):
    """The words for it; None if nothing of the page runs."""
    try:
        left = _left_of(first)
    except Failed as unknown:
        return f"the page of {file}: its first process ({first}) has ended, and whether something is left of it cannot be told ({unknown}): look again"
    if not left:
        return None
    names = format_name_list([f"{name} ({number})" for number, name in left])
    return f"{names}, of {file}, whose first process ({first}) has ended: end what is left of it first: sudo kill {' '.join(number for number, _ in left)}"


def _runs(page, when):
    """The page, in words, if it runs, or if that cannot be told; None if it does not, or if it is a program of server-boot's that open stops and leaves stopped."""
    from servertools import cleanroomsteps  # it imports this module

    if page.unit:
        return _unit_is_wrong(page.unit, when)
    file = page.file
    try:
        with open(plainfile.open_plain(at(file)), encoding="ascii") as held:          # whoever writes it could put a link or a pipe in its place
            number = held.read().strip()
    except FileNotFoundError:
        return None
    except OSError as error:
        return f"{file} cannot be read: {error.strerror}"
    except UnicodeDecodeError:
        number = ""
    if not number.isdigit() or int(number) == 0:
        return f"{file} holds no process number"
    program = at("/proc") / number
    if _has_ended(program):
        return _what_is_left(str(int(number)), file)
    name = f"{_read_proc(program, 'comm').strip()} ({number})"
    lacks = [word for word in page.words if word not in _read_proc(program, "cmdline")]
    if lacks:
        return f"{file} names {name}, whose command line lacks {' and '.join(lacks)}: end it if it is the page, and correct the line; if it is not, remove the file"
    group = _read_proc(program, "cgroup").strip().rpartition("::")[2]
    if group.startswith(BOOT_GROUPS):
        unit = group.split("/")[2]
        if when != LAST:
            return _unit_is_wrong(unit, when)
        if unit not in cleanroomsteps.programs_to_leave():
            return f"{name}, of {file}: {_would_start(unit)}"
    return f"{name}, of {file}: end it first"


def running_pages(pages, when):
    """The pages that must not run while a drive is open and do, or may, in words; "" if none does."""
    return "; ".join(filter(None, (_runs(page, when) for page in pages)))


def _must_not_run(pages, when):
    """The look at the pages that the settings name with PAGE; a note if they name none."""
    looked = "pages that must not run"
    if not pages:
        return Check(looked, "", f"no PAGE line of {SETTINGS} names one, so none was looked for", "to note")
    from servertools.cleanroomsteps import UNITS, program_name  # cleanroomsteps imports this module

    wrong = running_pages(pages, when)
    away = [program_name(page.unit) for page in pages if page.unit and not at(f"{UNITS}/{page.unit}").exists()]
    return _check(looked, "none", wrong or "; ".join(["none", *(f"there is no program {name} here" for name in away)]), not wrong)


def _must_be_empty(folders):
    """The look at the folders that the settings name with EMPTY; none if they name none."""
    if not folders:
        return []
    wrong = not_empty(folders)
    return [_check("folders that must be empty", "empty, or not there", wrong or "empty, or not there", not wrong)]


def look(code, settings, machine, network_may_be_open, none_started=False):
    """All that must be so before this drive is opened. none_started: open will start no program of server-boot's again."""
    return [_system_disk(machine), _memory(), _network(network_may_be_open), _command_log(), _work_disk(machine), *_other_disks(machine), _before(code), *_cut_off(), _drive(code), *_card(settings.card), *_no_scope(settings.card), *_writers(settings.card),
            *_must_be_empty(settings.empty), _must_not_run(settings.pages, NONE_STARTED if none_started else FIRST)]


def _no_drive_before():
    last = opened_before()
    return _check("private drives since the start", "none", "none" if last is None else f"{last}: restart the machine first", last is None)


def look_for_backup(main, backup, machine, network_may_be_open, settings):
    """All that must be so before a backup drive is brought up to date from its main drive."""
    return [_system_disk(machine), _memory(), _network(network_may_be_open), _command_log(), *_other_disks(machine), _no_drive_before(), *_cut_off(), _drive(main), _drive(backup), *_card(settings.card), *_writers(settings.card),
            _must_not_run(settings.pages, NONE_STARTED)]
