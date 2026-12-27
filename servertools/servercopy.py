"""server-copy: copy files and folders to and from a server, from the Mac. A temporary tool.

put copies local files or folders into a folder on the server; get copies files or folders on the server into a
folder here; rm removes a project's own files on the server; by tar over the ssh and settings after-job and
server-card use. It replaces nothing without --replace and checks afterwards that every file arrived whole. It never
starts or stops a server. PLAN.md, "server-copy, temporary", says what it does.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath

from servertools import (
    copyagain,
    copyhome,
    copyput,
    copyremove,
    servercardlink,
    servers,
)
from servertools.copybase import SAME_NAME, Refused, check_first, of_one_name, unreachable
from servertools.copyprogress import ProgressTracker

DIRECTIONS = ("put", "get", "home", "ls", "rm")
EXIT_CODES = """exit codes:
  0    copied, and every file checked at both ends; or listed; or removed
  2    bad arguments
  150  the settings file is missing or wrong, or names several servers and --server names none
  151  the server is refused: not in the settings file, or not in known_hosts
  152  the server's key cannot be read
  153  the server cannot be reached (it may be stopped), or the connection was lost and five copies did not get
       through, or it was not back within half an hour
  154  a name to be copied is already in the folder copied into, and --replace was not given
  155  a path to copy or remove is missing, or is not a file or a folder; the folder to list is not a folder
  156  tar failed, here or on the server
  157  the copy is not complete: a file is missing or of another size at the far end; or get --remove: the copy is whole, but
       something there is new or changed since, and nothing was removed
  158  rm: not this project's to remove (outside its folders in [owners SERVER], the folder itself,
       or a link leading out)
  159  rm: a removal failed part way (the message says what was removed)
  160  home: there is no rsync on this Mac (/usr/bin/rsync)
  161  home: the copy is not complete (rsync exit 23 or 24): run it again to carry on
  162  home: rsync failed in another way (the message gives its words)
  223  get, home and ls: a private drive is open on the server, or was since its last start, or that cannot be told:
       nothing is brought to the Mac beside one; put, rm and get --remove too: it would be done on the drive"""


def build_parser():
    parser = argparse.ArgumentParser(
        prog="server-copy",
        allow_abbrev=False,
        usage="server-copy [--settings FILE] [--server NAME] [--dry-run] [--replace] put LOCAL... SERVER_FOLDER\n"
              "       server-copy [--settings FILE] [--server NAME] [--dry-run] [--replace] --remove --who PROJECT "
              "get SERVER_PATH... LOCAL_FOLDER\n"
              "       server-copy [--settings FILE] [--server NAME] [--dry-run] home [--exclude PATTERN]... [--check] "
              "[--verbose] SERVER_PATH... LOCAL_FOLDER\n"
              "       server-copy [--settings FILE] [--server NAME] [--json] ls SERVER_FOLDER\n"
              "       server-copy [--settings FILE] [--server NAME] [--dry-run] --who PROJECT rm SERVER_PATH...",
        description="Copy files and folders to a server (put) or from it (get), by tar over ssh, to a server named "
                    "in the settings file and in its known_hosts. The folder copied into is made if missing. Nothing "
                    "is replaced without --replace, and every file is checked at both ends afterwards. ls lists the "
                    "files and folders directly in a server folder: size, last change (UTC) and name, one line each, "
                    "a folder's name ending /. rm removes a project's own files on the server.",
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--settings", help="the settings file (default: SERVER_TOOLS_SETTINGS, "
                                           "else servers.conf here)")
    parser.add_argument("--server", metavar="NAME",
                        help="the server (default: the only one in the settings file)")
    parser.add_argument("--dry-run", action="store_true",
                        help="make every check, the one on the server included, say what would be "
                             "copied, and copy nothing")
    parser.add_argument("--replace", action="store_true",
                        help="write over files of the same name in the folder copied into")
    parser.add_argument("--json", action="store_true",
                        help="with ls: the listing as JSON")
    parser.add_argument("--who", metavar="PROJECT",
                        help="the project whose files these are (for rm and get --remove)")
    parser.add_argument("--run-as", metavar="USER",
                        help="run every command on the server as this user, through sudo -n (put, get, ls and rm)")
    parser.add_argument("--remove", action="store_true",
                        help="with get: remove the copied paths from the server after a successful copy")
    parser.add_argument("--exclude", action="append", default=[], metavar="PATTERN",
                        help="with home: leave out files and folders matching this (rsync's pattern); again for more")
    parser.add_argument("--check", action="store_true",
                        help="with home: compare every file's sum, not only its size and time (slow on large files)")
    parser.add_argument("--verbose", action="store_true",
                        help="with home: name each file that came, a line each")
    parser.add_argument("direction", metavar="put|get|home|ls|rm")
    parser.add_argument("paths", nargs="*", metavar="PATH",
                        help="the files or folders to copy, then the folder to copy them into; for ls, the "
                             "server folder; for rm, the server paths to remove")
    return parser


def _check_run_as(args):
    if args.run_as is None:
        return
    if args.direction == "home":
        raise Refused("server-copy: --run-as is for put, get, ls and rm", 2)
    problem = servers.run_as_problem(args.run_as)
    if problem is not None:
        raise Refused(f"server-copy: --run-as {args.run_as}: {problem}", 2)


def _check_common(args):
    if args.remove and args.direction != "get":
        raise Refused("server-copy: --remove is for get", 2)
    if args.direction != "home":
        if args.exclude:
            raise Refused("server-copy: --exclude is for home", 2)
        if args.check:
            raise Refused("server-copy: --check is for home", 2)
        if args.verbose:
            raise Refused("server-copy: --verbose is for home", 2)
    else:
        if args.replace:
            raise Refused("server-copy: --replace is for put and get", 2)
        if args.who:
            raise Refused("server-copy: --who is for rm and get --remove", 2)


def _check_rm(args):
    if not args.who:
        raise Refused("server-copy: rm needs --who PROJECT, the project whose files these are", 2)
    if not args.paths:
        raise Refused("server-copy: rm needs at least one server path to remove", 2)
    if args.replace:
        raise Refused("server-copy: --replace is for put and get", 2)
    if args.json:
        raise Refused("server-copy: --json is for ls", 2)


def _check_ls(args):
    if args.who:
        raise Refused("server-copy: --who is for rm and get --remove", 2)
    if len(args.paths) != 1:
        raise Refused("server-copy: ls needs one server folder", 2)
    if args.replace:
        raise Refused("server-copy: --replace is for put and get", 2)
    if args.dry_run:
        raise Refused("server-copy: --dry-run is for put, get, home and rm", 2)


def _check_copy(args):
    if args.direction == "get" and args.remove:
        if not args.who:
            raise Refused("server-copy: get --remove needs --who PROJECT, the project whose files these are", 2)
    elif args.who:
        raise Refused("server-copy: --who is for rm and get --remove", 2)
    if args.json:
        raise Refused("server-copy: --json is for ls", 2)
    if len(args.paths) < 2:
        raise Refused(f"server-copy: {args.direction} needs at least one path to copy and then the "
                      "folder to copy into", 2)
    same = of_one_name(args.paths[:-1])
    if same:
        raise Refused(f"server-copy: {same[0]} and {same[1]} {SAME_NAME}: copy them into two folders, in two commands", 2)


def check_arguments(args):
    """Refuse a direction or a list of paths that cannot be a copy."""
    _check_run_as(args)
    if args.direction not in DIRECTIONS:
        raise Refused(f"server-copy: '{args.direction}' is not put, get, home, ls or rm", 2)
    _check_common(args)
    if args.direction == "rm":
        _check_rm(args)
    elif args.direction == "ls":
        _check_ls(args)
    else:
        _check_copy(args)


def server_for(args):
    """The settings, the server's name and the server, checked (L1); no connection yet."""
    path = servers.settings_path(args.settings)
    try:
        settings = servers.read_settings(path, "server-copy")
        name = servers.pick_server(settings, args.server, "server-copy", Refused, 150)
        lenient = (args.direction == "get" and not args.remove) or args.direction == "home"
        need_all = not lenient
        server = servers.check_server(settings, name, "server-copy", need_all=need_all)
        if lenient:
            for key in servers.missing_lines(server):
                print(f"server-copy: {path}: [server {name}] has no {key} line (not needed to copy files home): "
                      "add one", file=sys.stderr)
        return settings, name, dict(server, name=name, run_as=args.run_as)
    except servers.ServerError as error:
        raise Refused(error.message, error.code + 30) from None


