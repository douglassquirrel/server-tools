"""Tier 2: two lines of server-setup's list of exit codes, in its help, that had fallen behind what the commands do
(PLAN.md, "More small mends for card and the help"): 210 is also given by `driver list` and `driver install` when
`ubuntu-drivers list` itself fails, and 244 is also `log on`'s refusal under the read-only layer."""
import pytest

from servertools import serverbox, serversetup

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")

LINE_210 = "  210  driver: ubuntu-drivers could not list the drivers; driver install: no driver to choose, or the one named is not offered or not open\n"
LINE_244 = ("  244  read-only on or off: refused: nothing was changed; update, driver install, first-boot or log on: "
            "refused while the system disk is read-only\n")


def lines_for(code, text):
    return [line + "\n" for line in text.splitlines() if line.startswith(f"  {code}  ")]


@WAITING
def test_210_is_said_for_a_list_that_failed_too():
    assert lines_for(210, serversetup.EXIT_CODES) == [LINE_210]


@WAITING
def test_244_names_log_on_among_the_changes_refused_under_the_layer():
    assert lines_for(244, serverbox.EXIT_CODES) == [LINE_244]
    assert lines_for(244, serversetup.EXIT_CODES) == [LINE_244]


def test_the_lines_beside_them_are_as_they_were():
    assert lines_for(209, serversetup.EXIT_CODES) == ["  209  driver install: the hold is on (hold off first)\n"]
    assert lines_for(211, serversetup.EXIT_CODES) == ["  211  driver: ubuntu-drivers is not on the server\n"]
    assert lines_for(245, serverbox.EXIT_CODES) == [
        "  245  read-only on or off: the change failed, and was taken back; or the real system disk is still open: restart\n"]
