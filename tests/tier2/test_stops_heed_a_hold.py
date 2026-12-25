"""Tier 2: a stop of a server heeds a `card hold` (PLAN.md, "card hold"): work goes on though the card may be empty just now. An unattended stop refuses and names the hold; the dialog of a stop by hand
names it; the planned stop waits for its end, at most until the plan's own time; card status says so."""
import json
import shlex

import pytest
from conftest import (
    OLD_ADDRESS,
    START,
    STUBS,
    card_main,
    end,
    ended_job,
    other_job,
    read_state,
    with_card,
    write_state,
)

from servertools import afterjob, awsserver, nebiusserver

HOLD = {"id": 1, "who": "film", "what": "the third film", "since": START - 3600, "until": START + 3600}
WORDS = "hold 1, film, since 07:00Z until 09:00Z: the third film"
IDLE_HELD = json.dumps({"reservation": None, "running": None, "waiting": [], "ended": [], "reservations_waiting": [], "memory": None, "holds": [HOLD]})
BUSY_HELD = json.dumps({"reservation": None, "running": {"id": 7, "who": "lab"}, "waiting": [], "ended": [], "reservations_waiting": [], "memory": None, "holds": [HOLD]})


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def with_holds(folder, *holds):
    """Put these holds in card's state."""
    (folder / "state.json").write_text(json.dumps({**read_state(folder), "holds": list(holds), "next_hold": len(holds) + 1}), encoding="utf-8")


def after(clock, *args):
    return afterjob.main(["gex", "--card-job", "7", *args], clock=clock)


def last_line(capsys):
    return capsys.readouterr().out.splitlines()[-1]


