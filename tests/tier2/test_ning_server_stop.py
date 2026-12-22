"""Tier 2: ning-server stop, allow-stop and stop --unattended; a stop is by Nebius's API only, never a shutdown on the
server (PLAN.md "ning-server", items 5 and 6)."""
import json

import pytest
from conftest import INSTANCE, RFC_SEED, START, with_card

XFAIL = pytest.mark.xfail(strict=True, reason="waiting for the code")
IDLE = json.dumps({"reservation": None, "running": None, "waiting": [], "ended": [], "reservations_waiting": [],
                   "memory": None})
BUSY = json.dumps({"reservation": None, "running": {"id": 7, "who": "film"}, "waiting": [], "ended": [],
                   "reservations_waiting": [], "memory": None})


def ning(clock, *args):
    from servertools import nebiusserver
    return nebiusserver.main(list(args), clock=clock)


def code_now():
    from servertools import awsserver
    return awsserver.totp(awsserver.read_seed(RFC_SEED), int(START) // 30)


def running_then_stopped(site):
    site.started_at("2027-01-15T06:00:00Z")
    site.instance("RUNNING", "STOPPING", "STOPPED")
    site.answer("compute-instance-stop", 1, out='{"id": "computeoperation-e00stop"}\n')


def ok_file(site):
    return site.log / "ning-server-stop-allowed.json"


def allow(site, clock, *args):
    site.dialog(out="button returned:Allow, gave up:false\n")
    assert ning(clock, "allow-stop", *args) == 0


@XFAIL
def test_stops_a_running_server_on_the_dialogs_stop(ning_site, clock, capfd):
    running_then_stopped(ning_site)
    ning_site.dialog(out="button returned:Stop, gave up:false\n")
    assert ning(clock, "stop") == 0
    assert capfd.readouterr().out == ("card: idle since 2027-01-15T06:00Z (2 h 0 min)\nasked Nebius to stop ning\n"
                                      "ning: stopped\n")
    assert ning_site.commands() == ["profile-create", "compute-instance-get", "compute-instance-stop",
                                    "compute-instance-get", "compute-instance-get"]
    assert ning_site.calls("nebius")[2][4:] == ["compute", "instance", "stop", "--id", INSTANCE, "--async",
                                                "--format", "json"]
    log = ning_site.log_text()
    for line in ("ning stop: the server is running\n", "ning stop: the dialog's answer: Stop\n",
                 "ning stop: asked Nebius to stop it: done\n", "ning stop: stopped\n"):
        assert line in log


@XFAIL
def test_the_stop_dialog_says_how_long_it_has_run_and_what_it_has_cost(ning_site, clock):
    running_then_stopped(ning_site)
    ning_site.dialog(out="button returned:Stop, gave up:false\n")
    ning(clock, "stop")
    [call] = ning_site.calls("osascript")
    assert call[call.index("--") + 1:] == [
        ("Stop Ning ning? It has been running 2 h 0 min, about 3.60 USD so far. The card has been idle since 06:00Z "
         "(2 h 0 min)."), "Stop"]


@XFAIL
def test_never_shuts_the_server_down_from_inside(ning_site, clock, monkeypatch):
    with_card(ning_site, IDLE, monkeypatch=monkeypatch)
    running_then_stopped(ning_site)
    ning_site.dialog(out="button returned:Stop, gave up:false\n")
    assert ning(clock, "stop") == 0
    words = ning_site.ssh_log.read_bytes().decode("utf-8")
    assert "status" in words   # card was asked, over ssh: the one thing ssh is for here
    for word in ("shutdown", "poweroff", "halt", "systemctl", "init 0"):
        assert word not in words
    assert "compute-instance-stop" in ning_site.commands()


@XFAIL
def test_cancel_stops_nothing(ning_site, clock):
    running_then_stopped(ning_site)
    ning_site.dialog(out="", exit=1, err="execution error: User cancelled. (-128)\n")
    assert ning(clock, "stop") == 173
    assert "compute-instance-stop" not in ning_site.commands()


@XFAIL
def test_stops_on_the_phones_code(ning_site, clock):
    running_then_stopped(ning_site)
    assert ning(clock, "stop", "--code", code_now()) == 0
    assert ning_site.calls("osascript") == []
    assert "compute-instance-stop" in ning_site.commands()


@XFAIL
def test_a_stopped_server_needs_nothing(ning_site, clock, capfd):
    ning_site.instance("STOPPED")
    assert ning(clock, "stop") == 0
    assert capfd.readouterr().out == "ning: stopped (nothing to do)\n"
    assert ning_site.calls("osascript") == []


@XFAIL
def test_a_dry_run_asks_no_ok_and_stops_nothing(ning_site, clock, capfd):
    running_then_stopped(ning_site)
    assert ning(clock, "stop", "--dry-run") == 0
    assert capfd.readouterr().out.endswith(
        "dry run: ning is running; ning-server would ask for the OK, then ask Nebius to stop it (Nebius has no dry "
        "run: nothing was asked of it)\n")
    assert ning_site.calls("osascript") == []
    assert "compute-instance-stop" not in ning_site.commands()


@XFAIL
def test_says_when_it_has_not_stopped_in_ten_minutes(ning_site, clock, capfd):
    ning_site.started_at("2027-01-15T06:00:00Z")
    ning_site.instance("RUNNING", "STOPPING")
    ning_site.answer("compute-instance-stop", 1, out='{"id": "computeoperation-e00stop"}\n')
    ning_site.dialog(out="button returned:Stop, gave up:false\n")
    assert ning(clock, "stop") == 176
    assert capfd.readouterr().err == (
        "ning-server: ning is not stopped 10 minutes after the stop was asked for (it is stopping): look with  "
        "ning-server state\n")


@XFAIL
def test_a_refused_stop_is_reported(ning_site, clock, capfd):
    running_then_stopped(ning_site)
    ning_site.dialog(out="button returned:Stop, gave up:false\n")
    ning_site.fails("compute-instance-stop", 1, 15, "PermissionDenied desc = permission denied")
    assert ning(clock, "stop") == 174
    assert capfd.readouterr().err.endswith(
        "ning-server: Nebius refused to stop ning: permission denied; the key's service account needs the role "
        "compute.instance-power-operator on the machine\n")


# allow-stop and stop --unattended

@XFAIL
def test_allow_stop_asks_in_a_dialog_and_keeps_a_signed_ok(ning_site, clock, capfd):
    allow(ning_site, clock, "--reason", "night queue")
    [call] = ning_site.calls("osascript")
    assert call[call.index("--") + 1:] == [
        "Allow Ning ning to be stopped once, without asking, until 20:00Z? (night queue)", "Allow"]
    kept = json.loads(ok_file(ning_site).read_text())
    assert {key: kept[key] for key in ("server", "given", "until", "reason", "how")} == {
        "server": "ning", "given": START, "until": START + 12 * 3600, "reason": "night queue", "how": "dialog"}
    assert capfd.readouterr().out == "ning: one stop allowed without asking, until 2027-01-15T20:00Z\n"
    assert ning_site.calls("nebius") == []


@XFAIL
def test_an_unattended_stop_uses_the_ok_given_ahead(ning_site, clock, capfd):
    allow(ning_site, clock, "--reason", "night queue")
    clock.sleep(3600)
    running_then_stopped(ning_site)
    capfd.readouterr()
    assert ning(clock, "stop", "--unattended") == 0
    assert capfd.readouterr().out == (
        "card: idle since 2027-01-15T06:00Z (3 h 0 min)\n"
        "using the OK given ahead (dialog, until 2027-01-15T20:00Z: night queue)\nasked Nebius to stop ning\n"
        "ning: stopped\n")
    assert len(ning_site.calls("osascript")) == 1
    assert not ok_file(ning_site).exists()
    assert (ning_site.log / "ning-server-stop-allowed.json.used").exists()


@XFAIL
def test_an_unattended_stop_without_an_ok_is_refused(ning_site, clock, capfd):
    running_then_stopped(ning_site)
    assert ning(clock, "stop", "--unattended") == 173
    assert capfd.readouterr().err.endswith(
        "ning-server: not approved: no OK has been given ahead for an unattended stop of ning (ning-server allow-stop "
        "gives one); nothing was done\n")
    assert "compute-instance-stop" not in ning_site.commands()


@XFAIL
def test_an_ok_given_to_vmiao_server_is_not_one_for_ning(ning_site, clock, capfd):
    ning_site.log.mkdir(exist_ok=True)
    (ning_site.log / "aws-server-stop-allowed.json").write_text('{"server": "ning"}\n', encoding="utf-8")
    running_then_stopped(ning_site)
    assert ning(clock, "stop", "--unattended") == 173
    assert "compute-instance-stop" not in ning_site.commands()


@XFAIL
def test_an_unattended_stop_refuses_while_card_has_work_and_keeps_the_ok(ning_site, clock, capfd, monkeypatch):
    with_card(ning_site, BUSY, monkeypatch=monkeypatch)
    allow(ning_site, clock)
    running_then_stopped(ning_site)
    assert ning(clock, "stop", "--unattended") == 181
    assert capfd.readouterr().err.endswith(
        "ning-server: an unattended stop would cut off work on the card (job 7 running for film): not stopped; the OK "
        "given ahead is kept\n")
    assert ok_file(ning_site).exists() and "compute-instance-stop" not in ning_site.commands()


@XFAIL
def test_unattended_and_a_code_together_are_bad_arguments(ning_site, clock):
    assert ning(clock, "stop", "--unattended", "--code", "123456") == 2
