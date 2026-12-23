"""Tier 1: what `server-setup update --here --packages FOLDER` works out, before it changes anything, of the machine as the upgrade would leave it
(qiang's Request 30; Settled 226; PLAN.md, "Packages from a drive"): the driver's version, the kernel booted next, and that kernel's NVIDIA
module. Pure functions over the read's answer: the changes of a full upgrade simulated with the hold let go, and what each modules package it
would install says it needs. The packages and versions are invented, in the form Ubuntu's have."""
import pytest

from servertools import serverupdatehere as here

ARCHIVE = "Ubuntu:26.04/resolute-updates [amd64]"
KERNEL_21, KERNEL_24 = "7.0.0-1021-aws", "7.0.0-1024-aws"
MODULES_24 = f"linux-modules-nvidia-595-server-open-{KERNEL_24}"
MODULES_21 = f"linux-modules-nvidia-595-server-open-{KERNEL_21}"
HEADLESS = "nvidia-headless-no-dkms-595-server-open"
OLD, NEW = "595.58.03", "595.112.07"


def inst(name, new, old=None):
    return ("Inst", name, old or "", new)


def needs_of(version, kernel=KERNEL_24):
    return f"linux-image-{kernel} | linux-image-unsigned-{kernel}, nvidia-kernel-common-595-server (>= {version})"


NEW_KERNEL = [inst(f"linux-image-{KERNEL_24}", "7.0.0-1024.25"), inst(MODULES_24, "7.0.0-1024.25"),
              inst("linux-image-aws", "7.0.0-1024.25", "7.0.0-1021.21")]
DRIVER_UP = [inst(HEADLESS, f"{NEW}-0ubuntu0.26.04.1", f"{OLD}-0ubuntu2"),
             inst("nvidia-utils-595-server", f"{NEW}-0ubuntu0.26.04.1", f"{OLD}-0ubuntu2")]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_reads_the_changes_and_what_each_modules_package_needs():
    text = ("@@index@@ ignored\n@@after@@\n"
            f"Inst libc6 [2.43-2] (2.43-3 {ARCHIVE})\nInst {MODULES_24} (7.0.0-1024.25 {ARCHIVE})\nRemv old-thing [1.0-1]\n"
            f"@@aftermodules@@\n{MODULES_24} {needs_of(NEW)}\n@@afterend@@\n@@boot@@ x\n@@sim@@\nInst never-read [1] (2 {ARCHIVE})\n")
    assert here.read_after(text) == (
        [("Inst", "libc6", "2.43-2", "2.43-3"), ("Inst", MODULES_24, "", "7.0.0-1024.25"), ("Remv", "old-thing", "1.0-1", "")],
        {MODULES_24: needs_of(NEW)})


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_upgrade_that_changes_nothing_is_read_as_empty_not_as_missing():
    assert here.read_after("@@after@@\n@@aftermodules@@\n@@afterend@@\n@@boot@@ x\n") == ([], {})


