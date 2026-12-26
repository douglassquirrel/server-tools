"""Tier 2: card services and services --check (Miao task 12; PLAN.md, "card services: service files").

The services are invented; their commands are sh and echo. Nothing here starts a service."""
import errno
import json
import os
from pathlib import Path

import pytest
from conftest import card_main


def service(start="sh -c 'echo up'", stop="/bin/echo down", health="/bin/echo ok", maintainer="film-director-tools",
            needs="56G"):
    lines = [f"START={start}", f"STOP={stop}", f"HEALTH={health}", f"MAINTAINER={maintainer}"]
    return "\n".join(lines + ([f"NEEDS={needs}"] if needs else [])) + "\n"


@pytest.fixture
def services(folder):
    """A SERVICES folder in card's folder, with alpha and beta, named in card.conf."""
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    for name, text in (("alpha", service()), ("beta", service(maintainer="local-model-tools", needs=None))):
        (path / f"{name}.conf").write_text(text, encoding="utf-8")
        os.chmod(path / f"{name}.conf", 0o644)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    return path


def card(clock, folder, *args):
    return card_main(clock, "--dir", str(folder), *args)


LISTED = (
    "alpha (film-director-tools), needs 56G\n"
    "  start: sh -c 'echo up'\n"
    "  stop: /bin/echo down\n"
    "  health: /bin/echo ok\n"
    "beta (local-model-tools)\n"
    "  start: sh -c 'echo up'\n"
    "  stop: /bin/echo down\n"
    "  health: /bin/echo ok\n")


def test_lists_each_service_in_name_order(clock, folder, services, capsys):
    (services / "README.txt").write_text("not a service\n")
    assert card(clock, folder, "services") == 0
    assert capsys.readouterr().out == LISTED


def test_lists_them_as_json(clock, folder, services, capsys):
    assert card(clock, folder, "services", "--json") == 0
    assert json.loads(capsys.readouterr().out) == {
        "services": [
            {"name": "alpha", "maintainer": "film-director-tools", "needs": "56G", "start": ["sh", "-c", "echo up"],
             "stop": ["/bin/echo", "down"], "health": ["/bin/echo", "ok"], "wait": 600, "endpoint": None,
             "model": None, "context": None},
            {"name": "beta", "maintainer": "local-model-tools", "needs": None, "start": ["sh", "-c", "echo up"],
             "stop": ["/bin/echo", "down"], "health": ["/bin/echo", "ok"], "wait": 600, "endpoint": None,
             "model": None, "context": None}],
        "unusable": [], "not_offered": [], "loaded": None}


def test_takes_a_whole_path_for_the_folder(clock, folder, services, capsys):
    conf = (folder / "card.conf").read_text().replace("SERVICES=services", f"SERVICES={services}")
    (folder / "card.conf").write_text(conf)
    assert card(clock, folder, "services") == 0
    assert capsys.readouterr().out == LISTED


def test_says_so_when_card_conf_names_no_folder(clock, folder, capsys):
    assert card(clock, folder, "services") == 0
    assert capsys.readouterr().out == "No services: card.conf names no SERVICES folder.\n"


def test_refuses_a_folder_that_is_not_there(clock, folder, capsys):
    with (folder / "card.conf").open("a") as conf:
        conf.write("SERVICES=nowhere\n")
    assert card(clock, folder, "services") == 120
    assert capsys.readouterr().err == f"card: the SERVICES folder {folder / 'nowhere'} does not exist\n"


def test_a_file_others_can_write_is_listed_as_unusable_and_the_rest_are_listed(clock, folder, services, capsys):
    (services / "gamma.conf").write_text(service())
    os.chmod(services / "gamma.conf", 0o664)
    assert card(clock, folder, "services") == 129
    assert capsys.readouterr().out == LISTED + (
        "gamma: cannot be used: gamma.conf can be written by others than card's user\n")


def test_a_link_is_unusable(clock, folder, services, capsys):
    (services / "gamma.conf").symlink_to(services / "alpha.conf")
    assert card(clock, folder, "services", "--json") == 129
    assert json.loads(capsys.readouterr().out)["unusable"] == [
        {"name": "gamma", "why": "gamma.conf is a link, not a plain file"}]


