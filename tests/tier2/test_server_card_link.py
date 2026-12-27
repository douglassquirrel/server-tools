"""Tier 2: server-card `run` and `wait` when the connection is lost: the job goes on at the server and is waited for over a new connection (Request 17, part
2; film-director's three tests: a cut while the job waits its turn, a cut longer than the window, a job that ended meanwhile). The stand-in ssh gives call
N the answer in the files N, N.err and N.code; the clock is the test's."""
import io
import signal
import subprocess

import pytest
from conftest import CARD

from servertools import servercard, servercardlink

QUEUED = 'card: job 417 "scene 3: is queued. yes" (film) is queued.\n'
WAITS = "card: job 417 waits: 1 job goes first.\n"
GOES_ON = "server-card: job 417 goes on at gex: when it has ended, its whole output follows, from its beginning.\n"
LOST = "server-card: the connection to gex was lost: trying again in 5s.\n"
RESET = "Read from remote host 203.0.113.7: Connection reset by peer\n"
UNREACHABLE = ("server-card: cannot reach server gex (ssh exit 255): it may be stopped, or this network not let in. server-card never starts a "
               "server.")


class Clock:
    """A clock that moves only when it is slept on."""

    time = 0.0
    slept = None

    @classmethod
    def now(cls):
        return cls.time

    @classmethod
    def sleep(cls, seconds):
        cls.slept.append(seconds)
        cls.time += seconds


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(Clock, "time", 0.0)
    monkeypatch.setattr(Clock, "slept", [])
    monkeypatch.setattr(servercardlink, "Clock", Clock)
    return Clock


@pytest.fixture
def calls(site, tmp_path, monkeypatch):
    """calls(OUT, ERR, CODE), ...: the server's answers, in turn; a call past the last one fails as a lost connection does."""
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))

    def write(*answers, then=(("", "", 255),) * 200):
        for number, (out, err, code) in enumerate([*answers, *then], 1):
            (folder / str(number)).write_text(out, encoding="utf-8")
            (folder / f"{number}.err").write_text(err, encoding="utf-8")
            (folder / f"{number}.code").write_text(str(code), encoding="utf-8")
    return write


def run_job(*flags):
    return servercard.main([*flags, "run", "--name", "scene 3", "--who", "film", "--limit", "1h", "--", "make", "it's"])


def asked(site):
    """What each ssh call asked of the server."""
    return [call[-1] for call in site.ssh_calls()]


# run

def test_a_run_whose_connection_holds_is_as_it_was(site, calls, capfd):
    calls(("made\n", QUEUED + "card: job 417 ended with exit 3 after 5s.\n", 3))
    assert run_job() == 3
    said = capfd.readouterr()
    assert (said.out, said.err) == ("made\n", QUEUED + "card: job 417 ended with exit 3 after 5s.\n")
    assert len(site.ssh_calls()) == 1


def test_a_cut_while_the_job_waits_its_turn_is_survived_and_the_job_s_own_code_comes_back(site, calls, clock, capfd):
    calls(("", QUEUED + WAITS + RESET, 255), ("", "", 0), ("made\n", "job 417 (film) ended at 09:14Z with exit 3 after 2m: make\n", 3))
    assert run_job() == 3
    said = capfd.readouterr()
    assert said.out == "made\n"
    assert said.err == (QUEUED + WAITS + RESET + GOES_ON + LOST + "server-card: connected to gex again, after 5s.\n"
                        "job 417 (film) ended at 09:14Z with exit 3 after 2m: make\n")
    run, probe, wait = asked(site)
    assert "run --name" in run and probe == "true"
    assert " wait 417 --output" in wait and "make" not in wait
    assert clock.slept == [5]


def test_several_cuts_and_tries_that_fail(site, calls, clock, capfd):
    lost = ("", "ssh: connect to host 203.0.113.7 port 22: Operation timed out\n", 255)
    calls(("", QUEUED + RESET, 255), lost, lost, ("", "", 0), ("half", RESET, 255), ("", "", 0), ("whole\n", "", 0))
    assert run_job() == 0
    said = capfd.readouterr()
    assert said.out == "halfwhole\n"
    assert "Operation timed out" not in said.err       # ssh's own line at each try would hide what server-card says
    assert clock.slept == [5, 10, 20, 5]
    assert [text for text in asked(site) if text == "true"] == ["true"] * 4


