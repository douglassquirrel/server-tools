"""Tier 2: every call from the Mac to a server that shows, or works on, what lies in the work disk asks for cleanroom's marks first and stands there meanwhile (gardener, 27 December 2026, 09:39Z, point 3; PLAN.md, Settled 317): in a private session card's folder, the logs of the jobs and the projects'
folders are the drive's. `server-card log`, `wait --output`, `run` and `status`, card-pause, card-view, server-job, after-job's questions, server-hours, and what server-copy puts and removes. Only server-run does not ask: its words are the person's own. The drive is invented: a mark in a folder of the
test's own; the stand-in ssh runs each command in a real shell."""
import json
import subprocess

import pytest
from test_server_copy_beside_a_drive import marks, stood, work  # noqa: F401

from servertools import (
    afterjob,
    cardpause,
    cardview,
    drivemarks,
    servercard,
    servercopy,
    serverhours,
    serverjobcli,
    serverrun,
    servers,
    serversetup,
)

NOW = "nothing is done beside it"


@pytest.fixture
def private(site, marks, work):  # noqa: F811
    """A server on which a private drive is open, with a job of the session's in card's folder."""
    (marks / "open").write_text("c07\n", encoding="utf-8")
    (site.queue / "state.json").write_text(json.dumps({"next": 4, "jobs": [], "reservation": None, "ended": [{"id": 3, "who": "secret-film", "name": "secret", "command": ["true"], "exit": 0, "how": "ended", "started": 1, "ended": 2}]}), encoding="utf-8")
    (site.queue / "logs").mkdir(exist_ok=True)
    (site.queue / "logs" / "3.log").write_text("secret words\n", encoding="utf-8")
    return site


def nothing_came(capfd, code, wanted=servers.NOT_FIRST):
    heard = capfd.readouterr()
    assert code == wanted and "secret" not in heard.out + heard.err and NOW in heard.err
    return heard


@pytest.mark.parametrize("words", [["status"], ["status", "--json"], ["log", "3"], ["wait", "3", "--output"], ["run", "--who", "lab", "--", "true"], ["stop", "3"]])
def test_server_card_does_not_reach_the_card_of_a_session(private, capfd, words):
    before = (private.queue / "state.json").read_bytes()
    nothing_came(capfd, servercard.main(words))
    assert (private.queue / "state.json").read_bytes() == before


@pytest.mark.parametrize("words", [[], ["1h"], ["--end"], ["--more", "1h"]])
def test_card_pause_neither(private, capfd, words):
    nothing_came(capfd, cardpause.main(words))


def test_card_view_shows_that_a_drive_is_open_and_nothing_of_the_session(private):
    settings = servers.read_settings(private.settings, "card-view")
    look = cardview.Panel(settings, "gex", settings["servers"]["gex"], lambda: 0.0).look()
    assert look["status"] is None and look["processes"] == [] and NOW in look["problem"] and look["reachable"]


@pytest.mark.parametrize("words", [["output"], ["status"], ["stop"], ["list"], ["start"]])
def test_server_job_neither(private, capfd, words):
    more = ["--who", "lab"] + ([] if words == ["list"] else ["--name", "x"]) + (["--limit", "1h", "--", "true"] if words == ["start"] else [])
    heard = nothing_came(capfd, serverjobcli.main([*words, *more], sleep=lambda _seconds: None))
    assert heard.err.startswith("server-job: gex: a private drive (")


def test_after_job_stops_waiting_and_stops_no_server(private, clock, capfd):
    code = afterjob.main(["gex", "--card-job", "3", "--stop"], clock=clock)
    heard = capfd.readouterr()
    assert code == 124 and "not stopped: a private drive (" in heard.out + heard.err and not private.stopped.exists()


def test_server_hours_neither(private, capfd):
    (private.queue / "usage.log").write_text("secret\n", encoding="utf-8")
    nothing_came(capfd, serverhours.main([]), wanted=223)


@pytest.mark.parametrize("replace", [[], ["--replace"]])
def test_nothing_is_put_on_the_drive_by_mistake(private, tmp_path, capfd, replace):
    """It would be gone from the machine after the restart, and said to be copied."""
    (tmp_path / "a.txt").write_text("words\n", encoding="utf-8")
    before = sorted(private.results.rglob("*"))
    nothing_came(capfd, servercopy.main(["put", *replace, str(tmp_path / "a.txt"), str(private.results / "new")]))
    assert sorted(private.results.rglob("*")) == before


