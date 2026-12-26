"""server-copy rm: remove a project's own files and folders on a server, only inside the projects folder, never the
folder itself, nothing outside it, and nothing at all when one path fails a check. PLAN.md, "Request 04", says what
it does.
"""
import json
import os
import subprocess

from servertools import servers
from servertools.copybase import Refused, unreachable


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
import sys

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
    st = os.stat(path)
    return f"a file: {st.st_size} bytes"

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

places = []
for path, folder in pairs:
    if not os.path.lexists(path):
        print(json.dumps({"error": "not_found", "path": path}), flush=True)
        sys.exit(0)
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

removed_before = []
for i, (path, folder) in enumerate(pairs):
    place, name = places[i]
    try:
        os.fchdir(place)
        kind = describe(name)
        if dry_run:
            print(json.dumps({"done": True, "path": path, "kind": kind}), flush=True)
            continue
        if os.path.islink(name) or os.path.isfile(name):
            os.remove(name)
        elif os.path.isdir(name):
            shutil.rmtree(name)
    except OSError as e:
        remaining = [p for p, _ in pairs[i:]]
        print(json.dumps({"error": "remove_failed", "path": path, "strerror": e.strerror,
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


def _run_ssh(settings, server, pairs, dry_run):
    """Run the removal script on the server via ssh."""
    payload = {"pairs": pairs, "dry_run": dry_run}
    command = servers.remote(["python3", "-c", REMOVE, json.dumps(payload)])
    argv = servers.ssh_argv(settings, server, command)

    result = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True, check=False)

    return result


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
    if err_type == "changed":
        raise Refused(f"server-copy: a folder on the way to {out['path']} on {name} changed while it was looked at ({out['strerror']}); nothing was removed", 158)
    if err_type == "outside_link":
        path = out["path"]
        folder = out["folder"]
        raise Refused(f"server-copy: {path} on {name} leads outside {who}'s folder {folder} by a link; "
                      "nothing was removed", 158)
    if err_type == "remove_failed":
        path = out["path"]
        strerror = out["strerror"]
        removed_before = out.get("removed_before", [])
        remaining = out.get("remaining", [])
        rb_str = ", ".join(removed_before) if removed_before else "nothing"
        nr_str = ", ".join(remaining)
        raise Refused(f"server-copy: removing {path} on {name} failed ({strerror}); removed before it: "
                      f"{rb_str}; not removed: {nr_str}", 159)


def remove(settings, server, who, paths, dry_run):
    """Remove paths belonging to who on server, checking they are inside allowed folders."""
    name = server["name"]
    folders = [own_folder(server, who)]

    pairs = _check_paths(who, paths, folders, name)

    result = _run_ssh(settings, server, pairs, dry_run)

    if result.returncode == 255:
        raise unreachable(name)
    if result.returncode != 0:
        raise Refused(f"server-copy: the removal on {name} failed (python3 there: exit {result.returncode})", 156)

    _parse_output(result, name, who, dry_run)
