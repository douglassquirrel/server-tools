"""Tier 2: `card-try` and a private drive (gardener's reading of 5138ef8, 26 December 2026, mends 1 to 3; PLAN.md, Settled 305). While one is open, card's folder on the server is the drive's own, with jobs and numbers of its own: so whatever is asked
there asks for cleanroom's marks first, each time anew, and beside one nothing is sent, begun, read or taken away. The drive is invented: a mark in a folder of the test's own."""
import re
import shlex
import subprocess

import pytest
from test_card_try import Clock, lose, quick, trying  # noqa: F401

NOT_BEFORE = "before it is closed and gex has been restarted"
WORDS = {"open": "a private drive is open on gex", "closing": "a private drive is being closed on gex", "backup": "a private drive is being backed up on gex", "opened": "a private drive was opened on gex since its last start"}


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


def test_the_marks_are_cleanrooms_own():
    from servertools import cardstate, cardtry, cleanroomchecks, cleanroomsteps
    assert set(cardtry.MARKS) == {cleanroomsteps.OPEN, cleanroomsteps.BACKING, cleanroomchecks.OPENED, cardstate.CLOSING}


@pytest.mark.parametrize("name", list(WORDS))
def test_beside_any_mark_of_a_private_drive_nothing_is_sent(trying, mark, capfd, name):  # noqa: F811
    mark(name)
    assert trying.shell("true") == 223
    assert capfd.readouterr().err == f"card-try: {WORDS[name]}: nothing is tried there {NOT_BEFORE}. Nothing was sent\n"
    assert not trying.sent()


def test_a_drive_is_named_before_card_is_asked_for_anything(trying, mark, capfd):  # noqa: F811
    """In a session its queue is the drive's."""
    mark()
    (trying.site.queue / "state.json").write_text("{", encoding="utf-8")
    assert trying.shell("true") == 223
    assert capfd.readouterr().err.startswith("card-try: a private drive is open on gex: ")


def test_marks_that_cannot_be_looked_at_are_not_told_as_none(trying, capfd):  # noqa: F811
    trying.miao.chmod(0)
    try:
        assert trying.shell("true") == 223
    finally:
        trying.miao.chmod(0o755)
    assert capfd.readouterr().err == f"card-try: whether a private drive is open on gex cannot be told ({trying.miao}/open: Permission denied): nothing is tried there. Nothing was sent\n"


@pytest.mark.parametrize("name", ["open", "backup"])
def test_a_drive_opened_after_the_look_stops_the_sending(trying, mark, monkeypatch, capfd, name):  # noqa: F811
    after(monkeypatch, "look", lambda: mark(name))
    assert trying.shell("true") == 223
    assert capfd.readouterr().err.splitlines()[-1] == f"card-try: {WORDS[name]}: nothing is tried there {NOT_BEFORE}. Nothing was sent"
    assert not trying.folder.exists()


@pytest.mark.parametrize("words", [(), ("--no-card",)])
def test_a_drive_opened_after_the_sending_stops_the_beginning_and_all_stays(trying, mark, monkeypatch, capfd, tmp_path, words):  # noqa: F811
    after(monkeypatch, "send", mark)
    before = trying.state()
    assert trying.shell(f"echo x > '{tmp_path}/ran'", *words) == 227
    said = capfd.readouterr().err.splitlines()[-1]
    assert said.startswith(f"card-try: a private drive is open on gex: what the command left there is neither read nor taken away {NOT_BEFORE}. How it ended is not known. All of it stays in {trying.folder} there.")
    assert not (tmp_path / "ran").exists() and trying.state() == before and (trying.folder / "files").exists() and list(trying.out.iterdir()) == []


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
    assert "a private drive is open on gex: what the command left there is neither read" in heard.err.splitlines()[-1]
    assert trying.folder.exists() and list(trying.out.iterdir()) == []


