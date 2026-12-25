"""Tier 1: card-view's pure parts: the command for the server, reading its answer, masking, the page's view."""
import json
import subprocess

import pytest

from servertools import cardview, cardviewpage

NOW = 1_800_000_000.0  # 2027-01-15T08:00:00Z
SERVER = {"address": "203.0.113.7", "card": ["/srv/card/card", "--dir", "/srv/card queue"],
          "processes": ["nvidia-smi", "--query-compute-apps=pid,used_memory", "--format=csv,noheader"]}


def answer(status=None, card_code=0, uptime="93784.51 180000.00", processes="", commands=""):
    """What the server's shell prints for one look, as remote_command asks it."""
    status_text = json.dumps(status if status is not None else empty_status())
    return (f"{status_text}\n{cardview.MARK} {card_code}\n{uptime}\n{cardview.MARK}\n{processes}{cardview.MARK}\n"
            f"{commands}")


def empty_status(**changes):
    status = {"reservation": None, "running": None, "waiting": [], "ended": [], "reservations_waiting": [],
              "memory": None}
    status.update(changes)
    return status


def job(number, who="film", state="waiting", started=None, command=("make", "video"), limit=3600,
        stoppable=False):
    return {"id": number, "who": who, "command": list(command), "limit": limit, "stoppable": stoppable,
            "added": NOW - 600, "state": state, "pid": 4000 + number, "started": started, "requeued": False}


def test_the_command_for_the_server_quotes_each_word_of_card_and_processes():
    command = cardview.remote_command(SERVER)
    assert command.startswith("/srv/card/card --dir '/srv/card queue' status --json; ")
    assert "nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader" in command


def test_the_command_runs_in_a_shell_and_hands_awkward_words_over_whole(tmp_path):
    record = tmp_path / "record"
    awkward = ["it's", "a b", "$HOME `id`", "back\\slash", "Zoë"]
    script = tmp_path / "args"
    script.write_text(f'#!/bin/sh\nfor a in "$@"; do printf "%s|" "$a"; done > "{record}"\n', encoding="utf-8")
    script.chmod(0o755)
    server = {"card": [str(script), *awkward], "processes": None}
    subprocess.run(["sh", "-c", cardview.remote_command(server)], capture_output=True, check=False)
    assert record.read_text(encoding="utf-8") == "|".join(awkward + ["status", "--json"]) + "|"


def test_without_a_processes_line_the_command_asks_for_no_processes():
    command = cardview.remote_command({"card": ["card"], "processes": None})
    assert "ps -o" not in command
    assert command.count(cardview.MARK) == 2


def test_reads_cards_status_the_up_time_and_each_process_with_its_command_line():
    look = cardview.read_answer(answer(
        status=empty_status(memory="35000 MiB, 97871 MiB"),
        processes="4242, 34000 MiB\n4343, 1000 MiB\n",
        commands=" 4242 python3 main.py --listen 127.0.0.1\n 4343 /usr/bin/vllm serve model --api-key sk-1\n"), "")
    assert look["status"]["memory"] == "35000 MiB, 97871 MiB"
    assert look["uptime"] == 93784.51
    assert look["processes"] == [
        {"pid": 4242, "memory": "34000 MiB", "command": "python3 main.py --listen 127.0.0.1"},
        {"pid": 4343, "memory": "1000 MiB", "command": "/usr/bin/vllm serve model --api-key sk-1"}]
    assert look["problem"] is None


def test_a_process_whose_command_line_is_gone_is_still_listed():
    look = cardview.read_answer(answer(processes="77, 12 MiB\nnot a line\n"), "")
    assert look["processes"] == [{"pid": 77, "memory": "12 MiB", "command": None}]


def test_card_failing_is_a_problem_named_with_what_it_said():
    look = cardview.read_answer(f"\n{cardview.MARK} 120\n1.0 1.0\n{cardview.MARK}\n",
                                "card: the folder /srv/q does not exist: make it\n")
    assert look["status"] is None
    assert look["problem"] == "card status failed (exit 120): card: the folder /srv/q does not exist: make it"


def test_card_printing_what_is_not_json_is_a_problem():
    look = cardview.read_answer(f"oops\n{cardview.MARK} 0\n1.0 1.0\n{cardview.MARK}\n", "")
    assert look["problem"] == "card status --json did not print JSON: is the server's card up to date?"


