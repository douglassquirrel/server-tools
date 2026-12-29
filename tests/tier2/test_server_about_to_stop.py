"""Tier 2: `server-setup update`, `update --here`, `driver install` and `first-boot` do not begin where the machine is about to be switched off or restarted (gardener's reading of 11e690c, 28 December 2026, point 1; PLAN.md, Settled 352): somebody's `shutdown -h +10`, or a stop that
`card stop-after` planned, asked for already or still to come. For those ten minutes nothing runs or waits, and the power would go in the midst of apt."""
import json
import shlex
import subprocess

import pytest
from test_server_driver import FRESH, driver, read_answer
from test_server_driver import answers as driver_answers  # noqa: F401
from test_server_driver import dialog as driver_dialog  # noqa: F401
from test_server_first_boot import facts, first_boot
from test_server_update import answers, dialog, dialog_calls, update  # noqa: F401
from test_server_update_beside_work import card, server, told  # noqa: F401
from test_server_update_here import here, whole  # noqa: F401
from test_server_update_here import update as update_here

from servertools import cardapart, servers, serverwork
from servertools.serverreadonly import Failed

DUE = "@@shutdown@@ USEC=1798460000000000 WARN_WALL=1 MODE=poweroff \n"
RESTART = DUE.replace("poweroff", "reboot")
LINE = "Server stop: asked of the server at 11:39Z, after job 7 (film)."
PLANNED = {"stop_after": {"job": 7, "who": "film", "given": 1.0, "until": 4e9, "shutdown_at": None}, "stop_line": LINE}
OFF = "the server is to be switched off soon, as was asked of it (shutdown): call that off first (sudo shutdown -c there), or wait until it has been"
AGAIN = "the server is to be restarted soon, as was asked of it (shutdown): call that off first (sudo shutdown -c there), or wait until it has been"
PLAN = f'the server is to be switched off, as card there says ("{LINE}"): call that off first ({{}}cancel-stop there), or wait until it has been'


def with_plan():
    return json.dumps({**json.loads(card()), **PLANNED})


REAL = serverwork.stop_coming


@pytest.fixture(autouse=True)
def really_asked(site, monkeypatch):
    """`site` has driver install and first-boot told that nothing is planned; here they ask."""
    monkeypatch.setattr(serverwork, "stop_coming", REAL)


@pytest.fixture
def plan_words(site):
    """PLAN, with card's command as the settings have it."""
    words = servers.check_server(servers.read_settings(site.settings, "server-setup"), "gex", "server-setup")["card"]
    return PLAN.format(shlex.join(words) + " ")


# update, from the Mac: calls 2 and 3 are the look before the OK, 6 and 7 that before the restart

@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("said, words", [(DUE, OFF), (RESTART, AGAIN)])
def test_an_update_does_not_begin_before_a_shutdown(site, server, dialog, capfd, said, words, dry_run):  # noqa: F811
    server.call(3, said)
    assert update(site, dry_run) == 212
    assert capfd.readouterr() == ("", told(f"{words}; nothing was changed"))
    assert (len(site.ssh_calls()), dialog_calls(dialog), server.held) == (3, [], [])


def test_nor_where_card_has_planned_a_stop(site, server, dialog, capfd, plan_words):  # noqa: F811
    server.call(2, with_plan())
    assert update(site) == 212
    assert capfd.readouterr().err == told(f"{plan_words}; nothing was changed") and dialog_calls(dialog) == []


def test_one_that_is_asked_for_during_the_upgrade_is_said_and_the_server_not_restarted(site, server, capfd):  # noqa: F811
    server.call(7, DUE)
    assert update(site) == 212
    assert capfd.readouterr().err == told(f"upgraded, and the hold is on, but the server was not restarted: {OFF}; then restart it yourself, and run server-setup check")
    assert len(site.ssh_calls()) == 7


