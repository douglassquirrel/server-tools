"""server-copy: copy files and folders to and from a server, from the Mac. A temporary tool.

put copies local files or folders into a folder on the server; get copies files or folders on the server into a
folder here; by tar over the ssh and settings after-job and server-card use. It replaces nothing without --replace
and checks afterwards that every file arrived whole. It never starts or stops a server. PLAN.md, "server-copy,
temporary", says what it does.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path, PurePosixPath

from servertools import servers

DIRECTIONS = ("put", "get", "ls")
EXIT_CODES = """exit codes:
  0    copied, and every file checked at both ends; or listed
  2    bad arguments
  150  the settings file is missing or wrong, or names several servers and --server names none
  151  the server is refused: not in the settings file, or not in known_hosts
  152  the server's key cannot be read
  153  the server cannot be reached (it may be stopped), or the connection was lost
  154  a name to be copied is already in the folder copied into, and --replace was not given
  155  a path to copy is missing, or is not a file or a folder; the folder to list is not a folder
  156  tar failed, here or on the server
  157  the copy is not complete: a file is missing or of another size at the far end"""


class Refused(Exception):
    """A failure of server-copy's own: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def build_parser():
    parser = argparse.ArgumentParser(
        prog="server-copy",
        usage="server-copy [--settings FILE] [--server NAME] [--dry-run] [--replace] put LOCAL... SERVER_FOLDER\n"
              "       server-copy [--settings FILE] [--server NAME] [--dry-run] [--replace] get SERVER_PATH... "
              "LOCAL_FOLDER\n"
              "       server-copy [--settings FILE] [--server NAME] [--json] ls SERVER_FOLDER",
        description="Copy files and folders to a server (put) or from it (get), by tar over ssh, to a server named "
                    "in the settings file and in its known_hosts. The folder copied into is made if missing. Nothing "
                    "is replaced without --replace, and every file is checked at both ends afterwards. ls lists the "
                    "files directly in a server folder: size, last change (UTC) and name, one line each.",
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
    parser.add_argument("direction", metavar="put|get|ls")
    parser.add_argument("paths", nargs="*", metavar="PATH",
                        help="the files or folders to copy, then the folder to copy them into; for ls, the "
                             "server folder")
    return parser


def check_arguments(args):
    """Refuse a direction or a list of paths that cannot be a copy."""
    if args.direction not in DIRECTIONS:
        raise Refused(f"server-copy: '{args.direction}' is not put, get or ls", 2)
    if args.direction == "ls":
        if len(args.paths) != 1:
            raise Refused("server-copy: ls needs one server folder", 2)
        if args.replace or args.dry_run:
            raise Refused("server-copy: --replace and --dry-run are for put and get", 2)
    else:
        if args.json:
            raise Refused("server-copy: --json is for ls", 2)
        if len(args.paths) < 2:
            raise Refused(f"server-copy: {args.direction} needs at least one path to copy and then the "
                          "folder to copy into", 2)


def choose_server(settings, name, path):
    """The server's name: the one given, or the only one in the settings file."""
    if name:
        return name
    names = sorted(settings["servers"])
    if len(names) == 1:
        return names[0]
    raise Refused("server-copy: the settings file has more than one server: name one with "
                  f"--server ({', '.join(names)})" if names else
                  f"server-copy: {path} names no server", 150)


def server_for(args):
    """The settings, the server's name and the server, checked (L1); no connection yet."""
    path = servers.settings_path(args.settings)
    try:
        settings = servers.read_settings(path, "server-copy")
        name = choose_server(settings, args.server, path)
        return settings, name, dict(servers.check_server(settings, name, "server-copy"), name=name)
    except servers.ServerError as error:
        raise Refused(error.message, error.code + 30) from None



# Run on the server by its python3, with one JSON argument: what to look at. Prints its answer as JSON:
# kinds (is each path a file or folder), exists (which names are in a folder), files (each file under some names
# in a folder, with its size).
LOOK = """import json, os, sys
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
            if os.path.isfile(full):
                stat = os.stat(full)
                items.append([entry, stat.st_size, int(stat.st_mtime)])
        items.sort(key=lambda x: x[0])
        answer = items
else:
    answer = []
    for name in ask["names"]:
        top = os.path.join(ask["root"], name)
        tops = [top] if os.path.isfile(top) else [
            os.path.join(d, f) for d, _, fs in os.walk(top) for f in fs]
        answer += [[os.path.relpath(p, ask["root"]), os.path.getsize(p)] for p in tops if os.path.isfile(p)]
print(json.dumps(answer))
"""


def format_time(seconds):
    """Format seconds since epoch as UTC ISO string with Z."""
    t = time.gmtime(seconds)
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", t)


def do_ls(args, settings, name, server):
    """List files directly in the server folder."""
    folder = args.paths[0]
    result = ask_server(settings, server, {"op": "ls", "folder": folder})
    if isinstance(result, dict) and result.get("error"):
        raise Refused(f"server-copy: {folder} is not a folder on {name}", 155)

    lines = []
    objects = []
    for entry_name, size, mtime in result:
        time_str = format_time(mtime)
        if args.json:
            objects.append({"name": entry_name, "size": size, "modified": time_str})
        else:
            lines.append(f"{size} {time_str} {entry_name}")

    if args.json:
        print(json.dumps(objects))
    else:
        for line in lines:
            print(line)


def unreachable(name):
    return Refused(f"server-copy: cannot reach server {name} (ssh exit 255): it may be stopped, or "
                   "this network not let in. server-copy never starts a server.", 153)


def ask_server(settings, server, question):
    """Ask the server's python3 a question about its files; its answer, decoded."""
    command = servers.remote(["python3", "-c", LOOK, json.dumps(question)])
    done = subprocess.run(servers.ssh_argv(settings, server, command), stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, check=False)
    if done.returncode == 255:
        raise unreachable(server["name"])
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
    if ssh_code or here_code:
        where = f"tar on {name}: exit {ssh_code}" if ssh_code else f"tar here: exit {here_code}"
        raise Refused(f"server-copy: the copy of {source} failed ({where})", 156)


class TarCount:
    """Counts regular files and their bytes in a tar stream fed in chunks."""

    def __init__(self):
        self.files = 0
        self.bytes = 0
        self._partial_header = b""
        self._state = "header" # header, data, padding
        self._entry_type = None
        self._data_remaining = 0
        self._padding_remaining = 0
        self._pending_size = None
        self._pax_data = []
        self._is_pax = False

    def feed(self, chunk):
        """Feed a chunk of the tar stream."""
        data = self._partial_header + chunk
        self._partial_header = b""
        pos = 0
        n = len(data)

        while pos < n:
            if self._state == "header":
                if n - pos < 512:
                    self._partial_header = data[pos:]
                    return
                block = data[pos:pos+512]
                pos += 512
                self._process_header(block)

            elif self._state == "data":
                take = min(n - pos, self._data_remaining)
                chunk_data = data[pos:pos+take]
                pos += take
                self._consume_data(chunk_data)

            elif self._state == "padding":
                take = min(n - pos, self._padding_remaining)
                pos += take
                self._padding_remaining -= take
                if self._padding_remaining <= 0:
                    self._finish_entry()

    def _process_header(self, block):
        if block == b"\0" * 512:
            return

        size_val = self._parse_size(block[124:136])
        type_flag = block[156:157]

        self._entry_type = type_flag
        self._data_remaining = size_val
        self._padding_remaining = (512 - (size_val % 512)) % 512

        if type_flag == b'x':
            self._is_pax = True
            self._pax_data = []
            self._state = "data"
        elif type_flag == b'g':
            self._is_pax = False   # a global header: its records are not read
            self._state = "data"
        elif type_flag in (b'L', b'K'):
            self._is_pax = False
            self._state = "data"
        elif type_flag in (b'0', b'\0', b'7'):
            self._is_pax = False
            if self._pending_size is not None:
                self._data_remaining = self._pending_size
                self._padding_remaining = (512 - (self._data_remaining % 512)) % 512
                self._pending_size = None

            if self._data_remaining == 0:
                self.files += 1
                self._state = "header"
            else:
                self._state = "data"
        else:
            self._is_pax = False
            self._pending_size = None
            self._state = "data"

    def _consume_data(self, chunk_data):
        count = len(chunk_data)
        self._data_remaining -= count

        if self._entry_type in (b'0', b'\0', b'7'):
            self.bytes += count
            if self._data_remaining <= 0:
                self.files += 1
                self._state = "padding"
                return
        elif self._is_pax:
            self._pax_data.append(chunk_data)
            if self._data_remaining <= 0:
                self._parse_pax_records(b"".join(self._pax_data))
                self._state = "padding"
                return
        else:
            if self._data_remaining <= 0:
                self._state = "padding"
                return

    def _finish_entry(self):
        self._state = "header"

    def _parse_size(self, field):
        if field[0] & 0x80:
            return int.from_bytes(field[1:], byteorder='big')
        val_str = field.strip(b'\0').strip().decode('ascii', errors='ignore')
        if not val_str:
            return 0
        try:
            return int(val_str, 8)
        except ValueError:
            return 0

    def _parse_pax_records(self, data):
        """Take the size= of a pax header's records, `LENGTH key=value\\n`, LENGTH counting bytes."""
        while data:
            length_text, space, _ = data.partition(b" ")
            if not space or not length_text.isdigit() or not 0 < int(length_text) <= len(data):
                return   # not a record: stop, rather than guess
            record, data = data[:int(length_text)], data[int(length_text):]
            key, _, value = record[len(length_text) + 1:].partition(b"=")
            if key == b"size" and value.rstrip(b"\n").isdigit():
                self._pending_size = int(value.rstrip(b"\n"))


def check_complete(sent, arrived, where):
    """Refuse a copy in which a file sent is missing at the far end, or of another size."""
    arrived = {path: size for path, size in arrived}
    short = [path for path, size in sent if arrived.get(path) != size]
    if short:
        count = "1 file" if len(short) == 1 else f"{len(short)} files"
        raise Refused(f"server-copy: the copy {where} is not complete: {count} missing or of another "
                      f"size: {', '.join(short[:10])}", 157)


def get(args, settings, name, server, progress):
    """Copy each path on the server into the local folder, by tar over ssh."""
    local = Path(args.paths[-1])
    sources = [PurePosixPath(path) for path in args.paths[:-1]]
    local.mkdir(parents=True, exist_ok=True)
    sent = []
    for source in sources:
        command = servers.remote(["tar", "-C", str(source.parent), "-cf", "-", source.name])
        pipe(servers.ssh_argv(settings, server, command), ["tar", "-C", str(local), "-xf", "-"],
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
        command = (servers.remote(["mkdir", "-p", "--", folder]) + " && "
                   + servers.remote(["tar", "-C", folder, "-xf", "-"]))
        pipe(["tar", "--no-xattrs", "-C", str(source.parent), "-cf", "-", source.name],
             servers.ssh_argv(settings, server, command), source, name, "second", progress)
    sent = [item for source in sources for item in files_under(source.parent, [source.name])]
    arrived = ask_server(settings, server, {"op": "files", "root": folder,
                                            "names": [source.name for source in sources]})
    where = f"to {folder} on {name}"
    check_complete(sent, arrived, where)
    return where, sent


class ProgressTracker:
    """Tracks progress and prints lines based on clock."""
    def __init__(self, clock):
        self.clock = clock
        self.count = TarCount()
        self.last_time = clock()

    def feed(self, chunk):
        self.count.feed(chunk)

    def check(self):
        now = self.clock()
        if now - self.last_time >= 1.0:
            msg = f"server-copy: {self.count.files} {'file' if self.count.files == 1 else 'files'}, {self.count.bytes} bytes so far"
            print(msg, file=sys.stderr, flush=True)
            self.last_time = now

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


def main(argv, clock=time.monotonic):
    """Run server-copy with these arguments; returns the exit code."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    try:
        check_arguments(args)
        settings, name, server = server_for(args)
        if args.direction == "ls":
            do_ls(args, settings, name, server)
            return 0

        check, copy = (check_put, put) if args.direction == "put" else (check_get, get)
        check(args, settings, name, server)
        if args.dry_run:
            dry_run(args, settings, name, server)
        else:
            progress = ProgressTracker(clock)
            report(*copy(args, settings, name, server, progress))
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code
    return 0
