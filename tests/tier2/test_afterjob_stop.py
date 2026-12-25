"""Tier 2: after-job --stop stops the server only when every check passes."""
import pytest
from conftest import START, ended_job, other_job

from servertools import afterjob


def after(clock, *args):
    return afterjob.main(list(args), clock=clock)


def last_line(capsys):
    return capsys.readouterr().out.splitlines()[-1]


def test_stops_the_server_when_every_check_passes_and_says_its_state(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    code = after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home),
                 "--stop")
    assert code == 0
    assert site.stopped.read_text(encoding="utf-8") == "stop now\n"
    out = capsys.readouterr().out.splitlines()
    assert out[-4:] == [
        "08:00:00Z gex: safe to stop: card is idle and nobody is logged in.",
        "08:00:00Z gex: stop: stopping the server",
        "08:00:00Z gex: state: stopped",
        "08:00:00Z gex: stopped gex after job 7.",
    ]


def test_does_not_stop_while_another_job_waits(clock, site, stand_in_process, capsys):
    site.card_state([other_job(8, stand_in_process, who="film-director", state="waiting")],
                    ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 126
    assert last_line(capsys) == (
        "08:00:00Z gex: not stopped: card on gex has job 8 (film-director) waiting.")
    assert not site.stopped.exists()


def test_does_not_stop_while_a_job_runs(clock, site, stand_in_process, capsys):
    site.card_state([other_job(8, stand_in_process, who="squirrel")], ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 126
    assert last_line(capsys) == "08:00:00Z gex: not stopped: card on gex has job 8 (squirrel) running."
    assert not site.stopped.exists()


def test_does_not_stop_while_the_card_is_reserved(clock, site, capsys):
    site.card_state(reservation={"who": "squirrel", "until": START + 3600}, ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 126
    assert last_line(capsys) == (
        "08:00:00Z gex: not stopped: card on gex is reserved for squirrel until 09:00Z.")
    assert not site.stopped.exists()


def test_does_not_stop_while_someone_is_logged_in(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    site.who.write_text("squirrel pts/0 2027-01-15 07:40 (198.51.100.4)\n"
                        "squirrel pts/1 2027-01-15 07:41 (198.51.100.4)\n", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7", "--stop") == 126
    assert last_line(capsys) == "08:00:00Z gex: not stopped: squirrel is logged in on gex."
    assert not site.stopped.exists()


def test_stops_when_only_those_it_is_told_to_ignore_are_logged_in(clock, site):
    site.card_state(ended=[ended_job(7)])
    site.who.write_text("ubuntu pts/0 2027-01-15 07:40 (198.51.100.4)\n", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7", "--stop", "--ignore-user", "ubuntu") == 0
    assert site.stopped.exists()


def test_does_not_stop_when_the_job_failed(clock, site, capsys):
    site.card_state(ended=[ended_job(7, code=2)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 124
    assert not site.stopped.exists()


def test_does_not_stop_when_a_copy_failed(clock, site):
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.server / "missing"),
                 str(site.home), "--stop") == 125
    assert not site.stopped.exists()


def test_a_failed_stop_command_is_exit_127_and_its_state_is_not_asked(clock, site, capsys,
                                                                      monkeypatch):
    monkeypatch.setenv("AFTER_TEST_STOP_EXIT", "3")
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 127
    out = capsys.readouterr().out.splitlines()
    assert "state: stopped" not in "\n".join(out)
    assert out[-1] == "08:00:00Z gex: the stop command failed (exit 3): the server may still be running."


def test_a_failed_state_command_is_exit_127(clock, site, capsys, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_STATE_EXIT", "4")
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 127
    assert last_line(capsys) == (
        "08:00:00Z gex: the stop command ran, but the state command failed (exit 4): look at the "
        "server's state yourself.")


def test_a_stop_command_that_cannot_start_is_exit_127(clock, site, capsys):
    site.settings.write_text(site.settings.read_text(encoding="utf-8").replace(
        "stop-server", "no-such-stop-command"), encoding="utf-8")
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 127
    assert "the stop command could not start" in last_line(capsys)


def test_refuses_stop_before_connecting_when_the_server_has_no_stop_or_state(clock, site, capsys):
    site.write_settings(stop=False)
    assert after(clock, "gex", "--card-job", "7", "--stop") == 120
    assert capsys.readouterr().err.startswith("after-job: server gex has no stop in ")
    site.write_settings(state=False)
    assert after(clock, "gex", "--card-job", "7", "--stop") == 120
    assert site.ssh_calls() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_does_not_stop_when_who_fails(clock, site, capsys, monkeypatch, tmp_path):
    site.card_state(ended=[ended_job(7)])
    ask = afterjob.Run.ask
    monkeypatch.setattr(afterjob.Run, "ask", lambda self, words, **more: (127, "sh: who: not found\n") if words == ["who"] else ask(self, words, **more))
    assert after(clock, "gex", "--card-job", "7", "--stop") == 126
    assert last_line(capsys) == "08:00:00Z gex: not stopped: cannot tell whether anybody is logged in on gex (who ended with exit 127)."
    assert not site.stopped.exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_reservation_that_waits_for_a_job_is_said_without_a_time(clock, site, capsys):
    site.card_state(reservation={"who": "ana", "until": None, "duration": 3600, "after_job": 9}, ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--stop") == 126
    assert last_line(capsys) == "08:00:00Z gex: not stopped: card on gex is reserved for ana once job 9 ends."
