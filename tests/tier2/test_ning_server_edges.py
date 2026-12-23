"""Tier 2: ning-server's edges: an interrupted run, the key's form, what nebius is given, states it cannot act on, and
the firewall's rarer answers (PLAN.md "ning-server", items 2, 3, 5 and 7)."""
import json
import signal

from conftest import DEFAULT_GROUP, GROUP, PRIVATE_KEY, nebius_instance, nebius_rule

HOME_RULE = nebius_rule("vpcsecurityrule-e00home", "home", cidrs=("198.51.100.0/24",))
OLD = nebius_rule("vpcsecurityrule-e00old", "ning-server-let-me-in-20270114t1930z", cidrs=("203.0.113.77/32",))
ALLOW = "button returned:Allow, gave up:false\n"


def ning(clock, *args):
    from servertools import nebiusserver
    return nebiusserver.main(list(args), clock=clock)


def group(group_id, default=False):
    status = {"state": "READY", "default": True} if default else {"state": "READY"}
    return json.dumps({"metadata": {"id": group_id}, "spec": {}, "status": status}) + "\n"


def set_up(site, mac="198.51.100.4", rules=(HOME_RULE,), groups=((GROUP, False),)):
    site.answer("compute-instance-get", 1, out=nebius_instance("RUNNING", groups=[g for g, _ in groups]))
    for number, (group_id, default) in enumerate(groups, 1):
        site.answer("vpc-security-group-get", number, out=group(group_id, default))
    site.rules(*rules)
    (site.test_dir / "answers" / "curl.out").write_text(mac + "\n", encoding="utf-8")


def nebius_env(site, number):
    lines = (site.test_dir / "calls" / f"nebius.{number}.env").read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line)


# an interrupted run

def test_ctrl_c_while_it_waits_says_what_may_go_on_and_removes_the_keys_folder(ning_site, clock, capfd):
    ning_site.instance("STOPPED", "STARTING")
    ning_site.dialog()
    ning_site.answer("compute-instance-start", 1, out="{}\n")

    def interrupt():
        raise KeyboardInterrupt
    clock.at(12, interrupt)
    assert ning(clock, "start") == 130
    assert capfd.readouterr().err == (
        "ning-server: stopped before the end: what was asked of Nebius may still go on: look with  ning-server state\n")
    assert list(ning_site.temporary.iterdir()) == []


def test_the_window_closing_or_a_term_signal_ends_it_as_ctrl_c_does_and_the_handlers_are_put_back(ning_site, clock):
    from servertools import nebiusserver
    before = (signal.getsignal(signal.SIGHUP), signal.getsignal(signal.SIGTERM))
    seen = []
    ning_site.instance("STOPPED", "STARTING")
    ning_site.dialog()
    ning_site.answer("compute-instance-start", 1, out="{}\n")
    clock.at(6, lambda: seen.append((signal.getsignal(signal.SIGHUP), signal.getsignal(signal.SIGTERM))))
    clock.at(12, lambda: nebiusserver.interrupted(signal.SIGTERM, None))
    assert ning(clock, "start") == 130
    assert seen == [(nebiusserver.interrupted, nebiusserver.interrupted)]
    assert (signal.getsignal(signal.SIGHUP), signal.getsignal(signal.SIGTERM)) == before


# the key and what nebius is given

def test_a_private_key_not_in_pem_form_is_refused_without_naming_it(ning_site, clock, capfd, monkeypatch):
    monkeypatch.setenv("NEBIUS_PRIVATE_KEY", "abc123notakey")
    assert ning(clock, "state") == 172
    err = capfd.readouterr().err
    assert err == ("ning-server: NEBIUS_PRIVATE_KEY in the environment is not a private key in PEM form (it has no "
                   "BEGIN PRIVATE KEY line): put the key's whole text into the secret set again with  secrets set "
                   "ning-example NEBIUS_PRIVATE_KEY\n")
    assert "abc123" not in err
    assert ning_site.calls("nebius") == []


def test_a_key_without_a_last_newline_is_written_with_one(ning_site, clock, monkeypatch):
    monkeypatch.setenv("NEBIUS_PRIVATE_KEY", PRIVATE_KEY.rstrip("\n"))
    ning_site.instance("STOPPED")
    assert ning(clock, "state") == 0
    assert ning_site.files(1) == f"folder 700\nkey.pem 600\n{PRIVATE_KEY}"


def test_nebius_is_given_neither_the_key_nor_the_seed_and_its_home_is_the_private_folder(ning_site, clock):
    ning_site.instance("STOPPED")
    assert ning(clock, "state") == 0
    config = ning_site.calls("nebius")[0][1]
    for number in (1, 2):
        env = nebius_env(ning_site, number)
        assert "NEBIUS_PRIVATE_KEY" not in env and "TOTP_SEED" not in env
        assert env["HOME"] == config.rsplit("/", 1)[0]
        assert env["NEBIUS_SERVICE_ACCOUNT_ID"]   # the rest of the environment is passed on


def test_an_error_with_no_error_line_gives_nebiuss_last_line(ning_site, clock, capfd):
    ning_site.answer("compute-instance-get", 1, exit=1, err="something odd\nconnection reset by peer\n")
    assert ning(clock, "state") == 174
    assert capfd.readouterr().err == "ning-server: Nebius refused to look at ning: connection reset by peer\n"


# states it cannot act on

