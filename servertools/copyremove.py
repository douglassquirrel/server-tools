"""server-copy rm: remove a project's own files and folders on a server, only inside the projects folder, never the
folder itself, nothing outside it, and nothing at all when one path fails a check. PLAN.md, "Request 04", says what
it does.
"""
import json
import os
import shlex
import subprocess

from servertools import copyput, servers
from servertools.copybase import Refused, check_first, unreachable


def own_folder(server, who):
    """The project's own folder, PROJECTS/PROJECT, or raise Refused."""
    if not servers.NAME.fullmatch(who):
        raise Refused(f"server-copy: '{who}' is not a project's name: letters, digits, '.', '_' and '-', beginning "
                      "with a letter or digit; nothing was removed", 158)
    projects = server["projects"]
    if projects is None:
        name = server["name"]
        raise Refused(f"server-copy: the settings name no projects folder for server {name}: add a line "
                      f"projects = FOLDER (such as /data/work) under [server {name}]; nothing was removed", 158)
    return projects + "/" + who

REMOVE = r'''
import json
import os
import shutil
import stat
import sys
from servertools import whoseplace

def strictly_inside(path, folder):
    return path.startswith(folder + "/")

def walk_files(root):
    count, size = 0, 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for f in filenames:
            full = os.path.join(dirpath, f)
            try:
                st = os.lstat(full)
            except OSError:
                continue
            if not os.path.islink(full) and os.path.isfile(full):
                count += 1
                size += st.st_size
    return count, size

def describe(path):
    if os.path.islink(path):
        return "a link"
    if os.path.isdir(path):
        c, s = walk_files(path)
        w = "file" if c == 1 else "files"
        return f"a folder: {c} {w}, {s} bytes"
    st = os.lstat(path)
    if stat.S_ISREG(st.st_mode):
        return f"a file: {st.st_size} bytes"
    return "a pipe" if stat.S_ISFIFO(st.st_mode) else "a socket" if stat.S_ISSOCK(st.st_mode) else "a device"

data = json.loads(sys.argv[1])
pairs = data["pairs"]
dry_run = data["dry_run"]

FOLDER = getattr(os, "O_PATH", os.O_RDONLY) | os.O_DIRECTORY | os.O_NOFOLLOW

def opened(folder):
    # each folder is opened inside the one before it, and no link is followed: what is done in it afterwards is done in that very folder, whoever puts another, or a link, in a place on the way
    here = os.open("/", FOLDER)
    for name in folder.strip("/").split("/"):
        inside = os.open(name, FOLDER, dir_fd=here)
        os.close(here)
        here = inside
    return here

for path, folder in pairs:
    if not os.path.lexists(path):
        print(json.dumps({"error": "not_found", "path": path}), flush=True)
        sys.exit(0)

worked_as = None
try:
    # whoever could put another folder, or a link, in the place of the project's says what is "inside" it: so root goes on as that account, which removes nothing that it could not remove by itself
    could = whoseplace.who_could_move(pairs[0][1]) if os.geteuid() == 0 else None
    if could is not None:
        worked_as = whoseplace.become(could)
except whoseplace.Shared as shared:
    known = not isinstance(shared, whoseplace.Nameless)
    print(json.dumps({"error": "shared", "why": shared.what + (", who could lead the way to the project's folder elsewhere: give --run-as ACCOUNT" if known else " there, then again")}), flush=True)
    sys.exit(0)

places = []
for path, folder in pairs:
    above, name = os.path.split(path.rstrip("/"))
    real_folder = os.path.realpath(folder)
    real_path = os.path.realpath(path)
    real_above = os.path.realpath(above)
    if not strictly_inside(real_path, real_folder) or not strictly_inside(real_above + "/", real_folder):
        print(json.dumps({"error": "outside_link", "path": path, "folder": folder}), flush=True)
        sys.exit(0)
    try:
        places.append((opened(real_above), name))
    except OSError as e:
        print(json.dumps({"error": "changed", "path": path, "strerror": e.strerror}), flush=True)
        sys.exit(0)

def not_there(error):
    raise error

def files_of(name):
    # as server-copy's own look lists them (servercopy.LOOK, "files"), but a folder that cannot be read is told
    if os.path.isfile(name):
        return [name]
    return [p for d, _, fs in os.walk(name, onerror=not_there) for p in (os.path.join(d, f) for f in fs) if os.path.isfile(p)]

if data.get("came"):
    # all of it is compared before any of it is removed, and in the call that removes: a job may have written since the copy was checked
    came = {path: known for path, *known in json.load(sys.stdin)}
    others = []
    for (path, folder), (place, name) in zip(pairs, places):
        try:
            os.fchdir(place)
            others += [p for p in files_of(name) if came.get(p) != [os.stat(p).st_size, os.stat(p).st_mtime_ns]]
        except OSError as e:
            print(json.dumps({"error": "not_compared", "path": path, "strerror": e.strerror}), flush=True)
            sys.exit(0)
    if others:
        print(json.dumps({"error": "not_what_came", "count": len(others), "named": sorted(others)[:10]}), flush=True)
        sys.exit(0)

removed_before = []
for i, (path, folder) in enumerate(pairs):
    place, name = places[i]
    try:
        os.fchdir(place)
        kind = describe(name)
        if dry_run:
            print(json.dumps({"done": True, "path": path, "kind": kind}), flush=True)
            continue
        if os.path.isdir(name) and not os.path.islink(name):
            shutil.rmtree(name)
        else:
            os.remove(name)
    except OSError as e:
        remaining = [p for p, _ in pairs[i:]]
        print(json.dumps({"error": "remove_failed", "path": path, "strerror": e.strerror, "as": worked_as,
                          "removed_before": removed_before, "remaining": remaining}), flush=True)
        sys.exit(0)
    print(json.dumps({"done": True, "path": path, "kind": kind}), flush=True)
    removed_before.append(path)

print(json.dumps({"done_all": True}), flush=True)
'''