def test_the_question_goes_with_that_for_the_runs_and_is_answered_by_the_real_shell(tmp_path, monkeypatch):
    scheduled, groups = tmp_path / "scheduled", tmp_path / "groups"
    (groups / "system.slice/server-job-film-render.service").mkdir(parents=True)
    monkeypatch.setattr(serverwork, "SCHEDULED", str(scheduled))
    monkeypatch.setattr(serverwork.serverjobruns, "CGROUPS", str(groups))

    def asked():
        done = subprocess.run(serverwork.question(), capture_output=True, text=True, check=False)
        return serverwork.serverjobruns.told(done.returncode, serverwork.apart(done.stdout)[1]), serverwork.apart(done.stdout)[0]
    assert asked() == (["film-render"], "")
    scheduled.write_text("USEC=1\nMODE=reboot\n", encoding="utf-8")
    assert asked() == (["film-render"], "restarted")
    scheduled.write_text("USEC=1\n", encoding="utf-8")          # whatever it says, it is there
    assert asked() == (["film-render"], "switched off")


# driver install and first-boot

@pytest.mark.parametrize("dry_run", [False, True])
def test_a_driver_is_not_installed_before_a_shutdown(site, driver_answers, driver_dialog, capfd, dry_run):  # noqa: F811
    for number, out in ((1, read_answer(**FRESH)), (2, card()), (3, DUE)):
        driver_answers.call(number, out)
    assert driver(site, "install", dry_run=dry_run) == 212
    assert capfd.readouterr() == ("", f"server-setup: gex: driver install: {OFF}; nothing was installed\n") and driver_dialog.calls() == []


@pytest.mark.parametrize("more", [(), ("--dry-run",)])
def test_nor_does_first_boot_begin_where_a_stop_is_planned(site, driver_answers, driver_dialog, capfd, plan_words, more):  # noqa: F811
    for number, out in ((1, facts()), (2, with_plan()), (3, "")):
        driver_answers.call(number, out)
    assert first_boot(*more) == 212
    assert capfd.readouterr().err == f"server-setup: gex: first-boot: {plan_words}; nothing was changed\n" and driver_dialog.calls() == []


def test_what_cannot_be_told_is_a_note_there(site, driver_answers, driver_dialog, capfd):  # noqa: F811
    for number, out, code in ((1, facts(), 0), (2, "", 1), (3, "", 3)):
        driver_answers.call(number, out, code=code)
    assert first_boot("--dry-run") == 0
    assert "server-setup: gex: first-boot: note: whether a stop of the server is planned cannot be told (card status there ended with exit 1)\n" in capfd.readouterr().out


# update --here

def test_at_the_machine_a_shutdown_that_was_asked_for_is_seen(here, capfd, monkeypatch, tmp_path):  # noqa: F811
    whole(here)
    (tmp_path / "scheduled").write_text("USEC=1\nMODE=poweroff\n", encoding="utf-8")
    monkeypatch.setattr(serverwork, "SCHEDULED", str(tmp_path / "scheduled"))
    assert update_here() == 212
    err = capfd.readouterr().err
    assert err == "server-setup: here: update: this machine is to be switched off soon, as was asked of it (shutdown): call that off first (sudo shutdown -c), or wait until it has been; nothing was changed\n"


def test_and_a_stop_that_card_has_planned(here, capfd, monkeypatch):  # noqa: F811
    whole(here)
    monkeypatch.setattr(serverwork, "card_here", lambda: "/data/work/card-queue")
    monkeypatch.setattr(cardapart, "planned_stop", lambda card: (7, "film"))
    assert update_here() == 212
    err = capfd.readouterr().err
    assert err.startswith("server-setup: here: update: this machine is to be switched off after job 7 (film), as card has planned: call that off first (sudo ") and err.endswith(" cancel-stop), or wait until it has been; nothing was changed\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_and_that_card_cannot_be_asked_for_its_plan_is_a_note(here, capfd, monkeypatch):  # noqa: F811
    """As the other three say it (gardener's reading of 582901f, 29 December 2026)."""
    def cannot(card):
        raise Failed("card there gave no answer within 60 s")
    whole(here)
    monkeypatch.setattr(serverwork, "card_here", lambda: "/data/work/card-queue")
    monkeypatch.setattr(cardapart, "planned_stop", cannot)
    assert update_here("--dry-run") == 0
    assert "server-setup: here: update: note: whether a stop of this machine is planned cannot be told (card there gave no answer within 60 s)\n" in capfd.readouterr().out
