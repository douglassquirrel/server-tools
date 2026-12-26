"""Tier 2: `server-card install` asks the server's card whether a piece of work is going on there, and stops at it before anything is sent (PLAN.md, "card hold"; Request 28). The server's card is the real one, on an invented queue."""
import json
import os
import re
import shlex
import shutil
import time

import pytest
from conftest import FIRST, STUBS, set_setting

from servertools import servercard

ID = FIRST[:12]
LOG = "although-held.log"          # in the folder of server-tools' own install


def server_card(*args):
    return servercard.main(list(args))


def stand(site, *holds):
    """These holds stand in the server's card: (who, what), an hour old, with an hour to go; their times in words."""
    now = time.time()
    state = json.loads((site.queue / "state.json").read_text(encoding="utf-8"))
    state["holds"] = [{"id": number, "who": who, "what": what, "since": now - 3600, "until": now + 3600} for number, (who, what) in enumerate(holds, 1)]
    (site.queue / "state.json").write_text(json.dumps(state), encoding="utf-8")
    return " until ".join(time.strftime("%H:%MZ", time.gmtime(moment)) for moment in (now - 3600, now + 3600))


@pytest.fixture
def held(site, install):
    """film's hold on gex, in the words of a refusal."""
    return f"server-card: work is going on on gex: hold 1, film, since {stand(site, ('film', 'the third film'))}: the third film"


def nothing_sent(site, install):
    return not (install / "releases").exists() and not any("mkdir" in call[-1] for call in site.ssh_calls())


def test_an_install_stops_at_a_hold_before_anything_is_sent(site, install, held, capfd):
    assert server_card("install") == 144
    assert capfd.readouterr().err == f"{held}. Wait for its end, or ask film; with a yes from them or from the server's owner: --although-held NAME, the name of who said it. Nothing was installed\n"
    assert nothing_sent(site, install)


def test_every_hold_is_named_and_everybody_to_ask(site, install, capfd):
    times = stand(site, ("film", "the third film"), ("lab", "a $(measurement) of \"Zoë's\""))
    assert server_card("install") == 144
    assert capfd.readouterr().err == (f"server-card: work is going on on gex: hold 1, film, since {times}: the third film; hold 2, lab, since {times}: a $(measurement) of \"Zoë's\". "
                                      "Wait for their end, or ask film and lab; with a yes from them or from the server's owner: --although-held NAME, the name of who said it. Nothing was installed\n")


def kept(install):
    """The record's lines, without their times."""
    lines = (install / LOG).read_text(encoding="utf-8").splitlines()
    assert all(re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}Z ", line) for line in lines)
    return [line.partition(" ")[2] for line in lines]


def test_with_a_yes_it_installs_says_the_hold_and_the_server_keeps_who_said_it(site, install, held, capfd):
    assert server_card("install", "--although-held", "film") == 0
    assert capfd.readouterr().err == f"{held}. Going on all the same: film said yes (kept in {install / LOG} there).\n"
    assert os.readlink(install / "current") == f"releases/{ID}"
    assert kept(install) == [f"server-tools {ID}: film said yes: {held.partition('gex: ')[2]}"]


def test_each_yes_is_a_line_more_and_another_project_is_named_as_itself(site, claw, capfd):
    checkout, projects = claw
    stand(site, ("lab", "a $(measurement) of \"Zoë's\""))
    for name in ("lab", "Ana"):
        assert server_card("install", "--who", "bench", "--checkout", str(checkout), "--although-held", name) == 0
    first, second = kept(projects / "server-tools")
    assert first.startswith(f"bench {ID}: lab said yes: hold 1, lab, since ") and first.endswith(": a $(measurement) of \"Zoë's\"") and second.startswith(f"bench {ID}: Ana said yes: hold 1")


def test_a_yes_that_cannot_be_kept_installs_nothing(site, install, held, capfd):
    (install / LOG).mkdir(parents=True)
    assert server_card("install", "--although-held", "film") == 144
    err = capfd.readouterr().err
    assert f"server-card: that film said yes could not be written in {install / LOG} on gex (" in err and err.endswith("). Nothing was installed\n") and "Going on" not in err
    assert not (install / "releases").exists() and len(site.ssh_calls()) == 2         # the question, and the yes that could not be kept


