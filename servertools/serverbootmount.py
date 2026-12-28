"""server-boot mount: a memory disk (a tmpfs systemd mount unit) made at each start of the machine, before the programs that write in it.

`server-boot --here mount add|remove|list|status`. The machine's folders are taken from `serverbootbase.ROOT` each time, so the tests can put them
elsewhere."""
import functools
import grp
import json
import os
import pwd
import re
import shlex
import sys

from servertools import cleanroomlock, serverbootbase

PREFIX = "# server-boot mount "


def _fail(verb, path, words, code):
    """Say a failure; gives its exit code back."""
    print(f"server-boot: mount {verb}: {path}: {words}", file=sys.stderr)
    return code


def _say(verb, path, words):
    """Say a line of what was done."""
    print(f"server-boot: mount {verb}: {path}: {words}")


def _verb(verb):
    """Make a verb of a function: what it raises as _Failed is said, with its exit code."""
    def decorate(work):
        @functools.wraps(work)
        def run(*args, **kwargs):
            try:
                return work(*args, **kwargs)
            except serverbootbase._Failed as failed:
                path = args[0] if args else kwargs.get("path", "")
                return _fail(verb, path, failed.words, failed.code)
        return run
    return decorate


def _unit_name(path):
    """The unit's name from the path."""
    name = path[len("/run/"):] if path.startswith("/run/") else ""
    return f"run-{name}.mount"


def _unit_path(name):
    """The unit's file path."""
    return serverbootbase.ROOT / serverbootbase.UNITS / name


def _parse_meta(unit_file):
    """What the first line of the unit's file keeps; a _Failed if the file is not as we wrote it."""
    wrong = serverbootbase._Failed(f"{serverbootbase._shown(unit_file)} is not as server-boot wrote it: remove it and add it again")
    try:
        first = unit_file.read_text(encoding="utf-8").partition("\n")[0]
        meta = json.loads(first[len(PREFIX):]) if first.startswith(PREFIX) else None
    except (OSError, ValueError):
        raise wrong from None
    if not isinstance(meta, dict) or not {"path", "size", "mode", "owner"} <= set(meta):
        raise wrong
    return meta


def _show_unit(unit):
    """What systemd says of a unit, as a dict."""
    fields = {}
    out = serverbootbase._called("show", unit, "-p", "ActiveState,SubState,UnitFileState")
    for line in out.splitlines():
        key, equals, value = line.partition("=")
        if equals:
            fields[key] = value
    return fields


def _check_root():
    """Refuse when not root."""
    if os.geteuid() != 0:
        raise serverbootbase._refused("it needs root: run it with sudo in front")


def _check_layered():
    """Refuse while the system disk is read-only."""
    serverbootbase._check_layered()


def _validate_path(path):
    """Check path format."""
    if not re.fullmatch(r"/run/[a-z0-9_]+", path):
        raise serverbootbase._refused(f"path '{path}' is not /run/NAME, where NAME is a-z, 0-9 and _")


def _validate_size(size):
    """Check size format."""
    if not re.fullmatch(r"\d+[KMG]", size):
        raise serverbootbase._refused(f"size '{size}' is not a whole number and K, M or G, like 4G")


def _validate_mode(mode):
    """Check mode format."""
    if not re.fullmatch(r"[0-7]{4}", mode):
        raise serverbootbase._refused(f"mode '{mode}' is not four octal digits, like 0700")


def _get_user(owner):
    """Get user info; refuse if not found."""
    try:
        return pwd.getpwnam(owner)
    except KeyError:
        raise serverbootbase._refused(f"there is no user {owner} on this machine") from None


def _get_group(group):
    """Get group info; refuse if not found."""
    try:
        return grp.getgrnam(group)
    except KeyError:
        raise serverbootbase._refused(f"there is no group {group} on this machine") from None


def _mem_total_kb():
    """Read MemTotal from /proc/meminfo."""
    path = serverbootbase.ROOT / "proc/meminfo"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        raise serverbootbase._refused("/proc/meminfo cannot be read, so the size cannot be checked")
    for line in text.splitlines():
        if line.startswith("MemTotal:"):
            parts = line.split()
            if len(parts) >= 2:
                try:
                    return int(parts[1])
                except ValueError:
                    pass
    raise serverbootbase._refused("/proc/meminfo cannot be read, so the size cannot be checked")


def _check_size_limit(size, total_kb):
    """Check size against half memory."""
    units = {"K": 1, "M": 1024, "G": 1024 * 1024}
    num = int(size[:-1])
    unit = size[-1]
    size_kb = num * units[unit]
    half_kb = total_kb // 2
    if size_kb > half_kb:
        def fmt_kb(kb):
            g = kb // (1024 * 1024)
            if kb % (1024 * 1024) == 0:
                return f"{g}G"
            m = kb // 1024
            return f"{m}M"
        mem_str = fmt_kb(total_kb)
        half_str = fmt_kb(half_kb)
        raise serverbootbase._refused(f"a memory disk of {size} is more than half of this machine's memory ({mem_str}): give {half_str} or less")


