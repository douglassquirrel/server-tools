"""Tier 2: whatever stops a server sees a run of server-job, which holds no card and which card knows nothing of: after-job --stop, an unattended stop, a stop by hand (named in its dialog) and card's planned stop."""
import json
import shlex
import shutil

import pytest
from conftest import (
    COSTING,
    OLD_ADDRESS,
    STUBS,
    card_main,
    end,
    ended_job,
    other_job,
    remove_setting,
    with_card,
    write_state,
)

from servertools import afterjob, awsserver, nebiusserver

IDLE = json.dumps({"reservation": None, "running": None, "waiting": [], "ended": [], "reservations_waiting": [], "memory": None})
GOES = "a run of server-job goes on {}: film-night1"


class Groups:
    """The control groups of the invented server: a run goes while its folder is there."""

    def __init__(self, root):
        self.root = root
        (root / "system.slice").mkdir(parents=True)

    def begin(self, name="film-night1"):
        (self.root / "system.slice" / f"server-job-{name}.service").mkdir()

    def end(self, name="film-night1"):
        (self.root / "system.slice" / f"server-job-{name}.service").rmdir()

    def hide(self):
        shutil.rmtree(self.root)


@pytest.fixture
def groups(tmp_path, monkeypatch):
    from servertools import serverjobruns
    monkeypatch.setattr(serverjobruns, "CGROUPS", str(tmp_path / "cgroup"))
    return Groups(tmp_path / "cgroup")


# after-job --stop

def after(clock, *args):
    return afterjob.main(["gex", "--card-job", "7", "--stop", *args], clock=clock)


def test_after_job_does_not_stop_a_server_on_which_a_run_goes_on(clock, site, groups, capsys):
    site.card_state(ended=[ended_job(7)])
    groups.begin()
    began = clock.now()
    assert after(clock) == 126
    lines = capsys.readouterr().out.splitlines()
    assert lines[-1] == f"08:10:00Z gex: not stopped: {GOES.format('gex')}." + COSTING
    assert lines[-2] == f"08:00:00Z gex: {GOES.format('gex')}: looking again each minute, for 10m."
    assert clock.now() - began == 600 and not site.stopped.exists()


def test_after_job_stops_once_the_run_that_the_job_came_from_has_ended_too(clock, site, groups):
    """A program that queues its jobs is often a run of server-job itself, and ends a moment after its last job."""
    site.card_state(ended=[ended_job(7)])
    groups.begin()
    clock.at(90, groups.end)
    assert after(clock) == 0
    assert site.stopped.exists()


def test_after_job_waits_for_no_run_where_a_card_job_keeps_the_server_up_anyway(clock, site, groups, capsys, stand_in_process):
    site.card_state(jobs=[other_job(8, stand_in_process, state="waiting")], ended=[ended_job(7)])
    groups.begin()
    assert after(clock) == 126
    assert "card on gex has job 8" in capsys.readouterr().out.splitlines()[-1]
    assert clock.now() < 1_800_000_060


def test_after_job_does_not_stop_a_server_that_cannot_tell_of_its_runs(clock, site, groups, capsys):
    site.card_state(ended=[ended_job(7)])
    groups.hide()
    assert after(clock) == 126
    assert capsys.readouterr().out.splitlines()[-1].endswith("not stopped: whether a run of server-job goes on gex cannot be told." + COSTING)
    assert not site.stopped.exists()


def test_a_dry_run_of_after_job_names_the_run_and_does_not_wait(clock, site, groups, capsys):
    site.card_state(ended=[ended_job(7)])
    groups.begin()
    assert after(clock, "--dry-run") == 0
    assert f"as things are now, it would not: {GOES.format('gex')}." in capsys.readouterr().out
    assert clock.now() == 1_800_000_000


# vmiao-server and ning-server

@pytest.fixture(params=["vmiao", "ning"])
def rented(request, monkeypatch, clock, groups):
    """(the site, its command's main, its name, set it running and then stopped, whether it was asked to stop)"""
    site = request.getfixturevalue({"vmiao": "aws_site", "ning": "ning_site"}[request.param])
    with_card(site, IDLE, monkeypatch=monkeypatch)
    if request.param == "vmiao":
        site.describe(("running", OLD_ADDRESS), "stopped")
        site.answer("stop-instances", 1)
        return site, lambda *words: awsserver.main(list(words), clock=clock), "vmiao-server", lambda: "stop-instances" in site.aws_verbs()
    site.instance("RUNNING", "STOPPED")
    site.answer("compute-instance-stop", 1, out='{"id": "computeoperation-e00stop"}\n')
    return site, lambda *words: nebiusserver.main(list(words), clock=clock), "ning-server", lambda: "compute-instance-stop" in site.commands()


def allowed(site, command):
    site.dialog(out="button returned:Allow, gave up:false\n")
    assert command("allow-stop") == 0


def test_an_unattended_stop_refuses_while_a_run_goes_and_keeps_the_ok(rented, groups, capfd):
    site, command, prog, asked = rented
    groups.begin()
    allowed(site, command)
    assert command("stop", "--unattended") == 181
    assert capfd.readouterr().err.endswith(f"{prog}: an unattended stop would cut off a run of server-job (film-night1): not stopped; the OK given ahead is kept\n")
    assert not asked() and next(path.name for path in site.log.iterdir() if "allowed" in path.name).endswith(".json")


