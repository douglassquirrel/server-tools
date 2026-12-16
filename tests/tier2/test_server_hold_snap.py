"""Tier 2: server-setup hold also holds snapd's automatic refreshes (Miao task 95; Settled 141; Squirrel, 16 December 2026:
"yes it should"). On a server with `snap`, `hold on` runs `snap refresh --hold=forever`, `hold off` runs `snap refresh --unhold`
and `hold status` says whether the refreshes are held; "complete" needs it. With no snapd on the server everything is as it was
(the older tests in test_server_hold.py say so). The read's answer gets one more line, `@@snap@@ held`, `@@snap@@ not-held` or
`@@snap@@ none`; an answer without it counts as none."""
import pytest
from test_server_hold import (
    COMPLETE,
    FILE,
    NONE_HELD,
    NOT_PART,
    PART,
    PARTLY,
    PATH,
    SET,
    Answers,
    hold,
    on_script,
    read_answer,
    said,
)

from servertools import serverhold

HELD = "@@snap@@ held\n"
FREE = "@@snap@@ not-held\n"
NO_SNAPD = "@@snap@@ none\n"
SNAP_ON = "snap refresh --hold=forever >/dev/null"
SNAP_OFF = "snap refresh --unhold >/dev/null"
WORD_COMPLETE = "hold complete (7 of 7 held, our file, and the snap refresh hold)"


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


def mark(text, snap):
    """The read's answer with the snap line put before the @@file@@ part, which runs to the end of the answer."""
    return text.replace("@@file@@", snap + "@@file@@", 1)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_read_asks_whether_snap_refreshes_are_held():
    assert "@@snap@@" in serverhold.READ
    assert "snap refresh --time" in serverhold.READ
    assert serverhold.READ.index("@@snap@@") < serverhold.READ.index("@@file@@")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_read_hold_takes_the_snap_line_and_an_answer_without_one_is_none():
    assert serverhold.read_hold(mark(COMPLETE, HELD))["snap"] == "held"
    assert serverhold.read_hold(mark(COMPLETE, FREE))["snap"] == "not-held"
    assert serverhold.read_hold(mark(COMPLETE, NO_SNAPD))["snap"] is None
    assert serverhold.read_hold(COMPLETE)["snap"] is None


# status

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_with_the_snap_refreshes_held_says_so_and_is_complete(site, answers, capfd):
    answers.call(1, mark(COMPLETE, HELD))
    assert hold(site, "status") == 0
    assert capfd.readouterr() == (said(*[f"held: {n}" for n in SET], f"our file {PATH} is there, as hold on writes it",
                                       "snap refreshes: held", WORD_COMPLETE), "")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_with_the_snap_refreshes_free_is_206_saying_so(site, answers, capfd):
    answers.call(1, mark(COMPLETE, FREE))
    assert hold(site, "status") == 206
    assert capfd.readouterr() == (said(*[f"held: {n}" for n in SET], f"our file {PATH} is there, as hold on writes it",
                                       "snap refreshes: NOT held",
                                       "hold not complete (7 of 7 held, and our file; snap refreshes not held)"), "")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_with_part_held_no_file_and_snap_free_says_all_three(site, answers, capfd):
    answers.call(1, mark(PARTLY, FREE))
    assert hold(site, "status") == 206
    assert capfd.readouterr().out == said(
        *[f"held: {n}" if n in PART else f"NOT held: {n}" for n in SET], f"our file {PATH} is not there",
        "snap refreshes: NOT held", "hold not complete (4 of 7 held; our file not there; snap refreshes not held)")


def test_status_with_no_snapd_says_nothing_of_snap_and_is_as_before(site, answers, capfd):
    answers.call(1, mark(COMPLETE, NO_SNAPD))
    assert hold(site, "status") == 0
    out = capfd.readouterr().out
    assert "snap" not in out and "hold complete (7 of 7 held, and our file)" in out


