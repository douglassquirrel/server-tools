"""Tier 2: server-setup driver list and driver install against an invented server (Miao task 65a; PLAN.md
"server-setup", "Phase 2", 2b). The stand-in ssh answers each call in turn from a folder (AFTER_TEST_SSH_ANSWERS) and
keeps what each was sent; the OK's dialog is the stand-in osascript, which opens nothing."""

import pytest

from servertools import serverdriver, serverhold, servers

OFFERED = ["nvidia-driver-595-server-open, (kernel modules provided by linux-modules-nvidia-595-server-open-aws)",
           "nvidia-driver-620-server-open, (kernel modules provided by linux-modules-nvidia-620-server-open-aws)",
           "nvidia-driver-595-server, (kernel modules provided by linux-modules-nvidia-595-server-aws)",
           "nvidia-driver-620-open, (kernel modules provided by linux-modules-nvidia-620-open-aws)"]
HOLD_OFF = ("@@next@@ 7.0.0-1021-aws\n@@packages@@\n@@kernel@@\nlinux-image-7.0.0-1021-aws\nReverse Depends:\n"
            "  linux-image-aws\nlinux-image-aws\nReverse Depends:\n@@held@@\n@@file@@ none\n")
HOLD_ON = HOLD_OFF.replace("@@held@@\n", "@@held@@\nlinux-image-aws\n")
HOLD_FILE_ONLY = HOLD_OFF.replace("@@file@@ none\n", "@@file@@ there\n// ours\n")
INSTALLED = ("nvidia-headless-no-dkms-595-server-open hi ", "linux-modules-nvidia-595-server-open-aws hi ", "nvidia-utils-595-server hi ")
FRESH = {"running": "", "installed": ()}
WORDS = "Install the NVIDIA driver nvidia-driver-620-server-open on gex? The card changes to it at the next reboot."
SCRIPT = ("ubuntu-drivers install --gpgpu nvidia:620-server-open && DEBIAN_FRONTEND=noninteractive apt-get install -y "
          "nvidia-utils-620-server\n")
NOT_ANSWERING = ("server-setup: gex is not answering over ssh: it may be stopped, starting, or unreachable from here; "
                 "nothing was read.\n")


def read_answer(tool=True, offered=tuple(OFFERED), running="595.112.07", installed=INSTALLED, card=(), hold=HOLD_OFF):
    text = f"@@tool@@ {'yes' if tool else 'no'}\n" + "".join(f"{o}\n" for o in offered)
    text += f"@@running@@ {running}\n@@installed@@\n" + "".join(f"{i}\n" for i in installed)
    return text + "@@card@@\n" + "".join(f"{c}\n" for c in card) + hold


AFTER = read_answer(running="595.112.07", installed=("nvidia-headless-no-dkms-620-server-open ii ", "linux-modules-nvidia-620-server-open-aws ii ", "nvidia-utils-620-server ii "))


class Answers:
    def __init__(self, folder):
        self.folder = folder

    def call(self, number, out="", err="", code=0, hang=False):
        (self.folder / str(number)).write_text(out, encoding="utf-8")
        (self.folder / f"{number}.err").write_text(err, encoding="utf-8")
        (self.folder / f"{number}.code").write_text(str(code), encoding="utf-8")
        if hang:
            (self.folder / f"{number}.hang").write_text("", encoding="utf-8")

    def sent(self, number):
        return (self.folder / f"{number}.in").read_text(encoding="utf-8")


class Dialog:
    """The stand-in osascript: its answer, and the calls it was given."""

    def __init__(self, folder):
        self.folder = folder
        (folder / "calls").mkdir()
        (folder / "answers").mkdir()
        self.answer()

    def answer(self, out="button returned:Install, gave up:false\n", err="", code=0):
        (self.folder / "answers" / "osascript.out").write_text(out, encoding="utf-8")
        (self.folder / "answers" / "osascript.err").write_text(err, encoding="utf-8")
        (self.folder / "answers" / "osascript.exit").write_text(str(code), encoding="utf-8")

    def calls(self):
        found = sorted(self.folder.glob("calls/osascript.[0-9]*"))
        return [p.read_bytes().decode("utf-8").split("\0")[:-1] for p in found]


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


@pytest.fixture
def dialog(tmp_path, monkeypatch):
    folder = tmp_path / "dialog"
    folder.mkdir()
    monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(folder))
    return Dialog(folder)


