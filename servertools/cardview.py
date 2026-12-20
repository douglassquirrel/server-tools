"""card-view: a live page of the card's queue on a server, served on this Mac only while it runs.

Each look is one ssh connection to the server, reading only: card's status, the server's up time, and the processes
using the card. The page is served on 127.0.0.1 with a token, as podium's is (rule L3). PLAN.md, "card-view", says what
it does; the page's HTML is in cardviewpage.py."""
import argparse
import errno
import hmac
import http.server
import json
import os
import secrets
import shlex
import shutil
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path

from servertools import servers
from servertools.cardviewpage import page, view_html

MARK = "@@card-view@@"
LLAMA_MARK = "@@llama-swap@@"
HERE = "this machine"
CARD_PROGRAM = Path(__file__).resolve().parent.parent / "card"   # the card beside this program, for --here


def remote_command(server):
    """The one command for the server's shell that a look runs: card's status (and its exit code), the up time, with
    a processes line the processes using the card and their command lines, and with a llama_swap line what that
    command prints (llama-swap's /running), after a mark of its own. It reads only."""
    parts = [servers.remote(server["card"] + ["status", "--json"]), f'echo "{MARK} $?"', "cat /proc/uptime",
             f"echo {MARK}"]
    if server.get("processes"):
        parts += [f"found=$({servers.remote(server['processes'])})", 'printf "%s\\n" "$found"', f"echo {MARK}",
                  'for pid in $(printf "%s\\n" "$found" | cut -d, -f1); do ps -o pid=,args= -p "$pid"; done']
    if server.get("llama_swap"):
        parts += [f"echo {LLAMA_MARK}", servers.remote(server["llama_swap"])]
    return "; ".join(parts)


def split_llama(stdout):
    """(what the server printed before the llama-swap mark, what the llama-swap command printed or None if there was
    no mark: the settings have no llama_swap line)."""
    lines = stdout.splitlines()
    if LLAMA_MARK not in lines:
        return stdout, None
    at = lines.index(LLAMA_MARK)
    return "\n".join(lines[:at]) + "\n", "\n".join(lines[at + 1:])


def loading_of(text):
    """The models llama-swap's /running names, as [(model, state)]; False if the text is not an answer of that form."""
    try:
        found = json.loads(text)
    except ValueError:
        return False
    running = found.get("running") if isinstance(found, dict) else None
    if not isinstance(running, list):
        return False
    models = []
    for entry in running:
        if not (isinstance(entry, dict) and isinstance(entry.get("model"), str) and isinstance(entry.get("state"), str)):
            return False
        models.append((entry["model"], entry["state"]))
    return models


def sections_of(stdout):
    """The answer's parts between the marks, and the codes written after each mark."""
    sections, codes = [[]], []
    for line in stdout.splitlines():
        if line.startswith(MARK):
            codes.append(line[len(MARK):].strip())
            sections.append([])
        else:
            sections[-1].append(line)
    return sections, codes


def read_answer(stdout, stderr):
    """One look's facts from what the server printed: card's status, the up time, the processes using the card, and
    (only when the settings have a llama_swap line) look["loading"]: [(model, state)], or False if it did not answer."""
    look = {"reachable": True, "problem": None, "status": None, "uptime": None, "processes": []}
    stdout, llama = split_llama(stdout)
    sections, codes = sections_of(stdout)
    if not codes:
        look["problem"] = "the server's answer was cut short"
        return look
    said = next((line.strip() for line in stderr.splitlines() if line.strip()), "")
    if codes[0] != "0":
        look["problem"] = f"card status failed (exit {codes[0]})" + (f": {said}" if said else "")
    else:
        try:
            look["status"] = json.loads("\n".join(sections[0]))
        except ValueError:
            look["problem"] = "card status --json did not print JSON: is the server's card up to date?"
    look["uptime"] = up_time(sections[1] if len(sections) > 1 else [])
    commands = command_lines(sections[3] if len(sections) > 3 else [])
    for line in sections[2] if len(sections) > 2 else []:
        pid, comma, memory = line.partition(",")
        if comma and pid.strip().isdigit():
            look["processes"].append({"pid": int(pid), "memory": memory.strip(), "command": commands.get(int(pid))})
    if llama is not None:
        look["loading"] = loading_of(llama)
    return look


