"""Tier 2: ning-server state, and Nebius's refusals as ning-server says them (PLAN.md "ning-server", items 3 to 5)."""
import json

import pytest
from conftest import NING_ADDRESS

XFAIL = pytest.mark.xfail(strict=True, reason="waiting for the code")


def ning(clock, *args):
    from servertools import nebiusserver
    return nebiusserver.main(list(args), clock=clock)


@XFAIL
def test_a_running_server_started_by_ning_server_says_since_when_and_the_cost(ning_site, clock, capfd):
    ning_site.started_at("2027-01-15T06:00:00Z")
    ning_site.instance("RUNNING")
    assert ning(clock, "state") == 0
    assert capfd.readouterr().out == (
        f"ning: running at {NING_ADDRESS} since 2027-01-15T06:00Z (2 h 0 min, about 3.60 USD at 1.80 USD an hour)\n"
        "card: idle since 2027-01-15T06:00Z (2 h 0 min)\n")


@XFAIL
def test_a_running_server_started_some_other_way_says_it_does_not_know_since_when(ning_site, clock, capfd):
    ning_site.instance("RUNNING")
    assert ning(clock, "state") == 0
    assert capfd.readouterr().out == (
        f"ning: running at {NING_ADDRESS} (started outside ning-server: since when, not known)\n"
        "card: idle (since when, not known)\n")


@XFAIL
def test_a_card_whose_last_job_ended_is_idle_since_then_even_with_no_start_known(ning_site, clock, capfd):
    (ning_site.test_dir / "answers" / "card.out").write_text(json.dumps(
        {"reservation": None, "running": None, "waiting": [], "reservations_waiting": [], "memory": None,
         "ended": [{"id": 3, "ended": 1_800_000_000.0 - 1800}]}), encoding="utf-8")
    ning_site.instance("RUNNING")
    assert ning(clock, "state") == 0
    assert capfd.readouterr().out.endswith("card: idle since 2027-01-15T07:30Z (30 min)\n")


@XFAIL
@pytest.mark.parametrize("state, words", [("STOPPED", "stopped"), ("STARTING", "starting"), ("STOPPING", "stopping"),
                                          ("ERROR", "error")])
def test_a_server_not_running_says_its_state_and_asks_no_card(ning_site, clock, capfd, state, words):
    ning_site.instance(state)
    assert ning(clock, "state") == 0
    assert capfd.readouterr().out == f"ning: {words}\n"
    assert not (ning_site.test_dir / "calls" / "card").exists()


@XFAIL
def test_gives_it_as_json(ning_site, clock, capfd):
    ning_site.started_at("2027-01-15T06:00:00Z")
    ning_site.instance("RUNNING")
    assert ning(clock, "state", "--json") == 0
    assert json.loads(capfd.readouterr().out) == {
        "server": "ning", "state": "running", "address": NING_ADDRESS, "since": "2027-01-15T06:00:00Z",
        "minutes": 120, "cost": 3.6, "currency": "USD",
        "card": {"running": None, "waiting": 0, "reserved": None, "idle_since": "2027-01-15T06:00:00Z",
                 "idle_minutes": 120}}


@XFAIL
def test_json_of_a_stopped_server(ning_site, clock, capfd):
    ning_site.instance("STOPPED")
    assert ning(clock, "state", "--json") == 0
    assert json.loads(capfd.readouterr().out) == {
        "server": "ning", "state": "stopped", "address": NING_ADDRESS, "since": None, "minutes": None, "cost": None,
        "currency": "USD", "card": None}


@XFAIL
def test_a_server_with_no_public_address_says_so(ning_site, clock, capfd):
    ning_site.instance(("RUNNING", None))
    assert ning(clock, "state") == 0
    assert capfd.readouterr().out.startswith(
        "ning: running with no public address (started outside ning-server: since when, not known)\n")


@XFAIL
def test_keeps_the_state_beside_the_settings_for_anyone_to_read(ning_site, clock):
    ning_site.started_at("2027-01-15T06:00:00Z")
    ning_site.instance("RUNNING")
    assert ning(clock, "state") == 0
    path = ning_site.state_file()
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "server": "ning", "state": "running", "since": "2027-01-15T06:00:00Z", "minutes": 120, "cost": 3.6,
        "currency": "USD", "read": "2027-01-15T08:00:00Z"}
    assert path.stat().st_mode & 0o777 == 0o644


@XFAIL
def test_a_stopped_server_forgets_since_when_it_ran(ning_site, clock):
    ning_site.started_at("2027-01-15T06:00:00Z")
    ning_site.instance("STOPPED")
    assert ning(clock, "state") == 0
    assert json.loads(ning_site.state_file().read_text(encoding="utf-8"))["since"] is None


# Nebius's refusals (the CLI's exit codes, docs.nebius.com/cli/exit-codes)

@XFAIL
def test_a_permission_refused_names_the_role_the_key_needs(ning_site, clock, capfd):
    ning_site.fails("compute-instance-get", 1, 15, "PermissionDenied desc = permission denied")
    assert ning(clock, "state") == 174
    assert capfd.readouterr().err == (
        "ning-server: Nebius refused to look at ning: permission denied; the key's service account needs the role "
        "compute.instance-power-operator on the machine\n")


@XFAIL
def test_a_refused_sign_in_names_the_secret_set(ning_site, clock, capfd):
    ning_site.fails("compute-instance-get", 1, 7, "Unauthenticated desc = invalid credentials")
    assert ning(clock, "state") == 174
    assert capfd.readouterr().err == (
        "ning-server: Nebius refused the sign-in with the key from the secret set ning-example: check its "
        "NEBIUS_SERVICE_ACCOUNT_ID, NEBIUS_PUBLIC_KEY_ID and NEBIUS_PRIVATE_KEY\n")


@XFAIL
def test_any_other_refusal_gives_nebiuss_own_words_without_its_trace(ning_site, clock, capfd):
    ning_site.fails("compute-instance-get", 1, 13, "NotFound desc = instance not found")
    assert ning(clock, "state") == 174
    err = capfd.readouterr().err
    assert err == "ning-server: Nebius refused to look at ning: rpc error: code = NotFound desc = instance not found\n"


@XFAIL
@pytest.mark.parametrize("out", ["not json\n", '{"metadata": {}}\n', '{"status": {"state": 4}}\n'])
def test_an_answer_not_in_the_form_it_knows_is_refused(ning_site, clock, capfd, out):
    ning_site.answer("compute-instance-get", 1, out=out)
    assert ning(clock, "state") == 174
    assert capfd.readouterr().err.startswith(
        "ning-server: Nebius's answer about the server is not in the form ning-server knows: ")


@XFAIL
def test_with_several_servers_the_default_is_used_and_without_one_a_server_must_be_named(ning_site, clock, capfd):
    # PLAN.md "A default server in the settings file" (Settled 215)
    ning_site.instance("STOPPED")
    text = ning_site.settings.read_text(encoding="utf-8") + (
        "\n[server desk]\naddress = 192.0.2.1\nuser = ana\nkey = keys/id_example\n")
    ning_site.settings.write_text(text, encoding="utf-8")
    assert ning(clock, "state") == 170
    assert capfd.readouterr().err == (
        "ning-server: the settings file has more than one server: name one with --server (desk, ning)\n")
    ning_site.settings.write_text(text.replace("[project]\n", "[project]\ndefault = ning\n", 1), encoding="utf-8")
    assert ning(clock, "state") == 0
    assert capfd.readouterr().out == "ning: stopped\n"
