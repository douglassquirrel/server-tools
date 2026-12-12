"""Tier 1: server-setup hold's pure parts: reading the server's answer, the set held, our apt file and the script
for the changing call (Miao task 64a; Settled 104; PLAN.md "server-setup", "Phase 2", 2a). The answers are invented,
in the form seen on aws and on the Lima machine on 12 December 2026."""
import os
import shlex

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serverhold

PACKAGES = ["libnvidia-compute-595-server hi ", "linux-modules-nvidia-595-server-open-7.0.0-1021-aws hi ",
            "linux-modules-nvidia-595-server-open-aws hi ", "nvidia-utils-595-server ii ", "nvidia-old-thing un ",
            "xserver-xorg-video-nvidia-595 ii "]
KERNEL = ["linux-image-7.0.0-1021-aws", "Reverse Depends:", "  linux-image-aws",
          " |linux-modules-nvidia-595-server-open-7.0.0-1021-aws", " |linux-modules-7.0.0-1021-aws",
          "linux-image-aws", "Reverse Depends:", "  linux-aws", "  linux-aws", "linux-aws", "Reverse Depends:",
          "linux-headers-7.0.0-1021-aws", "Reverse Depends:", "  linux-headers-aws", "linux-headers-aws",
          "Reverse Depends:", "  linux-aws"]
HELD = ["libnvidia-compute-595-server", "linux-image-aws", "linux-modules-nvidia-595-server-open-7.0.0-1021-aws",
        "linux-modules-nvidia-595-server-open-aws", "some-other-package"]
SET = ["libnvidia-compute-595-server", "linux-aws", "linux-headers-aws", "linux-image-aws",
       "linux-modules-nvidia-595-server-open-7.0.0-1021-aws", "linux-modules-nvidia-595-server-open-aws",
       "nvidia-utils-595-server"]


def answer(next_kernel="7.0.0-1021-aws", packages=tuple(PACKAGES), kernel=tuple(KERNEL), held=tuple(HELD),
           file=None):
    """The hold read's answer, between its marks, as the server prints it."""
    text = f"@@next@@ {next_kernel}\n@@packages@@\n" + "".join(f"{p}\n" for p in packages)
    text += "@@kernel@@\n" + "".join(f"{k}\n" for k in kernel)
    text += "@@held@@\n" + "".join(f"{h}\n" for h in held)
    if file is None:
        return text + "@@file@@ none\n"
    return text + "@@file@@ there\n" + file


# read_hold

def test_reads_each_part_of_the_answer():
    facts = serverhold.read_hold(answer(file="line one\nline two\n"))
    assert facts == {
        "next": "7.0.0-1021-aws",
        "packages": [("libnvidia-compute-595-server", "hi"),
                     ("linux-modules-nvidia-595-server-open-7.0.0-1021-aws", "hi"),
                     ("linux-modules-nvidia-595-server-open-aws", "hi"), ("nvidia-utils-595-server", "ii"),
                     ("nvidia-old-thing", "un"), ("xserver-xorg-video-nvidia-595", "ii")],
        "kernel": ["linux-image-7.0.0-1021-aws", "linux-image-aws", "linux-modules-nvidia-595-server-open-7.0.0-1021-aws",
                   "linux-modules-7.0.0-1021-aws", "linux-image-aws", "linux-aws", "linux-aws", "linux-aws",
                   "linux-headers-7.0.0-1021-aws", "linux-headers-aws", "linux-headers-aws", "linux-aws"],
        "held": HELD,
        "file": "line one\nline two"}


def test_no_file_of_ours_is_none_and_an_empty_one_is_empty_text():
    assert serverhold.read_hold(answer())["file"] is None
    assert serverhold.read_hold(answer(file=""))["file"] == ""


def test_a_next_kernel_not_read_is_empty():
    facts = serverhold.read_hold(answer(next_kernel="", kernel=()))
    assert facts["next"] == "" and facts["kernel"] == []


@pytest.mark.parametrize("bad", ["it's-a-package", "$(reboot)", "Upper-Case", "-starts-with-a-dash", "a b c"])
def test_a_line_that_is_not_a_package_name_is_left_out_of_every_part(bad):
    facts = serverhold.read_hold(answer(packages=[f"{bad} ii "] + PACKAGES, kernel=[f"  {bad}"] + KERNEL,
                                        held=[bad] + HELD))
    names = [n for n, _ in facts["packages"]] + facts["kernel"] + facts["held"]
    assert bad not in names and bad.split()[0] not in names
    assert len(facts["packages"]) == len(PACKAGES) and facts["held"] == HELD


def test_names_with_plus_and_dot_are_package_names():
    facts = serverhold.read_hold(answer(packages=["libstdc++6 ii ", "nvidia-firmware-595-server-595.112.07 hi "]))
    assert facts["packages"] == [("libstdc++6", "ii"), ("nvidia-firmware-595-server-595.112.07", "hi")]


# hold_set

