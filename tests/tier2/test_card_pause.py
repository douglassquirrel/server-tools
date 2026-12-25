"""Tier 2: card-pause takes the card for its owner without stopping anyone, lengthens or ends the time held, and says
the picture in plain words (Miao task 28; local-llm-trial's Request 09; PLAN.md, "card-pause").

The server is the tests' invented one: the stand-in ssh runs the real card here, on a queue folder of the test's own,
on the real clock. Jobs "running" or "waiting" belong to a real child process of the test, as in card's own tests."""
import json
import math
import shlex
import subprocess
import time

import pytest
from conftest import START, STUBS, no_line, other_job, read_state

from servertools import cardpause

CARD_PAUSE = str(STUBS.parent.parent / "card-pause")
IDLE = "Held: nobody.\nRunning: nothing.\nWaiting: nothing.\n"


def card_pause(*args):
    return cardpause.main(list(args))


def hhmm(moment):
    return time.strftime("%H:%MZ", time.gmtime(moment))


def card_words(site):
    """Each ssh call's card verb and arguments, after the card command and its --dir."""
    calls = []
    for call in site.ssh_calls():
        words = shlex.split(call[-1])
        calls.append(" ".join(words[words.index("--dir") + 2:]))
    return calls


def busy(site, process, reservation=None):
    """Job 7 (film-director, "scene") running since 07:59Z with a 1h limit; 8 and 9 waiting behind it."""
    running = dict(other_job(7, process, who="film-director"), name="scene")
    first = dict(other_job(8, process, who="local-llm-trial", state="waiting"), name="eval")
    second = other_job(9, process, who="film", state="waiting")
    site.card_state([running, first, second], reservation=reservation)


def test_alone_it_shows_the_picture_of_an_idle_card_and_changes_nothing(site, capfd):
    site.card_state()
    before = (site.queue / "state.json").read_bytes()
    assert card_pause() == 0
    assert capfd.readouterr().out == IDLE
    assert card_words(site) == ["status --json"]
    assert (site.queue / "state.json").read_bytes() == before


def test_the_picture_names_the_job_running_its_end_and_those_waiting_in_turn_order(site, stand_in_process, capfd):
    busy(site, stand_in_process, reservation={"who": "squirrel", "until": None, "after_job": 7, "duration": 3600})
    assert card_pause() == 0
    assert capfd.readouterr().out == (
        "Held: for squirrel for 1h, from when job 7 ends.\n"
        f'Running: job 7 "scene" (film-director) since {hhmm(START - 30)}, ends by {hhmm(START + 3570)} at the '
        "latest.\n"
        'Waiting, in turn order: job 8 "eval" (local-llm-trial), job 9 (film).\n')


def test_the_picture_of_a_hold_under_way_says_until_when(site, capfd):
    until = time.time() + 3600
    site.card_state(reservation={"who": "squirrel", "until": until})
    assert card_pause() == 0
    assert capfd.readouterr().out.splitlines()[0] == f"Held: for squirrel until {hhmm(until)}."


def test_a_duration_holds_the_card_for_its_owner_once_the_job_running_ends(site, stand_in_process, capfd):
    busy(site, stand_in_process)
    assert card_pause("1h") == 0
    assert read_state(site.queue)["reservation"] == {"who": "squirrel", "until": None, "after_job": 7,
                                                     "duration": 3600}
    assert card_words(site) == ["reserve 1h --after-current", "status --json"]
    captured = capfd.readouterr()
    assert "card: reserved for squirrel for 1h once job 7" in captured.out + captured.err
    assert captured.out.endswith(
        "Held: for squirrel for 1h, from when job 7 ends.\n"
        f'Running: job 7 "scene" (film-director) since {hhmm(START - 30)}, ends by {hhmm(START + 3570)} at the '
        "latest.\n"
        'Waiting, in turn order: job 8 "eval" (local-llm-trial), job 9 (film).\n')


def test_for_holds_it_for_another_name(site, capfd):
    site.card_state()
    before = time.time()
    assert card_pause("30m", "--for", "film-director") == 0
    held = read_state(site.queue)["reservation"]
    assert held["who"] == "film-director"
    assert before + 1800 - 2 <= held["until"] <= time.time() + 1800 + 2
    assert card_words(site) == ["reserve 30m --after-current --who film-director", "status --json"]
    assert capfd.readouterr().out.endswith(f"Held: for film-director until {hhmm(held['until'])}.\n"
                                           "Running: nothing.\nWaiting: nothing.\n")


def test_cards_refusal_and_exit_code_are_passed_on_with_no_picture(site, capfd):
    site.card_state(reservation={"who": "film-director", "until": time.time() + 3600})
    assert card_pause("1h") == 121
    captured = capfd.readouterr()
    assert "film-director" in captured.err
    assert "Held:" not in captured.out
    assert card_words(site) == ["reserve 1h --after-current"]


