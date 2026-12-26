"""Tier 1: the rules of cleanroom backup as pure functions (PLAN.md, question 117; qiang's Request 21): the pair check, the list of changes rsync gives, and when it is too much to go on without a word."""
import pytest

from servertools import cleanroombackup, typed
from servertools.cleanroombackup import Pair
from servertools.serverreadonly import Failed

# The pair

OK, ADOPT = "ok", "adopt"


def test_a_backup_that_carries_the_mark_of_the_pair_is_the_pair():
    assert cleanroombackup.check_pair("i01", "i02", None, Pair("i01", "i02"), adopt=False) == OK


def test_giving_adopt_for_a_backup_that_is_marked_already_changes_nothing():
    assert cleanroombackup.check_pair("i01", "i02", None, Pair("i01", "i02"), adopt=True) == OK


def test_a_drive_with_no_mark_is_not_known_to_be_the_backup_and_adopt_says_that_it_is():
    with pytest.raises(Failed) as refused:
        cleanroombackup.check_pair("i01", "i02", None, None, adopt=False)
    assert str(refused.value) == "i02 has no backup mark, so it is not known to be the backup of i01: if it is, give --adopt"
    assert cleanroombackup.check_pair("i01", "i02", None, None, adopt=True) == ADOPT


def test_the_main_drive_given_second_is_refused_and_the_right_order_said():
    with pytest.raises(Failed) as refused:
        cleanroombackup.check_pair("i02", "i01", Pair("i01", "i02"), None, adopt=False)
    assert str(refused.value) == f"i02 is the backup of i01, so it cannot be copied from: the main drive goes first: {typed.line('cleanroom', 'backup', 'i01', 'i02')}"


def test_a_main_drive_that_is_the_backup_of_some_other_drive_is_refused():
    with pytest.raises(Failed) as refused:
        cleanroombackup.check_pair("i02", "i04", Pair("i01", "i02"), None, adopt=False)
    assert str(refused.value) == "i02 is the backup of i01, so it cannot be copied from"


def test_a_backup_of_another_drive_is_refused():
    with pytest.raises(Failed) as refused:
        cleanroombackup.check_pair("i01", "i02", None, Pair("i05", "i02"), adopt=False)
    assert str(refused.value) == "i02 is the backup of i05, not of i01"


def test_adopt_never_takes_over_a_backup_that_belongs_to_another_drive():
    with pytest.raises(Failed) as refused:
        cleanroombackup.check_pair("i01", "i02", None, Pair("i05", "i02"), adopt=True)
    assert str(refused.value) == "i02 is the backup of i05, not of i01"


def test_a_mark_that_names_another_code_for_the_drive_is_refused():
    with pytest.raises(Failed) as refused:
        cleanroombackup.check_pair("i01", "i02", None, Pair("i01", "i03"), adopt=False)
    assert str(refused.value) == "i02 carries the backup mark of another pair, i01 and i03"


def test_a_drive_cannot_be_its_own_backup():
    with pytest.raises(Failed) as refused:
        cleanroombackup.check_pair("i01", "i01", None, None, adopt=True)
    assert str(refused.value) == "the main drive and its backup must be two drives: i01 was given twice"


# What rsync says would change

LIST = """\
*deleting   gone.txt
>fc.t...... changed.txt
>f+++++++++ new.txt
>f+++++++++ a folder/a name with spaces.txt
cd+++++++++ a folder/
.d..t...... ./
.f..t...... kept.txt
.f...p..... mode.txt
"""


def test_the_list_is_sorted_into_new_changed_deleted_and_touched():
    changes = cleanroombackup.parse_changes(LIST)
    assert changes.new == ["new.txt", "a folder/a name with spaces.txt", "a folder/"]
    assert changes.changed == ["changed.txt"]
    assert changes.deleted == ["gone.txt"]
    assert changes.touched == ["./", "kept.txt", "mode.txt"]


def test_nothing_listed_is_nothing_to_do():
    changes = cleanroombackup.parse_changes("")
    assert (changes.new, changes.changed, changes.deleted, changes.touched) == ([], [], [], [])