def driver(site, action, wanted=None, dry_run=False):
    settings = servers.read_settings(site.settings, "server-setup")
    server = servers.check_server(settings, "gex", "server-setup")
    return serverdriver.driver(settings, server, "gex", action, wanted, dry_run)


def said(*lines):
    return "".join(f"server-setup: gex: {line}\n" for line in lines)


# driver list

def test_list_says_each_offered_driver_its_state_and_the_choice(site, answers, dialog, capfd):
    answers.call(1, read_answer())
    assert driver(site, "list") == 0
    assert capfd.readouterr() == (said(
        "driver: nvidia-driver-595-server-open (modules linux-modules-nvidia-595-server-open-aws): installed, running "
        "595.112.07",
        "driver: nvidia-driver-620-server-open (modules linux-modules-nvidia-620-server-open-aws)",
        "driver: nvidia-driver-595-server (modules linux-modules-nvidia-595-server-aws): not open",
        "driver: nvidia-driver-620-open (modules linux-modules-nvidia-620-open-aws)",
        "driver install would choose nvidia-driver-595-server-open (installed already)"), "")


def test_list_makes_one_call_the_read_and_opens_no_dialog(site, answers, dialog, capfd):
    answers.call(1, read_answer())
    driver(site, "list")
    [call] = site.ssh_calls()
    assert call[-1] == serverdriver.READ and call[-2] == "root@203.0.113.7"
    assert answers.sent(1) == "" and dialog.calls() == []


def test_list_with_none_offered_says_so(site, answers, dialog, capfd):
    answers.call(1, read_answer(offered=(), **FRESH))
    assert driver(site, "list") == 0
    assert capfd.readouterr().out == said(
        "no driver is offered (ubuntu-drivers list --gpgpu gives none)",
        "driver install would choose none: no -server-open driver is offered: name one with --driver")


@pytest.mark.parametrize("action", ["list", "install"])
def test_no_ubuntu_drivers_on_the_server_is_211(site, answers, dialog, capfd, action):
    answers.call(1, read_answer(tool=False, offered=(), **FRESH))
    assert driver(site, action) == 211
    assert capfd.readouterr() == ("", ("server-setup: gex: ubuntu-drivers is not on the server (Ubuntu's package "
                                      "ubuntu-drivers-common): nothing was changed\n"))
    assert len(site.ssh_calls()) == 1


# driver install: the refusals, each before any change and before the dialog

def test_install_of_the_driver_installed_already_changes_nothing(site, answers, dialog, capfd):
    answers.call(1, read_answer())
    assert driver(site, "install") == 0
    assert capfd.readouterr() == (said("driver install: nvidia-driver-595-server-open is installed already: nothing "
                                       "was installed"), "")
    assert len(site.ssh_calls()) == 1 and dialog.calls() == []


@pytest.mark.parametrize("hold", [HOLD_ON, HOLD_FILE_ONLY])
def test_install_while_the_hold_is_on_is_209(site, answers, dialog, capfd, hold):
    answers.call(1, read_answer(hold=hold, **FRESH))
    assert driver(site, "install") == 209
    assert capfd.readouterr() == ("", ("server-setup: gex: the hold is on: run server-setup hold off first, and hold "
                                      "on after; nothing was installed\n"))
    assert len(site.ssh_calls()) == 1 and dialog.calls() == []


def test_install_while_the_card_is_in_use_is_212(site, answers, dialog, capfd):
    answers.call(1, read_answer(card=("4242", "4343"), running="595.112.07", installed=()))
    assert driver(site, "install") == 212
    assert capfd.readouterr() == ("", "server-setup: gex: the card is in use (2 processes): nothing was installed\n")
    assert dialog.calls() == []


@pytest.mark.parametrize("wanted, words", [
    ("nvidia-driver-999-server-open",
     "nvidia-driver-999-server-open is not offered here: server-setup driver list says what is"),
    ("nvidia-driver-595-server", "nvidia-driver-595-server is not an open driver: the card needs the open kernel module")])
def test_install_of_a_driver_not_offered_or_not_open_is_210(site, answers, dialog, capfd, wanted, words):
    answers.call(1, read_answer(**FRESH))
    assert driver(site, "install", wanted) == 210
    assert capfd.readouterr() == ("", f"server-setup: gex: {words}\n")
    assert dialog.calls() == []