def _check_mounted(path):
    """Check if something is mounted at path."""
    mounts_path = serverbootbase.ROOT / "proc/mounts"
    try:
        text = mounts_path.read_text(encoding="utf-8")
    except OSError:
        return
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == path:
            raise serverbootbase._refused(f"something else is mounted at {path} already")


def _check_place(path):
    """Refuse cleanroom's own folder, there or not, and any place that something of the machine's has: a disk of another account's over it would hide it, and give that account what root or a service writes there."""
    if path == cleanroomlock.FOLDER:
        raise serverbootbase._refused("it is cleanroom's own folder, where its marks and its lock lie: give another name")
    if os.path.lexists(serverbootbase.ROOT / path.lstrip("/")):
        raise serverbootbase._refused("it is there already, and is no memory disk of server-boot's: a program of the machine may need it as it is: give another name; "
                                      f"if it is only left over from a memory disk, take it away first: sudo rmdir {path}")


def _unit_text(path, size, mode, owner, uid, gid, group=None):
    """Generate unit content."""
    meta = {"path": path, "size": size, "mode": mode, "owner": owner}
    if group:
        meta["group"] = group
    lines = [
        f"{PREFIX}{json.dumps(meta)}",
        "# Written by server-tools' server-boot mount add: take it away with server-boot mount remove.",
        "[Unit]",
        f"Description=server-boot: memory disk {path}",
        "",
        "[Mount]",
        "What=tmpfs",
        f"Where={path}",
        "Type=tmpfs",
        f"Options=size={size},mode={mode},uid={uid},gid={gid},nosuid,nodev",
        "",
        "[Install]",
        "WantedBy=local-fs.target",
        ""
    ]
    return "\n".join(lines)


def _check_add(path, size, mode, owner, group=None):
    """Check all refusals for add before writing; returns user info, group info and unit file path."""
    _check_root()
    _check_layered()
    _validate_path(path)
    _validate_size(size)
    _validate_mode(mode)
    user_info = _get_user(owner)
    group_info = _get_group(group) if group else None
    total_kb = _mem_total_kb()
    _check_size_limit(size, total_kb)
    unit_name = _unit_name(path)
    unit_file = _unit_path(unit_name)
    if unit_file.exists():
        raise serverbootbase._refused(f"it is there already: {serverbootbase._line('mount', 'remove', '--path', path)} first")
    _check_mounted(path)
    _check_place(path)
    return user_info, group_info, unit_name, unit_file


@_verb("add")
def add(path, size, mode, owner, dry_run, group=None):
    """Add a memory disk."""
    user_info, group_info, unit_name, unit_file = _check_add(path, size, mode, owner, group)
    gid = group_info.gr_gid if group_info else user_info.pw_gid
    text = _unit_text(path, size, mode, owner, user_info.pw_uid, gid, group)
    if dry_run:
        _say("add", path, f"would write {serverbootbase._shown(unit_file)}:")
        print(text, end="")
        _say("add", path, "--dry-run: nothing was changed")
        return 0
    try:
        unit_file.write_text(text, encoding="utf-8")
    except OSError as error:
        raise serverbootbase._Failed(f"{serverbootbase._shown(unit_file)} cannot be written: {error.strerror}; nothing was changed") from None
    try:
        serverbootbase._called("daemon-reload")
        serverbootbase._called("enable", "--now", unit_name)
    except serverbootbase._Failed as failed:
        serverbootbase._quiet("disable", "--now", unit_name)
        unit_file.unlink(missing_ok=True)
        serverbootbase._quiet("daemon-reload")
        left = _take_folder_away(path)          # it was not there before (_check_place), and the next add would be refused for it
        what_is_left = f"but the folder {path} was made and could not be taken away: {left}" if left else "so nothing is changed"
        raise serverbootbase._Failed(f"{failed.words}; the unit was taken back, {what_is_left}") from None
    group_part = f"group {group}, " if group else ""
    _say("add", path, f"wrote {serverbootbase._shown(unit_file)}: a memory disk of {size}, mode {mode}, owner {owner}, {group_part}made at each start")
    _say("add", path, "mounted now: what is written in it is gone when the machine stops, or when mount remove runs")
    return 0


def _take_folder_away(path):
    """Take away the folder that systemd made for the mount, and leaves; why it is still there, in the system's words, or None."""
    try:
        os.rmdir(serverbootbase.ROOT / path.lstrip("/"))
    except FileNotFoundError:
        return None
    except OSError as error:
        return error.strerror
    return None