def test_a_dry_run_reserves_nothing_and_shows_no_picture(site, stand_in_process, capfd):
    busy(site, stand_in_process)
    before = (site.queue / "state.json").read_bytes()
    assert card_pause("1h", "--dry-run") == 0
    assert card_words(site) == ["reserve 1h --after-current --dry-run"]
    assert (site.queue / "state.json").read_bytes() == before
    assert "Held:" not in capfd.readouterr().out


def test_more_lengthens_a_hold_waiting_on_a_job(site, stand_in_process, capfd):
    busy(site, stand_in_process, reservation={"who": "squirrel", "until": None, "after_job": 7, "duration": 3600})
    assert card_pause("--more", "30m") == 0
    assert read_state(site.queue)["reservation"] == {"who": "squirrel", "until": None, "after_job": 7,
                                                     "duration": 5400}
    assert card_words(site) == ["status --json", "reserve 5400s --after-current --who squirrel", "status --json"]
    assert capfd.readouterr().out.endswith('Waiting, in turn order: job 8 "eval" (local-llm-trial), job 9 (film).\n')


def test_more_lengthens_a_hold_under_way_from_what_is_left(site, capfd):
    until = time.time() + 600
    site.card_state(reservation={"who": "squirrel", "until": until})
    assert card_pause("--more", "30m") == 0
    assert abs(read_state(site.queue)["reservation"]["until"] - (until + 1800)) <= 3
    [status, reserve, again] = card_words(site)
    seconds = int(reserve.split()[1].rstrip("s"))
    assert abs(seconds - 2400) <= 3
    assert (status, reserve, again) == ("status --json", f"reserve {seconds}s --after-current --who squirrel",
                                        "status --json")


def test_more_with_nothing_held_is_refused(site, capfd):
    site.card_state()
    assert card_pause("--more", "30m") == 121
    assert capfd.readouterr().err == (
        "card-pause: the card is not held: nothing to lengthen; card-pause DURATION holds it.\n")
    assert card_words(site) == ["status --json"]


def test_end_releases_the_holder_and_shows_what_goes_next(site, stand_in_process, capfd):
    running_ended = {"who": "squirrel", "until": time.time() + 3600}
    waiting = [dict(other_job(8, stand_in_process, who="local-llm-trial", state="waiting"), name="eval")]
    site.card_state(waiting, reservation=running_ended)
    assert card_pause("--end") == 0
    assert read_state(site.queue)["reservation"] is None
    assert card_words(site) == ["status --json", "release --who squirrel", "status --json"]
    assert capfd.readouterr().out.endswith(
        'Held: nobody.\nRunning: nothing.\nWaiting, in turn order: job 8 "eval" (local-llm-trial).\n')


def test_end_with_nothing_held_says_so(site, capfd):
    site.card_state()
    assert card_pause("--end") == 0
    assert capfd.readouterr().out == "card-pause: the card is not held: nothing to end.\n"
    assert card_words(site) == ["status --json"]


def test_end_as_a_dry_run_releases_nothing(site, capfd):
    held = {"who": "squirrel", "until": math.floor(time.time()) + 3600}
    site.card_state(reservation=held)
    assert card_pause("--end", "--dry-run") == 0
    assert read_state(site.queue)["reservation"] == held
    assert card_words(site) == ["status --json", "release --who squirrel --dry-run"]


ONE_OF = "card-pause: give a DURATION, --more or --end, only one of them\n"
FOR_ALONE = "card-pause: --for goes with a DURATION, as in  card-pause 1h --for NAME\n"


@pytest.mark.parametrize(("args", "said"), [(("1h", "--end"), ONE_OF), (("1h", "--more", "30m"), ONE_OF),
                                            (("--more", "30m", "--end"), ONE_OF), (("--for", "film"), FOR_ALONE),
                                            (("--end", "--for", "film"), FOR_ALONE)])
def test_refuses_arguments_that_do_not_go_together(site, capfd, args, said):
    site.card_state()
    assert card_pause(*args) == 2
    assert capfd.readouterr().err == said
    assert card_words(site) == []


def test_a_server_it_cannot_reach_is_143(site, capfd):
    site.card_state()
    site.ssh_fails.write_text("5\n", encoding="utf-8")
    assert card_pause() == 143
    assert capfd.readouterr().err == (
        "card-pause: cannot reach server gex (ssh exit 255): it may be stopped, or this network not let in. card-pause "
        "never starts a server.\n")


def test_a_server_with_no_card_line_is_refused(site, capfd):
    site.write_settings(card=False)
    assert card_pause() == 140
    assert capfd.readouterr().err == no_line("card-pause", site.settings, "card")
    assert card_words(site) == []


def test_help_names_every_form_and_the_exit_codes(capfd):
    assert card_pause("--help") == 0
    out = capfd.readouterr().out
    for words in ("--more DURATION", "--end", "--for NAME", "--dry-run", "140", "141", "142", "143"):
        assert words in out