def test_a_drive_opened_while_the_files_came_home_keeps_the_folder(trying, mark, monkeypatch, capfd):  # noqa: F811
    after(monkeypatch, "bring_home", mark)
    assert trying.shell("exit 3") == 226
    said = capfd.readouterr().err.splitlines()[-1]
    assert said == f"card-try: the command ended with exit 3, but a private drive is open on gex: {trying.folder} there is not taken away {NOT_BEFORE}. Then: {trying.take_away()}"
    assert trying.folder.exists() and trying.brought() == ["output.log"]


def test_the_job_carries_the_folder_so_that_no_other_job_is_taken_for_it(trying, capfd):  # noqa: F811
    assert trying.shell("exit 3") == 3
    assert trying.state()["ended"][-1]["command"] == ["sh", str(trying.folder / "begin"), "sh", "-c", "exit 3"]
    assert f"starts: sh {shlex.quote(str(trying.folder / 'begin'))} sh -c 'exit 3'\n" in capfd.readouterr().err          # one line, for a person to read


def test_the_end_of_another_commits_try_with_the_same_command_is_not_this_ones(trying, capfd):  # noqa: F811
    """Two commits tried side by side: card does not take the second job, and the first one's end is there."""
    trying.site.card_state(ended=[{"id": 9, "who": "film", "name": "a try", "command": ["sh", "-c", "true"], "exit": 5, "how": "ended", "started": 1.0, "ended": 4_000_000_000.0}])
    assert trying.shell("true", "--uses", "nothing-such") == 225
    assert capfd.readouterr().err.splitlines()[-1] == "card-try: card did not take the job (its words are above): the command was not run"


def test_a_job_that_card_was_about_to_queue_when_the_connection_was_lost_is_waited_for(trying, quick, monkeypatch, capfd):  # noqa: F811
    from servertools import cardtry
    there, answers = cardtry.Trial.there, [{"how": "no job", "exit": None, "number": None}, {"how": "no job", "exit": None, "number": None}]
    monkeypatch.setattr(cardtry.Trial, "there", lambda self, what, **words: answers.pop() if what == "gather" and answers else there(self, what, **words))
    lose(trying, monkeypatch, "run --who", 1)
    monkeypatch.setenv("AFTER_TEST_SSH_CUT_BYTES", "9999")
    monkeypatch.setattr("servertools.servercardlink.QUEUED", re.compile(rb"no such line"))          # its number was not heard
    assert trying.shell("exit 3", clock=quick) == 3
    assert answers == []


