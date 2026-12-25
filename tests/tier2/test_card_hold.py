"""Tier 2: `card hold`: a line that says that a piece of work is being done on a server, though the card may be empty just now (PLAN.md, "card hold"; Request 28). It reserves nothing, ends by itself, and an install stops at it."""
import io
import json
import os
import tarfile

import pytest
from conftest import START, card_main, read_state

from servertools import serverrelease

WHAT = "the third film"
waiting = pytest.mark.xfail(strict=True, reason="waiting for Miao")
LINE = "Work going on: hold 1, film, since 08:00Z until 16:00Z: the third film"


def card(clock, folder, *words):
    return card_main(clock, "--dir", str(folder), *words)


def hold(clock, folder, *more, who="film", time="8h", what=WHAT):
    return card(clock, folder, "hold", "--who", who, "--for", time, *more, *([what] if what is not None else []))


def going_on(clock, folder, capsys):
    capsys.readouterr()
    assert card(clock, folder, "status") == 0
    return [line for line in capsys.readouterr().out.splitlines() if line.startswith("Work going on")]


def test_a_hold_is_written_and_status_shows_it(clock, folder, capsys):
    assert hold(clock, folder) == 0
    assert capsys.readouterr().out == ("card: hold 1: film until 16:00Z: the third film. It reserves nothing: jobs run as usual. It ends by itself then; sooner with: card hold --end 1 --who film\n")
    assert going_on(clock, folder, capsys) == [LINE]
    assert read_state(folder)["holds"] == [{"id": 1, "who": "film", "what": WHAT, "since": START, "until": START + 28800}]


def test_status_for_programs_has_the_holds_and_an_empty_list_when_there_is_none(clock, folder, capsys):
    assert card(clock, folder, "status", "--json") == 0
    assert json.loads(capsys.readouterr().out)["holds"] == []
    hold(clock, folder)
    capsys.readouterr()
    card(clock, folder, "status", "--json")
    assert json.loads(capsys.readouterr().out)["holds"] == [{"id": 1, "who": "film", "what": WHAT, "since": START, "until": START + 28800}]


def test_with_no_hold_status_says_nothing_of_it(clock, folder, capsys):
    assert going_on(clock, folder, capsys) == []


def test_it_ends_by_itself_at_its_time_whatever_became_of_whoever_wrote_it(clock, folder, capsys):
    hold(clock, folder, time="1h")
    clock.time = START + 3599
    assert len(going_on(clock, folder, capsys)) == 1
    clock.time = START + 3600
    assert going_on(clock, folder, capsys) == []


def test_a_job_runs_as_if_there_were_none(clock, folder, record, capsys):
    assert hold(clock, folder, who="ana") == 0
    capsys.readouterr()
    assert card(clock, folder, "run", "--who", "lab", "--name", "x", "--limit", "1m", "--no-wait", "--", "true") == 0
    assert "hold" not in capsys.readouterr().err
    assert card(clock, folder, "free", "--dry-run") == 121          # refused for want of a SERVICES folder, not for the hold
    assert "SERVICES" in capsys.readouterr().err


# Several, ended, renewed

def test_two_stand_at_once_and_when_one_is_ended_the_other_still_stands(clock, folder, capsys):
    hold(clock, folder)
    hold(clock, folder, who="lab", time="2h", what="a measurement")
    capsys.readouterr()
    assert card(clock, folder, "hold", "--end", "1", "--who", "film") == 0
    assert capsys.readouterr().out == "card: hold 1 (film: the third film) is ended.\n"
    assert going_on(clock, folder, capsys) == ["Work going on: hold 2, lab, since 08:00Z until 10:00Z: a measurement"]


def test_a_number_is_never_used_again(clock, folder, capsys):
    hold(clock, folder)
    card(clock, folder, "hold", "--end", "1", "--who", "film")
    hold(clock, folder)
    assert [each["id"] for each in read_state(folder)["holds"]] == [2]


def test_a_new_time_counts_from_now(clock, folder, capsys):
    hold(clock, folder, time="1h")
    clock.time = START + 1800
    capsys.readouterr()
    assert card(clock, folder, "hold", "--renew", "1", "--for", "2h", "--who", "film") == 0
    assert capsys.readouterr().out == "card: hold 1: film until 10:30Z: the third film.\n"
    assert going_on(clock, folder, capsys) == ["Work going on: hold 1, film, since 08:00Z until 10:30Z: the third film"]


@pytest.mark.parametrize("change", [("--end", "1"), ("--renew", "1", "--for", "1h")])
def test_another_names_hold_is_left_as_it_is(clock, folder, capsys, change):
    hold(clock, folder)
    before = read_state(folder)["holds"]
    capsys.readouterr()
    assert card(clock, folder, "hold", *change, "--who", "lab") == 121
    assert capsys.readouterr().err == "card: hold 1 is film's, not lab's: it is as it was.\n"
    assert read_state(folder)["holds"] == before


