"""Tier 2: server-setup update against an invented server (Miao task 66a; PLAN.md "server-setup", "Phase 2", 2c). The
stand-in ssh answers each call in turn from a folder (AFTER_TEST_SSH_ANSWERS) and keeps what each was sent; the dialog
is the stand-in osascript; hold itself (tested on its own) is replaced by a stand-in that records how it was asked;
the clock and the sleep are the test's own, so the waits take no time."""

import pytest

from servertools import serverhold, servers, serverupdate

OLD, NEW = "8f0b40c2-b7e7-4344-a077-f84b6949a72a", "aaba20ef-f7ce-4725-8916-2332a46cdadc"
SIM = ["Inst libapt-pkg7.0 [3.2.1ubuntu0.1] (3.2.2ubuntu0.1 Ubuntu:26.04/resolute-updates [amd64])",
       "Inst apt [3.2.1ubuntu0.1] (3.2.2ubuntu0.1 Ubuntu:26.04/resolute-updates [amd64])",
       "Inst linux-image-7.0.0-1024-aws (7.0.0-1024.25 Ubuntu:26.04/resolute-updates [amd64])",
       "Remv old-thing [1.0-1]"]
HELD = ["linux-aws", "linux-image-aws", "nvidia-utils-595-server"]
FILE = serverhold.blacklist_text(HELD)


def hold_part(next_kernel, held=tuple(HELD), file=FILE):
    text = (f"@@next@@ {next_kernel}\n@@packages@@\nnvidia-utils-595-server hi \n@@kernel@@\n"
            f"linux-image-{next_kernel}\nReverse Depends:\n  linux-image-aws\nlinux-image-aws\nReverse Depends:\n"
            "  linux-aws\n@@held@@\n" + "".join(f"{h}\n" for h in held))
    return text + ("@@file@@ none\n" if file is None else "@@file@@ there\n" + file)


def read_answer(boot=OLD, kernel_now="7.0.0-1018-aws", sim=tuple(SIM), heldnew=(), next_module="595.112.07",
                driver_version="595.112.07", running="595.112.07", card=(), next_kernel="7.0.0-1021-aws",
                held=tuple(HELD), file=FILE):
    text = f"@@boot@@ {boot}\n@@kernel_now@@ {kernel_now}\n@@sim@@\n" + "".join(f"{s}\n" for s in sim)
    text += "@@heldnew@@\n" + "".join(f"{h}\n" for h in heldnew)
    text += f"@@nextmodule@@ {next_module}\n@@driverversion@@ {driver_version}\n"
    text += ("@@tool@@ yes\nnvidia-driver-595-server-open, (kernel modules provided by "
             f"linux-modules-nvidia-595-server-open-aws)\n@@running@@ {running}\n@@installed@@\n"
             "nvidia-headless-no-dkms-595-server-open hi \n@@card@@\n" + "".join(f"{c}\n" for c in card))
    return text + hold_part(next_kernel, held, file)


BEFORE = read_answer()
AFTER_UPGRADE = read_answer(sim=(), next_kernel="7.0.0-1024-aws", held=(), file=None)
BACK = read_answer(boot=NEW, kernel_now="7.0.0-1024-aws", sim=(), next_kernel="7.0.0-1024-aws")
HOLD_OFF_SCRIPT = serverhold.change_script("off", HELD, True, serverhold.HOLD_FILE).rstrip("\n")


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

    def happy(self, polls=(OLD, NEW), back=BACK):
        """The whole run: read, upgrade, read again, reboot, the polls, the read when back."""
        self.call(1, BEFORE)
        self.call(3, AFTER_UPGRADE)
        for i, boot in enumerate(polls):
            self.call(5 + i, f"{boot}\n" if boot else "", code=0 if boot else 255)
        self.call(5 + len(polls), back)
        return 5 + len(polls)


class Clock:
    def __init__(self):
        self.now = 1000.0
        self.slept = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


@pytest.fixture
def dialog(tmp_path, monkeypatch):
    folder = tmp_path / "dialog"
    (folder / "calls").mkdir(parents=True)
    (folder / "answers").mkdir()
    (folder / "answers" / "osascript.out").write_text("button returned:Update, gave up:false\n", encoding="utf-8")
    monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(folder))
    return folder