def test_the_set_is_the_installed_nvidia_packages_and_the_kernels_unversioned_pullers_sorted_once_each():
    assert serverhold.hold_set(serverhold.read_hold(answer())) == SET


def test_the_set_leaves_out_nvidia_packages_not_installed_and_those_of_another_name():
    found = serverhold.hold_set(serverhold.read_hold(answer()))
    assert "nvidia-old-thing" not in found and "xserver-xorg-video-nvidia-595" not in found


def test_the_lima_machines_set_is_its_four_kernel_packages():
    kernel = ["linux-image-7.0.0-44-generic", "Reverse Depends:", "  linux-image-virtual",
              " |linux-main-modules-zfs-7.0.0-44-generic", "linux-image-virtual", "Reverse Depends:",
              "  linux-virtual", "linux-headers-7.0.0-44-generic", "Reverse Depends:", "  linux-headers-generic",
              "linux-headers-generic", "Reverse Depends:", "  linux-headers-virtual", "linux-headers-virtual",
              "Reverse Depends:", "  linux-virtual", "linux-virtual", "Reverse Depends:"]
    facts = serverhold.read_hold(answer(next_kernel="7.0.0-44-generic", packages=(), kernel=kernel, held=()))
    assert serverhold.hold_set(facts) == ["linux-headers-generic", "linux-headers-virtual", "linux-image-virtual",
                                          "linux-virtual"]


def test_with_nothing_installed_the_set_is_empty():
    facts = serverhold.read_hold(answer(packages=["nvidia-old-thing un "], kernel=(), held=()))
    assert serverhold.hold_set(facts) == []


# blacklist_text

def test_our_file_is_the_comments_the_five_prefixes_and_each_name_exactly():
    assert serverhold.blacklist_text(["linux-aws", "nvidia-firmware-595-server-595.112.07", "libstdc++6"]) == (
        "// server-tools' server-setup hold: written by hold on, removed by hold off; hold on writes it again.\n"
        "// Keeps unattended-upgrades from the NVIDIA driver and the kernel it was built for.\n"
        "Unattended-Upgrade::Package-Blacklist {\n"
        '    "nvidia-";\n'
        '    "libnvidia-";\n'
        '    "linux-modules-nvidia-";\n'
        '    "linux-image-";\n'
        '    "linux-headers-";\n'
        '    "linux-aws$";\n'
        '    "nvidia-firmware-595-server-595[.]112[.]07$";\n'
        '    "libstdc[+][+]6$";\n'
        "};\n")


def test_the_file_named_is_ours_beside_ubuntus():
    assert serverhold.HOLD_FILE == "/etc/apt/apt.conf.d/52server-tools-hold"


# change_script

def test_on_holds_the_names_then_writes_the_file_by_a_new_name_and_moves_it():
    assert serverhold.change_script("on", ["a", "b"], ["x", "y z"], "/p/f") == (
        "apt-mark hold -- a b >/dev/null && printf '%s\\n' x 'y z' > /p/f.new && mv /p/f.new /p/f\n")


def test_on_with_nothing_to_hold_only_writes_the_file():
    assert serverhold.change_script("on", [], ["x"], "/p/f") == "printf '%s\\n' x > /p/f.new && mv /p/f.new /p/f\n"


def test_on_with_no_file_to_write_only_holds():
    assert serverhold.change_script("on", ["a"], None, "/p/f") == "apt-mark hold -- a >/dev/null\n"


def test_off_unholds_the_names_then_removes_only_our_file():
    assert serverhold.change_script("off", ["a", "b"], True, "/p/our file") == (
        "apt-mark unhold -- a b >/dev/null && rm -f -- '/p/our file'\n")


def test_off_with_no_file_only_unholds_and_with_none_held_only_removes():
    assert serverhold.change_script("off", ["a"], False, "/p/f") == "apt-mark unhold -- a >/dev/null\n"
    assert serverhold.change_script("off", [], True, "/p/f") == "rm -f -- /p/f\n"


def test_every_name_line_and_path_is_quoted_as_data():
    names = ["it's", "$HOME", "a b", "`reboot`"]
    lines = ['say "$x"', "back\\slash", "</script>", "é"]
    script = serverhold.change_script("on", names, lines, "/tmp/our dir/f")
    assert script == ("apt-mark hold -- " + " ".join(shlex.quote(n) for n in names) + " >/dev/null && printf '%s\\n' "
                      + " ".join(shlex.quote(line) for line in lines) + " > '/tmp/our dir/f.new' && mv "
                      "'/tmp/our dir/f.new' '/tmp/our dir/f'\n")


# the read

def test_the_read_asks_for_each_part_and_changes_nothing():
    read = serverhold.READ
    for part in ("@@next@@", "@@packages@@", "@@kernel@@", "@@held@@", "@@file@@", "readlink /boot/vmlinuz",
                 "apt-cache rdepends --installed --recurse", "apt-mark showhold", serverhold.HOLD_FILE):
        assert part in read
    for change in ("apt-mark hold", "apt-mark unhold", "rm ", " > ", "mv ", "tee"):
        assert change not in read