def test_a_wrong_file_is_unusable_with_its_reason(clock, folder, services, capsys):
    (services / "gamma.conf").write_text(service().replace("HEALTH=/bin/echo ok\n", ""))
    os.chmod(services / "gamma.conf", 0o644)
    assert card(clock, folder, "services") == 129
    assert capsys.readouterr().out.endswith(
        "gamma: cannot be used: gamma.conf has no HEALTH: a service file needs START, STOP, HEALTH and MAINTAINER\n")


@pytest.fixture(params=["not text", "a failing disk"])
def unreadable(request, services, monkeypatch):
    """beta's file cannot be read, though its owner and rights are right; why, in words."""
    if request.param == "not text":
        (services / "beta.conf").write_bytes(b"START=/bin/echo caf\xe9\n")
        return "beta.conf cannot be read: it is not text"
    real = Path.read_text

    def failing(path, *args, **more):
        if path.name == "beta.conf":
            raise OSError(errno.EIO, "Input/output error")
        return real(path, *args, **more)
    monkeypatch.setattr(Path, "read_text", failing)
    return "beta.conf cannot be read (Input/output error)"


def test_a_file_that_cannot_be_read_is_unusable_and_the_rest_are_listed(clock, folder, services, unreadable, capsys):
    assert card(clock, folder, "services") == 129
    assert capsys.readouterr().out == LISTED.partition("beta")[0] + f"beta: cannot be used: {unreadable}\n"


def test_check_of_a_file_that_cannot_be_read_says_so(clock, folder, services, unreadable, capsys):
    assert card(clock, folder, "services", "--check", "beta") == 129
    assert capsys.readouterr() == ("", f"card: service beta: {unreadable}\n")


def test_a_file_whose_name_is_not_a_service_name_is_unusable(clock, folder, services, capsys):
    (services / "-x.conf").write_text(service())
    os.chmod(services / "-x.conf", 0o644)
    assert card(clock, folder, "services") == 129
    assert capsys.readouterr().out == LISTED + (
        "-x: cannot be used: '-x' is not a service name: letters, digits, '.', '_' and '-', starting with a letter or "
        "digit\n")


def test_a_folder_others_can_write_makes_every_service_unusable(clock, folder, services, capsys):
    os.chmod(services, 0o775)
    try:
        assert card(clock, folder, "services") == 129
    finally:
        os.chmod(services, 0o755)
    assert capsys.readouterr().err == (
        f"card: the SERVICES folder {services} can be written by others than card's user: no service in it is used\n")


def test_check_says_a_right_service_is_right_and_starts_nothing(clock, folder, services, capsys, tmp_path):
    marker = tmp_path / "started"
    (services / "alpha.conf").write_text(service(start=f"sh -c 'touch {marker}'"))
    assert card(clock, folder, "services", "--check", "alpha") == 0
    assert capsys.readouterr().out == (
        "card: service alpha: the file is right, and its programs are there (sh, /bin/echo, /bin/echo).\n")
    assert not marker.exists()


def test_check_finds_a_program_that_is_not_there(clock, folder, services, capsys):
    (services / "alpha.conf").write_text(service(health="/no/such/program --ready"))
    assert card(clock, folder, "services", "--check", "alpha") == 129
    assert capsys.readouterr().err == "card: service alpha: HEALTH's program /no/such/program is not there\n"


def test_check_finds_a_program_not_on_path(clock, folder, services, capsys):
    (services / "alpha.conf").write_text(service(start="no-such-program-here up"))
    assert card(clock, folder, "services", "--check", "alpha") == 129
    assert capsys.readouterr().err == "card: service alpha: START's program no-such-program-here is not there\n"


def test_check_passes_on_why_a_file_is_unusable(clock, folder, services, capsys):
    os.chmod(services / "alpha.conf", 0o666)
    assert card(clock, folder, "services", "--check", "alpha") == 129
    assert capsys.readouterr().err == (
        "card: service alpha: alpha.conf can be written by others than card's user\n")


def test_check_of_a_service_not_there_names_those_that_are(clock, folder, services, capsys):
    assert card(clock, folder, "services", "--check", "zeta") == 121
    assert capsys.readouterr().err == "card: there is no service 'zeta': the services are alpha and beta\n"


def test_check_with_no_services_folder_says_so(clock, folder, capsys):
    assert card(clock, folder, "services", "--check", "alpha") == 121
    assert capsys.readouterr().err == "card: there is no service 'alpha': card.conf names no SERVICES folder\n"


