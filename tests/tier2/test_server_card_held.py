"""Tier 2: `server-card install` asks the server's card whether a piece of work is going on there, and stops at it before anything is sent (PLAN.md, "card hold"; Request 28). The server's card is the real one, on an invented queue."""
import json
import os
import time

import pytest
from conftest import FIRST, set_setting

from servertools import servercard

ID = FIRST[:12]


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
    assert capfd.readouterr().err == f"{held}. Wait for its end, or ask film; to install all the same: --although-held. Nothing was installed\n"
    assert nothing_sent(site, install)


def test_every_hold_is_named_and_everybody_to_ask(site, install, capfd):
    times = stand(site, ("film", "the third film"), ("lab", "a $(measurement) of \"Zoë's\""))
    assert server_card("install") == 144
    assert capfd.readouterr().err == (f"server-card: work is going on on gex: hold 1, film, since {times}: the third film; hold 2, lab, since {times}: a $(measurement) of \"Zoë's\". "
                                      "Wait for their end, or ask film and lab; to install all the same: --although-held. Nothing was installed\n")


def test_although_held_it_installs_and_still_says_the_hold(site, install, held, capfd):
    assert server_card("install", "--although-held") == 0
    assert capfd.readouterr().err == f"{held}. Going on all the same, as told.\n"
    assert os.readlink(install / "current") == f"releases/{ID}"


def test_a_dry_run_says_the_hold_too(site, install, held, capfd):
    assert server_card("install", "--dry-run") == 0
    heard = capfd.readouterr()
    assert heard.err == f"{held}. An install would be refused without --although-held.\n" and heard.out.startswith("server-card: would install")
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


@pytest.mark.parametrize("answer, why", [
    ('echo \'{"running": null}\'', "its card is older than holds"),
    pytest.param("exit 127", "there is no card there yet", marks=pytest.mark.xfail(strict=True, reason="waiting for the code"))])
def test_with_no_card_there_yet_or_one_older_than_holds_that_is_said_and_the_install_goes_on(site, install, tmp_path, capfd, answer, why):
    """Or the first card that knows of holds could never be installed."""
    answers(site, tmp_path, answer)
    assert server_card("install") == 0
    assert capfd.readouterr().err.splitlines()[-1] == f"server-card: whether work is going on on gex cannot be told ({why}): ask before you go on."
    assert os.readlink(install / "current") == f"releases/{ID}"


NOT_TOLD = [("echo 'card: no folder' >&2; exit 120", "card status there ended with exit 120"),
            ("echo nonsense", "card status there gave no answer that can be read"),
            ('echo \'{"holds": 7}\'', "card status there gave no answer that can be read")]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("answer, why", NOT_TOLD)
def test_where_it_cannot_be_told_nothing_is_installed(site, install, tmp_path, capfd, answer, why):
    """What cannot be read is not known, and never "no hold"."""
    answers(site, tmp_path, answer)
    assert server_card("install") == 144
    assert capfd.readouterr().err == (f"server-card: whether work is going on on gex cannot be told ({why}). Ask whoever works there, and look with server-card status; to install all the same: --although-held. "
                                      "Nothing was installed\n")
    assert nothing_sent(site, install)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("answer, why", NOT_TOLD[:1])
def test_although_held_or_in_a_dry_run_it_goes_on_and_says_that_it_cannot_be_told(site, install, tmp_path, capfd, answer, why):
    answers(site, tmp_path, answer)
    assert server_card("install", "--dry-run") == 0
    assert capfd.readouterr().err == f"server-card: whether work is going on on gex cannot be told ({why}). An install would be refused without --although-held.\n"
    assert server_card("install", "--although-held") == 0
    assert capfd.readouterr().err == f"server-card: whether work is going on on gex cannot be told ({why}). Going on all the same, as told.\n"
    assert os.readlink(install / "current") == f"releases/{ID}"


def test_a_server_that_cannot_be_reached_is_said_as_before(site, install, capfd):
    site.ssh_fails.write_text("255\n", encoding="utf-8")
    assert server_card("install", "--although-held") == 143
    assert "cannot be told" not in capfd.readouterr().err


@pytest.mark.parametrize("words", [("--although-held", "--although-held"), ("--although-held=yes",)])
def test_the_flag_is_given_once_and_takes_nothing(site, install, capfd, words):
    assert server_card("install", *words) == 2
    assert capfd.readouterr().err == f"{servercard.INSTALL_USAGE}\n" and "[--although-held]" in servercard.INSTALL_USAGE


def test_a_hold_is_written_from_the_mac_too(site, install, capfd):
    assert server_card("hold", "--who", "film", "--for", "1h", "Zoë's $film") == 0
    assert server_card("status") == 0
    assert "Zoë's $film" in capfd.readouterr().out




@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_connection_lost_at_the_question_stops_the_install_though_the_next_one_would_work(site, install, held, capfd):
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    assert server_card("install") == 143
    assert "cannot reach server gex" in capfd.readouterr().err and nothing_sent(site, install)
