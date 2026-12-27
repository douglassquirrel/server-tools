"""Tier 2: `card-try` made smaller (PLAN.md, Settled 310; product-manager and model-manager-tools, 26 December 2026). The one rule: Ctrl-C, a kill or a closed window ends the command, or takes its job off the queue; after the command each step
is made once; whatever fails, nothing more is done, the folder stays, and one line, always the same, says where it is and how to take it away."""
import os
import re
import signal
import subprocess
import time

import pytest
from test_card_try import heard_until, lose, quick, started, trying  # noqa: F401
from test_card_try_drive import after, mark  # noqa: F401
from test_card_try_stops import LONG, begun, in_a_window, left, shown_until, typed


def the_line(trying, **more):  # noqa: F811
    """The one line on what stays, and the way on."""
    get = trying.line("server-copy", "get", str(trying.folder), str(trying.out), **more)
    return (f"What there is of it stays in {trying.folder} on gex. Once nothing of it runs there ({trying.line('server-card', 'status', **more)} shows its job) and no private drive is open there, nor was since its last start: "
            f"bring home what is wanted: {get}, then take it away: {trying.take_away(**more)}")


def last(capfd):
    return capfd.readouterr().err.splitlines()[-1]


def calls(trying, words):  # noqa: F811
    return [call for call in trying.site.ssh_calls() if words in call[-1]]


# One line, whatever the cause

CAUSES = [("echo x > a.log; chmod 0 a.log; exit 3", "it could not all be brought home: a.log (Permission denied)"), ("mkdir shut; chmod 0 shut; exit 3", "it could not all be brought home: shut (Permission denied)"),
          ("chmod 500 ..; exit 3", "what it left could not be gathered: {home}: Permission denied"), ("mkdir shut; echo x > shut/a; chmod 500 shut; exit 3", "the folder could not be taken away (above)"),
          ("head -c 5000 /dev/zero > a.log; exit 3", "what it left is 5.1 KB, and at most 4.0 KB come home")]


@pytest.mark.parametrize("script, why", CAUSES)
def test_whatever_keeps_the_folder_the_line_is_the_same(trying, monkeypatch, capfd, script, why):  # noqa: F811
    from servertools import cardtry
    monkeypatch.setattr(cardtry, "MOST", 4000)
    assert trying.shell(script, "--keep", "*.log") == 226
    subprocess.run(["chmod", "-R", "u+rwX", str(trying.folder)], check=True)
    said = re.sub(r"/card-try-\w+/\w+-\w+Z:", "/HOME:", last(capfd))
    said = re.sub(r"is 5\.\d KB", "is 5.1 KB", said)
    assert said == f"card-try: the command ended with exit 3, but {why.format(home=trying.folder.parent / 'HOME')}. {the_line(trying)}"


def test_a_folder_that_is_there_already_has_the_same_line(trying, capfd):  # noqa: F811
    trying.folder.mkdir()
    assert trying.shell("true") == 223
    assert last(capfd) == f"card-try: {trying.folder} is on gex already, of an earlier try or of one that goes on now. Nothing was sent. {the_line(trying)}"
    assert list(trying.folder.iterdir()) == []


def test_the_line_does_what_it_says_from_any_folder(trying, capfd, tmp_path):  # noqa: F811
    assert trying.shell("echo x > a.log; echo y > b.log; chmod 0 b.log; exit 3", "--keep", "*.log") == 226
    (trying.folder / "files" / "b.log").chmod(0o600)
    get, away = last(capfd).partition("bring home what is wanted: ")[2].split(", then take it away: ")
    assert (typed(get, tmp_path), typed(away, tmp_path)) == (0, 0)
    assert (trying.out / trying.folder.name / "files" / "b.log").exists() and not trying.folder.exists()


# Each step once

def test_a_copy_home_that_was_cut_off_is_not_made_again(trying, quick, monkeypatch, capfd):  # noqa: F811
    lose(trying, monkeypatch, "tar -C", 1)
    assert trying.shell("echo x > a.log; exit 3", "--keep", "*.log", clock=quick) == 226
    assert last(capfd) == f"card-try: the command ended with exit 3, but what it left could not be brought home (above). {the_line(trying)}"
    assert len(calls(trying, "-cf -")) == 1 and quick.time == 0 and (trying.folder / "files" / "a.log").exists()


