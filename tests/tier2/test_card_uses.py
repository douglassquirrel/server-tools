"""Tier 2: card run --uses and --keeps (Miao task 13; PLAN.md, "card services: a job names what it uses").

The services are invented. A job's services are checked and kept on it; nothing is started or stopped yet."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from conftest import card_main, other_job, write_state

from servertools import card


def service(start="sh -c 'echo up'"):
    return f"START={start}\nSTOP=/bin/echo down\nHEALTH=/bin/echo ok\nMAINTAINER=film-director-tools\n"


@pytest.fixture
def services(folder, tmp_path):
    """A SERVICES folder in card's folder, with alpha and beta, named in card.conf; alpha's START leaves a mark."""
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    texts = {"alpha": service(f"touch {tmp_path / 'alpha-started'}"), "beta": service()}
    for name, text in texts.items():
        (path / f"{name}.conf").write_text(text, encoding="utf-8")
        os.chmod(path / f"{name}.conf", 0o644)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    return path


def run(clock, folder, *extra):
    return card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "scene", "--limit", "1m", *extra,
                     "--", "true")


def test_a_job_that_uses_a_service_runs_and_starts_nothing(clock, folder, services, tmp_path, capsys):
    assert run(clock, folder, "--uses", "alpha", "--keeps", "beta") == 0
    assert not (tmp_path / "alpha-started").exists()


def test_dry_run_names_what_the_job_uses_and_keeps(clock, folder, services, capsys):
    assert run(clock, folder, "--uses", "alpha", "--keeps", "beta", "--dry-run") == 0
    assert capsys.readouterr().out == (
        "card: would queue job 1 for film: true (limit 1m, cannot be stopped; uses alpha; keeps beta); "
        "nothing ahead of it.\n")


def test_a_service_named_twice_is_kept_once(clock, folder, services, capsys):
    assert run(clock, folder, "--uses", "alpha", "--uses", "beta", "--uses", "alpha", "--dry-run") == 0
    assert "; uses alpha and beta)" in capsys.readouterr().out


def test_refuses_a_service_that_is_not_there_before_queueing(clock, folder, services, capsys):
    assert run(clock, folder, "--uses", "zeta") == 121
    assert capsys.readouterr().err == "card: --uses zeta: there is no service 'zeta': the services are alpha and beta\n"
    assert not (folder / "state.json").exists()


def test_refuses_it_in_a_dry_run_too(clock, folder, services, capsys):
    assert run(clock, folder, "--keeps", "zeta", "--dry-run") == 121
    assert capsys.readouterr().err == "card: --keeps zeta: there is no service 'zeta': the services are alpha and beta\n"


def test_refuses_a_service_that_cannot_be_used_saying_why(clock, folder, services, capsys):
    (services / "gamma.conf").write_text(service(), encoding="utf-8")
    os.chmod(services / "gamma.conf", 0o664)
    assert run(clock, folder, "--keeps", "gamma") == 121
    assert capsys.readouterr().err == (
        "card: --keeps gamma: service gamma cannot be used: gamma.conf can be written by others than card's user\n")
    assert not (folder / "state.json").exists()


def test_refuses_a_service_when_card_conf_names_no_folder(clock, folder, capsys):
    assert run(clock, folder, "--uses", "alpha") == 121
    assert capsys.readouterr().err == "card: --uses alpha: card.conf names no SERVICES folder\n"


def test_a_folder_others_can_write_refuses_the_job_with_the_folders_own_error(clock, folder, services, capsys):
    os.chmod(services, 0o775)
    try:
        assert run(clock, folder, "--uses", "alpha") == 129
    finally:
        os.chmod(services, 0o755)
    assert capsys.readouterr().err == (
        f"card: the SERVICES folder {services} can be written by others than card's user: no service in it is used\n")
    assert not (folder / "state.json").exists()


def test_refuses_a_service_both_used_and_kept(clock, folder, services, capsys):
    assert run(clock, folder, "--uses", "alpha", "--keeps", "alpha") == 2
    assert capsys.readouterr().err == (
        "card: alpha is named by both --uses and --keeps: a job uses a service or keeps it, not both\n")
    assert not (folder / "state.json").exists()


def test_a_job_naming_no_service_needs_no_services_folder(clock, folder, capsys):
    assert run(clock, folder) == 0


def test_status_shows_what_each_job_uses_and_keeps(clock, folder, stand_in_process, capsys):
    running = other_job(1, stand_in_process)
    running.update(uses=["alpha", "beta"], keeps=["gamma"])
    waiting = other_job(2, stand_in_process, state="waiting")
    waiting.update(uses=[], keeps=[])
    older = other_job(3, stand_in_process, state="waiting")
    write_state(folder, [running, waiting, older], next_number=4)
    assert card_main(clock, "--dir", str(folder), "status") == 0
    out = capsys.readouterr().out
    assert ("Running: job 1 (film) since 07:59Z, limit 1h, cannot be stopped; uses alpha and beta; keeps gamma: "
            "make video\n") in out
    assert "  job 2 (film), limit 1h, cannot be stopped: make video\n" in out
    assert "  job 3 (film), limit 1h, cannot be stopped: make video\n" in out




def test_help_names_uses_and_keeps(capsys):
    with pytest.raises(SystemExit):
        card.build_parser().parse_args(["run", "--help"])
    out = capsys.readouterr().out
    assert "--uses NAME" in out
    assert "--keeps NAME" in out


def test_refuses_a_service_when_the_folder_holds_none(clock, folder, services, capsys):
    for name in ("alpha", "beta"):
        (services / f"{name}.conf").unlink()
    assert run(clock, folder, "--uses", "alpha") == 121
    assert capsys.readouterr().err == (
        f"card: --uses alpha: there is no service 'alpha': the SERVICES folder {services} holds none\n")
    assert not (folder / "state.json").exists()