# after-job --stop

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_after_job_does_not_stop_a_server_with_a_hold_and_names_it(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    with_holds(site.queue, HOLD)
    assert after(clock, "--stop") == 126
    assert last_line(capsys) == f"08:00:00Z gex: not stopped: work is going on on gex: {WORDS}."
    assert not site.stopped.exists()


def test_after_job_stops_a_server_whose_hold_has_run_out(clock, site):
    site.card_state(ended=[ended_job(7)])
    with_holds(site.queue, {**HOLD, "since": 1, "until": 2})         # long over on the server's own clock, which is the real one here
    assert after(clock, "--stop") == 0
    assert site.stopped.exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dry_run_of_after_job_names_the_hold(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    with_holds(site.queue, HOLD)
    assert after(clock, "--stop", "--dry-run") == 0
    assert f"as things are now, it would not: work is going on on gex: {WORDS}." in capsys.readouterr().out


def asked(monkeypatch, late=0):
    """What after-job asks of the server, in order; its first question after `who` is answered this many seconds late."""
    questions, ask = [], afterjob.Run.ask

    def recorded(run, words, **more):
        if questions and questions[-1] == "who" and questions.count("who") == 1:
            run.clock.sleep(late)
        questions.append("who" if words == ["who"] else "card")
        return ask(run, words, **more)

    monkeypatch.setattr(afterjob.Run, "ask", recorded)
    return questions


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_after_job_asks_card_last_so_that_its_answer_is_fresh_when_the_server_is_stopped(clock, site, monkeypatch):
    site.card_state(ended=[ended_job(7)])
    questions = asked(monkeypatch)
    assert after(clock, "--stop") == 0
    assert questions == ["card", "who", "card"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_after_job_asks_both_again_when_the_second_answer_was_long_in_coming(clock, site, monkeypatch):
    site.card_state(ended=[ended_job(7)])
    questions = asked(monkeypatch, late=1800)
    assert after(clock, "--stop") == 0
    assert questions == ["card", "who", "card", "who", "card"]


# vmiao-server and ning-server

def allowed(site, clock, server):
    site.dialog(out="button returned:Allow, gave up:false\n")
    assert server(["allow-stop"], clock=clock) == 0


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_unattended_stop_refuses_at_a_hold_and_keeps_the_ok(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, IDLE_HELD, monkeypatch=monkeypatch)
    allowed(aws_site, clock, awsserver.main)
    aws_site.describe(("running", OLD_ADDRESS), "stopped")
    aws_site.answer("stop-instances", 1)
    assert aws_server(clock, "stop", "--unattended") == 181
    assert capfd.readouterr().err.endswith(f"vmiao-server: an unattended stop would cut off work that is going on ({WORDS}): not stopped; the OK given ahead is kept\n")
    assert (aws_site.log / "aws-server-stop-allowed.json").exists() and "stop-instances" not in aws_site.aws_verbs()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_unattended_stop_of_ning_refuses_at_a_hold_too(ning_site, clock, capfd, monkeypatch):
    with_card(ning_site, IDLE_HELD, monkeypatch=monkeypatch)
    allowed(ning_site, clock, nebiusserver.main)
    ning_site.instance("RUNNING", "STOPPED")
    assert nebiusserver.main(["stop", "--unattended"], clock=clock) == 181
    assert capfd.readouterr().err.endswith(f"ning-server: an unattended stop would cut off work that is going on ({WORDS}): not stopped; the OK given ahead is kept\n")
    assert "compute-instance-stop" not in ning_site.commands()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_unattended_stop_names_the_jobs_first_and_the_hold_after(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, BUSY_HELD, monkeypatch=monkeypatch)
    allowed(aws_site, clock, awsserver.main)
    aws_site.describe(("running", OLD_ADDRESS), "stopped")
    assert aws_server(clock, "stop", "--unattended") == 181
    assert f"would cut off work on the card (job 7 running for lab) and work that is going on ({WORDS}): not stopped" in capfd.readouterr().err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(("answer", "sentence"), [
    (IDLE_HELD, f" The card has been idle since 06:00Z (2 h 0 min). But work is going on: {WORDS}."),
    (BUSY_HELD, f" On the card: job 7 running for lab. A stop cuts that off. Work is going on too: {WORDS}.")])
def test_the_dialog_of_a_stop_by_hand_names_the_hold_and_the_answer_decides(aws_site, clock, monkeypatch, answer, sentence):
    with_card(aws_site, answer, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS), "stopped")
    aws_site.answer("stop-instances", 1)
    aws_site.dialog(out="button returned:Stop, gave up:false\n")
    assert aws_server(clock, "stop") == 0
    [call] = aws_site.calls("osascript")
    assert call[call.index("--") + 1].endswith(sentence)
    assert "stop-instances" in aws_site.aws_verbs()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_state_names_the_hold(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, IDLE_HELD, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out.endswith(f"card: idle since 2027-01-15T06:00Z (2 h 0 min); work going on: {WORDS}\n")
    assert aws_server(clock, "state", "--json") == 0
    assert json.loads(capfd.readouterr().out)["card"]["holds"] == [
        {"id": 1, "who": "film", "what": "the third film", "since": "2027-01-15T07:00:00Z", "until": "2027-01-15T09:00:00Z"}]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_holds_that_are_not_in_cards_form_are_an_answer_that_cannot_be_read(aws_site, clock, capfd, monkeypatch):
    with_card(aws_site, IDLE_HELD.replace('"until"', '"end"'), monkeypatch=monkeypatch)
    allowed(aws_site, clock, awsserver.main)
    aws_site.describe(("running", OLD_ADDRESS), "stopped")
    assert aws_server(clock, "stop", "--unattended") == 181
    assert "cannot tell what is on the card (card's answer is not in the form vmiao-server knows)" in capfd.readouterr().err


# The planned stop, on the server itself

@pytest.fixture
def stopped(folder, tmp_path, monkeypatch):
    """A card.conf with a SHUTDOWN that only writes down that it ran; the file it writes in."""
    path = tmp_path / "stopped"
    monkeypatch.setenv("AFTER_TEST_STOPPED", str(path))
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"SHUTDOWN={shlex.quote(str(STUBS / 'stop-server'))} shutdown -h +10\n")
    return path


def planned(clock, folder, process, *more):
    """A stop planned after job 5, which has ended."""
    write_state(folder, [other_job(5, process)], next_number=6)
    assert card_main(clock, "--dir", str(folder), "stop-after", "5", "--who", "lab", *more) == 0
    end(process)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_planned_stop_waits_for_a_hold_and_comes_once_it_has_run_out(clock, folder, stopped, stand_in_process):
    planned(clock, folder, stand_in_process)
    with_holds(folder, HOLD)
    card_main(clock, "--dir", str(folder), "release")
    assert not stopped.exists()
    clock.sleep(3601)
    card_main(clock, "--dir", str(folder), "release")
    assert stopped.read_text() == "stop shutdown -h +10\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_writing_a_hold_does_not_set_off_a_stop_that_is_due(clock, folder, stopped, stand_in_process):
    planned(clock, folder, stand_in_process)
    assert card_main(clock, "--dir", str(folder), "hold", "--who", "film", "--for", "1h", "the third film") == 0
    assert not stopped.exists()


def test_a_planned_stop_waits_for_a_hold_at_most_until_its_own_time(clock, folder, stopped, stand_in_process):
    planned(clock, folder, stand_in_process, "--within", "30m")
    with_holds(folder, HOLD)
    clock.sleep(1800)
    card_main(clock, "--dir", str(folder), "release")
    clock.sleep(3600)
    card_main(clock, "--dir", str(folder), "release")
    assert not stopped.exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_says_that_a_hold_keeps_the_server_up(clock, folder, stopped, stand_in_process, capsys):
    planned(clock, folder, stand_in_process)
    with_holds(folder, HOLD, {**HOLD, "id": 2, "who": "ana"})
    capsys.readouterr()
    card_main(clock, "--dir", str(folder), "status")
    [line] = [line for line in capsys.readouterr().out.splitlines() if line.startswith("Server stop")]
    assert line == "Server stop: after job 5 ends and the card is empty, until 20:00Z (lab). It waits for the end of hold 1 (film, until 09:00Z) and hold 2 (ana, until 09:00Z) too."
