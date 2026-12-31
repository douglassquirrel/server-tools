"""Tier 1: the room that a copy takes at its fullest, for cleanroom backup and work-backup alike (gardener's reading of fc5e797, 31 December 2026, mend 2)."""
import pytest

from servertools import workbackup

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


@WAITING
@pytest.mark.parametrize(("new", "changed", "room"), [
    ([], [], 0),
    ([5, 7], [], 12),
    ([], [(100, 90)], 100),          # the whole new one beside the old one
    ([], [(1, 90)], 1),              # and no more than that where it became small
    ([], [(90, 90)], 90),
    ([3], [(100, 90), (2, 50), (60, 20)], 3 + 10 + 40 + 90),
], ids=["nothing", "new", "grown", "shrunk", "the same size", "all of it"])
def test_the_room_at_the_fullest_moment(new, changed, room):
    assert workbackup.room_to_copy(new, changed) == room
