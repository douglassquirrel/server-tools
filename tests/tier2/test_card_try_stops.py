"""Tier 2: `card-try` stopped by hand, its window closed or its connection lost (gardener's reading of 5138ef8, 26 December 2026, mends 4, 5 and 9; PLAN.md, Settled 305): a stop that did not arrive is asked for again, a lost terminal
keeps nothing from being ended and cleared up, and no line that a person is told to type takes the folder from under a command that still runs. The jobs are real, short programs of the invented queue's real card."""
import json
import os
import pty
import shlex
import signal
import subprocess
import time

import pytest
from test_card_try import ID, PROGRAM, Clock, heard_until, lose, quick, started, trying  # noqa: F401

LONG = ("HEAD", "--", "sh", "-c", "echo begun; exec sleep 40")


def begun(trying, *words):  # noqa: F811
    """A try whose command runs."""
    child = started(trying, *words, *LONG)
    heard_until(child, "runs on gex without the card" if "--no-card" in words else "starts:")
    time.sleep(0.5)
    return child


def typed(line, folder):
    """What a line of ours does, typed in another folder with nothing set."""
    done = subprocess.run(line, shell=True, cwd=folder, capture_output=True, text=True, check=False)
    return done.returncode


def left(trying):  # noqa: F811
    """The jobs that go on, and whether the folder is there."""
    return trying.state()["jobs"], trying.folder.exists()


# A stop that did not arrive

@pytest.mark.parametrize("words", [(), ("--no-card",)])
def test_a_stop_that_did_not_arrive_is_asked_for_again_when_the_server_answers(trying, monkeypatch, words):  # noqa: F811
    lose(trying, monkeypatch, "stop", 0)
    child = begun(trying, *words)
    trying.site.ssh_fails.write_text("1\n", encoding="utf-8")
    child.send_signal(signal.SIGINT)
    said = child.stderr.read()
    assert child.wait() == 229
    assert "card-try: gex does not answer: the command goes on there until it does, and is ended then\n" in said
    assert said.splitlines()[-1].startswith("card-try: stopped by hand: the command was ended before its end: stopped by ")
    assert left(trying) == ([], False)


def test_a_stop_that_card_refused_is_said_and_asked_for_again(trying, quick, monkeypatch, capfd):  # noqa: F811
    from servertools import cardtry
    there, asked = cardtry.Trial.there, []

    def answered(self, what, **words):
        if what == "stop":
            asked.append(words["number"])
            return {"number": 100, "why": "card did not stop job 100: exit 120" if len(asked) == 1 else None}
        if what == "gather" and len(asked) == 1:
            return {"how": "goes on", "exit": None, "number": 100}
        return there(self, what, **words)
    run = cardtry.Trial.run

    def then_stopped(self):
        run(self)
        raise KeyboardInterrupt
    monkeypatch.setattr(cardtry.Trial, "there", answered)
    monkeypatch.setattr(cardtry.Trial, "run", then_stopped)
    assert trying.shell("exit 3", clock=quick) == 229
    assert asked == [100, 100] and "card-try: the command is not ended yet (card did not stop job 100: exit 120): it is asked again\n" in capfd.readouterr().err


def test_the_first_ctrl_c_while_the_end_is_waited_for_ends_the_command_too(trying, monkeypatch, capfd):  # noqa: F811
    class Pressed(Clock):
        def sleep(self, seconds):
            super().sleep(seconds)
            if self.time == seconds:
                raise KeyboardInterrupt
    lose(trying, monkeypatch, '"do": "gather"', 1)
    assert trying.shell("exit 3", clock=Pressed()) == 229
    assert capfd.readouterr().err.splitlines()[-1] == "card-try: stopped by hand: the command had ended with exit 3" and not trying.folder.exists()


# A window that is closed

def in_a_window(trying, *words):  # noqa: F811
    """card-try in a terminal of its own: (its process, the window's end of it)."""
    process, window = pty.fork()
    if process == 0:
        os.execv(str(PROGRAM), [str(PROGRAM), *trying.words, *words])
    return process, window


def shown_until(window, words):
    said = b""
    while words not in said:
        said += os.read(window, 4096)


@pytest.mark.parametrize("waits", [False, True])
def test_a_closed_window_ends_the_command_and_leaves_nothing_there(trying, waits):  # noqa: F811
    if waits:
        trying.site.card_state(reservation={"who": "ana", "since": time.time(), "until": time.time() + 600})
    process, window = in_a_window(trying, "--join", *LONG)
    shown_until(window, b"reserved for ana" if waits else b"starts:")
    time.sleep(0.5)
    os.close(window)
    os.waitpid(process, 0)
    assert left(trying) == ([], False)
    assert trying.state()["ended"][-1]["how"] == "stopped by card stop"


