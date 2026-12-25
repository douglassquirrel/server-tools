"""Tier 2: card-view serves a page of the card's queue on 127.0.0.1 with a token, looking at the server over the ssh
stand-in (which runs the server's command here). Most tests call main in this process, with a serve function that
asks the page over the loopback and then returns, as Ctrl-C would end it; one starts it as a program."""
import errno
import http.client
import io
import os
import signal
import socket
import subprocess
import sys
import threading

import pytest
from conftest import START, STUBS, other_job

from servertools import cardview

CARD_VIEW = str(STUBS.parent.parent / "card-view")


def clock():
    return START


def ask(server, path, method="GET"):
    """(status, body) for one request to the page."""
    connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
    try:
        connection.request(method, path)
        answer = connection.getresponse()
        return answer.status, answer.read().decode("utf-8"), dict(answer.getheaders())
    finally:
        connection.close()


def card_view(site, *argv, serve=None, token="the-token", make_server=cardview.Server):
    out, err = io.StringIO(), io.StringIO()
    code = cardview.main(["--settings", str(site.settings), "--port", "0", "--no-open", *argv], out, err,
                         token=token, serve=serve, clock=clock, make_server=make_server)
    return code, out.getvalue(), err.getvalue()


def asking(*paths, method="GET"):
    """A serve function that asks each path and keeps the answers, then returns as if stopped."""
    answers = []

    def serve(server):
        serving = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)   # it looks every 0.01 s whether it is to stop
        serving.start()
        try:
            for path in paths:
                answers.append(ask(server, path, method))
        finally:
            server.shutdown()
            serving.join()
    return serve, answers


def test_serves_the_page_with_the_queue_on_127_0_0_1_only_with_its_token(site, stand_in_process):
    site.card_state(jobs=[other_job(7, stand_in_process, who="local-llm-trial")])
    serve, answers = asking("/?t=the-token", "/", "/?t=wrong", "/view?t=the-token")
    code, out, err = card_view(site, serve=serve)
    assert (code, err) == (0, "")
    (status, body, headers), (no_token, _, _), (wrong, _, _), (fragment_status, fragment, _) = answers
    assert status == 200 and "<title>card-view: gex</title>" in body
    assert "job 7 (local-llm-trial) since 07:59Z" in body and "203.0.113.7" in body
    assert headers["Cache-Control"] == "no-store" and "default-src 'none'" in headers["Content-Security-Policy"]
    assert (no_token, wrong) == (403, 403)
    assert fragment_status == 200 and fragment.startswith('<p class="asof">') and "job 7" in fragment
    assert out.startswith("card-view is serving gex's card at http://127.0.0.1:")
    assert "/?t=the-token\n" in out and "stop it with Ctrl-C" in out and out.endswith("card-view stopped.\n")


def test_answers_nothing_but_get_and_nothing_at_other_addresses(site):
    site.card_state()
    serve, answers = asking("/?t=the-token", method="POST")
    card_view(site, serve=serve)
    serve2, answers2 = asking("/elsewhere?t=the-token")
    card_view(site, serve=serve2)
    assert (answers[0][0], answers2[0][0]) == (405, 404)


def test_each_look_is_one_ssh_call_that_reads_only(site, stand_in_process):
    site.card_state(jobs=[other_job(7, stand_in_process)])
    before = (site.queue / "state.json").read_text(encoding="utf-8")
    serve, _ = asking("/?t=the-token", "/view?t=the-token")
    card_view(site, serve=serve)
    calls = site.ssh_calls()
    assert len(calls) == 2
    assert calls[0][-2] == "root@203.0.113.7"
    assert calls[0][-1] == cardview.remote_command(read_server(site))
    assert (site.queue / "state.json").read_text(encoding="utf-8") == before


def read_server(site):
    from servertools import servers
    return servers.read_settings(site.settings, "card-view")["servers"]["gex"]


def test_shows_each_process_using_the_card_from_the_processes_line(site, stand_in_process, monkeypatch):
    site.settings.write_text(site.settings.read_text(encoding="utf-8")
                             + f"processes = {STUBS / 'card-processes'}\n", encoding="utf-8")
    monkeypatch.setenv("CARD_VIEW_TEST_PID", str(stand_in_process.pid))
    site.card_state()
    serve, answers = asking("/view?t=the-token")
    card_view(site, serve=serve)
    body = answers[0][1]
    assert f"Process {stand_in_process.pid}" in body and "34000 MiB" in body and "sleep 300" in body
    assert "memory held with no job running" in body


def test_a_server_it_cannot_reach_is_said_plainly_and_then_seen_again(site):
    site.card_state()
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    serve, answers = asking("/view?t=the-token", "/view?t=the-token")
    code, _, _ = card_view(site, serve=serve)
    assert code == 0
    first, second = answers[0][1], answers[1][1]
    assert "not reachable since 08:00Z" in first and "not seen since card-view started" in first
    assert "Connection timed out" in first
    assert "reachable</span>" in second and "not reachable" not in second


