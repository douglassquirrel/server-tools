"""card-view: a live page of the card's queue on a server, served on this Mac only while it runs.

Each look is one ssh connection to the server, reading only: card's status, the server's up time, and the processes
using the card. The page is served on 127.0.0.1 with a token, as podium's is (rule L3). PLAN.md, "card-view", says what
it does.
"""
import argparse
import errno
import hmac
import html
import http.server
import json
import re
import secrets
import subprocess
import threading
import time
import urllib.parse

from servertools import servers
from servertools.cardbase import clock_time, format_duration
from servertools.cardstate import ending_line, label
from servertools.cardstatus import job_line

MARK = "@@card-view@@"
MASKS = (
    (re.compile(r"(--(?:api[-_]key|token|password)(?:=|\s+))(\S+)", re.IGNORECASE), r"\1****"),
    (re.compile(r"\b([A-Za-z0-9_]*(?:KEY|TOKEN|PASSWORD|SECRET)=)(\S+)"), r"\1****"),
    (re.compile(r"\bhf_[A-Za-z0-9]{10,}"), "hf_****"),
)


def remote_command(server):
    """The one command for the server's shell that a look runs: card's status (and its exit code), the up time, and,
    with a processes line, the processes using the card and their command lines. It reads only."""
    parts = [servers.remote(server["card"] + ["status", "--json"]), f'echo "{MARK} $?"', "cat /proc/uptime",
             f"echo {MARK}"]
    if server.get("processes"):
        parts += [f"found=$({servers.remote(server['processes'])})", 'printf "%s\\n" "$found"', f"echo {MARK}",
                  'for pid in $(printf "%s\\n" "$found" | cut -d, -f1); do ps -o pid=,args= -p "$pid"; done']
    return "; ".join(parts)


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
    """One look's facts from what the server printed: card's status, the up time, the processes using the card."""
    look = {"reachable": True, "problem": None, "status": None, "uptime": None, "processes": []}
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


def masked(text):
    """A command line with the secrets it may carry masked: values of --api-key, --token and --password, of
    NAME= whose name ends in KEY, TOKEN, PASSWORD or SECRET, and Hugging Face tokens."""
    for pattern, replacement in MASKS:
        text = pattern.sub(replacement, text)
    return text


def shortened(text, length=100):
    """The text, cut to its start when it is longer than length."""
    return text if len(text) <= length else text[:length - 1] + "…"


def e(text):
    return html.escape(str(text), quote=True)


def command_html(text, length=100):
    """A command line for the page: masked, shortened, the whole (masked) in its title."""
    shown = masked(text)
    return f'<code title="{e(shown)}">{e(shortened(shown, length))}</code>'


