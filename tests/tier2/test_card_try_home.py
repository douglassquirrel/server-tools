"""Tier 2: what `card-try` says of what is sent, of what does not come home on purpose, and of a job that it leaves (gardener's reading of 5138ef8, 26 December 2026; PLAN.md, Settled 305, 310). What keeps the folder: test_card_try_once.py."""
import pytest
from test_card_try import lose, quick, trying  # noqa: F401


def last(capfd):
    return capfd.readouterr().err.splitlines()


def test_what_is_no_file_is_said_and_keeps_nothing(trying, capfd):  # noqa: F811
    assert trying.shell("mkfifo a.log", "--keep", "*.log") == 0
    assert "card-try: not brought home: a.log (no plain file)" in last(capfd) and not trying.folder.exists()


@pytest.mark.parametrize("status, words", [(" M servertools/card.py\n?? notes\n", "2 files here have changes that are in no commit: they are not sent"), (" M card\n", "1 file here has changes that are in no commit: they are not sent")])
def test_changes_that_are_in_no_commit_are_said_before_the_sending(trying, monkeypatch, tmp_path, capfd, status, words):  # noqa: F811
    (tmp_path / "status").write_text(status, encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_GIT_STATUS", str(tmp_path / "status"))
    assert trying.shell("true", "--only", "card", "--only", "servertools") == 0
    assert last(capfd)[0] == f"card-try: {words}"
    calls = [call.split("\0")[:-1] for call in trying.git_calls.read_text(encoding="utf-8").split("\036")[:-1]]
    assert ["-C", ".", "status", "--porcelain", "--", "card", "servertools"] in calls


def test_two_files_of_ones_own_with_one_name_are_refused_as_what_they_are(trying, tmp_path, capfd):  # noqa: F811
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "my.json").write_text("{}\n", encoding="utf-8")
    assert trying.shell("true", "--with", str(tmp_path / "a" / "my.json"), "--with", str(tmp_path / "b" / "my.json")) == 220
    assert capfd.readouterr().err == f"card-try: --with {tmp_path}/b/my.json: another --with has that name. Nothing was sent\n"


def test_a_job_left_to_go_on_is_named_with_a_whole_line(trying, quick, monkeypatch, capfd):  # noqa: F811
    from servertools import cardtry
    send = cardtry.Trial.send

    def then_away(self, *words):
        send(self, *words)
        trying.site.ssh_fails.write_text("999\n", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_SSH_CUT_BYTES", "9999")
    lose(trying, monkeypatch, "", 0)
    monkeypatch.setattr(cardtry.Trial, "send", then_away)
    assert trying.shell("exit 3", clock=quick) == 227
    assert f"server-card: job 100 goes on at gex all the same: {trying.line('server-card', 'wait', '100', '--output')} gives its exit code and output.\n" in capfd.readouterr().err


def test_server_card_run_stopped_before_the_number_was_heard_says_that_the_job_may_be_queued(site, monkeypatch, capfd):
    from servertools import servercard, servercardlink

    def pressed(*_args, **_more):
        raise KeyboardInterrupt
    monkeypatch.setattr(servercardlink, "ask", pressed)
    assert servercard.main(["run", "--who", "film", "--name", "x", "--limit", "1m", "--", "true"]) == 130
    assert capfd.readouterr().err == "server-card: stopped before card had said the job's number: the job may be queued all the same: look at server-card status before you run it again.\n"
