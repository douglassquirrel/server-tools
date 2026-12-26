"""Tier 2: what card says when it cannot use its queue names what is in the way, and a line that mends it (gardener's I3 and I4 of its second reading of 54cfeee, 26 December 2026); and the helper of a planned stop whose clock is set back (its S3).
As in test_card_permission.py the denial is made by patching, not by a file's rights: the tests run as root on the server too."""
import errno
import os
import pwd

import pytest
from conftest import START, card_main, write_state
from test_card_log_unreadable import HOW
from test_card_permission import deny_open
from test_card_stop_told import calls, planned, shutdown  # noqa: F401

from servertools import cardowner, cardstate

ME = pwd.getpwuid(os.geteuid()).pw_name
NOBODY_KNOWN = 987654


def another_owns(monkeypatch, *names, whose=NOBODY_KNOWN):
    """These files of the queue's are another account's."""
    real = cardowner.number_of
    monkeypatch.setattr(cardowner, "number_of", lambda path: whose if os.path.basename(path) in names else real(path))


# I3: the queue's owner was told to run card as the queue's owner

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("name, says", [("lock", "cannot write the queue in {folder}"), ("state.json", "cannot read the queue in {folder}"), ("state.json.new", "cannot write the queue in {folder}")])
def test_a_file_of_the_queue_that_is_anothers_is_named_with_the_line_that_mends_it(clock, folder, capsys, monkeypatch, name, says):
    write_state(folder)
    (folder / name).touch()
    deny_open(monkeypatch, name)
    another_owns(monkeypatch, name)
    assert card_main(clock, "--dir", str(folder), "release") == 131
    assert capsys.readouterr().err == f"card: {says.format(folder=folder)} (permission denied): {folder}/{name} is user {NOBODY_KNOWN}'s, and the queue {ME}'s: sudo chown -R {ME} {os.path.realpath(folder)}\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.skipif(os.geteuid() == 0, reason="root's files are nobody else's here")
def test_a_file_of_roots_is_called_roots(clock, folder, capsys, monkeypatch):
    (folder / "lock").touch()
    deny_open(monkeypatch, "lock")
    another_owns(monkeypatch, "lock", whose=0)
    card_main(clock, "--dir", str(folder), "release")
    assert f"{folder}/lock is root's, and the queue {ME}'s: " in capsys.readouterr().err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_who_is_not_the_queues_owner_is_told_to_run_card_as_its_owner(clock, folder, capsys, monkeypatch):
    (folder / "lock").touch()
    deny_open(monkeypatch, "lock")
    another_owns(monkeypatch, "lock", os.path.basename(folder))
    assert card_main(clock, "--dir", str(folder), "release") == 131
    assert capsys.readouterr().err == f"card: cannot write the queue in {folder} (permission denied): {HOW}\n"


# I4: a disk that is read-only, or fails, has no use for room

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("number, way", [
    (errno.EROFS, "that disk is read-only, as /data/work is after a private drive was open: restart the machine, then run it again"),
    (errno.EIO, "that disk has a fault, which running it again does not mend: look at what the kernel says of it (sudo dmesg)"),
])
def test_what_to_do_goes_by_what_is_wrong_with_the_disk(clock, folder, capsys, monkeypatch, number, way):
    write_state(folder)

    def fails(_folder, _state):
        raise OSError(number, os.strerror(number))
    monkeypatch.setattr(cardstate.Folder, "_write_state", fails)
    assert card_main(clock, "--dir", str(folder), "release") == 120
    assert capsys.readouterr().err == f"card: the queue in {folder} cannot be written ({os.strerror(number)}): what this command did may not be noted: {way}\n"


# S3: the helper counted its minute by the clock on the wall

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_clock_that_is_set_back_does_not_make_the_helper_sleep_for_hours(clock, folder, shutdown, stand_in_process, monkeypatch):  # noqa: F811
    planned(clock, folder, stand_in_process)
    slept, sleep = [], clock.sleep

    def counted(seconds):
        slept.append(seconds)
        sleep(seconds)
    monkeypatch.setattr(clock, "sleep", counted)

    def set_back():
        clock.time -= 5 * 3600
    clock.at(30, set_back)
    assert card_main(clock, "--dir", str(folder), "look-for-stop", "--until", str(START + 12 * 3600)) == 0
    assert calls(shutdown) == ["stop shutdown -h +10"] and sum(slept) == 60