def test_with_sudo_the_yes_is_kept_through_sudo_too(site, install, held, tmp_path, monkeypatch):
    monkeypatch.setenv("INSTALL_TEST_SUDO_LOG", str(tmp_path / "sudo calls"))
    monkeypatch.setenv("PATH", f"{STUBS / 'sudo'}:{os.environ['PATH']}")
    assert server_card("install", "--sudo", "--although-held", "film") == 0
    assert len(kept(install)) == 1 and all(call[-1].startswith("sudo -n ") for call in site.ssh_calls()[1:])


@pytest.mark.parametrize("hold, more", [(True, ("--dry-run",)), (False, ())])
def test_nothing_is_kept_in_a_dry_run_or_where_no_hold_stands(site, install, capfd, hold, more):
    if hold:
        stand(site, ("film", "the third film"))
    assert server_card("install", "--although-held", "film", *more) == 0
    assert not (install / LOG).exists() and "said yes" not in capfd.readouterr().err


def test_a_dry_run_says_the_hold_too(site, install, held, capfd):
    assert server_card("install", "--dry-run") == 0
    heard = capfd.readouterr()
    assert heard.err == f"{held}. An install would be refused without --although-held NAME.\n" and heard.out.startswith("server-card: would install")
    assert nothing_sent(site, install)


def test_another_projects_install_stops_too(site, claw, held, capfd):
    checkout, projects = claw
    assert server_card("install", "--who", "bench", "--checkout", str(checkout)) == 144
    assert capfd.readouterr().err.startswith(held) and not (projects / "bench").exists()


def test_with_no_hold_nothing_is_said_of_it(site, install, capfd):
    assert server_card("install") == 0
    assert capfd.readouterr().err == ""


def answers(site, tmp_path, answer):
    """The server's card is a program that answers so."""
    other = tmp_path / "other card"
    other.write_text(f"#!/bin/sh\n{answer}\n", encoding="utf-8")
    other.chmod(0o755)
    set_setting(site.settings, "card", f"'{other}'")


def goes_on(install, capfd, why):
    assert server_card("install") == 0
    assert capfd.readouterr().err.splitlines()[-1] == f"server-card: whether work is going on on gex cannot be told ({why}): ask before you go on."
    assert os.readlink(install / "current") == f"releases/{ID}"


def test_with_a_card_older_than_holds_that_is_said_and_the_install_goes_on(site, install, tmp_path, capfd):
    """Or the first card that knows of holds could never be installed."""
    answers(site, tmp_path, 'echo \'{"running": null}\'')
    goes_on(install, capfd, "its card is older than holds")


not_built = pytest.mark.xfail(strict=True, reason="waiting for the code")


def no_program(site, folder=""):
    """The server's card line names a program that is not there (exit 127), and this folder."""
    set_setting(site.settings, "card", shlex.join([f"{site.server}/no card", *(["--dir", str(folder)] if folder else [])]))


@pytest.mark.parametrize("queue_there", [False, True])
def test_where_no_card_ever_worked_the_install_goes_on(site, install, capfd, queue_there):
    """The folder with a card.conf alone is one made ready for the first card."""
    (site.queue / "state.json").unlink()
    if not queue_there:
        shutil.rmtree(site.queue)
    no_program(site, site.queue)
    goes_on(install, capfd, "there is no card there yet")


def refused(site, install, capfd, why):
    assert server_card("install") == 144
    err = capfd.readouterr().err
    assert err.startswith(f"server-card: whether work is going on on gex cannot be told (card there cannot be started (exit 127), {why}") and err.endswith(". Nothing was installed\n")
    assert "--although-held NAME" in err and nothing_sent(site, install)


@not_built
def test_a_card_that_cannot_be_started_where_one_has_worked_stops_the_install(site, install, capfd):
    """127 is also the exit where card is there and its python3, or the path in the settings, is not: a hold may stand."""
    no_program(site, site.queue)
    refused(site, install, capfd, f"but one has worked there: {site.queue}/state.json is there). ")


