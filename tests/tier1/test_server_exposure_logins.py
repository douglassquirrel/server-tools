"""Tier 1: the exposure read finds the logins by key in the journal by the program that logs them. Found 19 December 2026 on Ubuntu 26.04 (OpenSSH 10): each
connection runs as its own unit, sshd@N.service, and logs from the program sshd-session, so `journalctl -u ssh -u sshd` found none of six logins and a box
with ssh passwords on was never judged a fault."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serverexposure

LINE = "journalctl --no-pager -o cat _COMM=sshd _COMM=sshd-session 2>/dev/null | grep -c 'Accepted publickey' || true"


def test_the_logins_by_key_are_read_by_the_programs_that_log_them():
    assert LINE in serverexposure.READ.splitlines()


def test_they_are_no_longer_read_by_the_unit_of_the_service():
    assert "-u ssh" not in serverexposure.READ
