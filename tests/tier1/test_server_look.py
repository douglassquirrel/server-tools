"""Tier 1: the box's monthly look (qiang's Request 19, part 2; PLAN.md open question 114): what is read, the facts it gives and the check lines they
make, ok, not ok or to note. Facts from `smartctl -j` and `nvidia-smi` are invented here."""
import json
import os
import subprocess
from pathlib import Path

import pytest

from servertools import serverlook
from servertools.serverreport import Check


def smart(wear=12, temperature=38, name="nvme0n1"):
    """What the disk's part of the answer holds: smartctl's JSON, reduced to what the look reads."""
    log = {"percentage_used": wear, "temperature": temperature}
    return f"@@lookdisk@@ {name}\n" + json.dumps({"nvme_smart_health_information_log": log, "temperature": {"current": temperature}}) + "\n"


def answer(source="/dev/nvme1n1p1", used="41%", fstype="overlay", card="43, 0, 0, 0", xid=0, disks=None, end=True):
    """An answer to serverlook.READ inside the longer text of another command's."""
    lines = ["@@cpu@@ some cpu", "@@look@@", f"@@lookwork@@ {source}", f"@@lookfull@@ {used}", f"@@lookroot@@ {fstype}",
             "@@lookcard@@", *([card] if card else []), f"@@lookxid@@ {xid}"]   # a card that does not answer prints no line at all
    text = "\n".join(lines) + "\n" + (smart() if disks is None else "".join(disks))
    return text + ("@@look_end@@\n" if end else "") + "@@other@@\nsomething else\n"


def checks(**more):
    return serverlook.look_checks(serverlook.read_look(answer(**more)))


def test_the_read_asks_for_each_thing_and_ends_with_its_own_marker():
    for word in ("@@look@@", "findmnt", "/data/work", "df -P", "@@lookroot@@", "nvidia-smi", "ecc.errors.uncorrected.aggregate.total",
                 "retired_pages.pending", "temperature.gpu", "NVRM: Xid", "smartctl -j -A", "@@look_end@@"):
        assert word in serverlook.READ


def test_the_read_only_reads():
    for word in ("apt", "install", "mkdir", "rm ", "tee", "modprobe", "systemctl", "mount ", "> /", ">>"):
        assert word not in serverlook.READ.replace("2>/dev/null", "").replace(">/dev/null 2>&1", "")


def test_the_answer_is_read_into_facts():
    assert serverlook.read_look(answer()) == {
        "work": {"source": "/dev/nvme1n1p1", "used": 41}, "root": "overlay",
        "card": {"temperature": 43, "uncorrected": 0, "corrected": 0, "pending": 0, "xid": 0},
        "disks": [{"name": "nvme0n1", "wear": 12, "temperature": 38}]}


def test_an_answer_cut_short_is_no_facts():
    assert serverlook.read_look(answer(end=False)) is None
    assert serverlook.read_look("") is None


def test_what_cannot_be_read_is_none_or_empty_in_the_facts():
    facts = serverlook.read_look(answer(source="", used="", fstype="", card="", disks=["@@lookdisk@@ sda\n"]))
    assert facts == {"work": {"source": "", "used": None}, "root": "",
                     "card": {"temperature": None, "uncorrected": None, "corrected": None, "pending": None, "xid": 0},
                     "disks": [{"name": "sda", "wear": None, "temperature": None}]}


def test_the_card_answers_not_available_as_none():
    facts = serverlook.read_look(answer(card="38, [N/A], [N/A], [N/A]"))
    assert facts["card"] == {"temperature": 38, "uncorrected": None, "corrected": None, "pending": None, "xid": 0}


def test_a_good_box_makes_all_ok_lines_in_this_order():
    assert checks() == [
        Check("/data/work a disk of its own", "yes", "yes: on /dev/nvme1n1p1", "ok"),
        Check("room on /data/work", "under 90% used", "41% used", "ok"),
        Check("the system disk", "read-only", "read-only: changes go to memory (overlay)", "ok"),
        Check("the card's errors", "none", "none: no Xid in the kernel's log, no memory errors", "ok"),
        Check("the card's temperature at rest", "under 70 °C", "43 °C", "ok"),
        Check("wear of nvme0n1", "under 80% used", "12% used", "ok"),
        Check("temperature of nvme0n1", "under 70 °C", "38 °C", "ok")]