def test_install_with_none_to_choose_is_210(site, answers, dialog, capfd):
    answers.call(1, read_answer(offered=OFFERED[2:3], **FRESH))
    assert driver(site, "install") == 210
    assert capfd.readouterr().err == ("server-setup: gex: no -server-open driver is offered: name one with "
                                      "--driver\n")


def test_install_dry_run_says_what_it_would_install_and_opens_no_dialog(site, answers, dialog, capfd):
    answers.call(1, read_answer(**FRESH))
    assert driver(site, "install", dry_run=True) == 0
    assert capfd.readouterr() == (said(
        "driver install: would install nvidia-driver-620-server-open and nvidia-utils-620-server (ubuntu-drivers "
        "install --gpgpu nvidia:620-server-open, then apt-get install -y nvidia-utils-620-server)",
        "--dry-run: nothing was changed"), "")
    assert len(site.ssh_calls()) == 1 and dialog.calls() == []


def test_install_dry_run_still_refuses_while_the_hold_is_on(site, answers, dialog, capfd):
    answers.call(1, read_answer(hold=HOLD_ON, **FRESH))
    assert driver(site, "install", dry_run=True) == 209


# driver install: the OK

def test_the_ok_is_asked_in_a_dialog_naming_the_driver_and_server(site, answers, dialog, capfd):
    answers.call(1, read_answer(**FRESH))
    answers.call(3, AFTER)
    driver(site, "install")
    [call] = dialog.calls()
    assert call == ["-e", serverdriver.DIALOG[0], "-e", serverdriver.DIALOG[1], "-e", serverdriver.DIALOG[2], "--",
                    WORDS, "Install"]


@pytest.mark.parametrize("out, err, code, why", [
    ("", "execution error: User cancelled. (-128)\n", 1, "the dialog was cancelled"),
    ("button returned:, gave up:true\n", "", 0, "nobody answered the dialog in 5 minutes"),
    ("", "osascript: cannot reach the window server\n", 1,
     "the dialog could not be shown (osascript: cannot reach the window server)"),
    ("button returned:Something else, gave up:false\n", "", 0, "the dialog's answer was not Install")])
def test_anything_but_install_is_213_and_installs_nothing(site, answers, dialog, capfd, out, err, code, why):
    answers.call(1, read_answer(**FRESH))
    dialog.answer(out, err, code)
    assert driver(site, "install") == 213
    assert capfd.readouterr() == ("", f"server-setup: gex: not approved: {why}; nothing was installed\n")
    assert len(site.ssh_calls()) == 1


# driver install: the install and the read again

def test_install_runs_ubuntus_install_then_reads_again_and_says_what_next(site, answers, dialog, capfd):
    answers.call(1, read_answer(**FRESH))
    answers.call(3, AFTER)
    assert driver(site, "install") == 0
    assert capfd.readouterr() == (said(
        "driver install: installed nvidia-driver-620-server-open and nvidia-utils-620-server",
        "driver install: reboot for the new driver, then server-setup check, then server-setup hold on"), "")
    first, install, again = site.ssh_calls()
    assert first[-1] == serverdriver.READ and again[-1] == serverdriver.READ
    assert install[-1] == "sh -s" and answers.sent(2) == SCRIPT


def test_install_as_another_user_runs_through_sudo_n(site, answers, dialog, capfd):
    site.settings.write_text(site.settings.read_text(encoding="utf-8").replace("user = root", "user = claude"),
                             encoding="utf-8")
    answers.call(1, read_answer(**FRESH))
    answers.call(3, AFTER)
    assert driver(site, "install") == 0
    assert site.ssh_calls()[1][-1] == "sudo -n sh -s"


def test_install_of_a_named_driver(site, answers, dialog, capfd):
    answers.call(1, read_answer(**FRESH))
    answers.call(3, read_answer(installed=("nvidia-driver-620-open ii ", "linux-modules-nvidia-620-open-aws ii ", "nvidia-utils-620 ii ")))
    assert driver(site, "install", "nvidia-driver-620-open") == 0
    assert answers.sent(2) == ("ubuntu-drivers install --gpgpu nvidia:620-open && DEBIAN_FRONTEND=noninteractive "
                               "apt-get install -y nvidia-utils-620\n")


