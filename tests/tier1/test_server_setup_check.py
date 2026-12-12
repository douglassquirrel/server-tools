"""Tier 1: server-setup check's pure parts: reading the server's answer and judging it, and the commands it sends
(Miao tasks 61 and 62; Settled 93, 102; PLAN.md "server-setup", "Phase 1, read only"). The answers are invented, in
the form seen on aws on 12 December 2026."""
import os

import pytest

from servertools import serversetup

CARD = "NVIDIA RTX PRO 6000 Blackwell Server Edition, 97887 MiB, 595.112.07, 600.00 W"
HELD = ["libnvidia-cfg1-595-server hi ", "libnvidia-compute-595-server hi ", "nvidia-utils-595-server hi ",
        "libnvidia-encode1 un "]
NEXT = ("7.0.0-1021-aws", "595.112.07", "595.112.07")   # the kernel booted next, its module's version, the running one
NEXT_OK = ("ok", "the next kernel, 7.0.0-1021-aws, has the NVIDIA module 595.112.07, as running")


def answer(smi=CARD, smi_code=0, licence="Dual MIT/GPL", packages=tuple(HELD), kernel=NEXT, reboot=()):
    """The check command's answer, between its marks, as the server prints it."""
    return (f"@@smi@@ {smi_code}\n{smi}\n@@licence@@\n{licence}\n@@packages@@\n" + "".join(f"{p}\n" for p in packages)
            + "@@kernel@@\n" + "".join(f"{k}\n" for k in kernel)
            + "@@reboot@@\n" + "".join(f"{r}\n" for r in reboot))


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 62)")
def test_reads_each_part_of_the_answer():
    facts = serversetup.read_check(answer(reboot=("dbus", "libc6", "dbus")))
    assert facts == {"smi_code": 0, "smi": CARD, "licence": "Dual MIT/GPL",
                     "packages": [("libnvidia-cfg1-595-server", "hi"), ("libnvidia-compute-595-server", "hi"),
                                  ("nvidia-utils-595-server", "hi"), ("libnvidia-encode1", "un")],
                     "kernel": {"next": "7.0.0-1021-aws", "module": "595.112.07", "running": "595.112.07"},
                     "reboot": ["dbus", "libc6"]}


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 62)")
def test_reads_an_answer_with_empty_parts():
    facts = serversetup.read_check(answer(smi="", smi_code=9, licence="", packages=(), kernel=("", "", "")))
    assert facts == {"smi_code": 9, "smi": "", "licence": "", "packages": [],
                     "kernel": {"next": "", "module": "", "running": ""}, "reboot": []}


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 62)")
def test_an_answer_with_no_kernel_part_reads_it_as_empty():
    text = answer().replace("@@kernel@@\n7.0.0-1021-aws\n595.112.07\n595.112.07\n", "")
    assert serversetup.read_check(text)["kernel"] == {"next": "", "module": "", "running": ""}


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 62)")
def test_a_whole_answer_passes_every_check():
    assert serversetup.judge(serversetup.read_check(answer())) == [
        ("ok", "the card answers: NVIDIA RTX PRO 6000 Blackwell Server Edition, 97887 MiB, driver 595.112.07"),
        ("ok", "the open kernel module (Dual MIT/GPL)"),
        ("ok", "all 3 installed NVIDIA packages are held"),
        NEXT_OK]


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 62)")
def test_with_card_the_name_is_checked_after_the_card_answers():
    judged = serversetup.judge(serversetup.read_check(answer()), card="RTX PRO 6000")
    assert judged[1] == ("ok", "the card's name has RTX PRO 6000")
    assert len(judged) == 5


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 62)")
def test_a_next_kernel_whose_module_is_another_version_fails():
    judged = serversetup.judge(serversetup.read_check(answer(kernel=("7.0.0-1022-aws", "580.95.05", "595.112.07"))))
    assert judged[3] == ("FAIL", ("the next kernel, 7.0.0-1022-aws, has the NVIDIA module 580.95.05, not 595.112.07 as "
                                 "running: a reboot would leave the card without its driver"))


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 62)")
def test_a_next_kernel_with_no_module_fails():
    judged = serversetup.judge(serversetup.read_check(answer(kernel=("7.0.0-1022-aws", "", "595.112.07"))))
    assert judged[3] == ("FAIL", ("the next kernel, 7.0.0-1022-aws, has no NVIDIA module: a reboot would leave the card "
                                 "without its driver"))


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 62)")
def test_a_next_kernel_that_cannot_be_read_fails():
    judged = serversetup.judge(serversetup.read_check(answer(kernel=("", "", "595.112.07"))))
    assert judged[3] == ("FAIL", "the kernel the server boots next cannot be read")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 62)")