@pytest.fixture
def holds(monkeypatch):
    """hold's stand-in: records each action asked, prints one line, returns the code set in it."""
    asked = []
    result = {"code": 0}

    def fake_hold(settings, server, name, action, dry_run=False):
        asked.append(action)
        print(f"server-setup: {name}: (hold {action})")
        return result["code"]
    monkeypatch.setattr(serverupdate.serverhold, "hold", fake_hold)
    monkeypatch.setattr(serverupdate.serverwork, "look", lambda settings, server: ("", [], ""))          # nothing goes on there: test_server_update_beside_work.py
    fake_hold.asked = asked
    fake_hold.result = result
    return fake_hold


def update(site, dry_run=False, clock=None):
    clock = clock or Clock()
    settings = servers.read_settings(site.settings, "server-setup")
    server = servers.check_server(settings, "gex", "server-setup")
    return serverupdate.update(settings, server, "gex", dry_run, clock=clock.clock, sleep=clock.sleep)


def said(*lines):
    return "".join(f"server-setup: gex: {line}\n" for line in lines)


def dialog_calls(folder):
    return [p.read_bytes().decode("utf-8").split("\0")[:-1] for p in sorted(folder.glob("calls/osascript.[0-9]*"))]


# the run

def test_a_whole_update(site, answers, dialog, holds, capfd):
    last = answers.happy()
    assert update(site) == 0
    assert capfd.readouterr() == (said(
        "update: upgraded",
        "update: the kernel booted next, 7.0.0-1024-aws, has the NVIDIA module 595.112.07, as the driver",
        "(hold on)",
        f"update: rebooting gex (boot {OLD})",
        "update: waiting for gex to come back (at most 10 minutes)",
        "update: back: running kernel 7.0.0-1024-aws, driver 595.112.07",
        "update: done: the new kernel runs and the hold is on; now run server-setup check"), "")
    assert holds.asked == ["on"]
    calls = site.ssh_calls()
    assert len(calls) == last
    assert [c[-1] for c in calls] == [serverupdate.READ, "sh -s", serverupdate.READ, "sh -s",
                                      serverupdate.BOOT_READ, serverupdate.BOOT_READ, serverupdate.READ]


def test_the_upgrade_lets_the_hold_go_then_fetches_and_upgrades(site, answers, dialog, holds, capfd):
    answers.happy()
    update(site)
    assert answers.sent(2) == f"{HOLD_OFF_SCRIPT} && {serverupdate.UPGRADE}\n"
    assert answers.sent(4) == serverupdate.REBOOT


def test_with_nothing_held_the_upgrade_is_only_the_upgrade(site, answers, dialog, holds, capfd):
    answers.happy()
    answers.call(1, read_answer(held=(), file=None))
    update(site)
    assert answers.sent(2) == f"{serverupdate.UPGRADE}\n"


def test_as_another_user_the_changes_run_through_sudo_n(site, answers, dialog, holds, capfd):
    site.settings.write_text(site.settings.read_text(encoding="utf-8").replace("user = root", "user = claude"),
                             encoding="utf-8")
    answers.happy()
    assert update(site) == 0
    calls = site.ssh_calls()
    assert calls[1][-1] == "sudo -n sh -s" and calls[3][-1] == "sudo -n sh -s"


def test_waiting_polls_every_15_seconds_until_the_boot_id_changes(site, answers, dialog, holds, capfd):
    clock = Clock()
    answers.happy(polls=(OLD, None, OLD, NEW))
    assert update(site, clock=clock) == 0
    assert clock.slept == [15, 15, 15, 15]


def test_not_back_within_10_minutes_is_217(site, answers, dialog, holds, capfd):
    answers.happy(polls=[OLD] * 20 + [None] * 20 + [NEW])
    assert update(site) == 217
    _out, err = capfd.readouterr()
    assert err == ("server-setup: gex: update: gex did not come back within 10 minutes of the reboot: see vmiao-server "
                   "state, or the server's console\n")
    assert len(site.ssh_calls()) == 4 + 40