def test_a_cut_longer_than_half_an_hour_ends_as_before_and_names_the_job(site, calls, clock, capfd):
    calls(("", QUEUED + RESET, 255))
    assert run_job() == 143
    lines = capfd.readouterr().err.splitlines()
    assert lines[-2:] == ["server-card: no connection to gex for 30m: giving up.",
                          "server-card: job 417 goes on at gex all the same: server-card wait 417 --output gives its exit code and output."]
    assert 1800 <= clock.time < 1830


def test_a_server_that_was_never_reached_is_said_at_once_with_a_word_about_the_queue(site, calls, clock, capfd):
    calls(("", "ssh: connect to host 203.0.113.7 port 22: Connection timed out\n", 255))
    assert run_job() == 143
    assert capfd.readouterr().err.splitlines()[-1] == UNREACHABLE + servercardlink.MAYBE_QUEUED
    assert len(site.ssh_calls()) == 1 and clock.slept == []


def test_a_job_whose_own_exit_code_is_255_is_no_lost_connection(site, calls, capfd):
    calls(("", QUEUED + servercardlink.OWN_255 + "\n", 255))
    assert run_job() == 255
    assert len(site.ssh_calls()) == 1


def test_255_from_the_wait_after_a_cut_is_the_job_s_too(site, calls, capfd):
    calls(("", QUEUED + RESET, 255), ("", "", 0), ("", servercardlink.OWN_255 + "\n", 255))
    assert run_job() == 255
    assert len(site.ssh_calls()) == 3


def test_the_job_is_gone_when_the_server_answers_again(site, calls, capfd):
    calls(("", QUEUED + RESET, 255), ("", "", 0), ("", "card: there is no job 417\n", 125))
    assert run_job() == 125


def test_run_as_is_kept_for_the_wait(site, calls):
    calls(("", QUEUED + RESET, 255), ("", "", 0), ("", "", 0))
    assert run_job("--run-as", "miao") == 0
    assert asked(site)[2].startswith("sudo -n -u miao -- ")


def test_a_dead_link_is_noticed_in_a_minute(site, calls):
    calls(("", QUEUED, 0))
    run_job()
    [call] = site.ssh_calls()
    assert "ServerAliveInterval=15" in call and "ServerAliveCountMax=4" in call
    assert "StrictHostKeyChecking=yes" in call and "BatchMode=yes" in call


def card_is(monkeypatch, command):
    """Put this command in the place of card on the server; whatever else is quoted for the server is quoted as it is."""
    real = servercardlink.servers.remote
    monkeypatch.setattr(servercardlink.servers, "remote", lambda words: real(words) if words[0] == "echo" or words[:2] == ["sh", "-c"] else command)


def test_an_exit_code_255_of_card_s_own_is_marked_by_the_server_for_real(site, capfd, monkeypatch):
    card_is(monkeypatch, "sh -c 'echo said; exit 255'")
    assert run_job() == 255
    said = capfd.readouterr()
    assert said.out == "said\n"
    assert said.err == servercardlink.OWN_255 + "\n"


@pytest.mark.parametrize("code", [0, 3, 124])
def test_any_other_code_comes_back_unmarked_for_real(site, capfd, monkeypatch, code):
    card_is(monkeypatch, f"sh -c 'exit {code}'")
    assert run_job() == code
    assert capfd.readouterr().err == ""


# wait

def test_a_wait_survives_a_cut_too(site, calls, capfd):
    calls(("", "", 0), ("", RESET, 255), ("", "", 0), ("job 9 (film) ended\n", "", 4))
    assert servercard.main(["wait", "9"]) == 4
    said = capfd.readouterr()
    assert said.out == "job 9 (film) ended\n"
    assert said.err == RESET + LOST + "server-card: connected to gex again, after 5s.\n"
    assert all(" wait 9" in text for text in asked(site)[1::2])


def test_a_wait_on_a_server_that_does_not_answer_is_said_at_once(site, calls, clock, capfd):
    calls()
    assert servercard.main(["wait", "9"]) == 143
    assert capfd.readouterr().err.splitlines()[-1] == UNREACHABLE
    assert asked(site) == ["true"] and clock.slept == []


def test_a_wait_gives_up_after_half_an_hour(site, calls, capfd):
    calls(("", "", 0), ("", RESET, 255))
    assert servercard.main(["wait", "9"]) == 143
    assert capfd.readouterr().err.splitlines()[-1] == "server-card: no connection to gex for 30m: giving up."


