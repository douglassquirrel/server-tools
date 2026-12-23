"""Tier 2: `card log JOB` and `card wait JOB --output` when card's user may not enter the folder `output/` at all: asking
whether the file is there is then refused too, and that ended in a Python traceback (left over from task 211). It is the
same plain line and exit 131 as for a file it may not read (test_card_log_unreadable.py).

The tests run as root on a server too, where file modes stop nothing: so the refusal is made by patching pathlib."""
import pathlib

import pytest
from conftest import card_main, write_state
from test_card_log_unreadable import HOW, ended, keep_output

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


def refuse_all(monkeypatch, name, error):
    """Every way pathlib looks at the file called name raises error; every other file is as usual."""
    for method in ("exists", "is_file", "stat", "read_bytes"):
        real = getattr(pathlib.Path, method)

        def fake(self, *args, _real=real, **more):
            if self.name == name:
                raise error
            return _real(self, *args, **more)

        monkeypatch.setattr(pathlib.Path, method, fake)


@waiting
@pytest.mark.parametrize("verb", [("log", "1"), ("wait", "1", "--output")])
def test_an_output_folder_it_may_not_enter_is_131_with_one_plain_line(folder, clock, capfd, monkeypatch, verb):
    write_state(folder, ended=[ended(1)], next_number=2)
    path = keep_output(folder, 1)
    refuse_all(monkeypatch, "1.log", PermissionError(13, "Permission denied", str(path)))
    assert card_main(clock, "--dir", str(folder), *verb) == 131
    assert capfd.readouterr() == ("", f"card: cannot read job 1's kept output, {path} (permission denied): {HOW}\n")


def test_an_output_that_is_not_there_is_still_no_output(folder, clock, capfd):
    write_state(folder, ended=[ended(1)], next_number=2)
    assert card_main(clock, "--dir", str(folder), "log", "1") == 0
    out, err = capfd.readouterr()
    assert out + err == "card: job 1 kept no output.\n"
    keep_output(folder, 2)      # the folder is there, and the job's file is not
    assert card_main(clock, "--dir", str(folder), "log", "1") == 0
    out, err = capfd.readouterr()
    assert out + err == "card: job 1 kept no output.\n"