def _find_needing_mounts(path):
    """Find service units that need this mount; raises _refused if any found."""
    units_dir = serverbootbase.ROOT / serverbootbase.UNITS
    for sf in sorted(units_dir.glob("server-boot-*.service")):
        try:
            text = sf.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            if line.startswith("RequiresMountsFor="):
                parts = line[len("RequiresMountsFor="):].split()
                if path in parts:
                    who, _, name = sf.name[len("server-boot-"):-len(".service")].partition(".")
                    raise serverbootbase._refused(f"{who}/{name} needs it: {serverbootbase._line('remove', '--who', who, '--name', name)} first")


@_verb("remove")
def remove(path, dry_run):
    """Remove a memory disk."""
    _check_root()
    _check_layered()
    unit_name = _unit_name(path)
    unit_file = _unit_path(unit_name)
    if not unit_file.exists():
        raise serverbootbase._Failed(f"there is no such memory disk: {serverbootbase._line('mount', 'list')} says what there is", 249)
    _find_needing_mounts(path)
    if dry_run:
        _say("remove", path, f"would take away {serverbootbase._shown(unit_file)}: it would be unmounted, and what is in it would be gone")
        _say("remove", path, "--dry-run: nothing was changed")
        return 0
    try:
        serverbootbase._called("disable", "--now", unit_name)
    except serverbootbase._Failed as failed:
        who = f"Who uses it: sudo fuser -vm {shlex.quote(path)}"
        try:
            serverbootbase._called("enable", unit_name)          # systemd turned this off before it found that the disk is in use
        except serverbootbase._Failed:
            raise serverbootbase._Failed(f"{failed.words}; it is still there, but it may not be made at the next start any more: sudo systemctl enable {unit_name}. {who}") from None
        raise serverbootbase._Failed(f"{failed.words}; nothing was taken away. {who}") from None
    try:
        unit_file.unlink()
    except OSError as error:
        raise serverbootbase._Failed(f"{serverbootbase._shown(unit_file)} cannot be taken away: {error.strerror}; nothing was taken away") from None
    serverbootbase._quiet("daemon-reload")
    serverbootbase._quiet("reset-failed", unit_name)
    _take_folder_away(path)          # one with something in it stays
    _say("remove", path, f"took away {serverbootbase._shown(unit_file)}: it is unmounted, and what was in it is gone, and it is made no more at a start")
    return 0


def _list_one_disk(unit_file):
    """Say one memory disk's line, or why it cannot be told; the exit code."""
    try:
        meta = _parse_meta(unit_file)
        fields = _show_unit(unit_file.name)
    except serverbootbase._Failed as failed:
        return _fail("list", "/" + unit_file.stem.replace("-", "/", 1), failed.words, failed.code)
    active_state = fields.get("ActiveState", "")
    status_word = "mounted" if active_state == "active" else f"NOT mounted (systemd says {active_state})"
    _say("list", meta["path"], f"{status_word}, {meta['size']}, mode {meta['mode']}, owner {meta['owner']}")
    return 0


def list_all():
    """List all memory disks; 0 only if each could be asked about."""
    units_dir = serverbootbase.ROOT / serverbootbase.UNITS
    files = sorted(units_dir.glob("run-*.mount"))
    found = []
    for f in files:
        try:
            first_line = f.read_text(encoding="utf-8").partition("\n")[0]
            if first_line.startswith(PREFIX):
                found.append(f)
        except OSError:
            continue
    if not found:
        print("server-boot: mount list: no memory disk is added")
        return 0
    return max([_list_one_disk(f) for f in found])


@_verb("status")
def status(path):
    """Show status of a memory disk."""
    unit_name = _unit_name(path)
    unit_file = _unit_path(unit_name)
    if not unit_file.exists():
        raise serverbootbase._Failed(f"there is no such memory disk: {serverbootbase._line('mount', 'list')} says what there is", 249)
    meta = _parse_meta(unit_file)
    try:
        fields = _show_unit(unit_name)
    except serverbootbase._Failed as failed:
        raise serverbootbase._Failed(failed.words) from None
    active_state = fields.get("ActiveState", "")
    enabled = fields.get("UnitFileState", "") == "enabled"
    if active_state == "active":
        line1 = f"mounted, {meta['size']}, mode {meta['mode']}, owner {meta['owner']}"
    else:
        line1 = f"NOT mounted (systemd says {active_state}): systemctl status {unit_name} says why"
    _say("status", path, line1)
    if enabled:
        _say("status", path, "made at each start of the machine")
    else:
        state = fields.get("UnitFileState", "")
        _say("status", path, f"NOT made at each start of the machine (systemd says {state}): remove it and add it again")
    return 0 if active_state == "active" and enabled else 250