def test_the_other_verbs_are_asked_once_as_before(site, calls, capfd):
    calls()
    assert servercard.main(["status"]) == 143
    assert asked(site) and len(asked(site)) == 1


def test_ctrl_c_says_that_the_job_goes_on(site, calls, monkeypatch, capfd):
    calls(("", QUEUED + RESET, 255))

    def interrupted(seconds):
        raise KeyboardInterrupt
    monkeypatch.setattr(Clock, "sleep", staticmethod(interrupted))
    assert run_job() == 130
    assert capfd.readouterr().err.splitlines()[-1] == (
        "server-card: stopped waiting. Job 417 goes on at gex: server-card wait 417 --output gives its exit code and output, server-card stop 417 "
        "stops it.")


# the bytes

class Trickle(io.RawIOBase):
    """A stream that gives its bytes in the pieces it was made with."""

    def __init__(self, *pieces):
        self.pieces = list(pieces)

    def read1(self, size=-1):
        return self.pieces.pop(0) if self.pieces else b""

    read = read1


def test_what_card_says_is_passed_on_byte_for_byte_as_it_comes():
    pieces = [b"card: job 4", b"17 (film) is que", b"ued.\nprogress 10%\r", b"progress 20%\r\xff\xfe", b"\ncard: job 5 (x) is queued.\n"]
    out = io.BytesIO()
    assert servercardlink.pass_on(Trickle(*pieces), out) == (417, False)     # the first one is ours; a later line may be the job's own words
    assert out.getvalue() == b"".join(pieces)


def test_a_piece_is_passed_on_before_the_next_is_asked_for():
    out = io.BytesIO()
    seen = []

    class Watched(Trickle):
        def read1(self, size=-1):
            seen.append(out.getvalue())
            return super().read1(size)
        read = read1
    servercardlink.pass_on(Watched(b"half a li", b"ne\n"), out)
    assert seen == [b"", b"half a li", b"half a line\n"]


def test_the_mark_of_card_s_own_255_is_seen_when_cut_in_two():
    mark = servercardlink.OWN_255.encode()
    assert servercardlink.pass_on(Trickle(b"x\n" + mark[:9], mark[9:] + b"\n"), io.BytesIO()) == (None, True)


# An ssh that a signal ended (cast-tools' find, 25 December 2026): the job goes on at the server just as after a cut

@pytest.mark.parametrize("number", [9, 15])
def test_an_ssh_that_a_signal_ended_is_a_lost_connection_and_not_the_jobs_end(site, calls, capfd, number):
    calls(("", QUEUED, -number), ("", "", 0), ("made\n", "", 3))
    assert run_job() == 3
    said = capfd.readouterr()
    assert said.out == "made\n" and said.err.startswith(f"{QUEUED}server-card: ssh was ended here, by signal {number}: that is no end of the job.\n{GOES_ON}{LOST}")


def test_so_it_is_in_a_wait_and_while_the_server_is_asked_whether_it_answers(site, calls, clock, capfd):
    calls(("", "", 0), ("", "", -9), ("", "", -9), ("", "", 0), ("", "", -9), ("", "", 0), ("made\n", "", 0))
    assert servercard.main(["wait", "417", "--output"]) == 0
    assert capfd.readouterr().out == "made\n" and clock.slept == [5, 10, 5]


def test_one_that_ended_before_the_job_was_queued_does_not_say_that_the_server_was_not_reached(site, calls, capfd):
    calls(("", "", -9))
    assert run_job() == 143
    assert capfd.readouterr().err == ("server-card: ssh was ended here, by signal 9: that is no end of the job.\n"
                                      "server-card: the job may be queued all the same: look at server-card status before you run it again.\n")


def test_ctrl_c_while_the_connection_holds_says_so_too(site):
    """Before, the person saw a traceback, and nothing of the job that went on."""
    signal.signal(signal.SIGINT, signal.default_int_handler)          # a suite run in the background was started with Ctrl-C unheard, and so would the program be
    program = subprocess.Popen([str(CARD.parent / "server-card"), "run", "--name", "scene 3", "--who", "film", "--limit", "1m", "--", "sleep", "2"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    assert any("starts: sleep 2" in line for line in program.stderr)
    program.send_signal(signal.SIGINT)
    rest = program.stderr.read()
    assert (program.wait(), rest.splitlines()[0]) == (130, "server-card: stopped waiting. Job 1 goes on at gex: server-card wait 1 --output gives its exit code and output, server-card stop 1 stops it.")