def test_a_second_hangup_does_not_end_the_clearing_up(trying):  # noqa: F811
    child = begun(trying)
    child.send_signal(signal.SIGHUP)
    heard_until(child, "is being ended")
    child.send_signal(signal.SIGHUP)
    child.stderr.read()
    assert child.wait() == 229 and left(trying) == ([], False)


def test_when_nobody_hears_it_any_more_the_try_goes_on_to_its_end(trying):  # noqa: F811
    """Its standard error was a pipe whose reader has gone."""
    child = started(trying, "HEAD", "--", "sh", "-c", "sleep 1; echo said >&2; echo x > a.log; exit 3")
    heard_until(child, "starts:")
    child.stderr.close()
    assert child.wait() == 3
    assert left(trying) == ([], False) and trying.brought() == ["output.log"]


def test_an_ssh_that_cannot_be_started_after_the_sending_is_said_with_what_stays(trying, ssh_starts, capfd):  # noqa: F811
    ssh_starts(2)
    assert trying.shell("exit 3") == 227
    err = capfd.readouterr().err
    assert "Traceback" not in err and "Resource temporarily unavailable" in err.splitlines()[-1] and f"all of it stays in {trying.folder} on gex. " in err.splitlines()[-1]


# The lines to type

def test_after_a_second_ctrl_c_the_first_line_stops_the_job_and_the_folder_goes_last(trying, monkeypatch, tmp_path):  # noqa: F811
    lose(trying, monkeypatch, "stop", 0)
    child = begun(trying)
    trying.site.ssh_fails.write_text("99\n", encoding="utf-8")
    child.send_signal(signal.SIGINT)
    heard_until(child, "is ended then")
    child.send_signal(signal.SIGINT)
    said = child.stderr.read().splitlines()[-1]
    assert child.wait() == 227
    stop, get, away = trying.line("server-card", "stop", "100", "--who", "film"), trying.line("server-copy", "get", str(trying.folder), str(trying.out)), trying.take_away()
    assert said == (f"card-try: stopped by hand before the command had ended, and it may go on: all of it stays in {trying.folder} on gex. Its job's end and output: {trying.line('server-card', 'wait', '100', '--output')} To stop it: {stop} "
                    f"Once it has ended, bring it home: {get}, then take it away: {away}")
    trying.site.ssh_fails.write_text("0\n", encoding="utf-8")
    assert typed(stop, tmp_path) == 0 and trying.state()["jobs"] == []
    assert typed(stop, tmp_path) == 125          # typed twice, it only says so
    assert (typed(get, tmp_path), typed(away, tmp_path)) == (0, 0) and not trying.folder.exists()


def test_without_the_card_the_first_line_ends_the_command(trying, monkeypatch, tmp_path):  # noqa: F811
    lose(trying, monkeypatch, "stop", 0)
    child = begun(trying, "--no-card")
    trying.site.ssh_fails.write_text("99\n", encoding="utf-8")
    child.send_signal(signal.SIGINT)
    heard_until(child, "is ended then")
    child.send_signal(signal.SIGINT)
    said = heard_until(child, "before the command had ended")[-1]          # not to the pipe's end: the command still holds it here
    assert child.wait() == 227
    end = said.partition("To end it: ")[2].partition(" Once it has ended, bring it home: ")[0]
    ask = json.dumps({"do": "end", "folder": str(trying.folder), "marks": [f"/run/miao/{name}" for name in ("open", "closing", "backup", "opened")], "card": None})
    assert end == trying.line("server-run", "--args", "python3", "-I", str(trying.folder / "there.py"), ask)
    trying.site.ssh_fails.write_text("0\n", encoding="utf-8")
    assert typed(end, tmp_path) == 0
    until = time.monotonic() + 15
    while not (trying.folder / "end.json").exists() and time.monotonic() < until:
        time.sleep(0.1)
    assert '"stopped by hand"' in (trying.folder / "end.json").read_text(encoding="utf-8")


@pytest.mark.parametrize("words, what", [((), "job 100 runs in it, or waits to: wait until it has ended, or stop it: "), (("--no-card",), "a command runs in it (a try with --no-card): wait until it has ended, or end it: ")])
def test_a_folder_in_which_a_try_still_runs_is_never_offered_for_removal(trying, capfd, tmp_path, words, what):  # noqa: F811
    child = begun(trying, *words)
    assert trying.shell("true") == 223
    said = capfd.readouterr().err
    assert said.startswith(f"card-try: {trying.folder} is on gex already, and {what}") and " rm " not in said and said.endswith(". Nothing was sent\n")
    assert typed(said.partition(what)[2].rpartition(". Nothing was sent")[0], tmp_path) == 0
    child.stderr.read()
    assert child.wait() == 225 and not trying.folder.exists()


