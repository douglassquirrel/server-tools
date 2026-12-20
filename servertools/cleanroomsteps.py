"""The steps by which cleanroom opens and closes a private drive: the programs, the logs, the disks and the marks. PLAN.md, Settled 183."""
import shutil
import subprocess
import time
from pathlib import PurePosixPath

from servertools import cardload, serverreadonly
from servertools.cardbase import CardError
from servertools.cardservices import get_services_list
from servertools.cardstate import Folder, looking
from servertools.cleanroomchecks import AUDIT, WORK, at, is_active
from servertools.serverreadonly import Failed

AUDIT_CONF = "/etc/audit/auditd.conf"
JOURNAL_CONF = "/etc/systemd/journald.conf.d/zz-cleanroom.conf"   # read after log-folders' own, so it wins
JOURNAL_TEXT = "# cleanroom: the journal stays in memory until the next start.\n[Journal]\nStorage=volatile\n"
UNITS = "/etc/systemd/system"
OUTPUT_TEXT = "# cleanroom: what this program says goes to the private drive until the next start.\n[Service]\nStandardOutput=append:{}\n"
MARKS = "/run/miao"
CLIENT = f"{MARKS}/client"
PROGRAMS = f"{MARKS}/programs"       # the units that ran when a drive was first opened since the start, for the next opening


def run(*argv):
    """Run a program; a Failed with what it said if it fails. The machine's own paths are given as they are."""
    serverreadonly.run(*argv)


def write(path, text):
    """Write a file of the machine, with its folder."""
    try:
        at(path).parent.mkdir(parents=True, exist_ok=True)
        at(path).write_text(text, encoding="utf-8")
    except OSError as error:
        raise Failed(f"{path} cannot be written: {error.strerror}") from None


def unlock(device, code):
    """Have cryptsetup ask for the passphrase at the terminal and unlock the drive: whether it did. The passphrase is never ours."""
    try:
        return subprocess.run(["cryptsetup", "open", device, code], check=False).returncode == 0
    except OSError as error:
        raise Failed(f"cryptsetup: {error.strerror}") from None


def lock(code):
    run("cryptsetup", "close", code)


def mount(code, place, options="nosuid,nodev"):
    at(place).mkdir(parents=True, exist_ok=True)
    run("mount", "-o", options, f"/dev/mapper/{code}", str(at(place)))


def umount(place):
    """Unmount, never by force."""
    run("umount", str(at(place)))


def remount(place, how):
    """Make a mounted drive read-only ("ro") or writable ("rw")."""
    run("mount", "-o", f"remount,{how}", str(at(place)))


def make_work(how):
    """Make /data/work read-only ("ro"), or writable ("rw")."""
    run("mount", "-o", f"remount,{how}", str(at(WORK)))


def own_folder(code, place):
    """Make cleanroom's own folder on the drive, if this is its first time; whether it is. A Failed if the drive says that it is another."""
    folder = at(place) / "cleanroom"
    try:
        said = (folder / "code").read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        folder.mkdir(exist_ok=True)
        folder.chmod(0o700)
        (folder / "code").write_text(f"{code}\n", encoding="utf-8")
        return True
    if said != code:
        raise Failed(f"this drive says that it is {said}, not {code}")
    return False


# The programs of server-boot, and card's services

def program_name(unit):
    """in-house-tools/page, of server-boot-in-house-tools.page.service."""
    return unit[len("server-boot-"):-len(".service")].replace(".", "/", 1)


def running_programs():
    """The units of server-boot's programs that run."""
    return [unit for unit in sorted(path.name for path in at(UNITS).glob("server-boot-*.service")) if is_active(unit)]


def programs_before():
    """The units that ran when a drive was opened before, since the start, and are there still."""
    try:
        return [unit for unit in at(PROGRAMS).read_text(encoding="utf-8").split() if at(f"{UNITS}/{unit}").exists()]
    except OSError:
        return []