def test_start_refuses_a_stopping_server_and_says_to_wait(ning_site, clock, capfd):
    ning_site.instance("STOPPING")
    assert ning(clock, "start") == 176
    assert capfd.readouterr().err == "ning-server: ning is stopping: it cannot be started now: start it once it has stopped\n"


def test_start_refuses_a_server_in_error(ning_site, clock, capfd):
    ning_site.instance("ERROR")
    assert ning(clock, "start") == 176
    assert capfd.readouterr().err == "ning-server: ning is error: it cannot be started now; tell Squirrel\n"


def test_stop_refuses_a_starting_server(ning_site, clock, capfd):
    ning_site.instance("STARTING")
    assert ning(clock, "stop") == 176
    assert capfd.readouterr().err.endswith(
        "ning-server: ning is starting: it cannot be stopped now: stop it once it runs\n")


def test_a_running_server_with_no_public_address_cannot_be_started_into_use(ning_site, clock, capfd):
    ning_site.instance(("RUNNING", None))
    assert ning(clock, "start") == 176
    assert "is running with no public address, so it cannot be reached over ssh" in capfd.readouterr().err


def test_a_server_that_goes_into_error_while_starting_is_said_so(ning_site, clock, capfd):
    ning_site.instance("STOPPED", "STARTING", "ERROR")
    ning_site.dialog()
    ning_site.answer("compute-instance-start", 1, out="{}\n")
    assert ning(clock, "start") == 176
    assert capfd.readouterr().err == (
        "ning-server: ning is error, which was not expected: nothing further was done; tell Squirrel\n")


def test_the_stop_dialog_of_a_server_started_outside_says_its_running_time_is_not_known(ning_site, clock):
    ning_site.instance("RUNNING", "STOPPED")
    ning_site.answer("compute-instance-stop", 1, out="{}\n")
    ning_site.dialog(out="button returned:Stop, gave up:false\n")
    assert ning(clock, "stop") == 0
    [call] = ning_site.calls("osascript")
    assert call[call.index("--") + 1:] == [
        "Stop Ning ning? It was started outside ning-server: how long it has run is not known. The card is idle.",
        "Stop"]


def test_a_dry_run_of_an_unattended_stop_uses_nothing_up(ning_site, clock, capfd):
    ning_site.dialog(out=ALLOW)
    assert ning(clock, "allow-stop") == 0
    ning_site.instance("RUNNING")
    capfd.readouterr()
    assert ning(clock, "stop", "--unattended", "--dry-run") == 0
    assert capfd.readouterr().out.endswith(
        "dry run: ning is running; ning-server would ask Nebius to stop it (Nebius has no dry run: nothing was asked "
        "of it)\n")
    assert (ning_site.log / "ning-server-stop-allowed.json").exists()
    assert "compute-instance-stop" not in ning_site.commands()


# the firewall's rarer answers

def test_a_deny_rule_over_the_macs_address_keeps_it_out_whatever_allows_it(ning_site, clock, capfd):
    deny = nebius_rule("vpcsecurityrule-e00deny", "deny", cidrs=("198.51.100.4/32",), access="DENY")
    set_up(ning_site, rules=(HOME_RULE, deny))
    assert ning(clock, "firewall") == 182


def test_firewall_json_with_the_default_group(ning_site, clock, capfd):
    set_up(ning_site, groups=((DEFAULT_GROUP, True),))
    assert ning(clock, "firewall", "--json") == 0
    answer = json.loads(capfd.readouterr().out)
    assert (answer["let_in"], answer["by"], answer["rules"]) == (True, "default security group", [])


def test_let_me_in_with_the_default_group_beside_its_own_has_nothing_to_do(ning_site, clock, capfd):
    set_up(ning_site, mac="192.0.2.9", groups=((GROUP, False), (DEFAULT_GROUP, True)))
    assert ning(clock, "let-me-in") == 0
    assert capfd.readouterr().out.endswith("it lets everything in: nothing to do\n")
    assert ning_site.calls("osascript") == []


def test_only_removing_its_old_rule_asks_to_delete_it(ning_site, clock, capfd):
    set_up(ning_site, rules=(HOME_RULE, OLD))
    ning_site.dialog(out=ALLOW)
    ning_site.answer("vpc-security-rule-delete", 1, out="{}\n")
    assert ning(clock, "let-me-in") == 0
    [call] = ning_site.calls("osascript")
    assert call[call.index("--") + 1:] == [
        "Delete 1 old firewall rule on Ning ning: 203.0.113.77, added yesterday at 19:30 UTC?", "Allow"]
    assert "vpc-security-rule-create" not in ning_site.commands()


def test_a_refused_delete_says_the_mac_is_let_in_and_the_old_rule_left(ning_site, clock, capfd):
    set_up(ning_site, mac="192.0.2.9", rules=(OLD,))
    ning_site.dialog(out=ALLOW)
    ning_site.answer("vpc-security-rule-create", 1, out="{}\n")
    ning_site.fails("vpc-security-rule-delete", 1, 15, "PermissionDenied desc = permission denied")
    assert ning(clock, "let-me-in") == 174
    assert capfd.readouterr().err.endswith(
        "ning-server: Nebius refused to delete the rule ning-server-let-me-in-20270114t1930z (203.0.113.77/32): "
        "permission denied; the firewall needs a key whose service account may see and change that group's rules "
        "(Nebius's editor role on it) This Mac is let in; the old rule is left.\n")
