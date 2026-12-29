"""Tier 2: packages that dpkg has not set up whole are said by whatever installs on a server or says that nothing is to be installed: first-boot, driver install and check, as update does (gardener's Request 116, point 5).
The case: an upgrade whose last step failed, the boot image say, leaves nothing for apt to change; a restart then goes into a new kernel that has none."""
import subprocess

import pytest
from conftest import STUBS
from test_server_driver import FRESH, HOLD_ON, answers, dialog, driver, read_answer  # noqa: F401
from test_server_driver import said as said_on_gex
from test_server_first_boot import done, facts, first_boot
from test_server_setup import END, WHOLE, setup

from servertools import (
    serverdriver,
    serverfacts,
    serverfirstboot,
    servers,
    serverunwhole,
)

UNWHOLE = "@@unwhole@@\niF  initramfs-tools\niU  linux-image-7.0.0-1024-generic\n"
NAMES = "2 packages are not set up whole (initramfs-tools, linux-image-7.0.0-1024-generic): an upgrade or an install before this one failed or was cut off. Do not restart this machine: "
CONFIGURE = "sudo dpkg --configure -a (if it says that a package is missing: sudo apt-get -f install, then the same again)"
FIRST_BOOT_ON = NAMES + CONFIGURE + ", then run first-boot again"
DRIVER_ON = NAMES + CONFIGURE + ", then run driver install again"
UTILITIES = "nvidia-utils-595-server ii "
MODULES = "linux-modules-nvidia-595-server-open-aws ii "
DRIVER_ALONE = "nvidia-headless-no-dkms-595-server-open ii "


def beside(answer):
    """The answer of first-boot's read with these packages in it."""
    return answer.replace("@@upgrades@@", UNWHOLE + "@@upgrades@@")


# first-boot

@pytest.mark.parametrize("answer", [done(reboot="yes"), facts()])
@pytest.mark.parametrize("more", [(), ("--dry-run",)])
def test_first_boot_does_not_say_that_nothing_is_to_be_done(site, answers, dialog, capfd, answer, more):  # noqa: F811
    answers.call(1, beside(answer))
    assert first_boot(*more) == 232
    assert capfd.readouterr() == ("", said_on_gex(f"first-boot: {FIRST_BOOT_ON}"))
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


def test_first_boot_says_so_where_apt_itself_refuses_beside_them(site, answers, dialog, capfd):  # noqa: F811
    answers.call(1, beside(facts(end=False)).partition("@@upgrades@@")[0], "You might want to run 'apt --fix-broken install'\nE: Unmet dependencies.\n", 1)
    assert first_boot() == 232
    assert capfd.readouterr() == ("", said_on_gex(f"first-boot: apt cannot say what first-boot would change (E: Unmet dependencies.), and {FIRST_BOOT_ON}"))


def test_first_boot_is_not_done_where_its_own_change_leaves_them(site, answers, dialog, capfd):  # noqa: F811
    dialog.answer("button returned:Set up, gave up:false\n")
    answers.call(1, facts())
    answers.call(2)
    answers.call(3, beside(done(reboot="yes")))
    assert first_boot() == 232
    out, err = capfd.readouterr()
    assert "done" not in out
    assert err == said_on_gex(f"first-boot: the change was made, but {FIRST_BOOT_ON}")


def test_each_looks_for_them_before_apt_is_asked_anything():
    assert serverfirstboot.READ.index(serverunwhole.READ.rstrip("; ")) < serverfirstboot.READ.index("apt-get -s")
    assert serverdriver.READ.index(serverunwhole.READ) < serverdriver.READ.index("ubuntu-drivers list")


# driver install

@pytest.mark.parametrize("answer", [read_answer(), read_answer(**FRESH), read_answer(hold=HOLD_ON)])
@pytest.mark.parametrize("dry_run", [False, True])
def test_driver_install_says_it_first(site, answers, dialog, capfd, answer, dry_run):  # noqa: F811
    answers.call(1, UNWHOLE + answer)
    assert driver(site, "install", dry_run=dry_run) == 214
    assert capfd.readouterr() == ("", said_on_gex(f"driver install: {DRIVER_ON}"))
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


@pytest.mark.parametrize("there, lacks", [((DRIVER_ALONE, MODULES), "nvidia-utils-595-server"), ((DRIVER_ALONE, UTILITIES), "linux-modules-nvidia-595-server-open-aws"),
                                          ((DRIVER_ALONE,), "linux-modules-nvidia-595-server-open-aws and nvidia-utils-595-server")])
def test_a_driver_without_its_utilities_or_its_modules_is_not_installed_already(site, answers, dialog, capfd, there, lacks):  # noqa: F811
    """Its install is two, and the second had failed: nvidia-smi was missing, and nothing but typing by hand brought it."""
    answers.call(1, read_answer(running="", installed=there))
    assert driver(site, "install", dry_run=True) == 0
    assert capfd.readouterr() == (said_on_gex(
        f"driver install: nvidia-driver-595-server-open is installed, but not {lacks}: it is installed again",
        "driver install: would install nvidia-driver-595-server-open and nvidia-utils-595-server (ubuntu-drivers install --gpgpu nvidia:595-server-open, then apt-get install -y nvidia-utils-595-server)",
        "--dry-run: nothing was changed"), "")