def test_a_removal_that_does_not_arrive_is_not_made_again(trying, quick, monkeypatch, capfd):  # noqa: F811
    after(monkeypatch, "bring_home", lambda: trying.site.ssh_fails.write_text("1\n", encoding="utf-8"))
    assert trying.shell("exit 3", clock=quick) == 226
    assert last(capfd) == f"card-try: the command ended with exit 3, but the folder could not be taken away (above). {the_line(trying)}"
    assert quick.time == 0 and trying.folder.exists() and trying.brought() == ["output.log"]


def test_a_folder_that_is_not_seen_there_is_not_told_as_taken_away(trying, monkeypatch, capfd):  # noqa: F811
    """A disk that is not mounted, say: it would be there again later (gardener, 26 December 2026, 21:49Z, mend 2)."""
    after(monkeypatch, "bring_home", lambda: trying.folder.rename(trying.folder.parent / "elsewhere"))
    assert trying.shell("exit 3") == 226
    assert last(capfd) == f"card-try: the command ended with exit 3, but the folder could not be taken away (above). {the_line(trying)}"


def test_a_part_that_came_is_told_as_one(trying, monkeypatch, capfd):  # noqa: F811
    monkeypatch.setenv("AFTER_TEST_SSH_CUT_BYTES", "9000")
    lose(trying, monkeypatch, "tar -C", 1)
    assert trying.shell("head -c 500000 /dev/urandom > a.log; exit 3", "--keep", "*.log") == 226
    assert last(capfd) == f"card-try: the command ended with exit 3, but what it left could not be brought home (above); {trying.home()} holds a part of it only. {the_line(trying)}"


@pytest.mark.parametrize("how", [["false"], ["true"]])
def test_a_card_that_does_not_say_how_it_ended_is_asked_once(trying, monkeypatch, capfd, how):  # noqa: F811
    from servertools import cardtry
    run = cardtry.Trial.run

    def then_silent(self):
        run(self)
        self.card = how
    monkeypatch.setattr(cardtry.Trial, "run", then_silent)
    assert trying.shell("exit 3") == 227
    assert last(capfd) == f"card-try: how the command ended is not known, and it may go on: card there does not say. {the_line(trying)}"
    assert len(calls(trying, '"do": "gather"')) == 1


def test_a_server_that_stays_away_is_not_asked_any_more(trying, quick, monkeypatch, capfd):  # noqa: F811
    monkeypatch.setenv("AFTER_TEST_SSH_CUT_BYTES", "9999")
    lose(trying, monkeypatch, "", 0)
    after(monkeypatch, "send", lambda: trying.site.ssh_fails.write_text("999\n", encoding="utf-8"))
    assert trying.shell("exit 3", clock=quick) == 227
    assert last(capfd) == f"card-try: how the command ended is not known, and it may go on: the connection to gex was lost. {the_line(trying)}"
    assert calls(trying, '"do": "gather"') == []


def test_a_connection_lost_before_the_number_was_heard_is_no_job_that_card_did_not_take(trying, monkeypatch, capfd):  # noqa: F811
    """Card may be about to queue it: so the folder is not taken from under it."""
    lose(trying, monkeypatch, "run --who", 1)
    assert trying.shell("exit 3") == 227
    assert last(capfd) == f"card-try: how the command ended is not known, and it may go on: the connection to gex was lost. {the_line(trying)}" and trying.folder.exists()


def test_a_sending_cut_off_is_said_with_the_line(trying, monkeypatch, capfd):  # noqa: F811
    lose(trying, monkeypatch, "mkdir", 1)
    assert trying.shell("true") == 224
    assert last(capfd) == f"card-try: the connection to gex was lost while the files were sent. {the_line(trying)}"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_what_an_unpacking_that_failed_leaves_is_said_with_the_line(trying, monkeypatch, capfd):  # noqa: F811
    """It said that nothing was left, also where the clearing up had failed."""
    from servertools import cardtry
    fails = 'mkdir "$1/files/shut" && true > "$1/files/shut/x" && chmod 0 "$1/files/shut"; exit 2\n'
    assert cardtry.SEND.count('tar -xzf - -C "$1/files"\n') == 1
    monkeypatch.setattr(cardtry, "SEND", cardtry.SEND.replace('tar -xzf - -C "$1/files"\n', fails))
    try:
        assert trying.shell("true") == 224
    finally:
        (trying.folder / "files/shut").chmod(0o755)
    assert last(capfd) == f"card-try: the commit could not be unpacked on gex, nor what there was of it be taken away (the words are above). {the_line(trying)}"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_there_is_no_try_without_the_card(trying, capfd):  # noqa: F811
    """server-run is there for that; nobody had a use for it here (model-manager-tools, 27 December 2026)."""
    assert trying.shell("true", "--no-card") == 2
    assert "unrecognized arguments: --no-card" in capfd.readouterr().err and not trying.sent()