@pytest.mark.parametrize("change", [("--end", "1"), ("--renew", "1", "--for", "1h")])
def test_a_hold_that_is_over_can_be_neither_ended_nor_renewed(clock, folder, capsys, change):
    hold(clock, folder, time="1h")
    clock.time = START + 3600
    capsys.readouterr()
    assert card(clock, folder, "hold", *change, "--who", "film") == 121
    assert capsys.readouterr().err == "card: there is no hold 1 now: card status shows those that stand.\n"


# The words, and what is refused

def test_the_words_are_shown_as_they_are_on_one_line_and_never_run(clock, folder, tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)                  # a short name: the whole path of a Mac's temporary folder, twice, is over the 200 characters
    hold(clock, folder, what="Zoë's \"film\" $(touch ran) `touch ran`\nRunning: nothing.\t\x1b[31m!")
    [line] = going_on(clock, folder, capsys)
    assert line.endswith("until 16:00Z: Zoë's \"film\" $(touch ran) `touch ran` Running: nothing. [31m!")
    assert not (tmp_path / "ran").exists()


USAGE = 'card: hold: card hold --who NAME --for DURATION "WHAT IS BEING DONE"  or  card hold --renew N --for DURATION --who NAME  or  card hold --end N --who NAME\n'


@pytest.mark.parametrize("words", [("--for", "1h"), ("--for", "1h", ""), ("--for", "1h", " \n "), ("a film",), ("--end", "1", "--for", "1h"), ("--end", "1", "a film"), ("--renew", "1"),
                                   ("--renew", "1", "--for", "1h", "a film"), ("--renew", "1", "--end", "1")])
def test_what_makes_no_hold_is_refused_with_how_it_goes(clock, folder, capsys, words):
    assert card(clock, folder, "hold", "--who", "film", *words) == 2
    assert capsys.readouterr().err == USAGE
    assert not (folder / "state.json").exists()


@pytest.mark.parametrize("time, words", [("25h", "card: hold: --for: at most 24h\n"), ("0m", "card: '0m' is not a duration"), ("soon", "card: 'soon' is not a duration")])
def test_a_time_that_is_none_or_too_long_is_refused(clock, folder, capsys, time, words):
    assert hold(clock, folder, time=time) == 2
    assert capsys.readouterr().err.startswith(words)
    assert not (folder / "state.json").exists()


def test_words_that_are_too_long_are_refused(clock, folder, capsys):
    assert hold(clock, folder, what="x" * 201) == 2
    assert capsys.readouterr().err == "card: hold: say what is being done in at most 200 characters\n"
    assert hold(clock, folder, what="x" * 200) == 0


def test_a_name_is_needed_and_no_flag_can_be_shortened(clock, folder):
    assert card(clock, folder, "hold", "--for", "1h", "a film") == 2
    assert card(clock, folder, "hold", "--who", "film", "--fo", "1h", "a film") == 2


def test_the_help_says_who_reads_the_words(clock, capsys):
    card_main(clock, "hold", "--help")
    assert "no client's name" in " ".join(capsys.readouterr().out.split())


# card install-release, on the machine itself

A = "a" * 12


@pytest.fixture
def projects(folder, tmp_path, monkeypatch):
    """A projects folder with card's own state folder in it, and a release file to install there."""
    monkeypatch.delenv("CARD_DIR", raising=False)
    path = tmp_path / "work"
    path.mkdir()
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        info = tarfile.TarInfo("run")
        info.size = 4
        tar.addfile(info, io.BytesIO(b"echo"))
    (tmp_path / "film.release").write_bytes(serverrelease.make_release("film-director", A, A + "0" * 28, "2026-12-19T08:00:00Z", out.getvalue()))
    return path


def install(clock, projects, *more, before=()):
    return card_main(clock, *before, "install-release", str(projects.parent / "film.release"), "--projects", str(projects), *more)


HELD = "hold 1, film, since 08:00Z until 16:00Z: the third film"


@waiting
@pytest.mark.parametrize("where", ["--dir", "CARD_DIR", "card-queue"])
def test_a_release_is_not_installed_while_work_is_going_on(clock, folder, projects, monkeypatch, capsys, where):
    hold(clock, folder)
    capsys.readouterr()
    before = ()
    if where == "--dir":
        before = ("--dir", str(folder))
    elif where == "CARD_DIR":
        monkeypatch.setenv("CARD_DIR", str(folder))
    else:
        folder.rename(projects / "card-queue")
    assert install(clock, projects, before=before) == 132
    assert capsys.readouterr().err == f"card: install-release: work is going on here: {HELD}. Wait for its end, or ask film; with a yes from them or from the server's owner: --although-held NAME, the name of who said it. Nothing was changed\n"
    assert not (projects / "film-director").exists()


LOG = "server-tools/although-held.log"