def test_no_disk_mounted_at_the_work_folder_is_not_ok_and_says_what_it_costs():
    assert checks(source="")[0] == Check("/data/work a disk of its own", "yes",
                                         "no: nothing is mounted there, so what is written is lost at the next restart", "not ok")


@pytest.mark.parametrize("used, verdict", [("89%", "ok"), ("90%", "not ok"), ("100%", "not ok")])
def test_the_work_disk_is_not_ok_from_90_per_cent_full(used, verdict):
    assert checks(used=used)[1] == Check("room on /data/work", "under 90% used", f"{used.rstrip('%')}% used", verdict)


def test_room_not_read_is_to_note():
    assert checks(used="")[1] == Check("room on /data/work", "under 90% used", "not known: it could not be read", "to note")


def test_a_system_disk_that_can_be_written_is_to_note_with_its_kind():
    assert checks(fstype="ext4")[2] == Check("the system disk", "read-only", "can be written (ext4)", "to note")


def test_a_system_disk_not_read_is_to_note():
    assert checks(fstype="")[2] == Check("the system disk", "read-only", "not known: it could not be read", "to note")


def test_xid_lines_in_the_kernels_log_make_the_card_not_ok_and_are_counted():
    assert checks(xid=3)[3] == Check("the card's errors", "none", "3 Xid in the kernel's log", "not ok")


def test_memory_errors_and_pages_to_retire_are_named_each_and_are_not_ok():
    assert checks(card="43, 2, 5, 1")[3] == Check(
        "the card's errors", "none", "2 uncorrected memory errors; 1 page waiting to be retired", "not ok")


def test_corrected_memory_errors_alone_are_to_note():
    assert checks(card="43, 0, 4, 0")[3] == Check("the card's errors", "none", "4 corrected memory errors", "to note")


def test_memory_errors_not_reported_by_the_card_are_said_and_to_note():
    assert checks(card="43, [N/A], [N/A], [N/A]")[3] == Check(
        "the card's errors", "none", "none in the kernel's log; the card does not report memory errors", "to note")


@pytest.mark.parametrize("card, found, verdict", [("69, 0, 0, 0", "69 °C", "ok"), ("70, 0, 0, 0", "70 °C", "not ok"),
                                                  ("", "not known: it could not be read", "to note")])
def test_the_cards_temperature(card, found, verdict):
    assert checks(card=card)[4] == Check("the card's temperature at rest", "under 70 °C", found, verdict)


@pytest.mark.parametrize("wear, found, verdict", [(79, "79% used", "ok"), (80, "80% used", "not ok"), (None, "not known: it could not be read", "to note")])
def test_a_disks_wear(wear, found, verdict):
    assert checks(disks=[smart(wear=wear if wear is not None else "")])[5] == Check("wear of nvme0n1", "under 80% used", found, verdict)


@pytest.mark.parametrize("temperature, found, verdict", [(69, "69 °C", "ok"), (70, "70 °C", "not ok"), (None, "not known: it could not be read", "to note")])
def test_a_disks_temperature(temperature, found, verdict):
    assert checks(disks=[smart(temperature=temperature if temperature is not None else "")])[6] == Check(
        "temperature of nvme0n1", "under 70 °C", found, verdict)


def test_each_disk_has_its_own_two_lines_in_the_order_read():
    lines = checks(disks=[smart(name="nvme0n1"), smart(wear=85, name="nvme1n1")])
    assert [(check.looked, check.verdict) for check in lines[5:]] == [
        ("wear of nvme0n1", "ok"), ("temperature of nvme0n1", "ok"), ("wear of nvme1n1", "not ok"), ("temperature of nvme1n1", "ok")]


