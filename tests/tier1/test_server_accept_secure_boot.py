"""Tier 1: server-setup accept takes in Secure Boot's state (qiang's Request 31; PLAN.md "server-setup accept: a Secure Boot line"; Settled 227): its
read asks for it after the monthly look, before its own end marker; the facts hold it (`secure_boot`) only when the answer has its line; and the
judgement adds its one check after all the others, beside the state expected, only when the facts hold it."""
import copy

import pytest
from test_server_accept_judge import EXPECTED, FACTS
from test_server_accept_look import LITTLE, LITTLE_FACTS, LOOK

from servertools import serveraccept, serverlook, serversecureboot

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
END = "@@end@@\n"


def judged(expected=None, **changes):
    facts = copy.deepcopy(FACTS)
    facts.update(changes)
    return [tuple(check) for check in serveraccept.judge(facts, EXPECTED if expected is None else expected)]


@WAITING
def test_the_read_asks_for_secure_boot_once_after_the_look_and_before_its_own_end_marker():
    text = serveraccept.READ
    assert serversecureboot.READ and text.count(serversecureboot.READ) == 1
    assert text.index(serverlook.READ) < text.index(serversecureboot.READ) < text.index("echo @@end@@")
    assert text.rstrip().endswith("echo @@end@@")


@WAITING
@pytest.mark.parametrize("said, state", [("uefi 1", "on"), ("uefi 0", "off"), ("bios", "bios"), ("uefi", "")])
def test_the_facts_hold_the_state_when_its_line_is_there(said, state):
    assert serveraccept.read_accept(LITTLE + f"@@secureboot@@ {said}\n" + END) == {**LITTLE_FACTS, "secure_boot": state}


@WAITING
def test_the_facts_hold_it_beside_the_look():
    facts = serveraccept.read_accept(LITTLE + LOOK + "@@secureboot@@ uefi 1\n" + END)
    assert (facts["secure_boot"], facts["look"]) == ("on", serverlook.read_look(LOOK))


def test_the_facts_have_no_state_when_the_answer_has_no_line():
    assert "secure_boot" not in serveraccept.read_accept(LITTLE + END)


def test_the_judgement_is_as_before_when_the_facts_hold_no_state():
    """An older read's answer: no line, whatever is expected."""
    assert judged({**EXPECTED, "secure_boot": "on"}) == judged()
    assert [c[0] for c in judged()][-2:] == ["the network links", "the radios"]


@WAITING
@pytest.mark.parametrize("state, wanted, last", [
    ("on", "on", ("Secure Boot", "on", "on", "ok")),
    ("off", "on", ("Secure Boot", "on", "off", "not ok")),
    ("bios", "on", ("Secure Boot", "on", "cannot be read: this machine was started by BIOS, not UEFI", "not ok")),
    ("on", None, ("Secure Boot", "", "on", "to note")),
    ("bios", None, ("Secure Boot", "", "cannot be read: this machine was started by BIOS, not UEFI", "to note"))])
def test_its_check_comes_last_beside_the_state_expected(state, wanted, last):
    expected = dict(EXPECTED) if wanted is None else {**EXPECTED, "secure_boot": wanted}
    plain = judged(expected)
    assert judged(expected, secure_boot=state) == [*plain, last]


@WAITING
def test_it_comes_after_the_looks_checks():
    look = serverlook.read_look(LOOK)
    with_look = judged(look=look)
    assert judged(look=look, secure_boot="off") == [*with_look, ("Secure Boot", "", "off", "to note")]
