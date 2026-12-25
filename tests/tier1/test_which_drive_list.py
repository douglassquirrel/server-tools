"""Tier 1: which-drive's list of drives, and which serial numbers are a drive's own (PLAN.md, "which-drive"; qiang's Request 42). Every serial number here is invented."""
import datetime

import pytest

pytestmark = pytest.mark.xfail(reason="waiting for the code")
TODAY = datetime.date(2027, 1, 15)
GOOD = """# our drives
NX55Q0AB12 | NETAC | the recordings | no

SK77Z9CD34|SSK|nothing that is needed|yes, Ana Lee, 2026-12-24|256.0 GB|one piece
"""


def read(text):
    from servertools import whichdrive
    return whichdrive.read_list(text, TODAY)


def why(text):
    from servertools import whichdrive
    with pytest.raises(whichdrive.BadList) as bad:
        read(text)
    return str(bad.value)


def test_a_list_is_read_with_its_remarks_and_empty_lines_passed_over():
    listed = read(GOOD)
    assert sorted(listed) == ["NX55Q0AB12", "SK77Z9CD34"]
    netac, ssk = listed["NX55Q0AB12"], listed["SK77Z9CD34"]
    assert (netac.name, netac.holds, netac.erase, netac.size) == ("NETAC", "the recordings", None, None)
    assert (ssk.name, ssk.holds, ssk.erase, ssk.size) == ("SSK", "nothing that is needed", ("Ana Lee", "2026-12-24"), "256.0 GB")


@pytest.mark.parametrize("line, words", [
    ("NX55Q0AB12 | NETAC | the recordings", "line 2: it has 3 parts, not 4 or 6"),
    ("NX55Q0AB12 | NETAC | the recordings | no | x", "line 2: it has 5 parts, not 4 or 6"),
    (" | NETAC | the recordings | no", "line 2: a part of it is empty"),
    ("NX55Q0AB12 |  | the recordings | no", "line 2: a part of it is empty"),
    ("NX55Q0AB12 | NETAC | the recordings | yes", "line 2: its fourth part is neither `no` nor `yes, WHO, YYYY-MM-DD`"),
    ("NX55Q0AB12 | NETAC | the recordings | No", "line 2: its fourth part is neither `no` nor `yes, WHO, YYYY-MM-DD`"),
    ("NX55Q0AB12 | NETAC | the recordings | yes, 2026-12-24", "line 2: its fourth part is neither `no` nor `yes, WHO, YYYY-MM-DD`"),
    ("NX55Q0AB12 | NETAC | the recordings | yes, Ana, 2026-12-24 perhaps", "line 2: its fourth part is neither `no` nor `yes, WHO, YYYY-MM-DD`"),
    ("NX55Q0AB12 | NETAC | the recordings | no | 256 GB | one piece", "line 2: its fifth part is no size as which-drive shows it, such as 256.0 GB"),
    ("NX55Q0AB12 | NETAC | the recordings | no | 256.0 GB | a dock", "line 2: its last part is not `one piece`: leave out the size and that part for a drive that is not"),
    ("NX55Q0AB12 | NETAC | the recordings | no | 256.0 GB | ", "line 2: a part of it is empty"),
    ("NX55Q0AB12 | NETAC | the recordings | yes, Ana, 2026-02-30", "line 2: 2026-02-30 is no date"),
    ("NX55Q0AB12 | NETAC | the recordings | yes, Ana, 2027-01-16", "line 2: 2027-01-16 is still to come"),
    ("SK77Z9CD34 | SSK | nothing | no\nSK77Z9CD34 | NETAC | the recordings | no", "line 3: its serial number is on line 2 too")])
def test_a_list_with_one_bad_line_is_not_used_at_all(line, words):
    assert why(f"# our drives\n{line}\n") == words


def test_a_yes_given_today_counts():
    assert read("SK77Z9CD34 | SSK | nothing | yes, Ana, 2027-01-15")["SK77Z9CD34"].erase == ("Ana", "2027-01-15")


@pytest.mark.parametrize("serial, own", [
    ("NX55Q0AB12", True), ("S5TXNS0T22222A", True), ("60A44C3FB1D0", True), ("", False), ("A1B2C", False), ("000000000000", False), ("0000000001", False), ("FFFFFFFFFFFF", False),
    ("0123456789", False), ("123456789012", False), ("0123456789ABCDEF", False), ("0123456789abcdef", False), ("1234567890", False), ("DD564198838E4", True)])
def test_a_number_that_many_drives_give_is_no_drives_own(serial, own):
    from servertools import whichdrive
    assert whichdrive.is_its_own(serial) is own