def test_a_folder_left_while_card_does_not_answer_is_to_be_looked_at_first(trying, capfd):  # noqa: F811
    trying.folder.mkdir()
    (trying.site.queue / "state.json").write_text("{", encoding="utf-8")
    assert trying.shell("true", "--no-card") == 223
    assert capfd.readouterr().err == (f"card-try: {trying.folder} is on gex already, and whether a job still runs in it cannot be told, as card there does not answer: look first: {trying.line('server-card', 'status')}. Nothing was sent\n")


def test_a_folder_that_could_not_be_taken_away_goes_by_the_lines_that_are_said(trying, capfd, tmp_path):  # noqa: F811
    assert trying.shell("mkdir shut; echo x > shut/a; chmod 500 shut; exit 3") == 226
    said = capfd.readouterr().err.splitlines()[-1]
    writable, away = said.partition("make its folders writable: ")[2].split(", then: ")
    assert writable == trying.line("server-run", "--args", "chmod", "-R", "u+rwX", str(trying.folder)) and away == trying.take_away()
    assert (typed(writable, tmp_path), typed(away, tmp_path)) == (0, 0) and not trying.folder.exists()


def test_stopped_by_hand_when_all_was_home_only_the_folder_is_named(trying, monkeypatch, capfd):  # noqa: F811
    from servertools import cardtry

    def interrupted(_self):
        raise KeyboardInterrupt
    monkeypatch.setattr(cardtry.Trial, "take_away", interrupted)
    assert trying.shell("exit 3") == 226
    assert capfd.readouterr().err.splitlines()[-1] == f"card-try: stopped by hand when all was home: the command ended with exit 3, but {trying.folder} on gex may still be there: {trying.take_away()}"
    assert shlex.split(trying.take_away())[-1] == str(trying.folder)


# The window closed once the clearing up has begun (gardener's reading of 0eef736, 26 December 2026, mend 2; Settled 307)

def test_a_window_closed_after_ctrl_c_does_not_break_the_clearing_up_off(trying, monkeypatch):  # noqa: F811
    lose(trying, monkeypatch, "stop", 0)
    process, window = in_a_window(trying, *LONG)
    shown_until(window, b"starts:")
    time.sleep(0.5)
    trying.site.ssh_fails.write_text("1\n", encoding="utf-8")
    os.write(window, b"\x03")
    shown_until(window, b"is ended then")
    os.close(window)
    os.waitpid(process, 0)
    assert left(trying) == ([], False)


@pytest.mark.parametrize("step", ["get", "rm"])
def test_a_step_that_lost_its_ssh_to_a_closed_window_is_made_once_more(trying, monkeypatch, capfd, step):  # noqa: F811
    """The kernel's hangup ends the ssh and the tar of that moment too, here when they had done their work and could not say so."""
    from servertools import servercopy
    real, made = servercopy.main, []

    def hung_up(argv, **more):
        code = real(argv, **more)
        if step in argv:
            made.append(argv)
            if len(made) == 1:
                os.kill(os.getpid(), signal.SIGHUP)
                return 156
        return code
    monkeypatch.setattr(servercopy, "main", hung_up)
    assert trying.shell("exit 3") == 3
    assert len(made) == 2 and trying.brought() == ["output.log"] and not trying.folder.exists()
    assert capfd.readouterr().err.splitlines()[-1] == "card-try: the command ended with exit 3"


def test_a_step_that_fails_with_no_window_closed_is_not_made_again(trying, monkeypatch):  # noqa: F811
    from servertools import servercopy
    made = []
    monkeypatch.setattr(servercopy, "main", lambda argv, **_more: made.append(argv) or 156)
    assert trying.shell("exit 3") == 226 and len(made) == 1


# The runner of a command without the card is gone (mend 3): nothing is ended by a number alone

def runner_of(trying):  # noqa: F811
    """The numbers that the runner noted: its own, and the command's."""
    lines = (trying.folder / "runner").read_text(encoding="utf-8").splitlines()
    return int(lines[0]), int(lines[2])


GONE = "card-try: what ran the command on gex is gone (it was killed, or gex was restarted), so how the command ended is not known. "