# Run on the server by its python3, with one JSON argument: what to look at. Prints its answer as JSON:
# kinds (is each path a file or folder), exists (which names are in a folder), files (each file under some names
# in a folder, with its size).
LOOK = """import json, os, sys

def walk_stats(path):
    total_size = 0
    file_count = 0
    max_time = -1.0
    for root, dirs, files in os.walk(path, followlinks=False):
        for f in files:
            fp = os.path.join(root, f)
            try:
                st = os.lstat(fp)
            except OSError:
                continue
            if not os.path.islink(fp) and os.path.isfile(fp):
                total_size += st.st_size
                file_count += 1
            if st.st_mtime > max_time:
                max_time = st.st_mtime
        for d in dirs:
            dp = os.path.join(root, d)
            try:
                st = os.lstat(dp)
            except OSError:
                continue
            if st.st_mtime > max_time:
                max_time = st.st_mtime
    return total_size, file_count, max_time

ask = json.loads(sys.argv[1])
if ask["op"] == "kinds":
    answer = [os.path.isfile(p) or os.path.isdir(p) for p in ask["paths"]]
elif ask["op"] == "exists":
    answer = [n for n in ask["names"] if os.path.lexists(os.path.join(ask["folder"], n))]
elif ask["op"] == "ls":
    folder = ask["folder"]
    if not os.path.isdir(folder):
        answer = {"error": True}
    else:
        items = []
        for entry in os.listdir(folder):
            full = os.path.join(folder, entry)
            try:
                if os.path.isfile(full):
                    stat = os.stat(full)
                    items.append([entry, "file", stat.st_size, 0, int(stat.st_mtime)])
                elif os.path.isdir(full):
                    is_link = os.path.islink(full)
                    target_stat = os.stat(full)
                    if is_link:
                        size, count, mtime = 0, 0, target_stat.st_mtime
                    else:
                        size, count, max_walk = walk_stats(full)
                        own_mtime = target_stat.st_mtime
                        mtime = max(own_mtime, max_walk) if max_walk >= 0 else own_mtime
                    items.append([entry, "folder", size, count, int(mtime)])
            except OSError:
                pass
        items.sort(key=lambda x: x[0])
        answer = items
else:
    answer = []
    for name in ask["names"]:
        top = os.path.join(ask["root"], name)
        tops = [top] if os.path.isfile(top) else [
            os.path.join(d, f) for d, _, fs in os.walk(top) for f in fs]
        for p in tops:
            if os.path.isfile(p):
                st = os.stat(p)
                answer.append([os.path.relpath(p, ask["root"]), st.st_size, *([st.st_mtime_ns] if ask.get("times") else [])])
print(json.dumps(answer))
"""