def test_a_line_that_is_no_change_is_not_taken_for_one():
    with pytest.raises(Failed) as refused:
        cleanroombackup.parse_changes("sending incremental file list\n")
    assert str(refused.value) == "rsync said something that is not a list of changes: 'sending incremental file list'"


# When it is too much

def changes_of(deleted=0):
    return cleanroombackup.parse_changes("".join(f"*deleting   old{n}.txt\n" for n in range(deleted)))


@pytest.mark.parametrize("deleted, total", [(0, 100), (3, 100), (19, 100), (20, 400), (5, 10)])
def test_a_few_deletions_or_under_5_in_100_are_no_reason_to_stop(deleted, total):
    assert cleanroombackup.judge(changes_of(deleted), total, None, allow=False) == []


@pytest.mark.parametrize("deleted, total", [(20, 100), (21, 400), (200, 3000)])
def test_20_or_more_deletions_and_over_5_in_100_stop_it(deleted, total):
    assert cleanroombackup.judge(changes_of(deleted), total, None, allow=False) == [
        f"{deleted} of the backup's {total} files would be deleted: more than 5 in 100"]


def test_a_file_on_the_backup_newer_than_all_on_the_main_drive_stops_it():
    assert cleanroombackup.judge(changes_of(0), 100, "notes/today.txt", allow=False) == [
        "the backup holds a file newer than any on the main drive (notes/today.txt): work done on the backup would be lost"]


def test_both_reasons_are_given_together():
    assert len(cleanroombackup.judge(changes_of(30), 100, "x", allow=False)) == 2


def test_allow_deletions_goes_on_all_the_same():
    assert cleanroombackup.judge(changes_of(30), 100, "x", allow=True) == []


# gardener's reading of 47a72d1, its second small point: --adopt does not take over a drive that was opened as a main drive of its own

OWN_WORK = ("c08 was opened as a main drive of its own (its cleanroom/code says c08), so it may hold work of its own: --adopt does not write over such a drive; "
            "if it is truly to become the backup of c07, empty it first, by hand")


def test_adopt_refuses_a_drive_that_says_its_own_name():
    with pytest.raises(Failed) as refused:
        cleanroombackup.check_pair("c07", "c08", None, None, adopt=True, backup_name="c08")
    assert str(refused.value) == OWN_WORK


@pytest.mark.parametrize("name", [None, "c07"])
def test_adopt_takes_a_drive_that_has_no_name_or_its_main_drives(name):
    assert cleanroombackup.check_pair("c07", "c08", None, None, adopt=True, **({"backup_name": name} if name else {})) == ADOPT


# gardener, 26 December 2026, 20:04Z: a finished backup carries its main drive's own cleanroom/code, as the copy leaves out the mark and the log alone. One whose mark is lost says so of whom it is the backup

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("mark", [None, cleanroombackup.CUT_OFF])
def test_adopt_refuses_the_backup_of_another_drive_whose_mark_is_lost(mark):
    with pytest.raises(Failed) as refused:
        cleanroombackup.check_pair("c07", "c08", None, mark, adopt=True, backup_name="c01")
    said = str(refused.value)
    assert said.startswith("c08 is the backup of c01, or was opened as c01 (its cleanroom/code says c01): --adopt does not write over it as the backup of c07. If it is c01's backup and lost its mark, bring it up to date from c01: ")
    assert said.endswith("cleanroom backup c01 c08 --adopt; if it is truly to become the backup of c07, empty it first, by hand")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_name_that_is_no_code_is_not_repeated_and_refuses_too():
    with pytest.raises(Failed) as refused:
        cleanroombackup.check_pair("c07", "c08", None, None, adopt=True, backup_name="c07 \x1b[2J\nand more")
    assert str(refused.value) == ("c08 carries a cleanroom/code that is no drive's code, so it is not known whose work it holds: --adopt does not write over it; "
                                  "if it is truly to become the backup of c07, empty it first, by hand")
