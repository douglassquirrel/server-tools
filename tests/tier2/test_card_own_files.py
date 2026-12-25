"""Tier 2: card's own files (lock, state.json, usage.log) are plain files, or are refused in words: whoever may write in card's folder can put a link or a pipe in the place of one, and card, also when root runs it, would write
through the link, or wait at the pipe for ever (the reading of cleanroom, 25 December 2026). And a card.conf that is no text is said to be so."""
import os
import threading
import time

import pytest
from conftest import card_main

STOOD_STILL = 3          # seconds after which a card that waits at a pipe is let go, so that the test ends


@pytest.fixture
def pipe():
    """Makes a pipe, and lets go of whoever still waits at it after some seconds; .stood says whether anyone had to be."""
    class Pipe:
        stood = False

        def put(self, path):
            path.unlink(missing_ok=True)
            os.mkfifo(path)
            self.timer = threading.Timer(STOOD_STILL, self._let_go, (path,))
            self.timer.start()

        def _let_go(self, path):
            self.stood = True
            both_ends = os.open(path, os.O_RDWR | os.O_NONBLOCK)
            path.unlink()
            time.sleep(0.2)              # whoever waited has the pipe open now; one that reads gets its end next
            os.close(both_ends)
    found = Pipe()
    yield found
    found.timer.cancel()
    found.timer.join()


def not_plain(path):
    return f"card: {path} is not a plain file: a link, a pipe or a folder is in its place: take it away, and card makes its own\n"


def card(clock, folder, *words):
    return card_main(clock, "--dir", str(folder), *words)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("name", ["lock", "usage.log", "state.json.new"])
def test_a_link_in_the_place_of_a_file_that_card_writes_is_refused_and_not_written_through(clock, folder, capsys, name):
    other = folder.parent / "another-file"
    other.write_text("as it was\n", encoding="utf-8")
    assert card(clock, folder, "reserve", "1h", "--who", "ana") == 0
    (folder / name).unlink(missing_ok=True)
    (folder / name).symlink_to(other)
    capsys.readouterr()
    assert card(clock, folder, "release", "--who", "ana") == 120
    assert capsys.readouterr().err == not_plain(folder / name) and other.read_text(encoding="utf-8") == "as it was\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_link_in_the_place_of_the_queue_is_refused(clock, folder, capsys):
    other = folder.parent / "another-file"
    other.write_text('{"next": 1, "jobs": [], "reservation": null, "ended": []}', encoding="utf-8")
    (folder / "state.json").symlink_to(other)
    assert card(clock, folder, "status") == 120
    assert capsys.readouterr().err == not_plain(folder / "state.json")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("name", ["lock", "usage.log", "state.json", "state.json.new"])
def test_card_does_not_wait_at_a_pipe_in_the_place_of_one_of_its_files(clock, folder, capsys, pipe, name):
    assert card(clock, folder, "reserve", "1h", "--who", "ana") == 0
    pipe.put(folder / name)
    capsys.readouterr()
    code = card(clock, folder, "release", "--who", "ana")
    assert not pipe.stood and code == 120 and capsys.readouterr().err == not_plain(folder / name)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_in_the_place_of_the_lock_is_refused(clock, folder, capsys):
    (folder / "lock").mkdir()
    assert card(clock, folder, "reserve", "1h", "--who", "ana") == 120
    assert capsys.readouterr().err == not_plain(folder / "lock")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_card_conf_that_is_no_text_is_said_to_be_so(clock, folder, capsys):
    (folder / "card.conf").write_bytes(b"OWNER=\xff\xfe\n")
    assert card(clock, folder, "status") == 120
    assert capsys.readouterr().err == f"card: {folder / 'card.conf'} cannot be read: it is not text\n"
