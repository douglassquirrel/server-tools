"""Tier 2: vmiao-server refuses a shortened flag (non-negotiable 7; found missing while planning ning-server, PLAN.md
"ning-server", item 10)."""
import pytest

from servertools import awsserver


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("args", [["--serv", "aws", "state"], ["--sett", "servers.conf", "state"], ["state", "--js"],
                                  ["start", "--dry"], ["start", "--retry", "5"], ["stop", "--unatt"],
                                  ["allow-stop", "--with", "2h"], ["let-me-in", "--kee", "198.51.100.0/24"]])
def test_a_shortened_flag_is_refused(aws_site, clock, args):
    assert awsserver.main(list(args), clock=clock) == 2
    assert aws_site.calls("aws") == []