def test_a_service_that_does_not_start_is_no_end_of_the_command(trying, capfd):  # noqa: F811
    services = trying.site.queue / "services"
    services.mkdir(mode=0o755)
    (services / "ear.conf").write_text("START=/usr/bin/false\nSTOP=/usr/bin/true\nHEALTH=/usr/bin/false\nMAINTAINER=lab\n", encoding="utf-8")
    with open(trying.site.queue / "card.conf", "a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    assert trying.shell("true", "--uses", "ear") == 225
    assert capfd.readouterr().err.splitlines()[-1] == "card-try: card did not begin the command: a service did not start or stop, say (its words are above). It was not run"
    assert trying.brought() == ["output.log"] and not trying.folder.exists() and trying.state()["ended"][-1]["exit"] == 130


@pytest.mark.parametrize("command", ["./no-such", "no-such-program", "./servertools"])
def test_a_program_that_is_not_there_is_no_end_of_the_command_with_the_card_either(trying, capfd, command):  # noqa: F811
    assert trying.run("HEAD", "--", command) == 225
    err = capfd.readouterr().err
    assert f"card-try: could not start {command}: there is no such program, or it may not be run" in err
    assert err.splitlines()[-1] == "card-try: the command did not end by itself: could not start"


# The step itself asks (gardener's reading of 0eef736, 26 December 2026, mend 1): the copy and the removal may wait long for the connection after the last question

def test_a_drive_opened_after_the_gathering_stops_the_bringing_home(trying, mark, monkeypatch, capfd):  # noqa: F811
    after(monkeypatch, "end", mark)
    assert trying.shell("exit 3") == 226
    get = trying.line("server-copy", "get", str(trying.folder), str(trying.out))
    assert capfd.readouterr().err.splitlines()[-1] == (f"card-try: the command ended with exit 3, but a private drive is open on gex: what it left is neither brought home nor taken away. It stays in {trying.folder} there. "
                                                       f"Once the drive is closed and gex has been restarted, bring it home: {get}, then take it away: {trying.take_away()}")
    assert trying.folder.exists() and list(trying.out.iterdir()) == []


def test_a_copy_that_was_cut_off_is_not_made_again_beside_a_drive(trying, mark, quick, monkeypatch, capfd):  # noqa: F811
    """The Mac slept while the files came home, and a drive was opened before it woke."""
    from servertools import copyagain

    class Slept(Clock):
        def sleep(self, seconds):
            super().sleep(seconds)
            mark()
    monkeypatch.setattr(copyagain, "Clock", Slept())
    lose(trying, monkeypatch, "tar -C", 1)
    assert trying.shell("exit 3") == 226
    assert "but a private drive is open on gex: what it left is neither brought home nor taken away. " in capfd.readouterr().err.splitlines()[-1]
    assert trying.folder.exists() and list(trying.out.iterdir()) == []


def test_a_drive_opened_between_the_question_and_the_removal_keeps_the_folder(trying, mark, monkeypatch, capfd):  # noqa: F811
    """Else it would go in the drive's own layer, be told as gone, and be there again after the restart."""
    from servertools import cardtry
    there = cardtry.Trial.there

    def then_opened(self, what, **words):
        answer = there(self, what, **words)
        if what == "drive":
            mark()
        return answer
    monkeypatch.setattr(cardtry.Trial, "there", then_opened)
    assert trying.shell("exit 3") == 226
    said = capfd.readouterr().err
    assert said.splitlines()[-1] == f"card-try: the command ended with exit 3, but a private drive is open on gex: {trying.folder} there is not taken away {NOT_BEFORE}. Then: {trying.take_away()}"
    assert (trying.folder / "files" / "card").exists() and "is taken away" not in said


def test_a_drive_that_stopped_the_sending_is_said_also_where_the_server_answers_no_more(trying, mark, monkeypatch, capfd):  # noqa: F811
    after(monkeypatch, "look", mark)
    lose(trying, monkeypatch, '"do": "drive"', 9)
    assert trying.shell("true") == 223
    err = capfd.readouterr().err
    assert err.splitlines()[-1] == f"card-try: a private drive is open on gex, or was just now: nothing is tried there {NOT_BEFORE}. Nothing was sent" and "Traceback" not in err


@pytest.mark.parametrize("words", [(), ("--no-card",)])
def test_beside_a_drive_the_line_that_ends_the_command_comes_first_as_it_may_go_on(trying, mark, monkeypatch, capfd, words):  # noqa: F811
    """`cleanroom open` finds the job, undoes the opening, and the job runs on."""
    from servertools import cardtry
    run = cardtry.Trial.run

    def then_opened(self):
        run(self)
        mark()
        raise KeyboardInterrupt
    monkeypatch.setattr(cardtry.Trial, "run", then_opened)
    assert trying.shell("exit 3", *words) == 227
    said = capfd.readouterr().err.splitlines()[-1]
    first = "To end it: " if words else f"To stop it: {trying.line('server-card', 'stop', '100', '--who', 'film')} Once it has ended, bring it home: "
    assert "The command was not ended from here. " in said and first in said and said.endswith(f", then take it away: {trying.take_away()}")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_question_goes_on_where_the_account_may_not_enter_the_logins_folder(tmp_path):
    """sudo leaves the account where the login begins, which may be closed to it: seen on a real server, 26 December 2026."""
    from servertools import cardtry
    shut = tmp_path / "home of the login"
    shut.mkdir()
    asked = ["sh", "-c", cardtry.ASK_FIRST, "sh", ".", str(tmp_path / "none" / "open"), "--", "echo", "went on"]
    try:
        done = subprocess.run(["sh", "-c", 'cd "$1" && chmod 0 . && shift && exec "$@"', "sh", str(shut), *asked], capture_output=True, text=True, check=False)
    finally:
        shut.chmod(0o755)
    assert (done.returncode, done.stdout) == (0, "went on\n")