# hold on

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_on_with_everything_else_complete_only_holds_the_snap_refreshes(site, answers, capfd):
    answers.call(1, mark(COMPLETE, FREE))
    answers.call(3, mark(COMPLETE, HELD))
    assert hold(site, "on") == 0
    assert capfd.readouterr() == (said("hold on: held the snap refreshes", WORD_COMPLETE), "")
    assert answers.sent(2) == SNAP_ON + "\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_on_puts_the_snap_command_last_in_the_change_script(site, answers, capfd):
    answers.call(1, mark(PARTLY, FREE))
    answers.call(3, mark(COMPLETE, HELD))
    assert hold(site, "on") == 0
    assert capfd.readouterr().out == said(f"hold on: held 3: {', '.join(NOT_PART)}", f"hold on: wrote our file {PATH}",
                                          "hold on: held the snap refreshes", WORD_COMPLETE)
    assert answers.sent(2) == on_script(NOT_PART).rstrip("\n") + f" && {SNAP_ON}\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_on_when_all_complete_with_snap_held_changes_nothing_in_one_call(site, answers, capfd):
    answers.call(1, mark(COMPLETE, HELD))
    assert hold(site, "on") == 0
    assert capfd.readouterr() == (said("hold on: already complete (7 of 7 held, our file, and the snap refresh hold): "
                                       "nothing changed"), "")
    assert len(site.ssh_calls()) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_on_dry_run_says_it_would_hold_the_snap_refreshes_and_changes_nothing(site, answers, capfd):
    answers.call(1, mark(COMPLETE, FREE))
    assert hold(site, "on", dry_run=True) == 0
    assert capfd.readouterr() == (said("hold on: nothing to hold: all 7 held already",
                                       f"hold on: our file {PATH} is there already, as it should be",
                                       "hold on: would hold the snap refreshes", "--dry-run: nothing was changed"), "")
    assert len(site.ssh_calls()) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_on_that_leaves_the_snap_refreshes_free_is_207_saying_so(site, answers, capfd):
    answers.call(1, mark(COMPLETE, FREE))
    answers.call(3, mark(COMPLETE, FREE))
    assert hold(site, "on") == 207
    assert capfd.readouterr().out == said(
        "hold on: held the snap refreshes", f"our file {PATH} is there, as hold on writes it",
        "snap refreshes: NOT held", "hold not complete (7 of 7 held, and our file; snap refreshes not held)")


def test_on_with_no_snapd_runs_no_snap_command_and_says_nothing_of_it(site, answers, capfd):
    answers.call(1, mark(PARTLY, NO_SNAPD))
    answers.call(3, mark(COMPLETE, NO_SNAPD))
    assert hold(site, "on") == 0
    assert "snap" not in answers.sent(2) and "snap" not in capfd.readouterr().out


# hold off

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_off_puts_the_snap_unhold_last_and_says_the_refreshes_are_free(site, answers, capfd):
    answers.call(1, mark(COMPLETE, HELD))
    answers.call(3, mark(NONE_HELD, FREE))
    assert hold(site, "off") == 0
    assert capfd.readouterr() == (said(f"hold off: unheld 7: {', '.join(SET)}", f"hold off: removed our file {PATH}",
                                       "hold off: released the snap refreshes",
                                       "hold off (none of 7 held, no file of ours, and the snap refreshes free)"), "")
    assert answers.sent(2) == f"apt-mark unhold -- {' '.join(SET)} >/dev/null && rm -f -- {PATH} && {SNAP_OFF}\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_off_with_only_the_snap_refreshes_held_releases_only_those(site, answers, capfd):
    answers.call(1, mark(NONE_HELD, HELD))
    answers.call(3, mark(NONE_HELD, FREE))
    assert hold(site, "off") == 0
    assert answers.sent(2) == SNAP_OFF + "\n"
    assert capfd.readouterr().out == said("hold off: released the snap refreshes",
                                          "hold off (none of 7 held, no file of ours, and the snap refreshes free)")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_off_when_already_off_with_the_snap_refreshes_free_changes_nothing(site, answers, capfd):
    answers.call(1, mark(NONE_HELD, FREE))
    assert hold(site, "off") == 0
    assert capfd.readouterr() == (said("hold off: already off (none of 7 held, no file of ours, and the snap refreshes "
                                       "free): nothing changed"), "")
    assert len(site.ssh_calls()) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_off_dry_run_says_it_would_release_the_snap_refreshes(site, answers, capfd):
    answers.call(1, mark(read_answer(held=PART, file=FILE), HELD))
    assert hold(site, "off", dry_run=True) == 0
    assert capfd.readouterr() == (said(f"hold off: would unhold 4: {', '.join(PART)}",
                                       f"hold off: would remove our file {PATH}",
                                       "hold off: would release the snap refreshes", "--dry-run: nothing was changed"),
                                  "")
    assert len(site.ssh_calls()) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_off_that_leaves_the_snap_refreshes_held_is_207_saying_so(site, answers, capfd):
    answers.call(1, mark(NONE_HELD, HELD))
    answers.call(3, mark(NONE_HELD, HELD))
    assert hold(site, "off") == 207
    assert capfd.readouterr().out == said("hold off: released the snap refreshes", "snap refreshes: still held",
                                          "hold off not complete (0 of 7 still held; snap refreshes still held)")