def test_it_runs_as_a_program(site):
    site.card_state()
    done = subprocess.run([CARD_PAUSE], capture_output=True, text=True, check=False)
    assert (done.returncode, done.stdout) == (0, IDLE)


def test_the_jobs_in_the_state_are_left_as_they_were(site, stand_in_process):
    busy(site, stand_in_process)
    before = json.loads((site.queue / "state.json").read_text(encoding="utf-8"))["jobs"]
    card_pause()
    assert read_state(site.queue)["jobs"] == before


def test_when_cards_status_fails_its_own_message_and_code_are_passed_on(site, capfd):
    site.card_state()
    (site.queue / "state.json").write_text("not json at all\n", encoding="utf-8")
    assert card_pause() == 120
    assert "state.json" in capfd.readouterr().err


def test_a_server_named_with_server_is_used(site, capfd):
    site.card_state()
    assert card_pause("--server", "gex") == 0
    assert capfd.readouterr().out == IDLE


def test_several_servers_and_none_named_is_refused(site, capfd):
    with site.settings.open("a", encoding="utf-8") as settings:
        settings.write("\n[server desk]\naddress = 198.51.100.9\nuser = root\nkey = keys/id_example\n")
    assert card_pause() == 140
    assert capfd.readouterr().err == (
        "card-pause: the settings file has more than one server: name one with --server (desk, gex)\n")
    assert card_words(site) == []


def test_a_server_not_in_the_settings_is_refused(site, capfd):
    site.card_state()
    assert card_pause("--server", "elsewhere") == 141
    assert capfd.readouterr().err.startswith("card-pause: ")
    assert card_words(site) == []


def test_more_as_a_dry_run_changes_nothing_and_shows_no_picture(site, stand_in_process, capfd):
    held = {"who": "squirrel", "until": None, "after_job": 7, "duration": 3600}
    busy(site, stand_in_process, reservation=held)
    assert card_pause("--more", "30m", "--dry-run") == 0
    assert read_state(site.queue)["reservation"] == held
    assert card_words(site) == ["status --json", "reserve 5400s --after-current --who squirrel --dry-run"]
    assert "Held:" not in capfd.readouterr().out


def refusing_card(site, tmp_path):
    """A card that refuses reserve and release (exit 121, as card refuses), and is the real card otherwise."""
    wrapper = tmp_path / "refusing card"
    wrapper.write_text('#!/bin/sh\ncase "$3" in reserve|release) echo "card: refused here, for the test" >&2; '
                       f'exit 121 ;; esac\nexec {shlex.quote(str(STUBS.parent.parent / "card"))} "$@"\n',
                       encoding="utf-8")
    wrapper.chmod(0o755)
    text = site.settings.read_text(encoding="utf-8")
    line = next(line for line in text.splitlines() if line.startswith("card = "))
    site.settings.write_text(text.replace(line, f"card = {shlex.quote(str(wrapper))} --dir "
                                                f"{shlex.quote(str(site.queue))}"), encoding="utf-8")


@pytest.mark.parametrize("args", [("--more", "30m"), ("--end",)])
def test_cards_refusal_of_the_change_is_passed_on_with_no_picture(site, tmp_path, capfd, args):
    site.card_state(reservation={"who": "squirrel", "until": time.time() + 600})
    refusing_card(site, tmp_path)
    assert card_pause(*args) == 121
    captured = capfd.readouterr()
    assert "card: refused here, for the test" in captured.err
    assert "Held:" not in captured.out
    assert len(card_words(site)) == 2


def test_with_several_servers_the_default_is_used(site, capfd):
    # PLAN.md "A default server in the settings file" (Settled 215): as if --server gex were given
    text = site.settings.read_text(encoding="utf-8") + "\n[server desk]\naddress = 198.51.100.9\nuser = root\nkey = keys/id_example\n"
    site.settings.write_text(text, encoding="utf-8")
    named = card_pause("--server", "gex")
    named_out = capfd.readouterr().out
    site.settings.write_text(text.replace("[project]\n", "[project]\ndefault = gex\n", 1), encoding="utf-8")
    assert card_pause() == named
    assert capfd.readouterr().out == named_out


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_picture_names_every_job_that_shares_the_card(site, stand_in_process, capfd):
    jobs = [dict(other_job(number, stand_in_process, who="film"), uses=["flash"], shares="flash", share_most=3) for number in (7, 8)]
    site.card_state(jobs, reservation={"who": "squirrel", "until": None, "after_job": 7, "after_jobs": [7, 8], "duration": 3600})
    assert card_pause() == 0
    since, by = hhmm(START - 30), hhmm(START + 3570)
    assert capfd.readouterr().out == (
        "Held: for squirrel for 1h, from when jobs 7 and 8 end.\n"
        f"Running: job 7 (film) since {since}, ends by {by} at the latest.\n"
        f"Running: job 8 (film) since {since}, ends by {by} at the latest.\n"
        "Waiting: nothing.\n")