def _check_paths(who, paths, folders, name):
    """Check that each path is strictly inside one of the folders (the project's own, from own_folder)."""
    folder_list = ", ".join(folders)
    pairs = []
    for path in paths:
        valid = False
        if os.path.isabs(path):
            parts = path.split("/")
            if "." not in parts and ".." not in parts:
                for folder in folders:
                    if path.startswith(folder + "/"):
                        valid = True
                        break
        if not valid:
            msg = f"server-copy: {path} is not inside {who}'s folder on {name} ({folder_list}); nothing was removed"
            raise Refused(msg, 158)
        matched_folder = next(f for f in folders if path.startswith(f + "/"))
        pairs.append((path, matched_folder))
    return pairs


def _run_ssh(settings, server, pairs, dry_run, came):
    """Run the removal script on the server via ssh. What came goes on standard input: one word of a command may be 128 KB long on Linux, and the list of a long render's frames is longer."""
    payload = {"pairs": pairs, "dry_run": dry_run, "came": came is not None}
    command = servers.remote(copyput.sent(REMOVE, json.dumps(payload)))
    argv = servers.ssh_argv(settings, server, command)
    given = {"stdin": subprocess.DEVNULL} if came is None else {"input": json.dumps(came)}
    return subprocess.run(argv, stdout=subprocess.PIPE, text=True, check=False, **given)


def _parse_output(result, name, who, dry_run):
    """Parse output from the remote script, printing done lines and raising on error."""
    lines = result.stdout.strip().splitlines()
    for line in lines:
        if not line:
            continue
        try:
            out = json.loads(line)
        except json.JSONDecodeError:
            continue

        if out.get("done"):
            path = out["path"]
            kind = out["kind"]
            verb = "would remove" if dry_run else "removed"
            print(f"server-copy: {verb} {path} on {name} ({kind})")
        if "error" in out:
            _raise_refusal(out, name, who)
    if dry_run:
        print("server-copy: nothing was removed (a dry run)")


def _raise_refusal(out, name, who):
    """Raise the Refused for an error answered by the server (moved unchanged out of _parse_output)."""
    err_type = out["error"]
    if err_type == "not_found":
        path = out["path"]
        raise Refused(f"server-copy: {path} is not on {name}; nothing was removed", 155)
    if err_type == "shared":
        raise Refused(f"server-copy: {out['why']}; nothing was removed", 158)
    if err_type == "changed":
        raise Refused(f"server-copy: a folder on the way to {out['path']} on {name} changed while it was looked at ({out['strerror']}); nothing was removed", 158)
    if err_type == "outside_link":
        path = out["path"]
        folder = out["folder"]
        raise Refused(f"server-copy: {path} on {name} leads outside {who}'s folder {folder} by a link; "
                      "nothing was removed", 158)
    if err_type == "not_compared":
        raise Refused(f"server-copy: {out['path']} on {name} could not be looked through again ({out['strerror']}); nothing was removed. What came home is whole", 157)
    if err_type == "not_what_came":
        more = out["count"] - len(out["named"])
        raise Refused(f"server-copy: not removed, as it is new on {name}, or was written again there since it was copied: {', '.join(out['named'])}{f' and {more} more' if more else ''}; nothing was removed. "
                      "What came home is whole; for the rest, get again with --replace --remove", 157)
    if err_type == "remove_failed":
        path = out["path"]
        strerror = out["strerror"]
        account = out.get("as")
        if account:
            strerror += (f"; it works as {account} there, who could change the way to {who}'s folder, and removes only what {account} may: "
                         f'look there whose it is, and where it lies: ls -ld "$(readlink -f {shlex.quote(path)})"')
        removed_before = out.get("removed_before", [])
        remaining = out.get("remaining", [])
        rb_str = ", ".join(removed_before) if removed_before else "nothing"
        nr_str = ", ".join(remaining)
        raise Refused(f"server-copy: removing {path} on {name} failed ({strerror}); removed before it: "
                      f"{rb_str}; not removed: {nr_str}", 159)


def remove(settings, server, who, paths, dry_run, came=None):
    """Remove paths belonging to who on server, checking they are inside allowed folders. came: the files that came home, as (path from the folder that its thing lies in, size, time of its last change in nanoseconds): with it nothing is removed while a file there is new, or was written again."""
    name = server["name"]
    folders = [own_folder(server, who)]

    pairs = _check_paths(who, paths, folders, name)

    result = _run_ssh(settings, server, pairs, dry_run, came)

    if result.returncode == 255:
        raise unreachable(name)
    check_first(name, result.returncode)
    if result.returncode != 0:
        raise Refused(f"server-copy: the removal on {name} failed (python3 there: exit {result.returncode})", 156)

    _parse_output(result, name, who, dry_run)