# Ctrl-C, a kill, a closed window

@pytest.mark.parametrize("where, code, why", [
    ("send", 229, "stopped by hand while the files were sent"), ("bring_home", 226, "the command ended with exit 3, but stopped by hand before all was done"), ("take_away", 226, "the command ended with exit 3, but stopped by hand before all was done"),
    ("there", 227, "how the command ended is not known, and it may go on: stopped by hand")])
def test_after_the_command_ctrl_c_breaks_off_with_the_line(trying, monkeypatch, capfd, where, code, why):  # noqa: F811
    from servertools import cardtry
    there = cardtry.Trial.there

    def pressed(self, *words, **_more):
        if words and words[0] == "look":
            return there(self, *words)
        raise KeyboardInterrupt
    if where == "send":
        real = subprocess.run
        monkeypatch.setattr(cardtry.subprocess, "run", lambda argv, **more: pressed(None) if "mkdir" in argv[-1] else real(argv, **more))
    else:
        monkeypatch.setattr(cardtry.Trial, where, pressed)
    assert trying.shell("exit 3") == code
    assert last(capfd) == f"card-try: {why}. {the_line(trying)}"


def test_a_stop_that_does_not_arrive_is_asked_for_once_and_said(trying, monkeypatch):  # noqa: F811
    lose(trying, monkeypatch, '"do": "stop"', 0)
    child = begun(trying)
    trying.site.ssh_fails.write_text("1\n", encoding="utf-8")
    child.send_signal(signal.SIGINT)
    said = child.stderr.read().splitlines()[-1]
    assert child.wait() == 227
    assert said == f"card-try: how the command ended is not known, and it may go on: cannot reach server gex (ssh exit 255). {the_line(trying)}"
    jobs, there = left(trying)
    assert len(jobs) == 1 and there
    subprocess.run(trying.line("server-card", "stop", "100", "--who", "film"), shell=True, check=True, capture_output=True)


def test_stopped_before_the_number_was_heard_the_folder_stays(trying, monkeypatch, capfd):  # noqa: F811
    """Card may be about to queue the job."""
    from servertools import servercardlink

    def pressed(*_args, **_more):
        raise KeyboardInterrupt
    monkeypatch.setattr(servercardlink, "ask", pressed)
    assert trying.shell("exit 3") == 227
    assert last(capfd) == f"card-try: how the command ended is not known, and it may go on: card there has no job of it, and may be about to queue one. {the_line(trying)}"


@pytest.mark.parametrize("waits", [False, True])
def test_a_closed_window_ends_the_command_or_takes_its_job_off_the_queue_and_no_more(trying, waits):  # noqa: F811
    if waits:
        trying.site.card_state(reservation={"who": "ana", "since": time.time(), "until": time.time() + 600})
    process, window = in_a_window(trying, "--join", *LONG)
    shown_until(window, b"reserved for ana" if waits else b"starts:")
    time.sleep(0.5)
    os.close(window)
    os.waitpid(process, 0)
    assert left(trying) == ([], True) and trying.state()["ended"][-1]["how"] == "stopped by card stop"
    assert list(trying.out.iterdir()) == []


def test_a_window_closed_after_ctrl_c_leaves_the_stop_to_its_work(trying, monkeypatch, tmp_path):  # noqa: F811
    """The kernel's hangup reaches every program of the window: not the ssh that asks for the stop."""
    process, window = in_a_window(trying, "HEAD", "--", "sh", "-c", "trap 'sleep 2; exit 0' TERM; echo begun; while :; do sleep 0.1; done")
    shown_until(window, b"starts:")
    time.sleep(0.5)
    os.write(window, b"\x03")
    shown_until(window, b"is being ended")
    time.sleep(0.5)
    os.close(window)
    os.waitpid(process, 0)
    until = time.monotonic() + 20
    while trying.state()["jobs"] and time.monotonic() < until:
        time.sleep(0.1)
    assert left(trying) == ([], True)