def format_time(seconds):
    """Format seconds since epoch as UTC ISO string with Z."""
    t = time.gmtime(seconds)
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", t)


def reach(settings, name, server):
    """Raise unreachable if the server does not answer."""
    if not servercardlink.answers(settings, server):
        raise unreachable(name)


def do_ls(args, settings, name, server):
    """List files and folders directly in the server folder."""
    folder = args.paths[0]
    result = ask_server(settings, server, {"op": "ls", "folder": folder})
    if isinstance(result, dict) and result.get("error"):
        raise Refused(f"server-copy: {folder} is not a folder on {name}", 155)

    lines = []
    objects = []
    for entry_name, kind, size, files, mtime in result:
        time_str = format_time(mtime)
        if args.json:
            obj = {"name": entry_name, "kind": kind, "size": size, "modified": time_str}
            if kind == "folder":
                obj["files"] = files
            objects.append(obj)
        else:
            suffix = "/" if kind == "folder" else ""
            lines.append(f"{size} {time_str} {entry_name}{suffix}")

    if args.json:
        print(json.dumps(objects))
    else:
        for line in lines:
            print(line)


def ask_server(settings, server, question):
    """Ask the server's python3 a question about its files; its answer, decoded."""
    command = servers.remote(["python3", "-I", "-c", LOOK, json.dumps(question)])
    done = subprocess.run(servers.ssh_argv(settings, server, command), stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, check=False)
    if done.returncode == 255:
        raise unreachable(server["name"])
    check_first(server["name"], done.returncode)
    if done.returncode:
        raise Refused(f"server-copy: the check on {server['name']} failed (python3 there: exit "
                      f"{done.returncode})", 156)
    return json.loads(done.stdout)


def refuse_existing(names, folder, where):
    """Refuse, naming them all, the names already in the folder copied into."""
    if names:
        listed = ", ".join(repr(name) for name in names)
        raise Refused(f"server-copy: already in {folder}{where}: {listed}. Nothing was copied; give "
                      "--replace to write over them.", 154)


def check_put(args, settings, name, server):
    """Before a put: every local path is here, and no name is in the server folder yet."""
    for path in args.paths[:-1]:
        if not (Path(path).is_file() or Path(path).is_dir()):
            raise Refused(f"server-copy: {path} is not here, or is not a file or folder", 155)
    if not args.replace:
        names = [Path(path).absolute().name for path in args.paths[:-1]]
        there = ask_server(settings, server, {"op": "exists", "folder": args.paths[-1], "names": names})
        refuse_existing(there, args.paths[-1], f" on {name}")