def test_a_running_driver_whose_version_cannot_be_read_fails_the_kernel_line():
    judged = serversetup.judge(serversetup.read_check(answer(kernel=("7.0.0-1021-aws", "595.112.07", ""))))
    assert judged[3] == ("FAIL", ("the next kernel, 7.0.0-1021-aws, has the NVIDIA module 595.112.07, but the running "
                                 "driver's version cannot be read"))


def test_a_card_of_another_name_fails_the_name_check():
    judged = serversetup.judge(serversetup.read_check(answer()), card="H100")
    assert judged[1] == ("FAIL", "the card's name is NVIDIA RTX PRO 6000 Blackwell Server Edition, without H100")


def test_a_card_that_does_not_answer_fails_with_what_nvidia_smi_said():
    facts = serversetup.read_check(answer(smi="No devices were found", smi_code=6))
    judged = serversetup.judge(facts, card="RTX PRO 6000")
    assert judged[0] == ("FAIL", "the card does not answer: No devices were found (nvidia-smi exit 6)")
    assert judged[1] == ("FAIL", "the card's name cannot be read, as the card does not answer")


def test_no_devices_found_fails_even_with_exit_0():
    judged = serversetup.judge(serversetup.read_check(answer(smi="No devices were found", smi_code=0)))
    assert judged[0] == ("FAIL", "the card does not answer: No devices were found (nvidia-smi exit 0)")


def test_nvidia_smi_saying_nothing_fails_saying_so():
    judged = serversetup.judge(serversetup.read_check(answer(smi="", smi_code=127)))
    assert judged[0] == ("FAIL", "the card does not answer: nvidia-smi said nothing (nvidia-smi exit 127)")


def test_the_closed_module_fails_naming_its_licence():
    judged = serversetup.judge(serversetup.read_check(answer(licence="NVIDIA")))
    assert judged[1] == ("FAIL", "not the open kernel module: its licence is NVIDIA")


def test_no_module_licence_fails_saying_it_cannot_be_read():
    judged = serversetup.judge(serversetup.read_check(answer(licence="")))
    assert judged[1] == ("FAIL", "not the open kernel module: its licence cannot be read")


def test_installed_packages_not_held_fail_naming_each():
    packages = HELD + ["nvidia-kernel-common-595-server ii ", "linux-modules-nvidia-595-server-open-aws ii "]
    judged = serversetup.judge(serversetup.read_check(answer(packages=packages)))
    assert judged[2] == ("FAIL", ("2 installed NVIDIA packages are not held: nvidia-kernel-common-595-server, "
                                  "linux-modules-nvidia-595-server-open-aws"))


def test_one_package_not_held_is_said_in_the_singular():
    judged = serversetup.judge(serversetup.read_check(answer(packages=HELD + ["nvidia-utils ii "])))
    assert judged[2] == ("FAIL", "1 installed NVIDIA package is not held: nvidia-utils")


def test_no_nvidia_package_installed_fails():
    judged = serversetup.judge(serversetup.read_check(answer(packages=["libnvidia-encode1 un "])))
    assert judged[2] == ("FAIL", "no NVIDIA package is installed")


def test_a_package_held_but_not_installed_does_not_count():
    judged = serversetup.judge(serversetup.read_check(answer(packages=HELD + ["nvidia-old hn "])))
    assert judged[2] == ("ok", "all 3 installed NVIDIA packages are held")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 62)")
def test_a_reboot_wanted_is_a_note_after_the_checks():
    judged = serversetup.judge(serversetup.read_check(answer(reboot=("dbus", "linux-image-7.0.0-1021-aws", "dbus"))))
    assert judged[-1] == ("note", "a reboot is wanted, for dbus, linux-image-7.0.0-1021-aws")
    assert len(judged) == 5


@pytest.mark.parametrize("verb", ["inspect", "check", "baseline"])
def test_no_command_writes_on_the_server(verb):
    command = serversetup.COMMANDS[verb]
    for word in ("rm ", "mkdir", "tee ", "apt-get", "apt install", "apt-mark hold", "mv ", "cp ", "chmod", "touch "):
        assert word not in command, f"{verb}'s command has {word!r}"
    stripped = command.replace("2>&1", "").replace("2>/dev/null", "").replace(">/dev/null", "")
    assert ">" not in stripped, f"{verb}'s command sends output to a file"