def test_check_refuses_a_folder_that_is_not_there(clock, folder, capsys):
    with (folder / "card.conf").open("a") as conf:
        conf.write("SERVICES=nowhere\n")
    assert card(clock, folder, "services", "--check", "alpha") == 120
    assert capsys.readouterr().err == f"card: the SERVICES folder {folder / 'nowhere'} does not exist\n"


def test_check_of_a_service_in_an_empty_folder_says_it_holds_none(clock, folder, services, capsys):
    for name in ("alpha", "beta"):
        (services / f"{name}.conf").unlink()
    assert card(clock, folder, "services", "--check", "alpha") == 121
    assert capsys.readouterr().err == f"card: there is no service 'alpha': the SERVICES folder {services} holds none\n"


def test_check_refuses_a_name_that_is_not_a_service_name_and_reads_nothing_outside(clock, folder, services, capsys):
    (folder / "outside.conf").write_text(service(), encoding="utf-8")
    os.chmod(folder / "outside.conf", 0o644)
    assert card(clock, folder, "services", "--check", "../outside") == 129
    assert capsys.readouterr().err == (
        "card: service ../outside: '../outside' is not a service name: letters, digits, '.', '_' and '-', starting "
        "with a letter or digit\n")


def test_a_wrong_card_conf_is_passed_on_naming_services_among_the_settings(clock, folder, capsys):
    (folder / "card.conf").write_text("OWNER=ana\nCOLOUR=red\n", encoding="utf-8")
    assert card(clock, folder, "status") == 120
    assert capsys.readouterr().err == (
        "card: card.conf line 2: unknown setting 'COLOUR': the settings are OWNER, SHORT, GRACE, FREE, MEMORY, "
        "SHUTDOWN, SHUTDOWN_CANCEL, SERVICES, LONG_WINDOW, SCOPE, WORK_DISK and HOLDERS\n")


def test_refuses_a_services_path_that_is_a_file_not_a_folder(clock, folder, capsys):
    (folder / "services").write_text("not a folder\n", encoding="utf-8")
    with (folder / "card.conf").open("a") as conf:
        conf.write("SERVICES=services\n")
    assert card(clock, folder, "services") == 120
    assert capsys.readouterr().err == f"card: the SERVICES folder {folder / 'services'} does not exist\n"


def test_check_of_a_service_not_there_names_the_one_that_is(clock, folder, services, capsys):
    (services / "beta.conf").unlink()
    assert card(clock, folder, "services", "--check", "zeta") == 121
    assert capsys.readouterr().err == "card: there is no service 'zeta': the services are alpha\n"


def test_check_of_a_service_not_there_names_three_with_commas(clock, folder, services, capsys):
    (services / "gamma.conf").write_text(service(), encoding="utf-8")
    os.chmod(services / "gamma.conf", 0o644)
    assert card(clock, folder, "services", "--check", "zeta") == 121
    assert capsys.readouterr().err == "card: there is no service 'zeta': the services are alpha, beta and gamma\n"


WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


@pytest.mark.parametrize("start, noted", [
    ("tmux new-session -d -s big run", True), ("sh -c 'tmux new-session -d -s big run'", True), ("tmux -S /run/x.sock new-session -d run", False), ("tmux -L big new-session -d run", False), ("true tmuxed", False),
    ("tmux -f /etc/big.conf new-session -d run", True), ("tmux new-session -d -S /run/x.sock run", True),
    pytest.param("tmux -f /etc/big.conf -S /run/x.sock new-session -d run", False, marks=WAITING), pytest.param("sh -c 'tmux -2f /etc/big.conf -L big new-session -d run'", False, marks=WAITING),
])
def test_check_notes_a_start_that_shares_its_tmux_with_everybody(clock, folder, services, capsys, tmp_path, monkeypatch, start, noted):
    """Whatever else the account starts in that tmux server counts as the service's then: a film in it would be ended by a plain `cleanroom close` (gardener's M2 of its reading of 1699a63)."""
    from servertools import cardservices
    monkeypatch.setattr(cardservices, "check_program_exists", lambda *_args: None)
    (services / "big.conf").write_text(service(start=start))
    assert card(clock, folder, "services", "--check", "big") == 0
    note = "card: service big: its START begins a tmux with no socket of its own (-S FILE or -L NAME): what else is started in that tmux counts as the service's, and may be ended with it"
    assert (note in capsys.readouterr().out.splitlines()) is noted
