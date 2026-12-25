"""card-view's page: the HTML for a look at the server, its parts, and the page around it, with secrets masked."""
import html
import re

from servertools.cardbase import clock_time, format_duration
from servertools.cardstate import ending_line, label
from servertools.cardstatus import job_line

MASKS = (
    (re.compile(r"(--(?:api[-_]key|token|password)(?:=|\s+))(\S+)", re.IGNORECASE), r"\1****"),
    (re.compile(r"\b([A-Za-z0-9_]*(?:KEY|TOKEN|PASSWORD|SECRET)=)(\S+)"), r"\1****"),
    (re.compile(r"\bhf_[A-Za-z0-9]{10,}"), "hf_****"),
)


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


def expected_words(job, now):
    """Words about a running job's expected end time, or empty string if none."""
    expect = job.get("expect")
    if expect is None:
        return ""
    started = job["started"]
    end = started + expect
    if now <= end:
        return f"expected to end at {clock_time(end)}, "
    over = format_duration(now - end)
    exp_str = format_duration(expect)
    return f"{over} over its expected {exp_str}, "


def queue_html(status, now):
    """The reservation, the jobs running, and what waits, in turn order."""
    held = status.get("reservation")
    parts = ["<h2>Now</h2><section class=\"card\">",
             row("Reserved", f"for {e(held['who'])} until {clock_time(held['until'])}" if held else "no")]
    running = [status["running"], *status.get("running_beside", [])] if status.get("running") else []
    for job in running:
        expected = expected_words(job, now)
        parts.append(row("Running", f"{e(label(job))} since "
                                    f"{clock_time(job['started'])}, {expected}"
                                    + command_html(job_line(job), 140),
                         "busy"))
    if not running:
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
    if look.get("loading") is not None:
        parts.append(row("llama-swap", loading_words(look)))
    return "".join(parts) + "</section>"


def loading_words(look):
    """What llama-swap's /running said, in a line: each model with its state ("starting" is said as loading) and
    since when this page first saw that state; never an error of the page."""
    loading = look["loading"]
    if loading is False:
        return "not answering"
    if not loading:
        return "nothing loaded"
    seen = look.get("loading_seen", {})
    parts = []
    for model, state in loading:
        words = f"{e(model)} {e('loading' if state == 'starting' else state)}"
        if (model, state) in seen:
            words += f", seen since {clock_time(seen[(model, state)])}"
        parts.append(words)
    return ("; " if seen else ", ").join(parts)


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
        parts += [queue_html(look["status"], now), memory_html(look), ended_html(look["status"])]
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