def test_an_answer_cut_short_is_a_problem():
    look = cardview.read_answer('{"reservation": nu', "")
    assert look["status"] is None
    assert look["problem"] == "the server's answer was cut short"


def test_no_up_time_is_left_unknown():
    look = cardview.read_answer(answer(uptime=""), "cat: /proc/uptime: No such file or directory\n")
    assert look["uptime"] is None
    assert look["problem"] is None


@pytest.mark.parametrize("given, shown", [
    ("vllm serve m --api-key sk-abc123 --port 8000", "vllm serve m --api-key **** --port 8000"),
    ("run --token=abc --password hunter2", "run --token=**** --password ****"),
    ("env HF_TOKEN=hf_abcdefghijklmn OPENAI_API_KEY=x MY_SECRET=y PATH=/bin go",
     "env HF_TOKEN=**** OPENAI_API_KEY=**** MY_SECRET=**** PATH=/bin go"),
    ("download hf_abcdefghijklmnopqrstu now", "download hf_**** now"),
    ("plain words", "plain words"),
])
def test_secrets_in_command_lines_are_masked(given, shown):
    assert cardviewpage.masked(given) == shown


def test_a_long_command_line_is_shortened_to_its_start():
    assert cardviewpage.shortened("x" * 200, 20) == "x" * 19 + "…"
    assert cardviewpage.shortened("short", 20) == "short"


def view(look, **given):
    facts = {"name": "gex", "address": "203.0.113.7", "now": NOW, "last_seen": NOW, "down_since": None, "every": 30}
    facts.update(given)
    return cardviewpage.view_html(look, **facts)


def test_the_view_shows_the_server_reservation_running_and_waiting_in_turn_order():
    status = empty_status(
        reservation={"who": "ana", "until": NOW + 3600},
        running=job(7, who="voices", state="running", started=NOW - 300, command=("make", "it <now>")),
        waiting=[job(9, who="ana"), job(8, who="film")],
        reservations_waiting=[{"who": "film", "duration": 1800}])
    html = view(cardview.read_answer(answer(status=status), ""))
    assert "gex" in html and "203.0.113.7" in html and "up 1 d 2 h" in html
    assert "reachable" in html
    assert "ana until 09:00Z" in html
    assert "job 7 (voices) since 07:55Z" in html and "make &#x27;it &lt;now&gt;&#x27;" in html
    assert html.index("job 9 (ana)") < html.index("job 8 (film)")
    assert "film (30m)" in html


def test_the_view_shows_each_process_using_the_card_masked_and_marks_memory_held_with_no_job_running():
    look = cardview.read_answer(answer(
        status=empty_status(memory="35000 MiB, 97871 MiB"),
        processes="4242, 34000 MiB\n", commands=" 4242 vllm serve m --api-key sk-1\n"), "")
    html = view(look)
    assert "35000 MiB, 97871 MiB" in html
    assert "4242" in html and "34000 MiB" in html and "vllm serve m --api-key ****" in html
    assert "sk-1" not in html
    assert "held with no job running" in html


def test_the_view_does_not_mark_memory_held_while_a_job_runs():
    look = cardview.read_answer(answer(
        status=empty_status(running=job(1, state="running", started=NOW - 10)),
        processes="4242, 34000 MiB\n", commands=" 4242 vllm serve m\n"), "")
    html = view(look)
    assert "4242" in html and "vllm serve m" in html
    assert "held with no job running" not in html


def test_the_view_lists_the_ended_lately_newest_first_as_card_words_them():
    ended = [{"id": 1, "who": "film", "command": ["a"], "exit": 0, "how": "ended", "started": NOW - 900,
              "ended": NOW - 800},
             {"id": 2, "who": "ana", "command": ["b"], "exit": None, "how": "card stopped", "started": None,
              "ended": NOW - 700}]
    html = view(cardview.read_answer(answer(status=empty_status(ended=ended)), ""))
    assert "job 2 (ana) taken off at 07:48Z before it started" in html
    assert html.index("job 2 (ana)") < html.index("job 1 (film)")


def test_the_view_says_plainly_when_the_server_cannot_be_reached_since_when_and_when_last_seen():
    look = {"reachable": False, "problem": "ssh: connect to host 203.0.113.7 port 22: Connection timed out",
            "status": None, "uptime": None, "processes": []}
    html = view(look, last_seen=NOW - 3600, down_since=NOW - 600)
    assert "not reachable since 07:50Z" in html
    assert "last seen at 07:00Z" in html
    assert "Connection timed out" in html