def test_driver_list_says_what_is_missing_of_it(site, answers, dialog, capfd):  # noqa: F811
    answers.call(1, read_answer(running="", installed=(DRIVER_ALONE, MODULES)))
    assert driver(site, "list") == 0
    out = capfd.readouterr().out
    assert said_on_gex("driver: nvidia-driver-595-server-open (modules linux-modules-nvidia-595-server-open-aws): installed, but not nvidia-utils-595-server") in out
    assert out.endswith(said_on_gex("driver install would choose nvidia-driver-595-server-open (installed already, but not whole)"))


@pytest.mark.parametrize("after, words", [
    (read_answer(installed=("nvidia-headless-no-dkms-620-server-open ii ", "linux-modules-nvidia-620-server-open-aws ii ")),
     "the install ran, but nvidia-utils-620-server is not installed: see server-setup driver list"),
    pytest.param(UNWHOLE + read_answer(installed=("nvidia-headless-no-dkms-620-server-open ii ", "linux-modules-nvidia-620-server-open-aws ii ", "nvidia-utils-620-server ii ")),
                 f"the install ran, but {DRIVER_ON}")])
def test_an_install_that_left_something_out_is_not_done(site, answers, dialog, capfd, after, words):  # noqa: F811
    answers.call(1, read_answer(**FRESH))
    answers.call(3, after)
    assert driver(site, "install") == 214
    assert capfd.readouterr() == ("", said_on_gex(f"driver install: {words}"))


def test_a_driver_whose_modules_the_list_does_not_name_needs_none(site, answers, dialog, capfd):  # noqa: F811
    answers.call(1, read_answer(offered=("nvidia-driver-595-server-open",), installed=(DRIVER_ALONE, UTILITIES)))
    assert driver(site, "install") == 0
    assert "is installed already: nothing was installed" in capfd.readouterr().out


# With a folder of packages the machine may have no network: the way on goes by the folder

@pytest.mark.parametrize("verb, code", [("first-boot", 232), ("driver install", 214)])
def test_with_a_folder_nothing_is_fetched_from_the_network(site, answers, dialog, capfd, verb, code):  # noqa: F811
    left = "@@unwhole@@\niHR libc6\n"
    answers.call(1, facts().replace("@@upgrades@@", left + "@@upgrades@@") if verb == "first-boot" else left + read_answer(**FRESH))
    if verb == "first-boot":
        assert first_boot("--packages", "/mnt/t7/packages") == code
    else:
        settings = servers.read_settings(site.settings, "server-setup")
        assert serverdriver.driver(settings, servers.check_server(settings, "gex", "server-setup"), "gex", "install", packages="/mnt/t7/packages") == code
    err = capfd.readouterr().err
    assert err.endswith("first install libc6 anew from /mnt/t7/packages (sudo dpkg -i its .deb there), then sudo dpkg --configure -a (if it says that a package is missing: sudo dpkg -i its .deb from /mnt/t7/packages, "
                        f"then the same again), then run {verb} again\n") and "apt-get" not in err


# check, which is run before each restart

def test_check_fails_where_packages_are_not_whole(site, tmp_path, monkeypatch, capfd):
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWER", str(tmp_path / "answer"))
    (tmp_path / "answer").write_text(WHOLE + UNWHOLE + END, encoding="utf-8")
    assert setup("check") == 204
    out = capfd.readouterr().out
    assert said_on_gex("FAIL: 2 packages are not set up whole (initramfs-tools, linux-image-7.0.0-1024-generic): an upgrade or an install before this one failed or was cut off. "
                       f"Do not restart this machine: {CONFIGURE}, then run check again") in out


def test_check_asks_for_them_with_the_real_shell(tmp_path):
    (tmp_path / "says").write_text("ii  bash\niF  initramfs-tools\n", encoding="utf-8")
    ran = subprocess.run(["sh", "-c", serverfacts.COMMANDS["check"]], capture_output=True, text=True, check=False,
                         env={"PATH": f"{STUBS / 'dpkg'}:/usr/bin:/bin", "DPKG_TEST_SAYS": str(tmp_path / "says")})
    assert serverfacts.read_check(ran.stdout)["unwhole"] == ["initramfs-tools"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_line_for_a_missing_package_warns_of_what_apt_would_take_away():
    """Seen with the real apt, 29 December 2026: where what a package needs is nowhere to be had, `apt-get -f install` offers to remove the package, and Enter says yes."""
    facts = {"unwhole": ["nvidia-driver-595-server-open"], "anew": []}
    assert "sudo apt-get -f install, and answer n if it would remove the NVIDIA driver or a kernel, then the same again)" in serverunwhole.words(facts)
    assert "apt-get" not in serverunwhole.words(facts, folder="/mnt/t7/packages")
