"""Tier 2: `card-try` and a private drive (gardener's reading of 5138ef8, 26 December 2026, mends 1 to 3; PLAN.md, Settled 305, 310). While one is open, card's folder on the server is the drive's own, with jobs and numbers of its own: so whatever is
asked there asks for cleanroom's marks first, in the same command, and beside one nothing is sent, begun, read or taken away. The drive is invented: a mark in a folder of the test's own. What a drive stops that is opened between two steps:
test_card_try_once.py."""
import shlex
import subprocess

import pytest
from test_card_try import Clock, lose, quick, trying  # noqa: F401


@pytest.fixture
def mark(trying):  # noqa: F811
    """Set one of cleanroom's marks, as if a drive were opened just now."""
    def there(name="open"):
        (trying.miao / name).write_text("c07\n", encoding="utf-8")
    return there


def after(monkeypatch, name, then):
    """`then` happens as soon as this step of the try is over."""
    from servertools import cardtry
    step = getattr(cardtry.Trial, name)

    def and_then(self, *words):
        done = step(self, *words)
        then()
        return done
    monkeypatch.setattr(cardtry.Trial, name, and_then)


def beside(trying, name):  # noqa: F811
    """All that is said where a drive stops a try before its beginning."""
    return f"card-try: a private drive ({trying.miao}/{name} is there, or cannot be looked at): nothing is done beside it\ncard-try: nothing is done beside a private drive (above). Nothing was sent\n"


def test_the_marks_are_cleanrooms_own():
    from servertools import cardstate, cardtry, cleanroomchecks, cleanroomsteps
    assert set(cardtry.MARKS) == {cleanroomsteps.OPEN, cleanroomsteps.BACKING, cleanroomchecks.OPENED, cardstate.CLOSING}


@pytest.mark.parametrize("name", ["open", "closing", "backup", "opened"])
def test_beside_any_mark_of_a_private_drive_nothing_is_sent(trying, mark, capfd, name):  # noqa: F811
    mark(name)
    assert trying.shell("true") == 223
    assert capfd.readouterr().err == beside(trying, name) and not trying.sent()


def test_a_mark_that_is_a_link_to_nowhere_is_one(trying, capfd):  # noqa: F811
    (trying.miao / "open").symlink_to("/nowhere")
    assert trying.shell("true") == 223
    assert capfd.readouterr().err == beside(trying, "open")


def test_a_drive_is_named_before_card_is_asked_for_anything(trying, mark, capfd):  # noqa: F811
    """In a session its queue is the drive's."""
    mark()
    (trying.site.queue / "state.json").write_text("{", encoding="utf-8")
    assert trying.shell("true") == 223
    assert capfd.readouterr().err == beside(trying, "open")


def test_marks_that_cannot_be_looked_at_are_not_told_as_none(trying, capfd):  # noqa: F811
    trying.miao.chmod(0)
    try:
        assert trying.shell("true") == 223
    finally:
        trying.miao.chmod(0o755)
    assert capfd.readouterr().err == beside(trying, "open")


def test_a_drive_opened_while_the_connection_was_away_keeps_its_jobs_to_itself(trying, mark, quick, monkeypatch, capfd):  # noqa: F811
    """The Mac slept; the job ended, a drive was opened, and its own job has the same number now."""
    class Slept(Clock):
        def sleep(self, seconds):
            super().sleep(seconds)
            mark()
    lose(trying, monkeypatch, "run --who", 1)
    monkeypatch.setenv("AFTER_TEST_SSH_CUT_BYTES", "9999")
    assert trying.shell("echo of-this-number; exit 3", clock=Slept()) == 227
    heard = capfd.readouterr()
    assert heard.out.count("of-this-number") == 1          # what came before the connection was lost
    assert "it may go on: nothing is done beside a private drive (above). " in heard.err.splitlines()[-1]
    assert trying.folder.exists() and list(trying.out.iterdir()) == []


def test_the_job_carries_the_folder_so_that_no_other_job_is_taken_for_it(trying, capfd):  # noqa: F811
    assert trying.shell("exit 3") == 3
    assert trying.state()["ended"][-1]["command"] == ["sh", str(trying.folder / "begin"), "sh", "-c", "exit 3"]
    assert f"starts: sh {shlex.quote(str(trying.folder / 'begin'))} sh -c 'exit 3'\n" in capfd.readouterr().err          # one line, for a person to read


def test_the_end_of_another_commits_try_with_the_same_command_is_not_this_ones(trying, capfd):  # noqa: F811
    """Two commits tried side by side: card does not take the second job, and the first one's end is there."""
    trying.site.card_state(ended=[{"id": 9, "who": "film", "name": "a try", "command": ["sh", "-c", "true"], "exit": 5, "how": "ended", "started": 1.0, "ended": 4_000_000_000.0}])
    assert trying.shell("true", "--uses", "nothing-such") == 225
    assert capfd.readouterr().err.splitlines()[-1] == "card-try: card did not take the job (its words are above): the command was not run"


def test_a_service_that_does_not_start_is_no_end_of_the_command(trying, capfd):  # noqa: F811
    services = trying.site.queue / "services"
    services.mkdir(mode=0o755)
    (services / "ear.conf").write_text("START=/usr/bin/false\nSTOP=/usr/bin/true\nHEALTH=/usr/bin/false\nMAINTAINER=lab\n", encoding="utf-8")
    with open(trying.site.queue / "card.conf", "a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    assert trying.shell("true", "--uses", "ear") == 225
    assert capfd.readouterr().err.splitlines()[-1] == "card-try: card did not begin the command: a service did not start or stop, say (its words are above). It was not run"
    assert trying.brought() == ["output.log"] and not trying.folder.exists() and trying.state()["ended"][-1]["exit"] == 130


@pytest.mark.parametrize("words", [(), ("--no-card",)])
@pytest.mark.parametrize("command", ["./no-such", "no-such-program", "./servertools"])
def test_a_program_that_is_not_there_is_no_end_of_the_command(trying, capfd, command, words):  # noqa: F811
    assert trying.run(*words, "HEAD", "--", command) == 225
    heard = capfd.readouterr()
    assert f"card-try: could not start {command}: there is no such program, or it may not be run" in heard.err + heard.out
    assert heard.err.splitlines()[-1] == "card-try: the command did not end by itself: could not start"


def test_the_question_goes_on_where_the_account_may_not_enter_the_logins_folder(tmp_path):
    """sudo leaves the account where the login begins, which may be closed to it: seen on a real server, 26 December 2026."""
    from servertools import cardtry
    shut = tmp_path / "home of the login"
    shut.mkdir()
    asked = ["sh", "-c", cardtry.ASK_FIRST, "sh", str(tmp_path / "none" / "open"), "--", "echo", "went on"]
    try:
        done = subprocess.run(["sh", "-c", 'cd "$1" && chmod 0 . && shift && exec "$@"', "sh", str(shut), *asked], capture_output=True, text=True, check=False)
    finally:
        shut.chmod(0o755)
    assert (done.returncode, done.stdout) == (0, "went on\n")