def up_time(lines):
    """Seconds since the server started, from /proc/uptime's line; None if it said nothing readable."""
    try:
        return float(lines[0].split()[0])
    except (IndexError, ValueError):
        return None


def command_lines(lines):
    """ps's lines, by process number."""
    found = {}
    for line in lines:
        pid, _, command = line.strip().partition(" ")
        if pid.isdigit():
            found[int(pid)] = command.strip()
    return found


LOOK_SECONDS = 60
CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
OWN_CODES = {120: 160, 121: 161, 122: 162}
EXIT_CODES = """card-view serves on 127.0.0.1 only, only while this command runs, and every address needs the
token in the link it prints. It reads only: on the server, card status --json, /proc/uptime, and with
a processes line in the server's section of the settings file (a command printing each process's
number, a comma and its memory on the card, such as nvidia-smi
--query-compute-apps=pid,used_memory --format=csv,noheader), those processes' command lines, and
with a llama_swap line (a command printing llama-swap's /running, such as
curl -s -m 3 http://127.0.0.1:8090/running) which models llama-swap is loading or has ready.

With --here, card-view runs on the server itself (this machine): it looks at the card program beside it
in the folder --dir names (or CARD_DIR), with no ssh and no settings file, and --processes and
--llama-swap give the two commands as the settings file's lines would. It is still on 127.0.0.1 with
a token, still read only; from another machine reach it through an ssh tunnel.

exit codes:
  0    stopped with Ctrl-C
  2    bad arguments
  160  the settings file is missing or wrong, names no card for the server, or names several
       servers and --server names none; with --here, the card program beside card-view is missing
  161  the server is refused: not in the settings file, or not in known_hosts
  162  the server's key cannot be read
  164  it could not serve on 127.0.0.1 at the port"""


class Refused(Exception):
    """A failure of card-view's own, before it serves: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def unreachable(why):
    return {"reachable": False, "problem": why, "status": None, "uptime": None, "processes": []}


class Panel:
    """What the page shows: one look at the server each time it is asked, one look at a time."""

    def __init__(self, settings, name, server, clock, run=subprocess.run, path=None, every=30, here=False):
        self.settings, self.name, self.server, self.clock, self.run = settings, name, server, clock, run
        self.path, self.every, self.here = path, every, here
        self.lock = threading.Lock()
        self.last_seen = self.down_since = None
        self.seen = {}   # (model, state) -> when this Panel first saw llama-swap say it, as long as it goes on

    def reread(self):
        """The settings file read afresh (the server's address changes at each start); None, or what is wrong."""
        try:
            settings = servers.read_settings(self.path, "card-view")
            server = servers.check_server(settings, self.name, "card-view")
        except servers.ServerError as error:
            return error.message
        if server["card"] is None:
            return f"card-view: server {self.name} has no card in {self.path} now."
        self.settings, self.server = settings, server
        return None

    def look(self):
        """One look: the settings read again, then a single ssh call that reads only (here: the same command, in sh on
        this machine)."""
        if self.path is not None:
            wrong = self.reread()
            if wrong:
                return {"settings": wrong}
        if self.here:
            argv = ["sh", "-c", remote_command(self.server)]
        else:
            argv = servers.ssh_argv(self.settings, self.server, remote_command(self.server))
        try:
            done = self.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                            timeout=LOOK_SECONDS, check=False)
        except subprocess.TimeoutExpired:
            return unreachable(f"the server did not answer within {LOOK_SECONDS} seconds")
        if done.returncode == 255 and not self.here:
            said = [line for line in done.stderr.splitlines() if line.strip()]
            return unreachable(said[-1] if said else "ssh failed (exit 255)")
        return read_answer(done.stdout, done.stderr)

    def view(self):
        with self.lock:
            look = self.look()
            now = self.clock()
            if look.get("reachable"):
                self.last_seen, self.down_since = now, None
            elif "reachable" in look and self.down_since is None:
                self.down_since = now
            if isinstance(look.get("loading"), list):
                self.seen = {key: self.seen.get(key, now) for key in look["loading"]}
                look["loading_seen"] = dict(self.seen)
            return view_html(look, self.name, self.server["address"], now, self.last_seen, self.down_since,
                             self.every)