@waiting
def test_with_a_yes_it_is_installed_the_hold_is_named_and_who_said_it_is_kept(clock, folder, projects, capsys):
    hold(clock, folder)
    capsys.readouterr()
    assert install(clock, projects, "--although-held", "film", before=("--dir", str(folder))) == 0
    heard = capsys.readouterr()
    assert heard.err == f"card: install-release: work is going on here: {HELD}. Going on all the same: film said yes (kept in {projects / LOG}).\n"
    assert os.readlink(projects / "film-director" / "current") == f"releases/{A}" and heard.out.startswith("card: installed film-director")
    assert (projects / LOG).read_text(encoding="utf-8") == f"2027-01-15T08:00:00Z film.release: film said yes: {HELD}\n"


@waiting
def test_the_way_back_with_a_yes_keeps_whose_release_goes_back(clock, folder, projects, capsys):
    hold(clock, folder)
    assert card_main(clock, "--dir", str(folder), "install-release", "--back", "film-director", "--projects", str(projects), "--although-held", "Ana") != 0       # there is none before it
    assert (projects / LOG).read_text(encoding="utf-8") == f"2027-01-15T08:00:00Z back film-director: Ana said yes: {HELD}\n"


@waiting
def test_a_yes_that_cannot_be_kept_installs_nothing(clock, folder, projects, capsys):
    hold(clock, folder)
    (projects / LOG).mkdir(parents=True)
    capsys.readouterr()
    assert install(clock, projects, "--although-held", "film", before=("--dir", str(folder))) == 132
    assert capsys.readouterr().err == f"card: install-release: that film said yes could not be written in {projects / LOG} (Is a directory). Nothing was changed\n"
    assert not (projects / "film-director").exists()


@waiting
def test_in_a_dry_run_a_yes_is_not_kept(clock, folder, projects, capsys):
    hold(clock, folder)
    capsys.readouterr()
    assert install(clock, projects, "--although-held", "film", "--dry-run", before=("--dir", str(folder))) == 0
    assert capsys.readouterr().err == f"card: install-release: work is going on here: {HELD}. Going on all the same: film said yes.\n" and not (projects / LOG).exists()


@waiting
def test_the_yes_needs_a_name(clock, projects, capsys):
    assert install(clock, projects, "--although-held") == 2
    assert install(clock, projects, "--although-held", "") == 2
    assert not (projects / "film-director").exists()


def test_with_no_hold_it_is_installed_and_nothing_is_said_of_it(clock, folder, projects, capsys):
    folder.rename(projects / "card-queue")
    assert install(clock, projects) == 0
    assert capsys.readouterr().err == ""


def test_with_no_folder_of_cards_state_it_says_that_it_cannot_tell_and_goes_on(clock, folder, projects, capsys):
    assert install(clock, projects) == 0
    assert capsys.readouterr().err == f"card: install-release: whether work is going on here cannot be told (no card.conf in {projects / 'card-queue'}): ask before you go on, or give card's folder with --dir.\n"


def test_a_hold_that_could_not_be_written_is_not_said_to_stand(clock, folder, capsys):
    (folder / "state.json.new").mkdir()              # as on a full disk: the state cannot be written
    with pytest.raises(OSError):
        hold(clock, folder)
    assert capsys.readouterr().out == ""


# A state that cannot be read is not known, and never "no hold"

@pytest.fixture(params=["damaged", "no card.conf"])
def not_told(request, folder, projects):
    """card's folder, named by --dir, of which it cannot be told whether work is going on; and why, as it is said."""
    if request.param == "damaged":
        (folder / "state.json").write_text("{", encoding="utf-8")
        return folder
    named = projects / "another folder"
    named.mkdir()
    return named


@waiting
def test_a_release_is_not_installed_where_a_named_folder_cannot_tell(clock, projects, not_told, capsys):
    assert install(clock, projects, before=("--dir", str(not_told))) == 132
    err = capsys.readouterr().err
    assert err.startswith("card: install-release: whether work is going on here cannot be told (") and err.count("\n") == 1
    assert err.endswith("). Ask whoever works here, or give card's folder with --dir; with a yes from them or from the server's owner: --although-held NAME, the name of who said it. Nothing was changed\n")
    assert not (projects / "film-director").exists()


@waiting
def test_with_a_yes_it_is_installed_there_and_that_is_said_and_kept(clock, projects, not_told, capsys):
    assert install(clock, projects, "--although-held", "Ana", before=("--dir", str(not_told))) == 0
    err = capsys.readouterr().err
    assert err.startswith("card: install-release: whether work is going on here cannot be told (") and err.endswith(f"). Going on all the same: Ana said yes (kept in {projects / LOG}).\n")
    assert os.readlink(projects / "film-director" / "current") == f"releases/{A}"
    assert (projects / LOG).read_text(encoding="utf-8").startswith("2027-01-15T08:00:00Z film.release: Ana said yes: it could not be told (")