def test_the_view_of_a_server_never_seen_says_so():
    look = {"reachable": False, "problem": "x", "status": None, "uptime": None, "processes": []}
    assert "not seen since card-view started" in view(look, last_seen=None, down_since=NOW)


def test_the_view_shows_a_problem_with_card_and_nothing_made_up():
    look = cardview.read_answer(f"\n{cardview.MARK} 120\n1.0 1.0\n{cardview.MARK}\n", "card: no folder\n")
    html = view(look)
    assert "card status failed (exit 120): card: no folder" in html
    assert "Running" not in html


def test_the_whole_page_carries_the_view_and_refreshes_every_so_often():
    page = cardviewpage.page("<p>the view</p>", "gex", 30)
    assert "<p>the view</p>" in page
    assert "30000" in page
    assert "<title>card-view: gex</title>" in page
    assert "http" not in page.replace("http-equiv", "")


def test_a_line_from_ps_that_is_not_a_process_is_passed_over():
    look = cardview.read_answer(answer(processes="77, 12 MiB\n", commands="  PID ARGS\n 77 x y\n"), "")
    assert look["processes"] == [{"pid": 77, "memory": "12 MiB", "command": "x y"}]


def test_a_look_that_the_server_does_not_answer_in_time_is_not_reachable():
    def too_slow(argv, **given):
        raise subprocess.TimeoutExpired(argv, given["timeout"])
    settings = {"known_hosts": "known_hosts"}
    server = {"address": "203.0.113.7", "user": "root", "key": "k", "port": 22, "card": ["card"], "processes": None}
    panel = cardview.Panel(settings, "gex", server, lambda: NOW, run=too_slow)
    assert panel.look()["problem"] == "the server did not answer within 60 seconds"


def test_a_server_down_at_two_looks_is_down_since_the_first():
    def down(argv, **given):
        return subprocess.CompletedProcess(argv, 255, "", "ssh: connect to host 203.0.113.7 port 22: timed out\n")
    times = iter([NOW, NOW + 60])
    settings = {"known_hosts": "known_hosts"}
    server = {"address": "203.0.113.7", "user": "root", "key": "k", "port": 22, "card": ["card"], "processes": None}
    panel = cardview.Panel(settings, "gex", server, lambda: next(times), run=down)
    panel.view()
    assert "not reachable since 08:00Z" in panel.view()


def test_the_view_of_a_server_it_cannot_reach_explains_what_is_going_on_and_that_it_keeps_looking():
    look = {"reachable": False, "problem": "ssh: connect to host 203.0.113.7 port 22: Operation timed out",
            "status": None, "uptime": None, "processes": []}
    html = view(look, last_seen=NOW - 3600, down_since=NOW - 600)
    assert "gex cannot be reached" in html
    assert "it may be stopped, or still starting" in html
    assert "card-view keeps looking, every 30 s, and shows the queue again as soon as the server answers" in html


def test_the_view_shows_each_jobs_name_with_its_number():
    running = job(7, who="voices", state="running", started=NOW - 300)
    running["name"] = "voices <pass>"
    waiting = job(9, who="ana")
    waiting["name"] = "captions"
    ended = [{"id": 5, "who": "film", "name": "edit-video test", "command": ["a"], "exit": 0, "how": "ended",
              "started": NOW - 900, "ended": NOW - 800}]
    html = view(cardview.read_answer(answer(status=empty_status(running=running, waiting=[waiting], ended=ended)), ""))
    assert "job 7 &quot;voices &lt;pass&gt;&quot; (voices) since 07:55Z" in html
    assert "job 9 &quot;captions&quot; (ana)" in html
    assert "job 5 &quot;edit-video test&quot; (film) ended at 07:46Z" in html


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_every_job_that_shares_the_card_has_a_row():
    first = job(1, state="running", started=NOW - 60)
    second = {**job(2, who="voices", state="running", started=NOW - 30), "uses": ["flash"], "shares": "flash", "share_most": 7}
    html = cardviewpage.queue_html(empty_status(running=first, running_beside=[second]), NOW)
    assert html.count('<span class="label">Running</span>') == 2
    assert "job 1 (film) since 07:59Z" in html and "job 2 (voices) since 07:59Z" in html and "shares flash (at most 7 at once)" in html