def respond(method, target, token, panel, every):
    """(status, content type, body) for one request. Nothing is answered without the token."""
    parts = urllib.parse.urlsplit(target)
    given = urllib.parse.parse_qs(parts.query, keep_blank_values=True).get("t", [])
    if len(given) != 1 or not hmac.compare_digest(given[0].encode("utf-8"), token.encode("utf-8")):
        return 403, "text/plain", "card-view: this address needs the token: open the link card-view printed\n"
    if method not in ("GET", "HEAD"):
        return 405, "text/plain", "card-view: this address answers GET and nothing else\n"
    if parts.path == "/":
        return 200, "text/html", page(panel.view(), panel.name, every)
    if parts.path == "/view":
        return 200, "text/html", panel.view()
    return 404, "text/plain", "card-view: there is nothing at this address\n"


def handler_for(token, panel, every):
    """The request handler: every method goes through respond, and nothing is logged to the terminal."""
    class Handler(http.server.BaseHTTPRequestHandler):
        server_version = "card-view"
        sys_version = ""
        timeout = 90

        def reply(self):
            code, kind, body = respond(self.command, self.path, token, panel, every)
            data = body.encode("utf-8")
            self.send_response(code)
            for name, value in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(data))),
                                ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                                ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", CSP)):
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = do_OPTIONS = do_PATCH = reply

        def log_message(self, format, *args):
            pass

    return Handler


class Server(http.server.ThreadingHTTPServer):
    """One thread per request, so a browser's idle connection cannot hold the page up."""
    daemon_threads = True

    def handle_error(self, request, client_address):
        """A connection the browser dropped is nothing to tell the terminal about."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refused(f"card-view: {message} (card-view --help shows the form)", 2)


def build_parser():
    parser = Parser(prog="card-view", description="A live page of the card's queue on a server: what runs, what "
                    "waits, who holds the card, its memory and what ended lately, served on this Mac while this "
                    "command runs.", epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--settings", help="the settings file (default: SERVER_TOOLS_SETTINGS, else servers.conf "
                                           "here)")
    parser.add_argument("--server", metavar="NAME", help="the server (default: the only one in the settings file)")
    parser.add_argument("--port", default="8418", help="the port to serve on (default 8418; 0 for any free one); "
                                                       "if it is in use, a free one is used instead")
    parser.add_argument("--no-open", action="store_true", help="do not open the page in the browser")
    parser.add_argument("--every", default="30", metavar="SECONDS",
                        help="how often the page looks again (default 30, at least 10)")
    parser.add_argument("--here", action="store_true",
                        help="run on the server itself: look at card on this machine, with no ssh and no settings "
                             "file (needs --dir; reads only; the page is still on 127.0.0.1 with a token)")
    parser.add_argument("--dir", metavar="DIR", help="with --here: the folder holding card.conf and card's state "
                                                     "(default: CARD_DIR)")
    parser.add_argument("--processes", metavar="COMMAND", help="with --here: the command printing each process using "
                                                               "the card, as the settings file's processes line")
    parser.add_argument("--llama-swap", metavar="COMMAND", help="with --here: the command printing llama-swap's "
                                                                "/running, as the settings file's llama_swap line")
    return parser


FORM = "(card-view --help shows the form)"


def command_words(args, flag, name):
    """The words of a command given with --here, split as a shell would and never run by one; None if not given."""
    value = getattr(args, name)
    if not value:
        return None
    try:
        return shlex.split(value)
    except ValueError as error:
        raise Refused(f'card-view: {flag} "{value}" cannot be split into words: {error} {FORM}', 2) from None


def arguments(argv):
    """The parsed arguments, the port and the seconds between looks checked."""
    args = build_parser().parse_args(argv)
    if not (args.every.isdigit() and int(args.every) >= 10):
        raise Refused("card-view: --every must be a whole number of seconds, 10 or more", 2)
    if not (args.port.isdigit() and int(args.port) <= 65535):
        raise Refused("card-view: --port must be a number from 0 to 65535", 2)
    args.every, args.port = int(args.every), int(args.port)
    if args.here:
        if args.settings or args.server:
            raise Refused("card-view: --here reads no settings file and names no server: leave out --settings and "
                          f"--server {FORM}", 2)
        args.dir = args.dir or os.environ.get("CARD_DIR")
        if not args.dir:
            raise Refused("card-view: --here needs --dir DIR (the folder holding card.conf), or CARD_DIR set to it "
                          f"{FORM}", 2)
        args.processes = command_words(args, "--processes", "processes")
        args.llama_swap = command_words(args, "--llama-swap", "llama_swap")
    elif args.dir or args.processes or args.llama_swap:
        raise Refused("card-view: --dir, --processes and --llama-swap are for --here: add --here, or name the server "
                      f"in the settings file {FORM}", 2)
    return args


def here_server(args):
    """The server card-view looks at with --here: the card beside this program, on this machine."""
    return {"address": HERE, "card": [str(CARD_PROGRAM), "--dir", args.dir], "processes": args.processes or None,
            "llama_swap": args.llama_swap or None}


def server_for(args):
    """The settings, the server's name and the server, checked as server-card checks them (L1); nothing connects."""
    path = servers.settings_path(args.settings)
    try:
        settings = servers.read_settings(path, "card-view")
        names = sorted(settings["servers"])
        name = args.server or (names[0] if len(names) == 1 else None)
        if name is None:
            raise Refused("card-view: the settings file has more than one server: name one with --server "
                          f"({', '.join(names)})" if names else f"card-view: {path} names no server", 160)
        server = servers.check_server(settings, name, "card-view")
    except servers.ServerError as error:
        raise Refused(error.message, OWN_CODES[error.code]) from None
    if server["card"] is None:
        raise Refused(f"card-view: server {name} has no card in {path}: add a line card = THE CARD COMMAND ON THE "
                      "SERVER", 160)
    return settings, name, server


