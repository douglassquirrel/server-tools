"""Tier 1: card-try's part on the server, made smaller (PLAN.md, Settled 310): what is gathered, with two lists of what is not (what is left there on purpose, and what is missed), a stop that is asked for once, and a command without the card that
lives no longer than whoever holds its standard input. In this process, on invented folders; the command without the card in a process of its own."""
import os
from pathlib import Path

import pytest
from test_card_try_there import JOB, OURS, ask, brought, card, folder, there  # noqa: F401

GOES_ON = "card did not stop job 7: exit 120"


@pytest.fixture
def ended_job(folder, tmp_path):  # noqa: F811
    """The words of a card whose job 7 is this try's and has ended with 3."""
    (folder / "begun").write_text("", encoding="utf-8")
    return card(tmp_path, {"ended": [{**JOB, "how": "ended", "exit": 3, "started": 1000, "ended": 1001}]})


def gather(capsys, folder, words, *keep, **more):  # noqa: F811
    return ask(capsys, "gather", **{"folder": str(folder), "out": "home", "keep": list(keep), "card": words, "number": 7, **OURS, **more})


def test_what_is_not_brought_is_left_on_purpose_or_missed(capsys, folder, tmp_path, ended_job):  # noqa: F811
    (tmp_path / "secret.log").write_text("not ours\n", encoding="utf-8")
    os.symlink(tmp_path / "secret.log", folder / "files" / "one.log")
    os.mkfifo(folder / "files" / "two.log")
    (folder / "files" / "out" / "deep").chmod(0)
    try:
        seen = gather(capsys, folder, ended_job, "*.log", "out", "*.gif")
    finally:
        (folder / "files" / "out" / "deep").chmod(0o755)
    output = "card: job 7 starts\nsaid\nof 7\n"
    assert seen == {"how": "ended", "exit": 3, "number": 7, "files": 2, "bytes": 4 + 2 + len(output), "left": ["one.log (a link)", "two.log (no plain file)"], "missed": ["out/deep (Permission denied)"], "nothing_fits": ["*.gif"]}
    assert brought(folder) == ["files/out/a.png", "files/trial.log", "output.log"] and (folder / "home" / "output.log").read_text(encoding="utf-8") == output


def test_a_folder_that_cannot_be_looked_into_is_missed_only_where_something_was_asked_for(capsys, folder, ended_job):  # noqa: F811
    (folder / "files" / "out").chmod(0)
    try:
        assert gather(capsys, folder, ended_job)["missed"] == []
    finally:
        (folder / "files" / "out").chmod(0o755)


def test_an_output_that_card_does_not_give_is_missed(capsys, folder, ended_job):  # noqa: F811
    program = Path(ended_job[0])
    program.write_text(program.read_text(encoding="utf-8").replace('echo "of $2" >&2 ;;', "echo no room >&2; exit 120 ;;"), encoding="utf-8")
    assert gather(capsys, folder, ended_job, "*.log")["missed"] == ["output.log (card did not give all of it: exit 120)"]


def test_a_file_that_may_not_have_a_second_name_is_copied(capsys, folder, monkeypatch, ended_job):  # noqa: F811
    """Linux refuses one of another account's file that we may not write (fs.protected_hardlinks)."""
    def refused(*_args, **_more):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(there().os, "link", refused)
    seen = gather(capsys, folder, ended_job, "out")
    assert (seen["files"], seen["missed"]) == (2, []) and (folder / "home" / "files" / "out" / "deep" / "b.png").read_text(encoding="utf-8") == "bb\n"


def test_a_file_that_cannot_be_read_is_missed_and_the_rest_comes(capsys, folder, ended_job):  # noqa: F811
    (folder / "files" / "out" / "a.png").chmod(0)
    seen = gather(capsys, folder, ended_job, "out")
    assert (seen["files"], seen["missed"]) == (1, ["out/a.png (Permission denied)"]) and brought(folder) == ["files/out/deep/b.png", "output.log"]


@pytest.mark.parametrize("status, stops, number, why", [
    ({"running": JOB}, 0, 7, None), ({"waiting": [JOB]}, 0, None, None), ({"running": JOB}, 125, 7, None), ({"running": JOB}, 120, 7, GOES_ON), ({}, 0, 7, None), ({"ended": [{**JOB, "how": "ended", "exit": 0, "ended": 1001}]}, 0, None, None),
    ({}, 0, None, "card there has no job of it, and may be about to queue one"), ({"running": {**JOB, "command": ["./t", "of another"]}}, 0, 7, None)])
def test_a_stop_is_done_or_says_why_not(capsys, folder, tmp_path, status, stops, number, why):  # noqa: F811
    """125: it had ended just before. A number that was heard and that card has no more: that job is over."""
    assert ask(capsys, "stop", card=card(tmp_path, status, stops=stops), folder=str(folder), number=number, **OURS) == {"why": why}
    assert (tmp_path / "stopped").exists() is (status.get("running") == JOB or "waiting" in status)


def test_a_card_that_does_not_answer_is_no_stop(capsys, folder):  # noqa: F811
    assert ask(capsys, "stop", card=["false"], folder=str(folder), number=7, **OURS) == {"why": "card there does not say"}