def test_a_server_whose_card_fails_says_what_card_said(site):
    (site.queue / "card.conf").unlink()
    serve, answers = asking("/view?t=the-token")
    card_view(site, serve=serve)
    assert "card status failed (exit 120): card: there is no card.conf in" in answers[0][1]


def test_ctrl_c_stops_it_with_exit_0(site):
    def interrupted(server):
        raise KeyboardInterrupt
    code, out, _ = card_view(site, serve=interrupted)
    assert code == 0 and out.endswith("card-view stopped.\n")


def test_a_port_in_use_is_replaced_by_a_free_one(site):
    held = socket.socket()
    held.bind(("127.0.0.1", 0))
    held.listen(1)
    port = held.getsockname()[1]
    try:
        out, err = io.StringIO(), io.StringIO()
        code = cardview.main(["--settings", str(site.settings), "--port", str(port), "--no-open"], out, err,
                             serve=lambda server: None, clock=clock)
    finally:
        held.close()
    assert code == 0
    assert out.getvalue().startswith(f"Port {port} is in use: using ")


def test_a_port_it_cannot_serve_on_is_exit_164(site):
    def refusing(address, handler):
        raise OSError(errno.EACCES, "Permission denied")
    code, _, err = card_view(site, make_server=refusing)
    assert code == 164
    assert err == "card-view: could not start serving on 127.0.0.1 port 0 (Permission denied)\n"


def test_opens_the_page_in_the_browser_unless_told_not_to(site, tmp_path, monkeypatch):
    opened = tmp_path / "opened"
    monkeypatch.setenv("CARD_VIEW_TEST_OPENED", str(opened))
    out, err = io.StringIO(), io.StringIO()
    assert cardview.main(["--settings", str(site.settings), "--port", "0"], out, err, token="tok",
                         serve=lambda server: None, clock=clock) == 0
    assert opened.read_text(encoding="utf-8").endswith("/?t=tok\n")
    assert err.getvalue() == ""


def test_a_browser_that_cannot_be_opened_is_said_and_the_page_still_served(site, tmp_path, monkeypatch):
    monkeypatch.setenv("CARD_VIEW_TEST_OPENED", str(tmp_path / "opened"))
    monkeypatch.setenv("CARD_VIEW_TEST_OPEN_FAILS", "1")
    out, err = io.StringIO(), io.StringIO()
    assert cardview.main(["--settings", str(site.settings), "--port", "0"], out, err,
                         serve=lambda server: None, clock=clock) == 0
    assert err.getvalue() == ("card-view: the page could not be opened in the browser (open: no browser); open the "
                              "link above yourself\n")


@pytest.mark.parametrize("change, code, message", [
    (lambda site: site.write_settings(card=False), 160,
     ("card-view: {settings}: [server gex] has no card line: add one, such as card = "
     "/data/work/server-tools/current/card --dir /data/card-queue (every step of server-tools needs it)")),
    (lambda site: (site.project / "known_hosts").write_text("198.51.100.1 ssh-ed25519 AAAA\n", encoding="utf-8"),
     161, ("card-view: server gex (203.0.113.7) has no line in {known_hosts}: add its host key there first; "
          "card-view never adds one")),
    (lambda site: (site.project / "keys" / "id_example").unlink(), 162,
     "card-view: the key {key} for server gex cannot be read: check the path in the settings file"),
    (lambda site: site.settings.write_text(site.settings.read_text(encoding="utf-8")
                                           + "\n[server desk]\naddress = 198.51.100.2\nuser = ana\nkey = k\n",
                                           encoding="utf-8"),
     160, "card-view: the settings file has more than one server: name one with --server (desk, gex)"),
])
def test_refuses_before_serving_or_connecting(site, change, code, message):
    change(site)
    got, out, err = card_view(site, serve=lambda server: pytest.fail("it served"))
    assert got == code
    assert err == message.format(settings=site.settings, known_hosts=site.project / "known_hosts",
                                 key=site.project / "keys" / "id_example") + "\n"
    assert out == "" and site.ssh_calls() == []


@pytest.mark.parametrize("argv, message", [
    (["--every", "9"], "--every must be a whole number of seconds, 10 or more"),
    (["--every", "soon"], "--every must be a whole number of seconds, 10 or more"),
    (["--port", "70000"], "--port must be a number from 0 to 65535"),
    (["--colour"], "unrecognized arguments: --colour"),
])
def test_refuses_bad_arguments_with_exit_2(site, argv, message):
    got, _, err = card_view(site, *argv, serve=lambda server: pytest.fail("it served"))
    assert got == 2
    assert message in err


def test_an_unknown_server_named_is_refused(site):
    got, _, err = card_view(site, "--server", "nowhere", serve=lambda server: pytest.fail("it served"))
    assert got == 161
    assert err == "card-view: there is no server 'nowhere' in the settings file: it has gex\n"


