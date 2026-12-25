"""Tier 1: what other accounts can reach at the top of a private drive (question 165; PLAN.md, Settled 245)."""
import stat

import pytest

from servertools.cleanroomtop import reachable

HIS, MIAO, ROOT = 1000, 999, 0
FILE, FOLDER, LINK = stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK
BY_GROUP, SHUT, BY_ALL = (FOLDER | 0o710, HIS, MIAO), (FOLDER | 0o700, HIS, HIS), (FOLDER | 0o711, HIS, HIS)


def entry(name, kind, rights, owner=HIS, group=HIS):
    return name, kind | rights, owner, group


OWN = [entry("cleanroom", FOLDER, 0o700, ROOT, ROOT), entry("lost+found", FOLDER, 0o700, ROOT, ROOT), entry("add-ons", FOLDER, 0o700, MIAO, MIAO), entry("notes.txt", FILE, 0o600)]


@pytest.mark.parametrize("top", [BY_GROUP, SHUT, BY_ALL])
def test_a_drive_as_it_is_meant_to_be_has_nothing_to_say(top):
    assert reachable(top, OWN) == []


def test_nothing_is_reachable_in_a_top_folder_that_is_shut():
    assert reachable(SHUT, [entry("notes.txt", FILE, 0o644), entry("papers", FOLDER, 0o777), entry("theirs", FOLDER, 0o700, MIAO, MIAO)]) == []


@pytest.mark.parametrize("top, name, kind, rights, owner, group, why", [
    (BY_GROUP, "notes.txt", FILE, 0o644, HIS, HIS, "notes.txt (mode 644)"),
    (BY_GROUP, "papers", FOLDER, 0o755, HIS, HIS, "papers (mode 755)"),
    (BY_GROUP, "drop", FOLDER, 0o701, HIS, HIS, "drop (mode 701)"),
    (BY_GROUP, "shared", FOLDER, 0o750, HIS, MIAO, "shared (mode 750)"),
    (BY_GROUP, "theirs", FOLDER, 0o700, MIAO, MIAO, "theirs (another account's)"),
    (BY_GROUP, "add-ons", FOLDER, 0o755, MIAO, MIAO, "add-ons (mode 755)"),
    (BY_GROUP, "link", LINK, 0o777, HIS, HIS, "link (a link)"),
    (BY_ALL, "notes.txt", FILE, 0o640, HIS, HIS, "notes.txt (mode 640)"),
])
def test_what_another_account_can_reach_is_named_with_why(top, name, kind, rights, owner, group, why):
    assert reachable(top, [*OWN[:2], entry(name, kind, rights, owner, group)]) == [why]


def test_a_group_that_may_not_pass_the_top_is_not_counted():
    """Mode 640 for a group that is not the one let through: miao is neither in it nor let in as everybody."""
    assert reachable(BY_GROUP, [entry("notes.txt", FILE, 0o640), entry("roots", FOLDER, 0o750, ROOT, ROOT)]) == []


def test_the_names_come_in_order():
    assert reachable(BY_GROUP, [entry("b", FILE, 0o644), entry("a", FILE, 0o604)]) == ["a (mode 604)", "b (mode 644)"]


# The drive's own folder, cleanroom, in which root writes (our own reading, 25 December 2026)

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("kind, rights, owner, ours, why", [
    (FOLDER, 0o700, ROOT, ROOT, ""),
    (FOLDER, 0o700, HIS, HIS, ""),                       # not run as root: a test, or a try on one's own drive
    (FOLDER, 0o700, MIAO, ROOT, "it is account 999's"),
    (FOLDER, 0o700, MIAO, HIS, "it is account 999's"),
    (FOLDER, 0o750, ROOT, ROOT, "others can reach it, mode 750"),
    (FOLDER, 0o701, ROOT, ROOT, "others can reach it, mode 701"),
    (LINK, 0o777, ROOT, ROOT, "it is a link"),
    (FILE, 0o600, ROOT, ROOT, "it is no folder"),
])
def test_why_a_folder_is_not_as_cleanroom_makes_it(kind, rights, owner, ours, why):
    from servertools.cleanroomtop import why_not_ours
    assert why_not_ours(kind | rights, owner, ours) == why