@pytest.mark.parametrize("text", ["", "@@boot@@ x\n@@sim@@\n", "@@after@@\nInst libc6 [1] (2 x)\n", "@@after@@\n@@aftermodules@@\n",
                                  "@@aftermodules@@\n@@afterend@@\n"])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_answer_without_the_whole_part_is_none(text):
    assert here.read_after(text) is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_modules_package_whose_needs_apt_did_not_say_is_kept_with_nothing():
    assert here.read_after(f"@@after@@\n@@aftermodules@@\n{MODULES_24} \n@@afterend@@\n")[1] == {MODULES_24: ""}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_new_kernel_with_modules_of_the_drivers_version():
    assert here.foretell(NEW, NEW, KERNEL_21, NEW_KERNEL, {MODULES_24: needs_of(NEW)}) == (KERNEL_24, NEW, NEW, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_driver_and_a_new_kernel_together():
    assert here.foretell(OLD, OLD, KERNEL_21, NEW_KERNEL + DRIVER_UP, {MODULES_24: needs_of(NEW)}) == (KERNEL_24, NEW, NEW, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_new_kernel_with_no_modules_package_has_no_module():
    changes = [change for change in NEW_KERNEL if change[1] != MODULES_24]
    assert here.foretell(NEW, NEW, KERNEL_21, changes, {}) == (KERNEL_24, "", NEW, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_new_kernel_whose_modules_are_of_another_version():
    assert here.foretell(NEW, NEW, KERNEL_21, NEW_KERNEL, {MODULES_24: needs_of("595.130.02")}) == (KERNEL_24, "595.130.02", NEW, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_driver_alone_leaves_the_kernel_with_the_module_it_has():
    assert here.foretell(OLD, OLD, KERNEL_21, DRIVER_UP, {}) == (KERNEL_21, OLD, NEW, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_same_kernels_modules_built_again_for_the_new_driver():
    changes = DRIVER_UP + [inst(MODULES_21, "7.0.0-1021.21+1", "7.0.0-1021.21")]
    assert here.foretell(OLD, OLD, KERNEL_21, changes, {MODULES_21: needs_of(NEW, KERNEL_21)}) == (KERNEL_21, NEW, NEW, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nothing_of_the_kernel_or_the_driver_changes():
    assert here.foretell(NEW, NEW, KERNEL_21, [inst("libc6", "2.43-3", "2.43-2")], {}) == (KERNEL_21, NEW, NEW, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_newest_kernel_is_the_one_booted_next_by_number_not_by_letters():
    changes = [inst("linux-image-7.0.0-999-aws", "7.0.0-999.1"), inst(f"linux-image-{KERNEL_24}", "7.0.0-1024.25"),
               inst(MODULES_24, "7.0.0-1024.25")]
    assert here.foretell(NEW, NEW, "7.0.0-998-aws", changes, {MODULES_24: needs_of(NEW)})[0] == KERNEL_24


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_kernel_image_only_upgraded_is_no_new_kernel():
    changes = [inst(f"linux-image-{KERNEL_21}", "7.0.0-1021.21+1", "7.0.0-1021.21")]
    assert here.foretell(NEW, NEW, KERNEL_21, changes, {}) == (KERNEL_21, NEW, NEW, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_unsigned_image_is_a_kernel_too():
    changes = [inst(f"linux-image-unsigned-{KERNEL_24}", "7.0.0-1024.25"), inst(MODULES_24, "7.0.0-1024.25")]
    assert here.foretell(NEW, NEW, KERNEL_21, changes, {MODULES_24: needs_of(NEW)}) == (KERNEL_24, NEW, NEW, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_older_form_of_needs_with_both_bounds():
    needs = f"linux-image-{KERNEL_24}, nvidia-kernel-common-595-server (<= {OLD}-1), nvidia-kernel-common-595-server (>= {OLD})"
    assert here.foretell(OLD, OLD, KERNEL_21, NEW_KERNEL, {MODULES_24: needs})[1] == OLD


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("needs", ["", f"linux-image-{KERNEL_24}", "nvidia-kernel-common-595-server", "nvidia-kernel-common-595-server (>= soon)"])
def test_needs_that_name_no_version_cannot_be_told(needs):
    assert here.foretell(NEW, NEW, KERNEL_21, NEW_KERNEL, {MODULES_24: needs}) == (KERNEL_24, None, NEW, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_modules_of_the_kernel_booted_next_removed():
    changes = [("Remv", MODULES_21, "7.0.0-1021.21", "")]
    assert here.foretell(NEW, NEW, KERNEL_21, changes, {}) == (KERNEL_21, "", NEW, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_modules_of_two_branches_for_one_kernel_the_drivers_is_taken():
    other = f"linux-modules-nvidia-580-server-open-{KERNEL_24}"
    changes = NEW_KERNEL + [inst(other, "7.0.0-1024.25")]
    needs = {other: "nvidia-kernel-common-580-server (>= 580.95.05)", MODULES_24: needs_of(NEW)}
    assert here.foretell(NEW, NEW, KERNEL_21, changes, needs) == (KERNEL_24, NEW, NEW, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_driver_removed_and_none_put_in_its_place():
    changes = [("Remv", HEADLESS, f"{NEW}-0ubuntu0.26.04.1", "")]
    assert here.foretell(NEW, NEW, KERNEL_21, changes, {}) == (KERNEL_21, NEW, "", HEADLESS)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_branch_removed_for_another_is_the_new_drivers_version():
    changes = [("Remv", HEADLESS, f"{NEW}-0ubuntu0.26.04.1", ""), inst("nvidia-headless-no-dkms-600-server-open", "600.10.01-0ubuntu1")]
    assert here.foretell(NEW, NEW, KERNEL_21, changes, {})[2:] == ("600.10.01", None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_no_driver_installed_there_is_none_afterwards_either():
    assert here.foretell("", "", KERNEL_21, NEW_KERNEL, {MODULES_24: needs_of(NEW)}) == (KERNEL_24, NEW, "", None)