def test_an_install_that_fails_is_214_with_its_last_words_and_no_read_again(site, answers, dialog, capfd):
    answers.call(1, read_answer(**FRESH))
    answers.call(2, err="E: Could not get lock /var/lib/dpkg/lock-frontend\nE: Unable to acquire the dpkg frontend "
                        "lock\n\n", code=100)
    assert driver(site, "install") == 214
    assert capfd.readouterr() == ("", ("server-setup: gex: driver install: the install failed on the server (exit "
                                      "100): E: Unable to acquire the dpkg frontend lock\n"))
    assert len(site.ssh_calls()) == 2


def test_an_install_that_fails_saying_nothing_says_so(site, answers, dialog, capfd):
    answers.call(1, read_answer(**FRESH))
    answers.call(2, code=1)
    assert driver(site, "install") == 214
    assert capfd.readouterr().err == ("server-setup: gex: driver install: the install failed on the server (exit 1): "
                                      "it said nothing\n")


def test_an_install_that_ran_but_did_not_take_is_214(site, answers, dialog, capfd):
    answers.call(1, read_answer(**FRESH))
    answers.call(3, read_answer(**FRESH))
    assert driver(site, "install") == 214
    assert capfd.readouterr() == ("", ("server-setup: gex: driver install: the install ran, but "
                                      "nvidia-driver-620-server-open is not installed: see server-setup driver list\n"))


@pytest.mark.parametrize("how", ["lost", "hangs"])
def test_an_install_not_answering_is_203_may_or_may_not(site, answers, dialog, capfd, monkeypatch, how):
    monkeypatch.setattr(serverdriver, "INSTALL_TIME_LIMIT", 0.3)
    answers.call(1, read_answer(**FRESH))
    answers.call(2, code=255, hang=how == "hangs")
    assert driver(site, "install") == 203
    assert capfd.readouterr() == ("", ("server-setup: gex: driver install: the server stopped answering during the "
                                      "install: it may or may not have been made; see server-setup driver list\n"))
    assert len(site.ssh_calls()) == 2


def test_the_install_has_its_own_longer_time_limit(site, answers, dialog, capfd, monkeypatch):
    monkeypatch.setattr(serverdriver, "TIME_LIMIT", 0.3)
    monkeypatch.setattr(serverdriver, "INSTALL_TIME_LIMIT", 20)
    answers.call(1, read_answer(**FRESH))
    answers.call(3, AFTER)
    assert driver(site, "install") == 0


def test_a_read_again_not_answering_is_203_the_install_made(site, answers, dialog, capfd):
    answers.call(1, read_answer(**FRESH))
    answers.call(3, code=255)
    assert driver(site, "install") == 203
    assert capfd.readouterr().err == ("server-setup: gex: driver install: the install was made, but the server "
                                      "stopped answering before it could be read again; see server-setup driver "
                                      "list\n")


def test_a_read_again_that_fails_there_is_not_a_driver_that_is_not_installed(site, answers, dialog, capfd):
    """It ended with 214, "not installed" (gardener's reading of 37e7aa6, 27 December 2026)."""
    answers.call(1, read_answer(**FRESH))
    answers.call(3, err="a private drive (X): nothing is done beside it\n", code=223)
    assert driver(site, "install") == 210
    assert capfd.readouterr().err == ("server-setup: gex: driver install: the install was made, but the read after it failed on the server (exit 223): a private drive (X): nothing is done beside it; see server-setup driver list\n")


# the first read not answering

def test_a_first_read_not_answering_is_203(site, answers, dialog, capfd):
    answers.call(1, code=255)
    assert driver(site, "list") == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)


def test_a_first_read_past_the_time_limit_is_203(site, answers, dialog, capfd, monkeypatch):
    monkeypatch.setattr(serverdriver, "TIME_LIMIT", 0.3)
    answers.call(1, hang=True)
    assert driver(site, "install") == 203
    assert capfd.readouterr().err == "server-setup: gex did not answer within 0.3 seconds: nothing was read.\n"
    assert dialog.calls() == []


def test_holds_read_is_part_of_the_one_read(site, answers, dialog, capfd):
    answers.call(1, read_answer())
    driver(site, "list")
    assert site.ssh_calls()[0][-1].endswith(serverhold.READ)
