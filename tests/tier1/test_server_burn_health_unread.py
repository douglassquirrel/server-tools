"""Tier 1: a disk's health that could not be read is not ok where the disks are the test (Squirrel, 20 December 2026, to qiang's Request 17 reply: "Yes,
not ok"). In the burn-in's disks part (and all of it at once) a disk whose health smartctl does not say, before or after, is not ok, so that the run does not
end "passed" having looked at nothing; in the memory and card parts it stays a note, the disks not being what is tested. Accept's own health line is unchanged
(Settled 163: to note)."""
import pytest

WELL = {"passed": True, "hours": 3, "media_errors": 4}


def burnin():
    from servertools import serverburnin
    return serverburnin


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("before, after, found", [
    (None, None, "not looked at: smartctl says nothing of it"), (WELL, {**WELL, "passed": None}, "not said by smartctl"),
    (None, {**WELL, "passed": None}, "not said by smartctl")])
def test_an_unread_health_is_not_ok_when_the_disks_are_the_test(before, after, found):
    [check] = burnin().health_checks({"nvme0n1": before}, {"nvme0n1": after}, must_read=True)
    assert (check.looked, check.expected, check.found, check.verdict) == (
        "the health of nvme0n1 afterwards", "passed, no new media errors", found, "not ok")

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("before, after, found", [
    (None, None, "not looked at: smartctl says nothing of it"), (WELL, {**WELL, "passed": None}, "not said by smartctl")])
def test_an_unread_health_stays_a_note_when_the_disks_are_not_the_test(before, after, found):
    for given in ({}, {"must_read": False}):
        [check] = burnin().health_checks({"nvme0n1": before}, {"nvme0n1": after}, **given)
        assert (check.found, check.verdict) == (found, "to note")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("after, found, verdict", [(WELL, "passed, no new media errors", "ok"),
                                                   ({**WELL, "media_errors": 5}, "passed, 1 new media error", "not ok")])
def test_what_was_read_is_judged_as_before_when_it_must_be_read(after, found, verdict):
    [check] = burnin().health_checks({"nvme0n1": WELL}, {"nvme0n1": after}, must_read=True)
    assert (check.found, check.verdict) == (found, verdict)