def check_get(args, settings, name, server):
    """Before a get: every server path is a file or folder there, and no name is here yet."""
    sources = args.paths[:-1]
    kinds = ask_server(settings, server, {"op": "kinds", "paths": sources})
    for path, ok in zip(sources, kinds):
        if not ok:
            raise Refused(f"server-copy: {path} is not a file or folder on {name}", 155)
    if not args.replace:
        local = Path(args.paths[-1])
        names = [PurePosixPath(path).name for path in sources]
        refuse_existing([n for n in names if os.path.lexists(local / n)], local, "")


def files_under(root, names):
    """Every file under these names in this folder, as (path relative to it, size)."""
    found = []
    for name in names:
        top = root / name
        paths = [top] if top.is_file() else sorted(p for p in top.rglob("*") if p.is_file())
        found += [(str(p.relative_to(root)), p.stat().st_size) for p in paths]
    return found


def pipe(first, second, source, name, server_side, progress):
    """Run tar | tar through server-copy, counting for the progress, one end of it ssh; refuse a lost connection or a tar
    that failed."""
    # COPYFILE_DISABLE: macOS's tar adds no ._ file of Apple metadata for each file it packs.
    env = dict(os.environ, COPYFILE_DISABLE="1")
    sender = subprocess.Popen(first, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, env=env)
    receiver = subprocess.Popen(second, stdin=subprocess.PIPE, env=env)
    try:
        while True:
            chunk = sender.stdout.read(65536)
            if not chunk:
                break
            progress.feed(chunk)
            try:
                receiver.stdin.write(chunk)
            except BrokenPipeError:   # the unpacking tar has ended: its exit code says why
                break
            progress.check()
    finally:
        sender.stdout.close()
        try:
            receiver.stdin.close()
        except BrokenPipeError:
            pass
    codes = {"first": sender.wait(), "second": receiver.wait()}
    ssh_code = codes[server_side]
    here_code = codes["second" if server_side == "first" else "first"]
    if ssh_code == 255:
        raise Refused(f"server-copy: the connection to {name} was lost while copying {source}: the "
                      "copy is not complete. Run it again with --replace once the server can be "
                      "reached.", 153)
    check_first(name, ssh_code)
    if server_side == "second" and ssh_code == copyput.REFUSED:
        raise Refused(f"server-copy: {name} refused {source}, as said above: nothing of it was copied", 156)
    if ssh_code or here_code:
        where = f"tar on {name}: exit {ssh_code}" if ssh_code else f"tar here: exit {here_code}"
        raise Refused(f"server-copy: the copy of {source} failed ({where})", 156)


def check_complete(sent, arrived, where):
    """Refuse a copy in which a file sent is missing at the far end, or of another size."""
    arrived = {path: size for path, size in arrived}
    short = [path for path, size in sent if arrived.get(path) != size]
    if short:
        count = "1 file" if len(short) == 1 else f"{len(short)} files"
        raise Refused(f"server-copy: the copy {where} is not complete: {count} missing or of another "
                      f"size: {', '.join(short[:10])}", 157)


def get(args, settings, name, server, progress, before=None):
    """Copy each path on the server into the local folder, by tar over ssh. before: a list that gets the files of each path as they were just before its copy began: (path, size, time of the last change)."""
    if before is not None:
        before.clear()          # a copy that is made again after a lost connection
    local = Path(args.paths[-1])
    sources = [PurePosixPath(path) for path in args.paths[:-1]]
    local.mkdir(parents=True, exist_ok=True)
    sent = []
    for source in sources:
        if before is not None:
            before += ask_server(settings, server, {"op": "files", "root": str(source.parent), "names": [source.name], "times": True})
        command = servers.remote(["tar", "-C", str(source.parent), "-cf", "-", "--", source.name])
        pipe(copyagain.sooner(servers.ssh_argv(settings, server, command)), ["tar", "-C", str(local), "-xf", "-"],
             source, name, "first", progress)
        sent += ask_server(settings, server, {"op": "files", "root": str(source.parent),
                                              "names": [source.name]})
    where = f"from {name} to {local}"
    check_complete(sent, files_under(local, [source.name for source in sources]), where)
    return where, sent