def test_a_box_with_no_disk_answered_has_only_the_first_five_lines():
    assert len(checks(disks=[])) == 5


# a card that does not answer, and a count that could not be read (gardener's Request 03)

LOOK_STUBS = str(Path(__file__).resolve().parent.parent / "stubs" / "look")
NOT_READ = "not known: the kernel's log could not be read"


def looked(monkeypatch, log="", card=""):
    """The facts of the real script, run here with a stand-in journalctl and nvidia-smi that print LOG and CARD."""
    env = {**os.environ, "PATH": LOOK_STUBS + os.pathsep + os.environ["PATH"], "LOOK_TEST_LOG": log, "LOOK_TEST_CARD": card}
    done = subprocess.run(["sh", "-c", serverlook.READ], env=env, capture_output=True, text=True, check=False)
    return serverlook.read_look(done.stdout)["card"]


def test_the_error_count_is_not_taken_for_the_answer_of_a_card_that_gives_none():
    card = serverlook.read_look(answer(card="", xid=7))["card"]
    assert card == {"temperature": None, "uncorrected": None, "corrected": None, "pending": None, "xid": 7}
    assert checks(card="", xid=7)[3] == Check("the card's errors", "none", "7 Xid in the kernel's log", "not ok")


def test_the_real_script_with_a_card_that_does_not_answer_gives_its_error_count(monkeypatch):
    log = "Dec 24 21:00:00 box kernel: Linux version 7\nDec 24 21:00:01 box kernel: NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus.\n"
    assert looked(monkeypatch, log=log) == {"temperature": None, "uncorrected": None, "corrected": None, "pending": None, "xid": 1}


def test_the_real_script_with_a_healthy_card_and_log(monkeypatch):
    log = "Dec 24 21:00:00 box kernel: Linux version 7\n"
    assert looked(monkeypatch, log=log, card="43, 0, 0, 0\n") == {"temperature": 43, "uncorrected": 0, "corrected": 0, "pending": 0, "xid": 0}


@pytest.mark.parametrize("log", ["", "-- No entries --\n"])
def test_the_real_script_where_the_kernels_log_may_not_be_read_gives_no_count(monkeypatch, log):
    assert looked(monkeypatch, log=log, card="43, 0, 0, 0\n")["xid"] is None


@pytest.mark.parametrize("xid", ["", "many"])
def test_a_count_that_is_missing_or_unreadable_is_not_known(xid):
    assert serverlook.read_look(answer(xid=xid))["card"]["xid"] is None


@pytest.mark.parametrize("card, more", [("43, 0, 0, 0", "; no memory errors"), ("43, 0, 4, 0", "; 4 corrected memory errors"),
                                        ("43, [N/A], [N/A], [N/A]", "; the card does not report memory errors")])
def test_a_count_not_known_is_to_note_with_what_the_card_says(card, more):
    assert checks(card=card, xid="")[3] == Check("the card's errors", "none", NOT_READ + more, "to note")


def test_a_count_not_known_does_not_hide_other_errors():
    assert checks(card="43, 2, 0, 0", xid="")[3] == Check(
        "the card's errors", "none", "2 uncorrected memory errors; the kernel's log could not be read", "not ok")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize(("fstype", "found", "verdict"), [
    ("overlay ro,relatime", "read-only: changes go to memory (overlay)", "ok"),
    ("overlay rw,relatime", "read-only: changes go to memory (overlay), but the real disk below it can be written: restart the machine (sudo reboot)", "not ok"),
    ("overlay", "read-only: changes go to memory (overlay), but whether the real disk below it is read-only cannot be told: restart the machine (sudo reboot)", "not ok"),
    ("ext4", "can be written (ext4)", "to note")])
def test_the_real_disk_under_the_layer_is_looked_at_too(fstype, found, verdict):
    """gardener's Request 143: a read-only off may have left it open for writing."""
    assert "$(findmnt -n -o OPTIONS -M /run/rootfsbase 2>/dev/null)" in serverlook.READ
    assert Check("the system disk", "read-only", found, verdict) in checks(fstype=fstype)