@pytest.fixture
def own(site):
    """The project's own folder on the server, in which alone something may be removed."""
    folder = site.server / "projects" / "lab"
    folder.mkdir(parents=True)
    (folder / "old.txt").write_text("old\n", encoding="utf-8")
    from conftest import set_setting
    set_setting(site.settings, "projects", str(site.server / "projects"))
    return folder


def test_nor_is_anything_removed_that_only_the_drive_would_hide(own, private, capfd):
    nothing_came(capfd, servercopy.main(["rm", "--who", "lab", str(own / "old.txt")]))
    assert (own / "old.txt").exists()


def test_a_drive_opened_during_a_get_with_remove_leaves_what_was_to_be_removed(own, site, marks, tmp_path, capfd, monkeypatch):  # noqa: F811
    real = servercopy.report

    def report(*args):
        real(*args)
        (marks / "opened").write_text("c07\n", encoding="utf-8")
    monkeypatch.setattr(servercopy, "report", report)
    assert servercopy.main(["get", "--remove", "--who", "lab", str(own / "old.txt"), str(tmp_path / "home")]) == 223
    assert (own / "old.txt").exists() and (tmp_path / "home" / "old.txt").exists()


# What goes on as before, where no drive is

def test_with_no_drive_card_answers_as_ever_and_from_the_logins_own_folder(site, marks, capfd):  # noqa: F811
    assert servercard.main(["status"]) == 0
    assert "Running: nothing." in capfd.readouterr().out


def test_each_question_is_asked_from_the_work_disk(site, stood, work):  # noqa: F811
    """So that `cleanroom open` sees who asks."""
    servercard.main(["status"])
    cardpause.main([])
    assert stood() == [str(work.resolve())] * 2


def test_a_command_of_cards_still_runs_in_the_logins_own_folder(site, marks, tmp_path):  # noqa: F811
    """The question steps into the work disk, and the command goes back to where it would have begun: a job's own folder is that one."""
    done = subprocess.run([*drivemarks.beside_none(), "pwd", "-P"], capture_output=True, text=True, check=False, cwd=tmp_path)
    assert done.stdout.strip() == str(tmp_path.resolve())


def test_and_from_the_top_where_that_folder_may_not_be_entered(marks, tmp_path):  # noqa: F811
    """As with --run-as and a login's home that is shut to others: a name was looked for in the work disk then."""
    shut = tmp_path / "shut"
    shut.mkdir()
    done = subprocess.run(["sh", "-c", 'cd "$0"; chmod 000 .; exec "$@"', str(shut), *drivemarks.beside_none(), "pwd", "-P"], capture_output=True, text=True, check=False)
    shut.chmod(0o700)
    assert done.stdout.strip() == "/"


def test_server_run_does_not_ask(private, capfd):
    """Its words are the person's own."""
    assert serverrun.main(["gex", "echo hello"]) == 0
    assert "hello" in capfd.readouterr().out


@pytest.mark.parametrize("words", [["install", "--dry-run"], ["install", "--dry-run", "--although-held", "ana"]])
def test_no_release_is_installed_on_the_drive(own, private, capfd, monkeypatch, words):
    """It would be on the drive, not on the machine, and said to be installed."""
    monkeypatch.setattr(servercard, "check_clean", lambda *_args: None)
    monkeypatch.setattr(servercard, "get_commit", lambda *_args, **_more: "a" * 40)
    assert servercard.main(words) == 144
    heard = capfd.readouterr()
    assert NOW in heard.err and "Nothing was installed" in heard.err and "would install" not in heard.out


def test_what_vmiao_server_shows_of_card_says_that_a_drive_is_open(aws_site, clock, capfd, monkeypatch, marks):  # noqa: F811
    from test_vmiao_server_card import OLD_ADDRESS, aws_server, with_card
    (marks / "open").write_text("c07\n", encoding="utf-8")
    with_card(aws_site, "secret\n", monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "state") == 0
    said = capfd.readouterr().out
    assert said.endswith(f"card: could not be asked (a private drive ({marks}/open is there, or cannot be looked at): {NOW})\n") and "secret" not in said


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("words, code", [(["log", "status"], 220), (["block", "report"], 225), (["names", "report"], 228)])
def test_nor_do_server_setups_reports_of_what_went_on(private, capfd, words, code):
    """What programs of the session asked for by name, or tried to reach; each says it as a read that failed."""
    heard = nothing_came(capfd, serversetup.main([*words]), wanted=code)
    assert "the read failed on the server (exit 223): a private drive (" in heard.err and heard.out == ""