def test_runs_as_a_program_and_stops_on_ctrl_c(site):
    site.card_state()
    program = subprocess.Popen([sys.executable, CARD_VIEW, "--settings", str(site.settings), "--port", "0",
                                "--no-open"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               env={**os.environ, "PYTHONUNBUFFERED": "1"})
    try:
        first = program.stdout.readline()
        link = first.split(" at ", 1)[1].strip()
        port, query = link.split("127.0.0.1:", 1)[1].split("/", 1)
        connection = http.client.HTTPConnection("127.0.0.1", int(port), timeout=30)
        connection.request("GET", "/" + query)
        status = connection.getresponse().status
        connection.close()
        program.send_signal(signal.SIGINT)
        out, err = program.communicate(timeout=30)
    finally:
        program.kill()              # if Ctrl-C was not heard, it would run on for good
        program.wait()
    assert status == 200
    assert program.returncode == 0 and err == ""
    assert out.endswith("card-view stopped.\n")


def test_help_names_every_flag_and_exit_code(tmp_path):
    done = subprocess.run([sys.executable, CARD_VIEW, "--help"], cwd=tmp_path, capture_output=True, text=True,
                          check=False)
    assert done.returncode == 0
    for word in ("--settings", "--server", "--port", "--no-open", "--every", "127.0.0.1", "Ctrl-C", "processes"):
        assert word in done.stdout
    for code in (160, 161, 162, 164):
        assert f"{code} " in done.stdout


def test_a_head_request_gets_the_headers_and_no_page(site):
    site.card_state()
    raw = []

    def serve(server):
        serving = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)   # it looks every 0.01 s whether it is to stop
        serving.start()
        try:
            with socket.create_connection(("127.0.0.1", server.server_address[1]), timeout=30) as connection:
                connection.sendall(b"HEAD /view?t=the-token HTTP/1.0\r\n\r\n")
                raw.append(b"".join(iter(lambda: connection.recv(65536), b"")))
        finally:
            server.shutdown()
            serving.join()

    card_view(site, serve=serve)
    head, _, body = raw[0].partition(b"\r\n\r\n")
    assert head.startswith(b"HTTP/1.0 200 ") and b"Content-Length: " in head
    assert body == b""


def test_a_mac_without_open_says_so_and_still_serves(site, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    out, err = io.StringIO(), io.StringIO()
    assert cardview.main(["--settings", str(site.settings), "--port", "0"], out, err,
                         serve=lambda server: None, clock=clock) == 0
    assert err.getvalue().startswith("card-view: the page could not be opened in the browser (No such file")


def serving_with_changes(*steps):
    """A serve function that asks the view once for each step, first doing what the step says (a function or None)."""
    answers = []

    def serve(server):
        serving = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)   # it looks every 0.01 s whether it is to stop
        serving.start()
        try:
            for step in steps:
                if step:
                    step()
                answers.append(ask(server, "/view?t=the-token")[1])
        finally:
            server.shutdown()
            serving.join()
    return serve, answers


def test_a_new_address_written_to_the_settings_file_is_used_at_the_next_look(site):
    site.card_state()

    def server_started_again_elsewhere():
        text = site.settings.read_text(encoding="utf-8").replace("203.0.113.7", "198.51.100.9")
        site.settings.write_text(text, encoding="utf-8")
        (site.project / "known_hosts").write_text("198.51.100.9 ssh-ed25519 AAAAexample\n", encoding="utf-8")

    serve, answers = serving_with_changes(None, server_started_again_elsewhere)
    card_view(site, serve=serve)
    assert [call[-2] for call in site.ssh_calls()] == ["root@203.0.113.7", "root@198.51.100.9"]
    assert "198.51.100.9" in answers[1] and "reachable</span>" in answers[1]


def test_a_settings_file_that_cannot_be_read_for_now_is_said_and_read_again_at_the_next_look(site):
    site.card_state()
    good = site.settings.read_text(encoding="utf-8")
    serve, answers = serving_with_changes(
        lambda: site.settings.write_text("half written\n", encoding="utf-8"),
        lambda: site.settings.write_text(good, encoding="utf-8"))
    code, _, _ = card_view(site, serve=serve)
    assert code == 0
    assert "cannot be read as settings" in answers[0] and "card-view reads it again at the next look" in answers[0]
    assert site.ssh_calls()[0][-2] == "root@203.0.113.7" and len(site.ssh_calls()) == 1
    assert "reachable</span>" in answers[1]


def test_a_settings_file_that_loses_the_card_line_is_said_at_the_next_look(site):
    site.card_state()
    serve, answers = serving_with_changes(lambda: site.write_settings(card=False))
    card_view(site, serve=serve)
    assert "[server gex] has no card line" in answers[0] and "reads it again at the next look" in answers[0]
    assert site.ssh_calls() == []


def test_with_several_servers_the_default_is_used(site):
    # PLAN.md "A default server in the settings file" (Settled 215)
    import argparse
    text = site.settings.read_text(encoding="utf-8")
    site.settings.write_text(text.replace("[project]\n", "[project]\ndefault = gex\n", 1)
                             + "\n[server desk]\naddress = 198.51.100.2\nuser = ana\nkey = k\n", encoding="utf-8")
    chosen = cardview.server_for(argparse.Namespace(settings=str(site.settings), server=None))
    assert chosen[1] == "gex"