def test_a_restart_that_was_asked_for_and_not_made_is_not_told_as_a_server_that_did_not_come_back(site, answers, dialog, holds, capfd):
    answers.happy(polls=[OLD] * 41)
    answers.call(4, "", "sudo: a password is required\n", 1)
    assert update(site) == 217
    assert capfd.readouterr().err == ("server-setup: gex: update: gex was not restarted: 10 minutes after that was asked for (exit 1: sudo: a password is required) it answers, and still runs as it was started before: "
                                      "it is upgraded, and the hold is on: restart it yourself, then run server-setup check\n")


def test_an_upgrade_that_took_the_driver_away_is_not_followed_by_a_restart(site, answers, dialog, holds, capfd):
    answers.happy()
    answers.call(3, read_answer(sim=(), next_kernel="7.0.0-1024-aws", held=(), file=None, driver_version="", next_module="", running="595.112.07"))
    assert update(site) == 216
    assert capfd.readouterr().err == ("server-setup: gex: update: the upgrade took the NVIDIA driver (595.112.07) away, and put none in its place: not rebooted, and do not restart it; the hold was put back; "
                                      "see server-setup driver list\n")
    assert len(site.ssh_calls()) == 3 and holds.asked == ["on"]


def test_without_a_driver_there_is_no_module_to_match(site, answers, dialog, holds, capfd):
    answers.happy(back=read_answer(boot=NEW, kernel_now="7.0.0-1024-aws", sim=(), next_kernel="7.0.0-1024-aws",
                                   running="", driver_version="", next_module=""))
    answers.call(1, read_answer(driver_version="", next_module="", running=""))
    answers.call(3, read_answer(sim=(), next_kernel="7.0.0-1024-aws", held=(), file=None, driver_version="",
                                next_module="", running=""))
    assert update(site) == 0
    out = capfd.readouterr().out
    assert said("update: no NVIDIA driver installed: no module to match") in out
    assert said("update: back: running kernel 7.0.0-1024-aws, no NVIDIA driver") in out


# the refusals before any change

def test_the_card_in_use_is_212_before_anything(site, answers, dialog, holds, capfd):
    answers.call(1, read_answer(card=("4242",)))
    assert update(site) == 212
    assert capfd.readouterr() == ("", "server-setup: gex: the card is in use (1 processes): nothing was changed\n")
    assert len(site.ssh_calls()) == 1 and dialog_calls(dialog) == [] and holds.asked == []


def test_nothing_to_do_changes_nothing(site, answers, dialog, holds, capfd):
    answers.call(1, read_answer(sim=(), kernel_now="7.0.0-1021-aws"))
    assert update(site) == 0
    assert capfd.readouterr() == (said("update: nothing to update, and the server runs its newest kernel: nothing was "
                                       "changed"), "")
    assert len(site.ssh_calls()) == 1 and dialog_calls(dialog) == []


@pytest.mark.parametrize("dry_run", [False, True])
def test_a_read_that_failed_on_the_server_is_220_and_never_nothing_to_update(site, answers, dialog, holds, capfd, dry_run):
    answers.call(1, "", "sh: 1: Cannot fork\n", 2)
    assert update(site, dry_run) == 220
    assert capfd.readouterr() == ("", said("update: the read failed on the server (exit 2): sh: 1: Cannot fork; what it had read is not used"))
    assert len(site.ssh_calls()) == 1 and dialog_calls(dialog) == [] and holds.asked == []


def test_a_kernel_waiting_for_a_reboot_alone_is_something_to_do(site, answers, dialog, holds, capfd):
    answers.call(1, read_answer(sim=()))
    assert update(site, dry_run=True) == 0
    assert said("update: would change 0 packages (0 new, 0 upgraded, 0 removed)") in capfd.readouterr().out


def test_dry_run_says_what_would_change_and_opens_no_dialog(site, answers, dialog, holds, capfd):
    answers.call(1, read_answer(heldnew=("linux-aws 7.0.0-1021.22 7.0.0-1024.25",
                                         ("nvidia-utils-595-server 595.112.07-0ubuntu0.26.04.1 "
                                         "595.112.07-0ubuntu0.26.04.1"))))
    assert update(site, dry_run=True) == 0
    assert capfd.readouterr() == (said(
        "update: would change 4 packages (1 new, 2 upgraded, 1 removed)",
        "update: held, newer offered: linux-aws 7.0.0-1021.22 -> 7.0.0-1024.25",
        "update: then the hold put back, and a reboot (running kernel 7.0.0-1018-aws now)",
        "update: from the package lists as last fetched; the update fetches them first",
        "--dry-run: nothing was changed"), "")
    assert len(site.ssh_calls()) == 1 and dialog_calls(dialog) == [] and holds.asked == []


