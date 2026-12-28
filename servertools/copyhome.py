"""server-copy home: copy files and folders home from a server with the Mac's own rsync, over the same checked ssh
every tool uses, so that a second copy brings only what changed and a cut file is finished. PLAN.md, "server-copy
home", "How it is built", 72a, says what it does.
"""

import os
import re
import shlex
import shutil
import subprocess
import tempfile

from servertools import drivemarks, servers
from servertools.copybase import Refused

RSYNC = "/usr/bin/rsync"
NOT_THERE = re.compile(r'link_stat ".*" failed: No such file or directory')   # the server's rsync, of the path that it was given


def ssh_command(folder, server):
    """Return the ssh command string for rsync -e."""
    port = server["port"]
    return (f"ssh -F /dev/null -i {folder}/key -o IdentitiesOnly=yes -o BatchMode=yes "
            f"-o StrictHostKeyChecking=yes -o UserKnownHostsFile={folder}/known_hosts "
            "-o GlobalKnownHostsFile=/dev/null -o ServerAliveInterval=30 -o ServerAliveCountMax=6 "
            f"-o ConnectTimeout=30 -p {port}")


def asking():
    """What --rsync-path names: the server's rsync, begun only where no private drive is. Quoted twice, as the Mac's rsync splits it as a shell does, and ssh joins the words again without the quotes."""
    return shlex.quote(servers.remote(drivemarks.beside_none("rsync")))


def rsync_argv(ssh, server, source, local_folder, excludes, check, dry_run):
    """Return the argument list for rsync."""
    argv = [RSYNC, "-a", "--partial", "--itemize-changes", "--stats"]
    if check:
        argv.append("-c")
    if dry_run:
        argv.append("-n")
    for pattern in excludes:
        argv.append(f"--exclude={pattern}")
    argv.extend([f"--rsync-path={asking()}", "-e", ssh])

    remote = source.rstrip("/") or "/"
    user = server["user"]
    address = server["address"]
    dest = f"{user}@{address}:{shlex.quote(remote)}"

    local = local_folder.rstrip("/") + "/"
    argv.extend([dest, local])
    return argv


def read_output(text):
    """Parse rsync stdout into came, files, bytes."""
    result = {"came": [], "files": 0, "bytes": 0}
    lines = text.splitlines()
    for line in lines:
        if line.startswith(">f"):
            parts = line.split(" ", 1)
            if len(parts) > 1:
                result["came"].append(parts[1])
        else:
            m_files = re.match(r"^Number of files: ([\d,]+)", line)
            if m_files:
                result["files"] = int(m_files.group(1).replace(",", ""))
                continue
            m_bytes = re.match(r"^Total transferred file size: ([\d,]+) (?:B|bytes)\b", line)
            if m_bytes:
                result["bytes"] = int(m_bytes.group(1).replace(",", ""))
    return result


def _check_source(source):
    if not source.startswith("/"):
        raise Refused(f"server-copy: {source} is not an absolute server path: give it from /", 2)


def _check_rsync():
    if not os.access(RSYNC, os.X_OK):
        msg = (f"server-copy: there is no rsync at {RSYNC} on this Mac: it comes with macOS;"
               " nothing was copied")
        raise Refused(msg, 160)


def _refuse_early(sources, local_folder):
    for source in sources:
        _check_source(source)
    if os.path.exists(local_folder) and not os.path.isdir(local_folder):
        raise Refused(f"server-copy: {local_folder} is not a folder", 155)
    _check_rsync()


def _last_line(stderr):
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    return lines[-1] if lines else "it said nothing"


def _judge(proc, name, source):
    code = proc.returncode
    if code == 0:
        return
    last_err = _last_line(proc.stderr)
    refusal = drivemarks.refusal(proc.stderr)
    if refusal or code == servers.NOT_FIRST:          # by the words first: another rsync may end as where a connection was lost
        raise Refused(f"server-copy: nothing of {source} is copied from {name} now: {refusal or last_err}", servers.NOT_FIRST)
    if code in (12, 255):
        msg = (f"server-copy: cannot reach server {name}, or the connection was lost (rsync exit {code}):"
               f" {last_err}; server-copy never starts a server; run it again to carry on")
        raise Refused(msg, 153)
    if code == 23 and NOT_THERE.search(proc.stderr):
        raise Refused(f"server-copy: {source} is not on {name}", 155)
    if code in (23, 24):
        msg = (f"server-copy: the copy of {source} from {name} is not complete (rsync exit {code}):"
               f" {last_err}; run it again to carry on")
        raise Refused(msg, 161)
    msg = f"server-copy: rsync failed copying {source} from {name} (exit {code}): {last_err}"
    raise Refused(msg, 162)


def size_words(size):
    """A size as a person says it, in thousands: 999 B, 61.4 KB, 20.0 MB, 1.5 GB."""
    if size < 1000:
        return f"{size} B"
    if size < 1_000_000:
        return f"{size / 1000:.1f} KB"
    if size < 1_000_000_000:
        return f"{size / 1_000_000:.1f} MB"
    return f"{size / 1_000_000_000:.1f} GB"


def counted(number, one, many):
    """A number with its word: 1 file, 2 files."""
    if number == 1:
        return f"1 {one}"
    return f"{number} {many}"


def _say(name, source, local_folder, found, dry_run, verbose=False):
    k = len(found["came"])
    f = found["files"]
    b = found["bytes"]
    remote = source.rstrip("/") or "/"

    if verbose:
        for item in found["came"]:
            if dry_run:
                print(f"server-copy: would come: {item}")
            else:
                print(f"server-copy: came: {item}")

    count_str = counted(k, "file", "files")
    total_str = counted(f, "file or folder", "files and folders")
    if dry_run:
        msg = (f"server-copy: would bring home from {name}: {count_str} of {total_str} in {remote};"
               " nothing was copied")
    else:
        msg = (f"server-copy: home from {name}: {count_str} came ({size_words(b)}) of {total_str} in {remote},"
               f" into {local_folder}")
    print(msg)


def bring(settings, server, name, source, local_folder, excludes=(), check=False, dry_run=False):
    """Copy one server path home using rsync. Returns the parsed output dict. Prints nothing."""
    _check_source(source)
    _check_rsync()

    temp_dir = tempfile.mkdtemp(prefix="server-copy-home-")
    try:
        key_path = os.path.abspath(str(server["key"]))
        known_hosts_path = os.path.abspath(str(settings["known_hosts"]))
        os.symlink(key_path, os.path.join(temp_dir, "key"))
        os.symlink(known_hosts_path, os.path.join(temp_dir, "known_hosts"))

        ssh_str = ssh_command(temp_dir, server)
        argv = rsync_argv(ssh_str, server, source, local_folder, excludes, check, dry_run)
        proc = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace", check=False)
        _judge(proc, name, source)
        return read_output(proc.stdout)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def home(settings, server, name, sources, local_folder, excludes=(), check=False, dry_run=False, verbose=False):
    """Copy files/folders home using rsync."""
    _refuse_early(sources, local_folder)
    if not dry_run:
        os.makedirs(local_folder, exist_ok=True)

    for source in sources:
        found = bring(settings, server, name, source, local_folder, excludes, check, dry_run)
        _say(name, source, local_folder, found, dry_run, verbose)
