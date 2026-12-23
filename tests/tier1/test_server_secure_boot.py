"""Tier 1: Secure Boot's state for server-setup accept (qiang's Request 31; PLAN.md open question 149): the read, the state it gives and the check
line beside the state expected. The read's answers are those the real machines gave on 23 December 2026 (kept-scripts/secure-boot-read.sh): a Lima
machine started by UEFI with Secure Boot off said `uefi 0`, a server started by BIOS said `bios`; `uefi 1` is what the same read gives where the
firmware's SecureBoot variable holds 1."""
import pytest

from servertools import serversecureboot
from servertools.serverreport import Check

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
VARIABLE = "/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"
BIOS = "cannot be read: this machine was started by BIOS, not UEFI"
NOT_SAID = "cannot be read: this machine was started by UEFI, but its SecureBoot variable is not there or is neither 0 nor 1"


def answer(said="uefi 1"):
    """An answer to serversecureboot.READ inside the longer text of another command's."""
    return f"@@kernel@@ 7.0.0-48-generic\n@@secureboot@@ {said}".rstrip() + "\n@@end@@\n"


@WAITING
def test_the_read_is_the_one_line_tried_on_the_real_machines():
    assert serversecureboot.READ == (
        'echo "@@secureboot@@ $(if [ -d /sys/firmware/efi ]; then echo "uefi $(od -An -tu1 -j4 -N1 ' + VARIABLE
        + " 2>/dev/null | tr -d ' ')\"; else echo bios; fi)\"\n")


@WAITING
@pytest.mark.parametrize("said, state", [
    ("uefi 1", "on"), ("uefi 0", "off"), ("bios", "bios"),
    ("uefi", ""), ("uefi 2", ""), ("uefi 10", ""), ("uefi on", ""), ("", ""), ("something else", ""), ("bios 1", "")])
def test_the_state_the_answer_gives(said, state):
    assert serversecureboot.read_secure_boot(answer(said)) == state


@WAITING
def test_spaces_around_the_answer_do_not_count():
    assert serversecureboot.read_secure_boot("@@secureboot@@   uefi   1  \n") == "on"


@WAITING
@pytest.mark.parametrize("text", ["", "@@kernel@@ 7.0.0-48-generic\n@@end@@\n", "the word @@secureboot@@ uefi 1 inside a line\n"])
def test_no_state_when_the_answer_has_no_such_line(text):
    assert serversecureboot.read_secure_boot(text) is None


@WAITING
@pytest.mark.parametrize("state, wanted, check", [
    ("on", "on", Check("Secure Boot", "on", "on", "ok")),
    ("off", "off", Check("Secure Boot", "off", "off", "ok")),
    ("on", "off", Check("Secure Boot", "off", "on", "not ok")),
    ("off", "on", Check("Secure Boot", "on", "off", "not ok"))])
def test_a_state_that_was_read_is_ok_only_when_it_is_the_one_expected(state, wanted, check):
    assert serversecureboot.secure_boot_checks(state, wanted) == [check]


@WAITING
@pytest.mark.parametrize("state, found", [("on", "on"), ("off", "off"), ("bios", BIOS), ("", NOT_SAID)])
def test_with_nothing_expected_it_is_only_noted(state, found):
    assert serversecureboot.secure_boot_checks(state, None) == [Check("Secure Boot", "", found, "to note")]


@WAITING
@pytest.mark.parametrize("wanted", ["on", "off"])
@pytest.mark.parametrize("state, found", [("bios", BIOS), ("", NOT_SAID)])
def test_a_state_that_cannot_be_read_is_never_a_pass_when_one_is_expected(state, found, wanted):
    """Qiang's Request 31: on a machine started by BIOS, a plain line saying it cannot be read, not a pass."""
    assert serversecureboot.secure_boot_checks(state, wanted) == [Check("Secure Boot", wanted, found, "not ok")]