def span(seconds):
    """A length of time for people: 5 min, 2 h 5 min, 1 d 2 h."""
    minutes = int(seconds // 60)
    days, hours, minutes = minutes // 1440, minutes // 60 % 24, minutes % 60
    if days:
        return f"{days} d {hours} h"
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def server_html(look, name, address, now, last_seen, down_since, every):
    """The server's line: reachable and up how long, or not reachable since when, with what that may mean."""
    head = f'<p class="server"><span class="name">{e(name)}</span> <span class="muted">{e(address)}</span> '
    if look["reachable"]:
        up = f", up {span(look['uptime'])}" if look["uptime"] is not None else ""
        return head + f'<span class="badge ok">reachable</span>{e(up)}</p>'
    seen = f"last seen at {clock_time(last_seen)}" if last_seen else "not seen since card-view started"
    return (head + f'<span class="badge alert">not reachable since {clock_time(down_since)}</span> {e(seen)}</p>'
            f'<p class="problem">{e(name)} cannot be reached: it may be stopped, or still starting (it is started '
            "and stopped by hand, and may come back at a new address, which card-view reads from the settings file). "
            f"card-view keeps looking, every {every} s, and shows the queue again as soon as the server answers.</p>"
            f'<p class="muted">What ssh said: {e(look["problem"])}</p>')


def queue_html(status):
    """The reservation, the job running, and what waits, in turn order."""
    held = status.get("reservation")
    parts = ["<h2>Now</h2><section class=\"card\">",
             row("Reserved", f"for {e(held['who'])} until {clock_time(held['until'])}" if held else "no")]
    running = status.get("running")
    if running:
        parts.append(row("Running", f"{e(label(running))} since "
                                    f"{clock_time(running['started'])}, " + command_html(job_line(running), 140),
                         "busy"))
    else:
        parts.append(row("Running", "nothing"))
    for entry in status.get("reservations_waiting", []):
        parts.append(row("Reservation waits", f"{e(entry['who'])} ({format_duration(entry['duration'])})"))
    for job in status.get("waiting", []):
        parts.append(row("Waits", f"{e(label(job))}, " + command_html(job_line(job), 140)))
    return "".join(parts) + "</section>"


def row(label, content, kind=""):
    return f'<div class="row {kind}"><span class="label">{label}</span><span class="what">{content}</span></div>'


def memory_html(look):
    """The card's memory: card's MEMORY line, and each process using the card."""
    status = look["status"]
    parts = ["<h2>The card</h2><section class=\"card\">"]
    if status.get("memory"):
        parts.append(row("Memory in use", e(status["memory"])))
    for process in look["processes"]:
        command = command_html(process["command"]) if process["command"] else "its command line was not found"
        parts.append(row(f"Process {process['pid']}", f"{e(process['memory'])}: {command}"))
    if look["processes"] and not status.get("running"):
        parts.append(row("Note", "memory held with no job running", "warn"))
    if len(parts) == 1:
        parts.append(row("Memory in use", "not known: card.conf has no MEMORY, and the server no processes line"))
    return "".join(parts) + "</section>"


def ended_html(status):
    """The jobs ended lately, newest first, in card's words."""
    ended = list(reversed(status.get("ended", [])))
    lines = "".join(f'<li>{command_html(ending_line(entry), 160)}</li>' for entry in ended)
    return "<h2>Ended lately</h2><section class=\"card\">" + (
        f'<ul class="ended">{lines}</ul>' if lines else '<p class="empty">nothing</p>') + "</section>"


def view_html(look, name, address, now, last_seen, down_since, every):
    """The page's view of one look: the server, then (when card answered) the queue, the card, the ended."""
    if look.get("settings"):
        return (f'<p class="asof">as of {clock_time(now)}</p><p class="problem">{e(look["settings"])} card-view '
                "reads it again at the next look.</p>")
    parts = [f'<p class="asof">as of {clock_time(now)}</p>',
             server_html(look, name, address, now, last_seen, down_since, every)]
    if look["reachable"] and look["status"] is None:
        parts.append(f'<p class="problem">{e(look["problem"])}</p>')
    if look["status"] is not None:
        parts += [queue_html(look["status"]), memory_html(look), ended_html(look["status"])]
    return "".join(parts)


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>card-view: %%NAME%%</title>
<style>
:root { --bg: #F4F0EE; --card: #FFFFFF; --ink: #333333; --muted: #6E6661; --line: #DED5CE; --accent: #D15727;
  --small-accent: #A6451F; --fill: #A6451F; --on: #FFFFFF; --alert: #A51E22; --alert-text: #A51E22;
  --ok: #3B7A55; --gold: #A6904B; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #211D1B; --card: #2B2623; --ink: #F4F0EE; --muted: #B8ADA5; --line: #4A413B;
    --small-accent: #F0A283; --alert-text: #F2A0A3; }
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 17px/1.35 "EB Garamond", Georgia, serif; }
.page { max-width: 60rem; margin: 0 auto; padding: 14px 16px 32px; }
.top { display: flex; align-items: center; gap: 10px; }
.mark { flex: none; width: 30px; height: 30px; border-radius: 50%; background: var(--accent); color: var(--on);
  font-weight: 600; font-size: 19px; line-height: 30px; text-align: center; }
h1 { font-size: 26px; font-weight: 600; margin: 0; line-height: 1; }
.top button { margin-left: auto; }
h2, .asof { font-size: 13px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.1em;
  color: var(--small-accent); }
h2 { margin: 14px 0 5px; }
.asof { margin: 8px 0 12px; font-variant-numeric: tabular-nums; }
.asof::after { content: ""; display: block; width: 9rem; height: 3px; background: var(--accent); margin-top: 6px; }
button { font: inherit; font-size: 15px; color: var(--small-accent); background: var(--card);
  border: 1px solid var(--line); border-radius: 999px; padding: 1px 11px; cursor: pointer; }
button:hover { background: var(--fill); border-color: var(--fill); color: var(--on); }
button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.card { background: var(--card); border: 1px solid var(--line); border-radius: 6px; margin: 0 0 8px;
  overflow: hidden; }
.row { display: grid; grid-template-columns: 10rem minmax(0, 1fr); gap: 2px 12px; padding: 5px 12px; }
.row + .row { border-top: 1px solid var(--line); }
.label { font-weight: 600; }
.row.busy .label { color: var(--small-accent); }
.row.warn { border: 2px solid var(--gold); }
.what { min-width: 0; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.server { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; margin: 0 0 8px; }
.server .name { font-weight: 600; font-size: 20px; }
.muted, .empty { color: var(--muted); }
.empty { font-style: italic; margin: 0; padding: 5px 12px; }
.badge { font-size: 14px; font-weight: 600; border-radius: 11px; padding: 0 9px; color: var(--on); }
.badge.ok { background: var(--ok); }
.badge.alert { background: var(--alert); }
.problem, .lost { color: var(--alert-text); font-weight: 600; margin: 0 0 10px; white-space: pre-wrap;
  overflow-wrap: anywhere; }
.lost { background: var(--alert); color: var(--on); border-radius: 6px; padding: 7px 12px; }
ul.ended { list-style: none; margin: 0; padding: 0; }
ul.ended li { padding: 4px 12px; }
ul.ended li + li { border-top: 1px solid var(--line); }
code { font: 13px/1.45 "IBM Plex Mono", ui-monospace, SFMono-Regular, Menlo, monospace; overflow-wrap: anywhere; }
@media (max-width: 640px) { .row { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<div class="page">
<header class="top"><span class="mark" aria-hidden="true">C</span><h1>card-view</h1>
<button id="refresh" type="button">Refresh</button></header>
<p id="lost" class="lost" hidden>card-view does not answer: it has stopped, or the Mac has slept. Start it again
in Terminal.</p>
<main id="view">%%VIEW%%</main>
</div>
<script>
(function () {
  var token = new URLSearchParams(location.search).get("t") || "";
  var busy = false;
  function look() {
    if (busy) { return; }
    busy = true;
    fetch("/view?t=" + encodeURIComponent(token), {cache: "no-store"}).then(function (answer) {
      if (!answer.ok) { throw new Error("status " + answer.status); }
      return answer.text();
    }).then(function (made) {
      document.getElementById("view").innerHTML = made;
      document.getElementById("lost").hidden = true;
    }).catch(function () {
      document.getElementById("lost").hidden = false;
    }).then(function () { busy = false; });
  }
  document.getElementById("refresh").addEventListener("click", look);
  setInterval(look, %%EVERY%%);
})();
</script>
</body>
</html>
"""


def page(view, name, every):
    """The whole page around a view; its script fetches a new view every `every` seconds and on Refresh."""
    return PAGE.replace("%%NAME%%", e(name)).replace("%%EVERY%%", str(int(every * 1000))).replace("%%VIEW%%", view)


LOOK_SECONDS = 60
CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
OWN_CODES = {120: 160, 121: 161, 122: 162}
EXIT_CODES = """card-view serves on 127.0.0.1 only, only while this command runs, and every address needs the
token in the link it prints. It reads only: on the server, card status --json, /proc/uptime, and with
a processes line in the server's section of the settings file (a command printing each process's
number, a comma and its memory on the card, such as nvidia-smi
--query-compute-apps=pid,used_memory --format=csv,noheader), those processes' command lines.

exit codes:
  0    stopped with Ctrl-C
  2    bad arguments
  160  the settings file is missing or wrong, names no card for the server, or names several
       servers and --server names none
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

    def __init__(self, settings, name, server, clock, run=subprocess.run, path=None, every=30):
        self.settings, self.name, self.server, self.clock, self.run = settings, name, server, clock, run
        self.path, self.every = path, every
        self.lock = threading.Lock()
        self.last_seen = self.down_since = None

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
        """One look: the settings read again, then a single ssh call that reads only."""
        if self.path is not None:
            wrong = self.reread()
            if wrong:
                return {"settings": wrong}
        argv = servers.ssh_argv(self.settings, self.server, remote_command(self.server))
        try:
            done = self.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                            timeout=LOOK_SECONDS, check=False)
        except subprocess.TimeoutExpired:
            return unreachable(f"the server did not answer within {LOOK_SECONDS} seconds")
        if done.returncode == 255:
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
    return parser


def arguments(argv):
    """The parsed arguments, the port and the seconds between looks checked."""
    args = build_parser().parse_args(argv)
    if not (args.every.isdigit() and int(args.every) >= 10):
        raise Refused("card-view: --every must be a whole number of seconds, 10 or more", 2)
    if not (args.port.isdigit() and int(args.port) <= 65535):
        raise Refused("card-view: --port must be a number from 0 to 65535", 2)
    args.every, args.port = int(args.every), int(args.port)
    return args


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
        settings, name, server = server_for(args)
        token = token or secrets.token_urlsafe(32)
        panel = Panel(settings, name, server, clock or time.time, path=servers.settings_path(args.settings),
                      every=args.every)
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
        if not args.no_open:
            open_in_browser(link, err)
        try:
            (serve or (lambda running: running.serve_forever()))(serving)
        except KeyboardInterrupt:
            pass
        out.write("card-view stopped.\n")
    finally:
        serving.server_close()
    return 0