@not_built
def test_a_folder_that_cannot_be_looked_into_is_not_one_where_no_card_worked(site, install, capfd):
    no_program(site, site.queue)
    site.queue.chmod(0)
    try:
        refused(site, install, capfd, "and whether one has worked there cannot be told: ")
    finally:
        site.queue.chmod(0o755)


@not_built
def test_a_card_line_that_names_no_folder_leaves_nowhere_to_look(site, install, capfd):
    no_program(site)
    refused(site, install, capfd, "and whether one has worked there cannot be told: the settings' card line names no --dir). ")


@not_built
def test_a_connection_lost_at_the_look_for_an_earlier_card_stops_the_install(site, install, capfd, monkeypatch):
    no_program(site, site.queue)
    monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", "ls -d")
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    assert server_card("install") == 143
    assert "cannot reach server gex" in capfd.readouterr().err and nothing_sent(site, install)


NOT_TOLD = [("echo 'card: no folder' >&2; exit 120", "card status there ended with exit 120"),
            ("echo nonsense", "card status there gave no answer that can be read"),
            ('echo \'{"holds": 7}\'', "card status there gave no answer that can be read")]


@pytest.mark.parametrize("answer, why", NOT_TOLD)
def test_where_it_cannot_be_told_nothing_is_installed(site, install, tmp_path, capfd, answer, why):
    """What cannot be read is not known, and never "no hold"."""
    answers(site, tmp_path, answer)
    assert server_card("install") == 144
    assert capfd.readouterr().err == (f"server-card: whether work is going on on gex cannot be told ({why}). Ask whoever works there, and look with server-card status; with a yes from them or from the server's owner: --although-held NAME, the name of who said it. "
                                      "Nothing was installed\n")
    assert nothing_sent(site, install)


@pytest.mark.parametrize("answer, why", NOT_TOLD[:1])
def test_with_a_yes_or_in_a_dry_run_it_goes_on_and_says_that_it_cannot_be_told(site, install, tmp_path, capfd, answer, why):
    answers(site, tmp_path, answer)
    assert server_card("install", "--dry-run") == 0
    assert capfd.readouterr().err == f"server-card: whether work is going on on gex cannot be told ({why}). An install would be refused without --although-held NAME.\n"
    assert not (install / LOG).exists()
    assert server_card("install", "--although-held", "Ana") == 0
    assert capfd.readouterr().err == f"server-card: whether work is going on on gex cannot be told ({why}). Going on all the same: Ana said yes (kept in {install / LOG} there).\n"
    assert os.readlink(install / "current") == f"releases/{ID}" and kept(install) == [f"server-tools {ID}: Ana said yes: it could not be told ({why})"]


def test_a_server_that_cannot_be_reached_is_said_as_before(site, install, capfd):
    site.ssh_fails.write_text("255\n", encoding="utf-8")
    assert server_card("install", "--although-held", "film") == 143
    assert "cannot be told" not in capfd.readouterr().err


@pytest.mark.parametrize("words", [("--although-held",), ("--although-held", "--dry-run"),
                                   ("--although-held", "film", "--although-held", "film"), ("--although-held=film",), ("--although-held", "fi lm")])
def test_the_flag_is_given_once_and_takes_a_name(site, install, capfd, words):
    assert server_card("install", *words) == 2
    assert capfd.readouterr().err == f"{servercard.INSTALL_USAGE}\n" and site.ssh_calls() == []


def test_a_hold_is_written_from_the_mac_too(site, install, capfd):
    assert server_card("hold", "--who", "film", "--for", "1h", "Zoë's $film") == 0
    assert server_card("status") == 0
    assert "Zoë's $film" in capfd.readouterr().out




def test_a_connection_lost_at_the_question_stops_the_install_though_the_next_one_would_work(site, install, held, capfd):
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    assert server_card("install") == 143
    assert "cannot reach server gex" in capfd.readouterr().err and nothing_sent(site, install)
