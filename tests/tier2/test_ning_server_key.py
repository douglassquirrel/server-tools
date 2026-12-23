"""Tier 2: how ning-server hands the key from its secret set to nebius: a private folder of its own for each run, and
nothing left behind (PLAN.md "ning-server", item 2; question 129, way (a))."""
from pathlib import Path

from conftest import ACCOUNT, INSTANCE, PRIVATE_KEY, PROJECT, PUBLIC_KEY


def ning(clock, *args):
    from servertools import nebiusserver
    return nebiusserver.main(list(args), clock=clock)


def test_makes_its_own_cli_settings_first_in_a_private_folder(ning_site, clock):
    ning_site.instance("STOPPED")
    assert ning(clock, "state") == 0
    first = ning_site.calls("nebius")[0]
    config = Path(first[1])
    folder = config.parent
    assert folder.parent == ning_site.temporary and config.name == "config.yaml"
    assert first == ["-c", str(config), "profile", "create", "ning-server", "--endpoint", "api.nebius.cloud",
                     "--service-account-id", ACCOUNT, "--public-key-id", PUBLIC_KEY, "--private-key-file-path",
                     str(folder / "key.pem"), "--parent-id", PROJECT, "--skip-auth"]


def test_the_key_is_in_a_folder_only_it_can_open_while_nebius_runs(ning_site, clock):
    ning_site.instance("STOPPED")
    assert ning(clock, "state") == 0
    for number in (1, 2):
        assert ning_site.files(number) == f"folder 700\nkey.pem 600\n{PRIVATE_KEY}"


def test_every_later_call_uses_that_settings_file_and_profile(ning_site, clock):
    ning_site.instance("STOPPED")
    assert ning(clock, "state") == 0
    first, second = ning_site.calls("nebius")
    assert second == ["-c", first[1], "-p", "ning-server", "compute", "instance", "get", "--id", INSTANCE,
                      "--format", "json"]


def test_the_folder_is_gone_after_a_failure_too(ning_site, clock, capfd):
    ning_site.fails("compute-instance-get", 1, 15, "PermissionDenied desc = permission denied")
    assert ning(clock, "state") == 174
    assert list(ning_site.temporary.iterdir()) == []


def test_a_failed_settings_step_is_said_plainly_and_nothing_is_left(ning_site, clock, capfd):
    ning_site.answer("profile-create", 1, exit=4, err="Error: config error: cannot write the profile\n")
    assert ning(clock, "state") == 174
    assert capfd.readouterr().err == (
        "ning-server: nebius could not take the key from the secret set ning-example: config error: cannot write the "
        "profile\n")
    assert ning_site.commands() == ["profile-create"]
    assert list(ning_site.temporary.iterdir()) == []


def test_the_key_is_never_in_an_argument_the_output_the_record_or_the_state_file(ning_site, clock, capfd):
    ning_site.instance("RUNNING")
    assert ning(clock, "state") == 0
    secret_line = PRIVATE_KEY.splitlines()[1]
    said = capfd.readouterr()
    assert secret_line not in said.out + said.err
    assert not any(secret_line in argument for call in ning_site.calls("nebius") for argument in call)
    assert secret_line not in ning_site.log_text()
    assert secret_line not in ning_site.state_file().read_text(encoding="utf-8")


def test_it_never_names_the_users_own_cli_settings(ning_site, clock):
    ning_site.instance("STOPPED")
    assert ning(clock, "state") == 0
    # "/.nebius", the folder: the endpoint api.nebius.cloud, which the first call must name, has ".nebius" in it too
    assert not any("/.nebius" in argument or argument.startswith(".nebius") or "~" in argument
                   for call in ning_site.calls("nebius") for argument in call)
