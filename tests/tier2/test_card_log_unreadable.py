"""Tier 2: `card log JOB` and `card wait JOB --output` when the job's kept output cannot be read (PLAN.md, "card: a kept
output it may not read"; open question 125). Seen on a server on 21 December 2026: jobs run as root had left
`output/N.log` root's alone, and `card log N` as another user ended in a Python traceback. It is now one plain line and
exit 131, the code for a file of the queue that card's user cannot read.

The tests run as root on a server too, where file modes stop nothing: so the refusal is made by patching
`Path.read_bytes` to raise for the one file, not by changing its mode."""
import pathlib

import pytest
from conftest import card_main, read_state, write_state

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
HOW = "run card as the queue's owner, or ask its owner"


def ended(number):
    return {"id": number, "who": "film", "command": ["make", "video"], "exit": 3, "how": "ended", "started": 100, "ended": 200}


def keep_output(folder, number, text="from the job\n"):
    (folder / "output").mkdir(mode=0o700, exist_ok=True)
    path = folder / "output" / f"{number}.log"
    path.write_text(text, encoding="utf-8")
    return path


def refuse_read(monkeypatch, name, error):
    """Path.read_bytes on the file called name raises error; every other file is read as usual."""
    real = pathlib.Path.read_bytes

    def fake(self):
        if self.name == name:
            raise error
        return real(self)

    monkeypatch.setattr(pathlib.Path, "read_bytes", fake)


def denied(path):
    return PermissionError(13, "Permission denied", str(path))


@WAITING
def test_log_of_an_output_it_may_not_read_is_131_with_one_plain_line(folder, clock, capfd, monkeypatch):
    write_state(folder, ended=[ended(1)], next_number=2)
    path = keep_output(folder, 1)
    refuse_read(monkeypatch, "1.log", denied(path))
    assert card_main(clock, "--dir", str(folder), "log", "1") == 131
    assert capfd.readouterr() == ("", f"card: cannot read job 1's kept output, {path} (permission denied): {HOW}\n")


@WAITING
def test_wait_with_output_it_may_not_read_is_131_with_the_same_line(folder, clock, capfd, monkeypatch):
    write_state(folder, ended=[ended(1)], next_number=2)
    path = keep_output(folder, 1)
    refuse_read(monkeypatch, "1.log", denied(path))
    assert card_main(clock, "--dir", str(folder), "wait", "1", "--output") == 131
    assert capfd.readouterr() == ("", f"card: cannot read job 1's kept output, {path} (permission denied): {HOW}\n")


@WAITING
@pytest.mark.parametrize("verb", [("log", "1"), ("wait", "1", "--output")])
def test_any_other_failure_to_read_it_is_131_with_the_systems_words(folder, clock, capfd, monkeypatch, verb):
    write_state(folder, ended=[ended(1)], next_number=2)
    path = keep_output(folder, 1)
    refuse_read(monkeypatch, "1.log", OSError(5, "Input/output error", str(path)))
    assert card_main(clock, "--dir", str(folder), *verb) == 131
    assert capfd.readouterr() == ("", f"card: cannot read job 1's kept output, {path} (Input/output error): {HOW}\n")


@WAITING
def test_the_refusal_names_the_job_asked_for_and_changes_nothing(folder, clock, capfd, monkeypatch):
    write_state(folder, ended=[ended(1), ended(12)], next_number=13)
    keep_output(folder, 1)
    path = keep_output(folder, 12, "a line with $HOME, 'quotes' and \u00e9\n")
    before = read_state(folder)
    refuse_read(monkeypatch, "12.log", denied(path))
    assert card_main(clock, "--dir", str(folder), "log", "12") == 131
    assert capfd.readouterr() == ("", f"card: cannot read job 12's kept output, {path} (permission denied): {HOW}\n")
    assert read_state(folder) == before
    assert path.read_text(encoding="utf-8") == "a line with $HOME, 'quotes' and \u00e9\n"


def test_an_output_it_may_read_is_printed_as_before_beside_one_it_may_not(folder, clock, capfd, monkeypatch):
    write_state(folder, ended=[ended(1), ended(2)], next_number=3)
    keep_output(folder, 1, "the first job's words\n")
    refuse_read(monkeypatch, "2.log", denied(keep_output(folder, 2)))
    assert card_main(clock, "--dir", str(folder), "log", "1") == 0
    assert capfd.readouterr() == ("the first job's words\n", "")


def test_wait_without_output_never_opens_the_kept_output(folder, clock, capfd, monkeypatch):
    write_state(folder, ended=[ended(1)], next_number=2)
    refuse_read(monkeypatch, "1.log", denied(keep_output(folder, 1)))
    assert card_main(clock, "--dir", str(folder), "wait", "1") == 3
    out, err = capfd.readouterr()
    assert err == "" and out.count("\n") == 1 and "job 1" in out
