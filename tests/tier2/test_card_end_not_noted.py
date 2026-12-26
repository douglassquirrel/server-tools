"""Tier 2: card run ends as its job did, also where the job's end cannot be noted (gardener's second reading for the T7, M2, 26 December 2026). It ended with 120 or 131, "refused, nothing was run", for a job that had run to its end: a caller that reads them so (cast-tools' voice-speak) threw away
what the job had made. A job that could not be queued ends with them as before."""
import errno
import os

import pytest
from conftest import read_state
from test_card_stop_told import calls, card, shutdown

from servertools import cardjobs, cardstate

__all__ = ["shutdown"]
NOT_ROOT = pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")


def run(clock, folder, *command):
    clock.real_wait = 5
    return card(clock, folder, "run", "--name", "take", "--who", "lab", "--limit", "1h", "--", *command)


def fills_the_disk(folder, monkeypatch):
    """Once the job has made its file there is no space left: every write of the state fails."""
    write, made = cardstate.Folder._write_state, folder / "made"

    def fails(self, state):
        if made.exists():
            raise OSError(errno.ENOSPC, "No space left on device")
        write(self, state)
    monkeypatch.setattr(cardstate.Folder, "_write_state", fails)
    return made


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("code", [0, 3])
def test_a_job_that_filled_the_disk_ends_with_its_own_code(clock, folder, monkeypatch, capsys, code):
    made = fills_the_disk(folder, monkeypatch)
    assert run(clock, folder, "sh", "-c", f"touch '{made}'; exit {code}") == code
    err = capsys.readouterr().err
    assert f"card: job 1 has ended, and that may not be noted: the queue in {folder} cannot be written (No space left on device): look at that disk before the next job\n" in err
    assert f"card: job 1 ended with exit {code} after " in err and "run it again" not in err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@NOT_ROOT
def test_a_log_of_use_that_is_anothers_does_not_change_the_code_of_a_job(clock, folder, capsys):
    (folder / "usage.log").write_text("", encoding="utf-8")
    (folder / "usage.log").chmod(0o444)
    assert run(clock, folder, "true") == 0
    err = capsys.readouterr().err
    assert (f"card: job 1 has ended, and not all of that could be noted: {folder}/usage.log cannot be written (permission denied): the change itself is noted, its line in the log of use is not: " in err)
    assert "card: job 1 ended with exit 0 after " in err
    assert [(one["id"], one["exit"]) for one in read_state(folder)["ended"]] == [(1, 0)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@NOT_ROOT
def test_a_queue_that_may_not_be_written_any_more_does_not_change_it_either(clock, folder, capsys):
    try:
        assert run(clock, folder, "sh", "-c", f"chmod 555 '{folder}'; exit 7") == 7
    finally:
        folder.chmod(0o755)
    assert "card: job 1 has ended, and not all of that could be noted: cannot write the queue in " in capsys.readouterr().err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_queue_that_went_away_with_its_drive_does_not_change_it_either(clock, folder, capsys):
    assert run(clock, folder, "sh", "-c", f"mv '{folder}' '{folder}.away'; exit 7") == 7
    assert "card: job 1 has ended, and that may not be noted: " in capsys.readouterr().err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_stopped_at_its_limit_ends_as_such_with_no_note_of_it(clock, folder, monkeypatch, capsys):
    made = fills_the_disk(folder, monkeypatch)
    stop = cardjobs.stop
    monkeypatch.setattr(cardjobs, "stop", lambda *args: (made.touch(), stop(*args))[1])
    assert card(clock, folder, "run", "--name", "take", "--who", "lab", "--limit", "1m", "--", "sleep", "30") == 122
    err = capsys.readouterr().err
    assert "card: job 1 has ended, and that may not be noted: " in err and "card: job 1 was stopped at its limit of 1m." in err





def test_a_job_that_cannot_be_queued_is_refused_as_before(clock, folder, monkeypatch, capsys):
    made = fills_the_disk(folder, monkeypatch)
    made.touch()
    assert run(clock, folder, "true") == 120
    assert "ended with exit" not in capsys.readouterr().err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_planned_stop_that_cannot_be_noted_at_the_jobs_end_does_not_change_it(clock, folder, shutdown, monkeypatch, capsys):
    """The stop is due at that very end: it is asked for, and the job's code stands."""
    copied = cardjobs.finish_copying

    def planned_meanwhile(child):
        copied(child)
        assert card(clock, folder, "stop-after", "1", "--who", "lab") == 0

    def full(*_):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(cardjobs, "finish_copying", planned_meanwhile)
    monkeypatch.setattr(cardstate.Folder, "note_how_it_was_asked", full)
    assert run(clock, folder, "sh", "-c", "exit 5") == 5
    err = capsys.readouterr().err
    assert calls(shutdown) == ["stop shutdown -h +10"] and "card: job 1 has ended, and that may not be noted: " in err and "card: job 1 ended with exit 5 after " in err