def test_the_ok_is_asked_in_a_dialog_counting_the_changes(site, answers, dialog, holds, capfd):
    answers.happy()
    answers.call(1, read_answer(heldnew=("linux-aws 7.0.0-1021.22 7.0.0-1024.25",)))
    update(site)
    [call] = dialog_calls(dialog)
    assert call == ["-e", serverupdate.serverdriver.DIALOG[0], "-e", serverupdate.serverdriver.DIALOG[1], "-e",
                    serverupdate.serverdriver.DIALOG[2], "--",
                    "Update gex? 5 packages change, the hold is let go and put back, and the server reboots.", "Update"]


def test_not_approved_is_213_and_changes_nothing(site, answers, dialog, holds, capfd):
    answers.call(1, BEFORE)
    (dialog / "answers" / "osascript.out").write_text("", encoding="utf-8")
    (dialog / "answers" / "osascript.err").write_text("execution error: User cancelled. (-128)\n", encoding="utf-8")
    (dialog / "answers" / "osascript.exit").write_text("1", encoding="utf-8")
    assert update(site) == 213
    assert capfd.readouterr() == ("", ("server-setup: gex: not approved: the dialog was cancelled; nothing was "
                                      "changed\n"))
    assert len(site.ssh_calls()) == 1 and holds.asked == []


# failures after a change

def test_an_upgrade_that_fails_puts_the_hold_back_and_is_215(site, answers, dialog, holds, capfd):
    answers.call(1, BEFORE)
    answers.call(2, err="E: Sub-process /usr/bin/dpkg returned an error code (1)\n", code=100)
    assert update(site) == 215
    out, err = capfd.readouterr()
    assert out == said("(hold on)")
    assert err == ("server-setup: gex: update: the upgrade failed on the server (exit 100): E: Sub-process "
                   "/usr/bin/dpkg returned an error code (1); the hold was put back as said above. Do not restart it: run this update again\n")
    assert holds.asked == ["on"] and len(site.ssh_calls()) == 3          # the third: which packages the failed upgrade left not whole


# an upgrade or a read after it that is not answered: test_server_update_left.py


def test_a_read_after_the_upgrade_that_fails_there_is_no_server_that_stopped_answering(site, answers, dialog, holds, capfd):
    """As where a private drive was opened meanwhile (gardener's reading of 37e7aa6, 27 December 2026)."""
    answers.call(1, BEFORE)
    answers.call(3, err="a private drive (X): nothing is done beside it\n", code=223)
    assert update(site) == 220
    assert capfd.readouterr().err == ("server-setup: gex: update: the read failed on the server (exit 223): a private drive (X): nothing is done beside it; what it had read is not used\n"
                                      "server-setup: gex: update: the upgrade was made, but it could not be read again, as said above; the hold may be off: do not restart it: run this update again\n")


@pytest.mark.parametrize("module, words", [("580.95.05", "580.95.05"), ("", "none")])
def test_a_next_kernel_without_the_drivers_module_is_216_not_rebooted(site, answers, dialog, holds, capfd, module,
                                                                       words):
    answers.call(1, BEFORE)
    answers.call(3, read_answer(sim=(), next_kernel="7.0.0-1024-aws", next_module=module, held=(), file=None))
    assert update(site) == 216
    out, err = capfd.readouterr()
    assert out == said("update: upgraded", "(hold on)")
    assert err == (f"server-setup: gex: update: the kernel booted next, 7.0.0-1024-aws, has the NVIDIA module {words}, "
                   "not 595.112.07 as the driver: not rebooted, and do not restart it; the hold was put back\n")
    assert holds.asked == ["on"] and len(site.ssh_calls()) == 3


def test_a_hold_that_cannot_be_put_back_ends_there_with_its_code(site, answers, dialog, holds, capfd):
    answers.call(1, BEFORE)
    answers.call(3, AFTER_UPGRADE)
    holds.result["code"] = 207
    assert update(site) == 207
    assert len(site.ssh_calls()) == 3


