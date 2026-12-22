"""Tier 2: ning-server start, with the OK for that one start (PLAN.md "ning-server", items 3 to 5)."""
import json

import pytest
from conftest import INSTANCE, KNOWN_KEY, NING_ADDRESS, NING_NEW_ADDRESS, RFC_SEED, START

XFAIL = pytest.mark.xfail(strict=True, reason="waiting for the code")
DIALOG_TEXT = "Start Ning ning? It costs about 1.80 USD an hour while it runs."


def ning(clock, *args):
    from servertools import nebiusserver
    return nebiusserver.main(list(args), clock=clock)


def code_now():
    from servertools import awsserver
    return awsserver.totp(awsserver.read_seed(RFC_SEED), int(START) // 30)


def stopped_then_started(site, address=NING_ADDRESS):
    site.instance("STOPPED", ("STARTING", address), ("RUNNING", address))
    site.answer("compute-instance-start", 1, out='{"id": "computeoperation-e00start"}\n')


@XFAIL
def test_starts_a_stopped_server_on_the_dialogs_start(ning_site, clock, capfd):
    stopped_then_started(ning_site)
    ning_site.dialog()
    settings, known = ning_site.settings.read_bytes(), ning_site.known_hosts.read_bytes()
    assert ning(clock, "start") == 0
    out = capfd.readouterr().out
    assert out.startswith("asked Nebius to start ning\n")
    assert f"ning: running at {NING_ADDRESS} since 2027-01-15T08:00Z (0 min, about 0.00 USD at 1.80 USD an hour)\n" in out
    assert ning_site.commands() == ["profile-create", "compute-instance-get", "compute-instance-start",
                                    "compute-instance-get", "compute-instance-get"]
    assert ning_site.calls("nebius")[2][4:] == ["compute", "instance", "start", "--id", INSTANCE, "--async",
                                                "--format", "json"]
    assert (ning_site.settings.read_bytes(), ning_site.known_hosts.read_bytes()) == (settings, known)
    assert ning_site.calls("ssh-keyscan") == []   # the address is the one known: nothing to check again


@XFAIL
def test_the_dialog_names_the_action_and_the_cost_and_passes_its_words_as_data(ning_site, clock):
    stopped_then_started(ning_site)
    ning_site.dialog()
    ning(clock, "start")
    [call] = ning_site.calls("osascript")
    script, given = call[:call.index("--")], call[call.index("--") + 1:]
    assert given == [DIALOG_TEXT, "Start"]
    assert not any("ning" in part or "USD" in part for part in script)
    assert 'default button "Cancel"' in " ".join(script) and "giving up after 300" in " ".join(script)


@XFAIL
def test_keeps_when_it_started_it_for_state_and_stop(ning_site, clock):
    stopped_then_started(ning_site)
    ning_site.dialog()
    assert ning(clock, "start") == 0
    kept = json.loads(ning_site.state_file().read_text(encoding="utf-8"))
    assert (kept["state"], kept["since"]) == ("running", "2027-01-15T08:00:00Z")


@XFAIL
def test_records_the_asking_the_answer_and_each_call(ning_site, clock):
    stopped_then_started(ning_site)
    ning_site.dialog()
    ning(clock, "start")
    log = ning_site.log_text()
    assert (ning_site.log / "ning-server-2027-01-15.log").exists()
    assert log.startswith(f"2027-01-15T08:00:00Z ning start: run from {ning_site.project}\n")
    for line in ("ning start: the server is stopped\n", "ning start: asked for the OK in a dialog\n",
                 "ning start: the dialog's answer: Start\n", "ning start: asked Nebius to start it: done\n",
                 f"ning start: running at {NING_ADDRESS}\n"):
        assert line in log


@XFAIL
@pytest.mark.parametrize("out, exit, err", [
    ("", 1, "execution error: User cancelled. (-128)\n"),
    ("button returned:Stop, gave up:false\n", 0, ""),
    ("button returned:, gave up:true\n", 0, ""),
])
def test_anything_but_start_starts_nothing(ning_site, clock, out, exit, err):
    stopped_then_started(ning_site)
    ning_site.dialog(out=out, exit=exit, err=err)
    assert ning(clock, "start") == 173
    assert "compute-instance-start" not in ning_site.commands()


@XFAIL
def test_starts_on_the_phones_code_without_a_dialog(ning_site, clock):
    stopped_then_started(ning_site)
    assert ning(clock, "start", "--code", code_now()) == 0
    assert ning_site.calls("osascript") == []
    assert "compute-instance-start" in ning_site.commands()


@XFAIL
def test_a_wrong_code_starts_nothing(ning_site, clock, capfd):
    stopped_then_started(ning_site)
    wrong = f"{(int(code_now()) + 1) % 1_000_000:06d}"
    assert ning(clock, "start", "--code", wrong) == 173
    assert "compute-instance-start" not in ning_site.commands()


@XFAIL
def test_a_used_code_is_not_taken_twice(ning_site, clock, capfd):
    stopped_then_started(ning_site)
    code = code_now()
    assert ning(clock, "start", "--code", code) == 0
    assert (ning_site.log / "ning-server-last-code").exists()
    ning_site.instance("STOPPED")
    assert ning(clock, "start", "--code", code) == 173


@XFAIL
def test_a_running_server_needs_nothing(ning_site, clock, capfd):
    ning_site.instance("RUNNING")
    assert ning(clock, "start") == 0
    assert capfd.readouterr().out.startswith(f"ning: running at {NING_ADDRESS} (nothing to do)\n")
    assert ning_site.calls("osascript") == [] and "compute-instance-start" not in ning_site.commands()


@XFAIL
def test_a_starting_server_is_waited_for_without_an_ok(ning_site, clock, capfd):
    ning_site.instance("STARTING", "STARTING", "RUNNING")
    assert ning(clock, "start") == 0
    assert ning_site.calls("osascript") == [] and "compute-instance-start" not in ning_site.commands()


@XFAIL
def test_a_dry_run_asks_no_ok_and_starts_nothing(ning_site, clock, capfd):
    ning_site.instance("STOPPED")
    assert ning(clock, "start", "--dry-run") == 0
    assert capfd.readouterr().out == (
        "dry run: ning is stopped; ning-server would ask for the OK, then ask Nebius to start it (Nebius has no dry "
        "run: nothing was asked of it)\n")
    assert ning_site.calls("osascript") == []
    assert ning_site.commands() == ["profile-create", "compute-instance-get"]
    assert not ning_site.state_file().exists()


@XFAIL
def test_no_room_on_nebius_says_so_and_how_to_try_again(ning_site, clock, capfd):
    ning_site.instance("STOPPED")
    ning_site.dialog()
    ning_site.fails("compute-instance-start", 1, 25, "ResourceExhausted desc = not enough resources")
    assert ning(clock, "start") == 175
    assert capfd.readouterr().err == (
        "ning-server: Nebius has not enough resources to start ning now: try again later, or with --retry-minutes N\n")


@XFAIL
def test_retries_while_there_is_no_room_for_as_long_as_it_is_told(ning_site, clock):
    ning_site.instance("STOPPED", "STARTING", "RUNNING")
    ning_site.dialog()
    ning_site.fails("compute-instance-start", 1, 25, "ResourceExhausted desc = not enough resources")
    ning_site.answer("compute-instance-start", 2, out='{"id": "computeoperation-e00start"}\n')
    assert ning(clock, "start", "--retry-minutes", "6") == 0
    assert ning_site.commands().count("compute-instance-start") == 2
    assert clock.now() >= START + 180
    assert len(ning_site.calls("osascript")) == 1   # one OK covers the tries


@XFAIL
def test_says_when_it_is_not_running_after_ten_minutes(ning_site, clock, capfd):
    ning_site.instance("STOPPED", "STARTING")
    ning_site.dialog()
    ning_site.answer("compute-instance-start", 1, out='{"id": "computeoperation-e00start"}\n')
    assert ning(clock, "start") == 176
    assert capfd.readouterr().err == (
        "ning-server: ning is not running 10 minutes after the start was asked for (it is starting): look with  "
        "ning-server state\n")


@XFAIL
def test_a_new_address_with_the_known_host_key_is_written_into_the_settings(ning_site, clock, capfd):
    stopped_then_started(ning_site, NING_NEW_ADDRESS)
    ning_site.dialog()
    ning_site.keyscan(f"{NING_NEW_ADDRESS} {' '.join(KNOWN_KEY)}\n")
    before = ning_site.settings.read_text()
    assert ning(clock, "start") == 0
    assert ning_site.settings.read_text() == before.replace(f"address = {NING_ADDRESS}",
                                                            f"address = {NING_NEW_ADDRESS}")
    assert ning_site.known_hosts.read_text().endswith(f"{NING_NEW_ADDRESS} {' '.join(KNOWN_KEY)}\n")


@XFAIL
def test_a_new_address_with_another_host_key_changes_nothing(ning_site, clock, capfd):
    stopped_then_started(ning_site, NING_NEW_ADDRESS)
    ning_site.dialog()
    ning_site.keyscan(f"{NING_NEW_ADDRESS} ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAnotherKey\n")
    settings, known = ning_site.settings.read_bytes(), ning_site.known_hosts.read_bytes()
    assert ning(clock, "start") == 177
    assert (ning_site.settings.read_bytes(), ning_site.known_hosts.read_bytes()) == (settings, known)