def listen(port, handler, make_server):
    """(server, the port asked for if it was in use and another was taken). 127.0.0.1 only."""
    try:
        return make_server(("127.0.0.1", port), handler), None
    except OSError as why:
        if why.errno != errno.EADDRINUSE or port == 0:
            raise Refused(f"card-view: could not start serving on 127.0.0.1 port {port} ({why.strerror})",
                          164) from None
    return make_server(("127.0.0.1", 0), handler), port


def open_in_browser(link, err):
    """Open the page with macOS's open. If that fails the page is still served: say so and carry on."""
    try:
        done = subprocess.run(["open", link], capture_output=True, text=True, check=False)
        why = None if done.returncode == 0 else (done.stderr or done.stdout).strip() or f"exit {done.returncode}"
    except OSError as failed:
        why = failed.strerror
    if why:
        err.write(f"card-view: the page could not be opened in the browser ({why}); open the link above yourself\n")


def main(argv, out, err, token=None, serve=None, clock=None, make_server=Server):
    """Run card-view; return its exit code. token, serve (what runs the server until it is stopped), clock and
    make_server are for tests to supply."""
    if argv[:1] in (["-h"], ["--help"]):
        out.write(build_parser().format_help())
        return 0
    try:
        args = arguments(argv)
        if args.here:
            if not CARD_PROGRAM.is_file():
                raise Refused(f"card-view: --here: there is no card program at {CARD_PROGRAM}", 160)
            settings, name, server, path = None, HERE, here_server(args), None
        else:
            settings, name, server = server_for(args)
            path = servers.settings_path(args.settings)
        token = token or secrets.token_urlsafe(32)
        panel = Panel(settings, name, server, clock or time.time, path=path, every=args.every, here=args.here)
        serving, busy = listen(args.port, handler_for(token, panel, args.every), make_server)
    except Refused as refused:
        err.write(refused.message + "\n")
        return refused.code
    try:
        port = serving.server_address[1]
        if busy is not None:
            out.write(f"Port {busy} is in use: using {port} instead.\n")
        link = f"http://127.0.0.1:{port}/?t={urllib.parse.quote(token, safe='')}"
        out.write(f"card-view is serving {name}'s card at {link}\n"
                  "It runs only while this command runs: stop it with Ctrl-C.\n")
        out.flush()
        if not args.no_open and not (args.here and shutil.which("open") is None):   # a server has no browser
            open_in_browser(link, err)
        try:
            (serve or (lambda running: running.serve_forever()))(serving)
        except KeyboardInterrupt:
            pass
        out.write("card-view stopped.\n")
    finally:
        serving.server_close()
    return 0