@pytest.mark.parametrize("back, words", [
    (read_answer(boot=NEW, kernel_now="7.0.0-1021-aws", sim=(), next_kernel="7.0.0-1024-aws"),
     "the kernel is 7.0.0-1021-aws, not 7.0.0-1024-aws"),
    (read_answer(boot=NEW, kernel_now="7.0.0-1024-aws", sim=(), next_kernel="7.0.0-1024-aws", running=""),
     "the driver running is none, not 595.112.07"),
    (read_answer(boot=NEW, kernel_now="7.0.0-1024-aws", sim=(), next_kernel="7.0.0-1024-aws", held=HELD[:1]),
     "the hold is not complete: see server-setup hold status"),
    (read_answer(boot=NEW, kernel_now="7.0.0-1021-aws", sim=(), next_kernel="7.0.0-1024-aws", running="580.95.05"),
     "the kernel is 7.0.0-1021-aws, not 7.0.0-1024-aws; the driver running is 580.95.05, not 595.112.07")])
def test_back_but_not_as_expected_is_218_saying_what(site, answers, dialog, holds, capfd, back, words):
    answers.happy(back=back)
    assert update(site) == 218
    assert capfd.readouterr().err == f"server-setup: gex: update: back, but not as expected: {words}\n"


def test_the_read_when_back_not_answering_is_203(site, answers, dialog, holds, capfd):
    answers.happy(back="")
    answers.call(7, code=255)
    assert update(site) == 203
    assert capfd.readouterr().err == ("server-setup: gex is not answering over ssh: it may be stopped, starting, or "
                                      "unreachable from here; nothing was read.\n")


def test_the_first_read_not_answering_is_203(site, answers, dialog, holds, capfd):
    answers.call(1, code=255)
    assert update(site) == 203
    assert len(site.ssh_calls()) == 1


# the hold said to be put back only when it was (gardener's Request 02)

MAY_BE_OFF = "the hold may be off: look with server-setup hold status, and put it back with server-setup hold on"


def test_an_upgrade_that_fails_and_a_hold_that_cannot_be_put_back_says_it_may_be_off(site, answers, dialog, holds, capfd):
    answers.call(1, BEFORE)
    answers.call(2, err="E: Sub-process /usr/bin/dpkg returned an error code (1)\n", code=100)
    holds.result["code"] = 207
    assert update(site) == 215
    assert capfd.readouterr().err == ("server-setup: gex: update: the upgrade failed on the server (exit 100): E: Sub-process "
                                      f"/usr/bin/dpkg returned an error code (1); {MAY_BE_OFF}. Do not restart it: run this update again\n")
    assert holds.asked == ["on"] and len(site.ssh_calls()) == 3          # the third: which packages the failed upgrade left not whole


def test_a_next_kernel_without_the_module_and_a_hold_that_cannot_be_put_back_says_it_may_be_off(site, answers, dialog, holds, capfd):
    answers.call(1, BEFORE)
    answers.call(3, read_answer(sim=(), next_kernel="7.0.0-1024-aws", next_module="580.95.05", held=(), file=None))
    holds.result["code"] = 203
    assert update(site) == 216
    assert capfd.readouterr().err == ("server-setup: gex: update: the kernel booted next, 7.0.0-1024-aws, has the NVIDIA module 580.95.05, "
                                      f"not 595.112.07 as the driver: not rebooted, and do not restart it; {MAY_BE_OFF}\n")
    assert holds.asked == ["on"] and len(site.ssh_calls()) == 3


def test_after_a_failed_upgrade_nothing_is_said_of_the_hold_before_it_was_put_back(site, answers, dialog, holds, monkeypatch, capfd):
    said_before = []

    def hold(settings, server, name, action, dry_run=False):
        said_before.append(capfd.readouterr().err)
        return 0
    monkeypatch.setattr(serverupdate.serverhold, "hold", hold)
    answers.call(1, BEFORE)
    answers.call(2, err="E: no\n", code=100)
    assert update(site) == 215
    assert len(said_before) == 1 and "hold" not in said_before[0]
    assert "the hold was put back" in capfd.readouterr().err
