"""Tier 2: what `card-try` says of what came home and what did not (gardener's reading of 5138ef8, 26 December 2026, mends 6 and 10, points 1, 3 and 4, small 1 to 3; PLAN.md, Settled 305): nothing that is missing is told as home, and then the
folder on the server stays."""
import shlex
from collections import namedtuple

import pytest
from test_card_try import ID, lose, quick, trying  # noqa: F401

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")


def last(capfd):
    return capfd.readouterr().err.splitlines()


def test_a_gathering_that_fails_is_told_with_the_commands_own_end(trying, capfd):  # noqa: F811
    assert trying.shell("chmod 500 ..; exit 3") == 226
    trying.folder.chmod(0o755)
    *before, said = last(capfd)
    assert said.startswith(f"card-try: the command ended with exit 3, but what it left could not be brought home (above): it stays in {trying.folder} on gex. Bring it home: ")
    assert before[-1].startswith(f"card-try: nothing could be gathered on gex: {trying.folder}/{ID}-") and before[-1].endswith(": Permission denied") and (trying.folder / "files").exists()


def test_an_output_that_card_does_not_give_keeps_the_folder(trying, monkeypatch, capfd):  # noqa: F811
    """The job's own output is taken away under card's hands."""
    assert trying.shell(f"echo x > a.log; chmod 0 {shlex.quote(str(trying.site.queue))}/output/* ; exit 3", "--keep", "*.log") == 226
    for path in (trying.site.queue / "output").iterdir():
        path.chmod(0o600)
    said = last(capfd)
    assert any(line.startswith("card-try: output.log is not whole: card log 100 ended with exit ") for line in said) and said[-1].startswith("card-try: the command ended with exit 3, but ")
    assert trying.brought() == ["files/a.log", "output.log"] and trying.folder.exists()


Usage = namedtuple("Usage", "total used free")


def test_what_does_not_fit_on_this_mac_is_not_brought(trying, monkeypatch, capfd):  # noqa: F811
    from servertools import cardtry
    monkeypatch.setattr(cardtry.shutil, "disk_usage", lambda _path: Usage(10, 9, 1200), raising=False)
    assert trying.shell("head -c 5000 /dev/zero > a.log; exit 3", "--keep", "*.log") == 226
    said = last(capfd)
    assert said[-2].startswith("card-try: what is to come home is 5.") and said[-2].endswith(f" KB, and the disk of {trying.out} has 1.2 KB free: nothing was brought")
    assert list(trying.out.iterdir()) == [] and trying.folder.exists()


def test_much_is_said_before_it_comes(trying, monkeypatch, capfd):  # noqa: F811
    from servertools import cardtry
    monkeypatch.setattr(cardtry, "MUCH", 4000, raising=False)
    assert trying.shell("head -c 5000 /dev/zero > a.log", "--keep", "*.log") == 0
    said = [line for line in last(capfd) if "come home" in line]
    assert len(said) == 1 and said[0].startswith("card-try: 5.") and said[0].endswith(" KB come home (output.log and 1 file)")


def test_what_is_no_file_is_said(trying, capfd):  # noqa: F811
    assert trying.shell("mkfifo a.log", "--keep", "*.log") == 0
    assert "card-try: not brought home, as they are no plain files: a.log" in last(capfd)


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
