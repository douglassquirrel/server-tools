"""Tier 1: the file of expected values server-setup accept compares a machine with (--expect FILE; qiang's Request 02; Settled 147; PLAN.md
"server-setup accept"). KEY=VALUE lines, as card.conf's. The values here are invented."""
import pytest

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")

WHOLE = """\
# Example box, from its build sheet
PROCESSOR=Example 9000X
RELEASE=26.04
DRIVER=595
CUDA=13.2

CARD=Example RTX 9 Workstation Edition
CARD_MEMORY=95G
CARD_POWER=600W
MEMORY=250G
MODULES=4x64G
DISK=2T Example SSD 9
DISK=4T Example SSD 9
DISK_HOURS=50
"""


def read_expected(text):
    from servertools import serverexpect
    return serverexpect.read_expected(text)


def refusal(text):
    from servertools import serverexpect
    with pytest.raises(serverexpect.ExpectError) as caught:
        serverexpect.read_expected(text)
    return str(caught.value)


def test_every_key():
    assert read_expected(WHOLE) == {
        "processor": "Example 9000X", "release": "26.04", "driver": "595", "cuda": (13, 2),
        "card": "Example RTX 9 Workstation Edition", "card_memory": 95, "card_power": 600, "memory": 250, "modules": (4, 64),
        "disks": [(2.0, "Example SSD 9"), (4.0, "Example SSD 9")], "disk_hours": 50}


def test_a_key_left_out_is_not_there_and_no_disks_are_an_empty_list():
    assert read_expected("# nothing yet\n\n") == {"disks": []}


def test_spaces_around_the_key_and_the_value_do_not_count():
    assert read_expected("  MEMORY =  250G \n DISK = 1.8T  Example SSD  \n") == {"memory": 250, "disks": [(1.8, "Example SSD")]}


@pytest.mark.parametrize("line, words", [
    pytest.param("COLOUR=red", ("unknown key 'COLOUR': it knows PROCESSOR, RELEASE, SECURE_BOOT, DRIVER, CUDA, CARD, CARD_MEMORY, CARD_POWER, "
                                "MEMORY, MODULES, DISK and DISK_HOURS"), marks=WAITING),
    pytest.param("SECURE_BOOT=yes", "SECURE_BOOT: 'yes' is not on or off", marks=WAITING),
    pytest.param("SECURE_BOOT=ON", "SECURE_BOOT: 'ON' is not on or off", marks=WAITING),
    ("MEMORY", "'MEMORY' is not KEY=VALUE"),
    ("PROCESSOR=", "PROCESSOR has no value"),
    ("MEMORY=250", "MEMORY: '250' is not a size such as 250G"),
    ("MEMORY=lots", "MEMORY: 'lots' is not a size such as 250G"),
    ("CARD_MEMORY=95T", "CARD_MEMORY: '95T' is not a size such as 250G"),
    ("CARD_POWER=600", "CARD_POWER: '600' is not a power such as 600W"),
    ("MODULES=256G", "MODULES: '256G' is not a number of modules and their size such as 4x64G"),
    ("CUDA=13", "CUDA: '13' is not a version such as 13.2"),
    ("DISK=2T", "DISK: '2T' is not a size and a model such as 2T Example SSD"),
    ("DISK=Example SSD", "DISK: 'Example SSD' is not a size and a model such as 2T Example SSD"),
    ("DISK_HOURS=few", "DISK_HOURS: 'few' is not a number of hours such as 50")])
def test_a_wrong_line_is_named_by_its_number(line, words):
    assert refusal(f"# a comment\n\n{line}\n") == f"line 3: {words}"


@WAITING
@pytest.mark.parametrize("state", ["on", "off"])
def test_secure_boot_is_expected_on_or_off(state):
    """Qiang's Request 31: the state accept compares the machine's Secure Boot with."""
    assert read_expected(f"RELEASE=26.04\nSECURE_BOOT={state}\n") == {"release": "26.04", "secure_boot": state, "disks": []}


def test_a_key_given_twice_is_refused_but_for_disk():
    assert refusal("MEMORY=250G\nMEMORY=128G\n") == "line 2: MEMORY is there twice"


def test_the_texts_are_taken_as_they_are():
    """A driver's whole version, and quotes and equals signs in a name, are text like any other."""
    assert read_expected("DRIVER=595.112.07\nCARD=Example's \"RTX\" 9 = new\n") == {
        "driver": "595.112.07", "card": "Example's \"RTX\" 9 = new", "disks": []}


def test_a_wrong_value_is_said_between_plain_quotes_whatever_is_in_it():
    assert refusal("MEMORY=it's\n") == "line 1: MEMORY: 'it's' is not a size such as 250G"