def stop_programs(units):
    if units:
        run("systemctl", "stop", *units)


def output_to(units, folder):
    """Have what the programs say go to a folder of the drive."""
    at(folder).mkdir(parents=True, exist_ok=True)
    for unit in units:
        write(f"{UNITS}/{unit}.d/90-cleanroom.conf", OUTPUT_TEXT.format(f"{folder}/{unit[len('server-boot-'):-len('.service')]}.log"))
    run("systemctl", "daemon-reload")


def stop_services(card, stopped):
    """Stop every service that card has loaded, and put the name of each in stopped as it stops."""
    try:
        folder = Folder(at(card))
        usable, _, wrong = get_services_list(folder)
        if wrong:
            raise wrong
        loaded = looking(folder, time.time()).get("loaded", {})
        for service in usable:
            if cardload.is_loaded(service["name"], loaded, service):
                cardload.stop_service(service)
                with folder.changing(time.time()) as state:
                    state.setdefault("loaded", {}).pop(service["name"], None)
                stopped.append(service["name"])
    except CardError as error:
        raise Failed(error.message[len("card: "):]) from None


# The logs

def read_audit_conf():
    try:
        return at(AUDIT_CONF).read_text(encoding="utf-8")
    except OSError as error:
        raise Failed(f"{AUDIT_CONF} cannot be read: {error.strerror}") from None


def put_audit_conf(text):
    """Write auditd's settings and have it start anew with them; a Failed if it does not run then."""
    write(AUDIT_CONF, text)
    run("systemctl", "restart", AUDIT)
    if not is_active(AUDIT):
        raise Failed("auditd does not run after its log was moved")


def log_to(folder):
    """Have the command log kept in a folder, from now on."""
    try:
        at(folder).mkdir(parents=True, exist_ok=True)
        at(folder).chmod(0o750)
    except OSError as error:
        raise Failed(f"{folder} cannot be made: {error.strerror}") from None
    lines, wanted = read_audit_conf().splitlines(), f"log_file = {folder}/audit.log"
    found = [number for number, line in enumerate(lines) if line.partition("=")[0].strip() == "log_file"]
    for number in found:
        lines[number] = wanted
    put_audit_conf("\n".join(lines if found else [*lines, wanted]) + "\n")


def journal_in_memory():
    write(JOURNAL_CONF, JOURNAL_TEXT)
    run("systemctl", "restart", "systemd-journald")


def journal_as_before():
    at(JOURNAL_CONF).unlink(missing_ok=True)
    run("systemctl", "restart", "systemd-journald")


# The folders that programs write in

def put_in_place(folder, place):
    """Mount the drive's own folder over one of /data/work's, made as that one is if the drive has none yet."""
    own = f"{place}/cleanroom/work/{PurePosixPath(folder).relative_to(WORK)}"
    try:
        if not at(own).is_dir():
            at(own).mkdir(parents=True)
            _as(at(folder), at(own))
    except OSError as error:
        raise Failed(f"{own} cannot be made: {error.strerror}") from None
    run("mount", "--bind", str(at(own)), str(at(folder)))


def bring_card_conf(card, place):
    """Put the machine's card.conf on the drive: the settings are the machine's, not a session's."""
    own = at(f"{place}/cleanroom/work/{PurePosixPath(card).relative_to(WORK)}")
    try:
        own.mkdir(parents=True, exist_ok=True)
        _as(at(card), own)
        shutil.copyfile(at(card) / "card.conf", own / "card.conf")
        _as(at(card) / "card.conf", own / "card.conf")
    except OSError as error:
        raise Failed(f"card.conf cannot be brought to the drive: {error.strerror}") from None


def _as(one, other):
    """Give other the owner and the rights of one."""
    held = one.stat()
    shutil.chown(other, held.st_uid, held.st_gid)
    other.chmod(held.st_mode & 0o7777)