# Without the card: the command lives no longer than the connection

def test_without_the_card_a_connection_that_is_gone_ends_the_command_there(trying, tmp_path):  # noqa: F811
    child = started(trying, "--no-card", "HEAD", "--", "sh", "-c", f"echo $$ > '{tmp_path}/number'; exec sleep 41")
    heard_until(child, "runs on gex without the card")
    until = time.monotonic() + 20
    while not (tmp_path / "number").exists() and time.monotonic() < until:
        time.sleep(0.05)
    time.sleep(0.2)
    number = int((tmp_path / "number").read_text(encoding="utf-8"))
    child.kill()          # card-try is gone at once, and with it all that held the connection
    child.wait()
    while time.monotonic() < until:
        try:
            os.kill(number, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        raise AssertionError("the command goes on")
    assert trying.folder.exists()


def test_without_the_card_a_lost_connection_is_not_waited_for(trying, quick, monkeypatch, capfd):  # noqa: F811
    lose(trying, monkeypatch, '"do": "run"', 1)
    assert trying.shell("exit 3", "--no-card", clock=quick) == 227
    assert last(capfd) == f"card-try: how the command ended is not known, and it may go on: the connection to gex was lost. {the_line(trying)}"
    assert quick.time == 0 and calls(trying, '"do": "gather"') == []


def test_what_was_started_apart_and_still_writes_keeps_the_folder(trying, monkeypatch, capfd):  # noqa: F811
    from servertools import cardtry, cardtrythere
    text = cardtry.THERE.replace("PATIENCE = 10 ", "PATIENCE = 1 ")
    assert text != cardtry.THERE and cardtrythere.PATIENCE == 10
    monkeypatch.setattr(cardtry, "THERE", text)
    assert trying.shell("python3 -c \"import subprocess; subprocess.Popen(['sleep', '5'], start_new_session=True)\"; exit 3", "--no-card") == 226
    assert last(capfd) == f"card-try: the command ended with exit 3, but it could not all be brought home: output.log (something that the command started apart from itself goes on, and may still write). {the_line(trying)}"


# No step beside a private drive: the question is in each step's own command

BESIDE = "nothing is done beside a private drive (above)"


@pytest.mark.parametrize("step, code, why", [
    ("look", 223, None), ("send", 227, f"how the command ended is not known, and it may go on: {BESIDE}"), ("run", 227, f"how the command ended is not known, and it may go on: {BESIDE}"),
    ("bring_home", 226, "the command ended with exit 3, but the folder could not be taken away (above)")])
@pytest.mark.parametrize("words", [(), ("--no-card",)])
def test_a_drive_opened_after_a_step_stops_all_that_would_follow(trying, mark, monkeypatch, capfd, tmp_path, step, code, why, words):  # noqa: F811
    after(monkeypatch, step, mark)
    assert trying.shell(f"echo x > '{tmp_path}/ran'; exit 3", *words) == code
    err = capfd.readouterr().err
    assert f"a private drive ({trying.miao}/open is there, or cannot be looked at): nothing is done beside it\n" in err
    assert err.splitlines()[-1] == (f"card-try: {why}. {the_line(trying)}" if why else f"card-try: {BESIDE}. Nothing was sent")
    assert trying.folder.exists() is (step != "look") and (tmp_path / "ran").exists() is (step in ("run", "bring_home")) and (step == "bring_home" or not trying.out.exists() or list(trying.out.iterdir()) == [])


@pytest.mark.parametrize("words", [(), ("--no-card",)])
def test_every_call_to_the_server_asks_for_the_drive_itself(trying, words):  # noqa: F811
    assert trying.shell("exit 3", *words) == 3
    asked = [call[-1] for call in trying.site.ssh_calls()]          # look, send, the command, its end, server-copy's
    assert len(asked) >= 7 and all("nothing is done beside it" in words and "marks/backup" in words for words in asked)
