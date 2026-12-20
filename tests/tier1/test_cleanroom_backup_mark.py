"""Tier 1: the mark that a backup drive carries (PLAN.md, question 117; qiang's Request 21): one line, MAIN=code BACKUP=code, in the drive's top folder."""
import pytest

from servertools import cleanroombackup
from servertools.serverreadonly import Failed

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


@WAITING
def test_the_mark_is_one_line_naming_the_main_drive_and_its_backup():
    assert cleanroombackup.mark_text("i01", "i02") == "MAIN=i01 BACKUP=i02\n"


@WAITING
def test_a_mark_is_read_back_as_the_pair_it_names():
    pair = cleanroombackup.parse_mark("MAIN=c07 BACKUP=c08\n")
    assert (pair.main, pair.backup) == ("c07", "c08")


@WAITING
def test_the_words_may_come_in_either_order_and_spaces_and_newlines_do_not_matter():
    pair = cleanroombackup.parse_mark("  BACKUP=c08   MAIN=c07 \n\n")
    assert (pair.main, pair.backup) == ("c07", "c08")


@WAITING
@pytest.mark.parametrize("text", ["", "\n", "MAIN=c07", "BACKUP=c08", "MAIN=c07 BACKUP=c07", "MAIN=c07 BACKUP=zz", "MAIN=c07 BACKUP=c08 EXTRA=1",
                                  "MAIN=c07 MAIN=c09 BACKUP=c08", "MAIN c07 BACKUP c08", "main=c07 backup=c08", "MAIN=c07\nBACKUP=c08\nMAIN=c09"])
def test_a_mark_that_is_not_a_pair_of_two_codes_is_refused_and_shown_as_it_is(text):
    with pytest.raises(Failed) as refused:
        cleanroombackup.parse_mark(text)
    assert str(refused.value) == f"the mark {text.strip()!r} is not MAIN=CODE BACKUP=CODE, two different codes such as c07 and c08"