def put(args, settings, name, server, progress):
    """Copy each local path into the folder on the server, by tar over ssh."""
    folder = args.paths[-1]
    sources = [Path(path).absolute() for path in args.paths[:-1]]
    for source in sources:
        command = servers.remote(copyput.command(folder, source.name))
        pipe(["tar", "--no-xattrs", "-C", str(source.parent), "-cf", "-", source.name],
             copyagain.sooner(servers.ssh_argv(settings, server, command)), source, name, "second", progress)
    sent = [item for source in sources for item in files_under(source.parent, [source.name])]
    arrived = ask_server(settings, server, {"op": "files", "root": folder,
                                            "names": [source.name for source in sources]})
    where = f"to {folder} on {name}"
    check_complete(sent, arrived, where)
    return where, sent


def dry_run(args, settings, name, server):
    """Say what would be copied, and how much, and copy nothing."""
    sources = args.paths[:-1]
    if args.direction == "put":
        paths = [Path(path).absolute() for path in sources]
        sent = [item for path in paths for item in files_under(path.parent, [path.name])]
        where = f"to {args.paths[-1]} on {name}"
    else:
        sent = []
        for path in map(PurePosixPath, sources):
            sent += ask_server(settings, server, {"op": "files", "root": str(path.parent),
                                                  "names": [path.name]})
        where = f"from {name} to {args.paths[-1]}"
    count = "1 file" if len(sent) == 1 else f"{len(sent)} files"
    print(f"server-copy: would copy {', '.join(sources)} {where} ({count}, "
          f"{sum(size for _, size in sent)} bytes)")


def report(where, copied):
    """The one line said when the copy is done."""
    count = "1 file" if len(copied) == 1 else f"{len(copied)} files"
    print(f"server-copy: copied {count}, {sum(size for _, size in copied)} bytes {where}")


def bring_home(args, settings, name, server):
    """Run copyhome.home with retry logic if connection is lost."""
    def do_copy():
        copyhome.home(settings, server, name, args.paths[:-1], args.paths[-1], args.exclude, args.check,
                      args.dry_run, verbose=args.verbose)
    if args.dry_run:
        do_copy()
        return

    def ask():
        reach(settings, name, server)

    copyagain.at_start(ask, settings, server)
    copyagain.again(do_copy, settings, server)


def copy_files(args, settings, name, server, clock):
    """Check and copy files with retry logic if connection is lost; for a get that is to remove them: the files, as `get` says them in before."""
    check, copy = (check_put, put) if args.direction == "put" else (check_get, get)
    to_remove, before = args.direction == "get" and args.remove, []
    if args.dry_run:
        check(args, settings, name, server)
        dry_run(args, settings, name, server)
        return

    def ask_check():
        check(args, settings, name, server)

    copyagain.at_start(ask_check, settings, server)

    if args.direction == "put" and args.replace:
        def ask_reach():
            reach(settings, name, server)

        copyagain.at_start(ask_reach, settings, server)

    def do_copy():
        progress = ProgressTracker(clock)
        return copy(args, settings, name, server, progress, *([before] if to_remove else []))

    where, copied = copyagain.again(do_copy, settings, server)
    report(where, copied)
    return before if to_remove else None


def remove_there(args, settings, name, server, paths, came=None):
    """Remove paths on the server, waiting for it to be reachable first; came: the files that a get brought home, the only ones that may go."""
    folders = [copyremove.own_folder(server, args.who)]
    copyremove._check_paths(args.who, paths, folders, name)
    if not args.dry_run:
        def ask_reach():
            reach(settings, name, server)
        copyagain.at_start(ask_reach, settings, server)
    copyremove.remove(settings, server, args.who, paths, args.dry_run, came)


def main(argv, clock=time.monotonic, first=None, once=False):
    """Run server-copy with these arguments; returns the exit code. first: words that are run on the server before each thing done there, in the same command and in the place of the question for a private drive, which they ask too (servers.ssh_argv; not for home, whose rsync has an ssh of its own); where they do not go
    on to it, nothing more is done, and the code is servers.NOT_FIRST. once: a lost connection is the end of it, and nothing is tried again."""
    try:
        args = build_parser().parse_intermixed_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    try:
        check_arguments(args)
        settings, name, server = server_for(args)
        server["first"], server["once"] = first, once
        if args.direction == "ls":
            do_ls(args, settings, name, server)
            return 0
        if args.direction == "rm":
            remove_there(args, settings, name, server, args.paths)
            return 0
        if args.direction == "home":
            bring_home(args, settings, name, server)
            return 0

        if args.direction == "get" and args.remove:
            sources = args.paths[:-1]
            folders = [copyremove.own_folder(server, args.who)]
            copyremove._check_paths(args.who, sources, folders, name)

        came = copy_files(args, settings, name, server, clock)

        if args.direction == "get" and args.remove:
            remove_there(args, settings, name, server, args.paths[:-1], came)
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code
    return 0
