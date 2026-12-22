"""Tier 1: card.conf's WORK_DISK line and the test of whether that folder is a disk of its own (qiang's Request 19, part 1; PLAN.md
open question 114). A folder is a disk of its own when /proc/mounts has a device under /dev/ mounted exactly there; a memory layer
(overlay, tmpfs) or no line at all is not."""
import pytest

from servertools.cardbase import CardError, parse_conf


def test_work_disk_is_a_setting_that_is_kept_as_written():
    assert parse_conf("OWNER=ana\nWORK_DISK=/data/work\n")["WORK_DISK"] == "/data/work"


def test_no_work_disk_line_means_no_check():
    assert "WORK_DISK" not in parse_conf("OWNER=ana\n")


def test_work_disk_must_be_a_full_path():
    with pytest.raises(CardError) as caught:
        parse_conf("OWNER=ana\nWORK_DISK=data/work\n")
    assert caught.value.message == ("card: card.conf line 2: WORK_DISK: 'data/work' is not a full path: give the folder as /data/work, "
                                    "starting with a slash")


@pytest.mark.xfail(strict=True, reason="waiting for the code: HOLDERS is a setting of card.conf (card free, Request 29)")
def test_the_unknown_setting_message_names_work_disk():
    with pytest.raises(CardError) as caught:
        parse_conf("OWNER=ana\nWORK_DISKS=/data/work\n")
    assert "SCOPE, WORK_DISK and HOLDERS" in caught.value.message