def test_where_the_runner_alone_was_killed_what_goes_on_is_named_and_the_line_ends_it(trying, tmp_path):  # noqa: F811
    child = begun(trying, "--no-card")
    runner, command = runner_of(trying)
    os.kill(runner, signal.SIGKILL)
    said = heard_until(child, "what ran the command")[-1]
    assert child.wait() == 227
    assert said.startswith(f"{GONE}Of the command there still runs: {command} sleep 40. All of it stays in {trying.folder} there. To end it: ")
    end, _, rest = said.partition("To end it: ")[2].partition(" Once it has ended, bring it home: ")
    assert trying.shell("true") == 223          # and the folder is not offered for removal while it runs
    assert typed(end, tmp_path) == 0
    with pytest.raises(ProcessLookupError):
        os.kill(command, 0)
    assert typed(end, tmp_path) == 0
    get, away = rest.strip().split(", then take it away: ")
    assert (typed(get, tmp_path), typed(away, tmp_path)) == (0, 0) and not trying.folder.exists()


def test_where_the_runner_is_gone_and_the_command_too_no_line_ends_anything(trying):  # noqa: F811
    child = begun(trying, "--no-card")
    runner, command = runner_of(trying)
    os.kill(runner, signal.SIGKILL)
    os.kill(command, signal.SIGKILL)
    said = heard_until(child, "what ran the command")[-1]
    assert child.wait() == 227
    assert said.startswith(f"{GONE}Nothing of it runs there any more. All of it stays in {trying.folder} there. Bring it home: ") and "To end it" not in said


def test_stopped_by_hand_what_the_dead_runner_left_running_is_ended_too(trying, monkeypatch):  # noqa: F811
    lose(trying, monkeypatch, '"do": "gather"', 0)
    child = begun(trying, "--no-card")
    runner, command = runner_of(trying)
    trying.site.ssh_fails.write_text("1\n", encoding="utf-8")
    os.kill(runner, signal.SIGKILL)
    heard_until(child, "was lost: trying again")
    child.send_signal(signal.SIGINT)
    assert heard_until(child, "what ran the command")[-1].startswith(f"{GONE}Nothing of it runs there any more. ") and child.wait() == 227
    with pytest.raises(ProcessLookupError):
        os.kill(command, 0)


def test_a_folder_that_a_try_may_be_bringing_home_is_said_to_be_so(trying, capfd):  # noqa: F811
    home = f"{ID}-20261226T200000Z"
    (trying.folder / home).mkdir(parents=True)
    assert trying.shell("true") == 223
    assert capfd.readouterr().err == (f"card-try: {trying.folder} is on gex already, and a try may be bringing it home just now ({home} lies in it): wait until that has ended; if none does, bring home what is wanted, then take it away: "
                                      f"{trying.take_away()}. Nothing was sent\n")


@pytest.mark.parametrize("silent, code", [(2, 3), (3, 227)])
def test_a_card_that_does_not_say_how_it_ended_is_asked_again_before_that_is_final(trying, quick, monkeypatch, silent, code):  # noqa: F811
    from servertools import cardtry
    there, asked = cardtry.Trial.there, []

    def answered(self, what, **words):
        if what == "gather" and len(asked) < silent:
            asked.append(what)
            return {"how": "not known", "exit": None, "number": None}
        return there(self, what, **words)
    monkeypatch.setattr(cardtry.Trial, "there", answered)
    assert trying.shell("exit 3", clock=quick) == code and len(asked) == silent


def test_a_window_closed_in_the_middle_of_the_copy_home_leaves_nothing_there(trying, monkeypatch, tmp_path):  # noqa: F811
    """The kernel's hangup reaches the ssh and the tar of that moment as well."""
    wait = tmp_path / "the server's tar waits"
    wait.write_text("", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_TAR_WAITS", str(wait))
    process, window = in_a_window(trying, "--keep", "*.log", "HEAD", "--", "sh", "-c", "echo x > a.log; exit 3")
    until = time.monotonic() + 20
    while not (tmp_path / "the server's tar waits.now").exists() and time.monotonic() < until:
        time.sleep(0.02)
    os.close(window)
    time.sleep(0.5)
    wait.unlink()
    _, status = os.waitpid(process, 0)
    assert (os.WEXITSTATUS(status), left(trying)) == (3, ([], False)) and trying.brought() == ["files/a.log", "output.log"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_after_a_hangup_nothing_is_written_to_a_terminal_that_still_seems_to_be_there(monkeypatch):
    """The signal comes a moment before the terminal is gone: seen with a real ssh, 26 December 2026. A line of server-copy's a second later then broke the clearing up off."""
    from servertools import cardtry
    nowhere = []
    monkeypatch.setattr(cardtry.os, "isatty", lambda _number: True)
    monkeypatch.setattr(cardtry, "_to_nowhere", nowhere.append)
    monkeypatch.setattr(cardtry.signal, "signal", lambda *_: None)
    stops = cardtry.Stops()
    stops.clearing = True
    stops.hear(signal.SIGHUP, None)
    assert nowhere == [1, 2] and stops.once_more()