def test_an_unattended_stop_refuses_where_it_cannot_tell_of_the_runs(rented, groups, capfd):
    site, command, prog, asked = rented
    groups.hide()
    allowed(site, command)
    assert command("stop", "--unattended") == 181
    assert capfd.readouterr().err.endswith(f"{prog}: an unattended stop cannot tell whether a run of server-job goes: not stopped; the OK given ahead is kept\n")
    assert not asked()


def test_an_unattended_stop_goes_ahead_where_no_run_goes(rented_without_groups):
    site, command, _prog, asked = rented_without_groups
    allowed(site, command)
    assert command("stop", "--unattended") == 0
    assert asked()


@pytest.fixture
def rented_without_groups(aws_site, clock, monkeypatch):
    with_card(aws_site, IDLE, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS), "stopped")
    aws_site.answer("stop-instances", 1)
    return aws_site, lambda *words: awsserver.main(list(words), clock=clock), "vmiao-server", lambda: "stop-instances" in aws_site.aws_verbs()


@pytest.mark.parametrize("so, words, shown", [
    ("begin", " A run of server-job goes: film-night1. A stop cuts it off.", "; a run of server-job goes: film-night1\n"),
    ("hide", " Whether a run of server-job goes cannot be told.", "; whether a run of server-job goes cannot be told\n")])
def test_the_dialog_of_a_stop_by_hand_names_the_run_and_the_answer_decides(rented, groups, capfd, so, words, shown):
    site, command, _prog, asked = rented
    getattr(groups, so)()
    site.dialog(out="button returned:Stop, gave up:false\n")
    assert command("stop") == 0
    [call] = site.calls("osascript")
    assert call[call.index("--") + 1].endswith(words)
    assert shown in capfd.readouterr().out and asked()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("why", ["card fails", "no card line"])
def test_the_dialog_names_the_run_where_card_gives_no_answer_too(rented, groups, monkeypatch, why):
    site, command, _prog, asked = rented
    if why == "card fails":
        with_card(site, "", exit=1, monkeypatch=monkeypatch)
    else:
        remove_setting(site.settings, "card")
    groups.begin()
    site.dialog(out="button returned:Stop, gave up:false\n")
    assert command("stop") == 0
    [call] = site.calls("osascript")
    assert call[call.index("--") + 1].endswith(" What is on the card could not be asked. A run of server-job goes: film-night1. A stop cuts it off.") and asked()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_server_that_does_not_answer_is_asked_once_and_the_dialog_says_what_is_not_known(rented, groups, monkeypatch, tmp_path):
    site, command, _prog, asked = rented
    fails = tmp_path / "ssh fails"
    fails.write_text("9\n", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_SSH_FAILS", str(fails))
    site.dialog(out="button returned:Stop, gave up:false\n")
    assert command("stop") == 0
    [call] = site.calls("osascript")
    assert call[call.index("--") + 1].endswith(" What is on the card could not be asked. Whether a run of server-job goes cannot be told.")
    assert site.ssh_log.read_bytes().count(b"\036") == 1 and asked()


def test_the_question_of_stop_after_names_a_run_that_goes(aws_site, groups, clock, monkeypatch):
    with_card(aws_site, IDLE, monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS))
    groups.begin()
    aws_site.dialog(out="button returned:Cancel, gave up:false\n")
    awsserver.main(["stop-after", "7"], clock=clock)
    [call] = aws_site.calls("osascript")
    assert " A run of server-job goes: film-night1. The planned stop waits for its end, but a card older than 28 December 2026 does not." in call[call.index("--") + 1]


# The planned stop, on the server itself

@pytest.fixture
def stopped(folder, tmp_path, monkeypatch, groups):
    """A card.conf with a SHUTDOWN that only writes down that it ran; the file it writes in."""
    path = tmp_path / "stopped"
    monkeypatch.setenv("AFTER_TEST_STOPPED", str(path))
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"SHUTDOWN={shlex.quote(str(STUBS / 'stop-server'))} shutdown -h +10\n")
    return path


def look(clock, folder):
    card_main(clock, "--dir", str(folder), "release")          # any change of card's looks whether the stop is due


def test_a_planned_stop_waits_for_a_run_and_comes_once_it_has_ended(clock, folder, stopped, stand_in_process, groups, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    groups.begin()
    assert card_main(clock, "--dir", str(folder), "stop-after", "5", "--who", "lab") == 0
    assert capsys.readouterr().out.endswith("\ncard: It waits for the end of server-job's run film-night1 too.\n")
    end(stand_in_process)
    look(clock, folder)
    assert not stopped.exists()
    card_main(clock, "--dir", str(folder), "status")
    [line] = [line for line in capsys.readouterr().out.splitlines() if line.startswith("Server stop")]
    assert line == "Server stop: after job 5 ends and the card is empty, until 20:00Z (lab). It waits for the end of server-job's run film-night1 too."
    groups.end()
    look(clock, folder)
    assert stopped.read_text() == "stop shutdown -h +10\n"


def test_a_planned_stop_does_not_come_where_the_runs_cannot_be_told_and_status_says_why(clock, folder, stopped, stand_in_process, groups, capsys):
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    assert card_main(clock, "--dir", str(folder), "stop-after", "5", "--who", "lab") == 0
    end(stand_in_process)
    groups.hide()
    look(clock, folder)
    assert not stopped.exists()
    capsys.readouterr()
    card_main(clock, "--dir", str(folder), "status")
    assert "It waits for the end of server-job's runs, if any goes (that cannot be told here), too." in capsys.readouterr().out
