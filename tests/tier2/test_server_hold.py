"""Tier 2: server-setup hold status, on and off against an invented server (Miao task 64a; Settled 104; PLAN.md
"server-setup", "Phase 2", 2a). The stand-in ssh answers each call in turn from a folder (AFTER_TEST_SSH_ANSWERS) and
keeps what each was sent; the changing script itself is run here under sh, with a stand-in apt-mark."""
import os
import shlex
import subprocess

import pytest
from conftest import STUBS

from servertools import serverhold, servers

PATH = "/etc/apt/apt.conf.d/52server-tools-hold"
SET = ["libnvidia-compute-595-server", "linux-aws", "linux-headers-aws", "linux-image-aws",
       "linux-modules-nvidia-595-server-open-7.0.0-1021-aws", "linux-modules-nvidia-595-server-open-aws",
       "nvidia-utils-595-server"]
PART = ["libnvidia-compute-595-server", "linux-image-aws", "linux-modules-nvidia-595-server-open-7.0.0-1021-aws",
        "linux-modules-nvidia-595-server-open-aws"]
NOT_PART = ["linux-aws", "linux-headers-aws", "nvidia-utils-595-server"]
FILE = ("// server-tools' server-setup hold: written by hold on, removed by hold off; hold on writes it again.\n"
        "// Keeps unattended-upgrades from the NVIDIA driver and the kernel it was built for.\n"
        "Unattended-Upgrade::Package-Blacklist {\n"
        '    "nvidia-";\n    "libnvidia-";\n    "linux-modules-nvidia-";\n    "linux-image-";\n    "linux-headers-";\n'
        + "".join(f'    "{name.replace(".", "[.]")}$";\n' for name in SET) + "};\n")
PACKAGES = ["libnvidia-compute-595-server hi ", "linux-modules-nvidia-595-server-open-7.0.0-1021-aws hi ",
            "linux-modules-nvidia-595-server-open-aws hi ", "nvidia-utils-595-server ii ", "nvidia-old-thing un "]
KERNEL = ["linux-image-7.0.0-1021-aws", "Reverse Depends:", "  linux-image-aws",
          " |linux-modules-nvidia-595-server-open-7.0.0-1021-aws", "linux-image-aws", "Reverse Depends:",
          "  linux-aws", "linux-aws", "Reverse Depends:", "linux-headers-7.0.0-1021-aws", "Reverse Depends:",
          "  linux-headers-aws", "linux-headers-aws", "Reverse Depends:", "  linux-aws"]
NOT_ANSWERING = ("server-setup: gex is not answering over ssh: it may be stopped, starting, or unreachable from here; "
                 "nothing was read.\n")


def read_answer(held=(), file=None, next_kernel="7.0.0-1021-aws", packages=tuple(PACKAGES), kernel=tuple(KERNEL)):
    """The hold read's answer as the server prints it: the set as above, these held, our file or none."""
    text = f"@@next@@ {next_kernel}\n@@packages@@\n" + "".join(f"{p}\n" for p in packages)
    text += "@@kernel@@\n" + "".join(f"{k}\n" for k in kernel)
    text += "@@held@@\n" + "".join(f"{h}\n" for h in list(held) + ["some-other-package"])
    return text + ("@@file@@ none\n" if file is None else "@@file@@ there\n" + file)


COMPLETE = read_answer(held=SET, file=FILE)
PARTLY = read_answer(held=PART)
NONE_HELD = read_answer()


class Answers:
    """The stand-in ssh's answers, one for each call in turn, and what each call was sent."""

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


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


def hold(site, action, dry_run=False):
    settings = servers.read_settings(site.settings, "server-setup")
    server = servers.check_server(settings, "gex", "server-setup")
    return serverhold.hold(settings, server, "gex", action, dry_run)


def said(*lines):
    return "".join(f"server-setup: gex: {line}\n" for line in lines)


def on_script(names):
    lines = " ".join(shlex.quote(line) for line in FILE.splitlines())
    held = f"apt-mark hold -- {' '.join(names)} >/dev/null && " if names else ""
    return f"{held}printf '%s\\n' {lines} > {PATH}.new && mv {PATH}.new {PATH}\n"


# status

def test_status_says_each_package_held_and_our_file_and_is_complete(site, answers, capfd):
    answers.call(1, COMPLETE)
    assert hold(site, "status") == 0
    assert capfd.readouterr() == (said(*[f"held: {n}" for n in SET],
                                       f"our file {PATH} is there, as hold on writes it",
                                       "hold complete (7 of 7 held, and our file)"), "")


def test_status_makes_one_call_the_read_and_sends_it_nothing(site, answers, capfd):
    answers.call(1, COMPLETE)
    hold(site, "status")
    [call] = site.ssh_calls()
    assert call[-1] == serverhold.READ and call[-2] == "root@203.0.113.7"
    assert "StrictHostKeyChecking=yes" in call and "BatchMode=yes" in call
    assert answers.sent(1) == ""


def test_status_not_complete_is_206_naming_what_is_not_held(site, answers, capfd):
    answers.call(1, PARTLY)
    assert hold(site, "status") == 206
    assert capfd.readouterr().out == said(
        *[f"{'held' if n in PART else 'NOT held'}: {n}" for n in SET], f"our file {PATH} is not there",
        "hold not complete (4 of 7 held; our file not there)")


def test_status_with_our_file_not_as_it_should_be_is_206(site, answers, capfd):
    answers.call(1, read_answer(held=SET, file="// an older file\n"))
    assert hold(site, "status") == 206
    out = capfd.readouterr().out
    assert said(f"our file {PATH} is there, but not as hold on would write it now",
                "hold not complete (7 of 7 held; our file not as it should be)") in out


def test_status_with_our_file_right_but_some_not_held_is_206(site, answers, capfd):
    answers.call(1, read_answer(held=PART, file=FILE))
    assert hold(site, "status") == 206
    assert capfd.readouterr().out.endswith(said("hold not complete (4 of 7 held, and our file)"))


@pytest.mark.parametrize("action", ["status", "on", "off"])
def test_a_next_kernel_not_read_is_208_and_changes_nothing(site, answers, capfd, action):
    answers.call(1, read_answer(next_kernel="", kernel=()))
    assert hold(site, action) == 208
    assert capfd.readouterr() == ("", ("server-setup: gex: the kernel the server boots next cannot be read "
                                      "(/boot/vmlinuz): nothing was changed\n"))
    assert len(site.ssh_calls()) == 1


@pytest.mark.parametrize("action", ["status", "on", "off"])
def test_nothing_to_hold_is_208_and_changes_nothing(site, answers, capfd, action):
    answers.call(1, read_answer(packages=["nvidia-old-thing un "], kernel=()))
    assert hold(site, action) == 208
    assert capfd.readouterr() == ("", ("server-setup: gex: nothing to hold: no NVIDIA package and no package pulling "
                                      "in the next kernel is installed\n"))
    assert len(site.ssh_calls()) == 1


# hold on

def test_on_when_complete_changes_nothing_in_one_call(site, answers, capfd):
    answers.call(1, COMPLETE)
    assert hold(site, "on") == 0
    assert capfd.readouterr() == (said("hold on: already complete (7 of 7 held, and our file): nothing changed"), "")
    assert len(site.ssh_calls()) == 1


def test_on_dry_run_says_what_it_would_hold_and_write_in_one_call(site, answers, capfd):
    answers.call(1, PARTLY)
    assert hold(site, "on", dry_run=True) == 0
    assert capfd.readouterr() == (said(f"hold on: would hold 3: {', '.join(NOT_PART)}",
                                       f"hold on: would write our file {PATH}", "--dry-run: nothing was changed"), "")
    assert len(site.ssh_calls()) == 1 and answers.sent(1) == ""


def test_on_dry_run_with_all_held_or_the_file_right_says_so(site, answers, capfd):
    answers.call(1, read_answer(held=SET))
    assert hold(site, "on", dry_run=True) == 0
    assert said("hold on: nothing to hold: all 7 held already", f"hold on: would write our file {PATH}") in (
        capfd.readouterr().out)
    (answers.folder / "count").unlink()
    answers.call(1, read_answer(held=PART, file=FILE))
    assert hold(site, "on", dry_run=True) == 0
    assert said(f"hold on: would hold 3: {', '.join(NOT_PART)}",
                f"hold on: our file {PATH} is there already, as it should be") in capfd.readouterr().out


def test_on_holds_what_is_not_held_writes_our_file_and_reads_again(site, answers, capfd):
    answers.call(1, PARTLY)
    answers.call(3, COMPLETE)
    assert hold(site, "on") == 0
    assert capfd.readouterr() == (said(f"hold on: held 3: {', '.join(NOT_PART)}", f"hold on: wrote our file {PATH}",
                                       "hold complete (7 of 7 held, and our file)"), "")
    first, change, again = site.ssh_calls()
    assert first[-1] == serverhold.READ and again[-1] == serverhold.READ
    assert change[-1] == "sh -s" and change[-2] == "root@203.0.113.7"
    assert answers.sent(2) == on_script(NOT_PART)


def test_on_with_all_held_only_writes_the_file(site, answers, capfd):
    answers.call(1, read_answer(held=SET))
    answers.call(3, COMPLETE)
    assert hold(site, "on") == 0
    assert capfd.readouterr().out == said(f"hold on: wrote our file {PATH}", "hold complete (7 of 7 held, and our file)")
    assert answers.sent(2) == on_script([])


def test_as_another_user_the_change_runs_through_sudo_n(site, answers, capfd):
    site.settings.write_text(site.settings.read_text(encoding="utf-8").replace("user = root", "user = claude"),
                             encoding="utf-8")
    answers.call(1, PARTLY)
    answers.call(3, COMPLETE)
    assert hold(site, "on") == 0
    first, change, again = site.ssh_calls()
    assert change[-1] == "sudo -n sh -s" and change[-2] == "claude@203.0.113.7"
    assert first[-1] == serverhold.READ and again[-1] == serverhold.READ


def test_on_that_leaves_the_hold_not_complete_is_207_saying_what(site, answers, capfd):
    answers.call(1, PARTLY)
    answers.call(3, read_answer(held=SET[:-1], file=FILE))
    assert hold(site, "on") == 207
    assert capfd.readouterr().out == said(
        f"hold on: held 3: {', '.join(NOT_PART)}", f"hold on: wrote our file {PATH}",
        "NOT held: nvidia-utils-595-server", f"our file {PATH} is there, as hold on writes it",
        "hold not complete (6 of 7 held, and our file)")


def test_a_change_that_fails_on_the_server_is_207_with_its_last_words_and_the_read_after(site, answers, capfd):
    answers.call(1, PARTLY)
    answers.call(2, err="Reading package lists...\nE: Could not get lock /var/lib/dpkg/lock-frontend. It is held by "
                        "process 4242 (unattended-upgr)\n", code=100)
    answers.call(3, PARTLY)
    assert hold(site, "on") == 207
    out, err = capfd.readouterr()
    assert err == ("server-setup: gex: hold on: the change failed on the server (exit 100): E: Could not get lock "
                   "/var/lib/dpkg/lock-frontend. It is held by process 4242 (unattended-upgr)\n")
    assert out == said(*[f"NOT held: {n}" for n in NOT_PART], f"our file {PATH} is not there",
                       "hold not complete (4 of 7 held; our file not there)")
    assert len(site.ssh_calls()) == 3


def test_a_change_that_fails_saying_nothing_says_so(site, answers, capfd):
    answers.call(1, PARTLY)
    answers.call(2, code=1)
    answers.call(3, PARTLY)
    assert hold(site, "on") == 207
    assert capfd.readouterr().err == ("server-setup: gex: hold on: the change failed on the server (exit 1): it said "
                                      "nothing\n")


def test_a_failed_change_is_207_even_when_the_read_after_is_complete(site, answers, capfd):
    answers.call(1, PARTLY)
    answers.call(2, err="something odd\n", code=2)
    answers.call(3, COMPLETE)
    assert hold(site, "on") == 207


# hold off

def test_off_unholds_the_set_removes_our_file_and_reads_again(site, answers, capfd):
    answers.call(1, COMPLETE)
    answers.call(3, NONE_HELD)
    assert hold(site, "off") == 0
    assert capfd.readouterr() == (said(f"hold off: unheld 7: {', '.join(SET)}", f"hold off: removed our file {PATH}",
                                       "hold off (none of 7 held, no file of ours)"), "")
    assert answers.sent(2) == f"apt-mark unhold -- {' '.join(SET)} >/dev/null && rm -f -- {PATH}\n"
    assert site.ssh_calls()[1][-1] == "sh -s"


def test_off_unholds_only_the_held_packages_of_the_set_never_another(site, answers, capfd):
    answers.call(1, PARTLY)
    answers.call(3, NONE_HELD)
    assert hold(site, "off") == 0
    assert answers.sent(2) == f"apt-mark unhold -- {' '.join(PART)} >/dev/null\n"
    assert "some-other-package" not in answers.sent(2)
    assert capfd.readouterr().out == said(f"hold off: unheld 4: {', '.join(PART)}",
                                          "hold off (none of 7 held, no file of ours)")


def test_off_when_already_off_changes_nothing_in_one_call(site, answers, capfd):
    answers.call(1, NONE_HELD)
    assert hold(site, "off") == 0
    assert capfd.readouterr() == (said("hold off: already off (none of 7 held, no file of ours): nothing changed"), "")
    assert len(site.ssh_calls()) == 1


def test_off_dry_run_says_what_it_would_unhold_and_remove_in_one_call(site, answers, capfd):
    answers.call(1, read_answer(held=PART, file=FILE))
    assert hold(site, "off", dry_run=True) == 0
    assert capfd.readouterr() == (said(f"hold off: would unhold 4: {', '.join(PART)}",
                                       f"hold off: would remove our file {PATH}", "--dry-run: nothing was changed"), "")
    assert len(site.ssh_calls()) == 1


def test_off_dry_run_with_none_held_or_no_file_says_so(site, answers, capfd):
    answers.call(1, read_answer(file=FILE))
    assert hold(site, "off", dry_run=True) == 0
    assert said("hold off: nothing to unhold: none of 7 held", f"hold off: would remove our file {PATH}") in (
        capfd.readouterr().out)
    (answers.folder / "count").unlink()
    answers.call(1, PARTLY)
    assert hold(site, "off", dry_run=True) == 0
    assert said(f"hold off: would unhold 4: {', '.join(PART)}", "hold off: no file of ours to remove") in (
        capfd.readouterr().out)


def test_off_that_leaves_packages_held_or_the_file_is_207_saying_what(site, answers, capfd):
    answers.call(1, COMPLETE)
    answers.call(3, read_answer(held=["linux-aws"], file=FILE))
    assert hold(site, "off") == 207
    assert capfd.readouterr().out == said(
        f"hold off: unheld 7: {', '.join(SET)}", f"hold off: removed our file {PATH}", "held: linux-aws",
        f"our file {PATH} is still there", "hold off not complete (1 of 7 still held; our file still there)")


def test_off_that_fails_on_the_server_says_hold_off(site, answers, capfd):
    answers.call(1, COMPLETE)
    answers.call(2, err="sudo: a password is required\n", code=1)
    answers.call(3, COMPLETE)
    assert hold(site, "off") == 207
    assert capfd.readouterr().err == ("server-setup: gex: hold off: the change failed on the server (exit 1): sudo: a "
                                      "password is required\n")


# the server not answering

def test_a_first_read_not_answering_is_203_and_nothing_more(site, answers, capfd):
    answers.call(1, code=255)
    assert hold(site, "on") == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)
    assert len(site.ssh_calls()) == 1


def test_a_first_read_past_the_time_limit_is_203(site, answers, capfd, monkeypatch):
    monkeypatch.setattr(serverhold, "TIME_LIMIT", 0.3)
    answers.call(1, hang=True)
    assert hold(site, "status") == 203
    assert capfd.readouterr().err == "server-setup: gex did not answer within 0.3 seconds: nothing was read.\n"


@pytest.mark.parametrize("how", ["lost", "hangs"])
def test_a_change_not_answering_is_203_may_or_may_not_and_no_read_after(site, answers, capfd, monkeypatch, how):
    monkeypatch.setattr(serverhold, "TIME_LIMIT", 0.3)
    answers.call(1, PARTLY)
    answers.call(2, code=255, hang=how == "hangs")
    assert hold(site, "on") == 203
    assert capfd.readouterr() == ("", ("server-setup: gex: hold on: the server stopped answering during the change: "
                                      "it may or may not have been made; see server-setup hold status\n"))
    assert len(site.ssh_calls()) == 2


def test_a_read_after_not_answering_is_203_the_change_made(site, answers, capfd):
    answers.call(1, COMPLETE)
    answers.call(3, code=255)
    assert hold(site, "off") == 203
    out, err = capfd.readouterr()
    assert out == said(f"hold off: unheld 7: {', '.join(SET)}", f"hold off: removed our file {PATH}")
    assert err == ("server-setup: gex: hold off: the change was made, but the server stopped answering before it "
                   "could be read again; see server-setup hold status\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_read_after_that_fails_there_is_no_server_that_stopped_answering(site, answers, capfd):
    """As where a private drive was opened meanwhile (gardener's reading of 37e7aa6, 27 December 2026)."""
    answers.call(1, COMPLETE)
    answers.call(3, err="a private drive (X): nothing is done beside it\n", code=223)
    assert hold(site, "off") == 220
    assert capfd.readouterr().err == ("server-setup: gex: hold: the read failed on the server (exit 223): a private drive (X): nothing is done beside it; what it had read is not used\n"
                                      "server-setup: gex: hold off: the change was made, but it could not be read again, as said above; see server-setup hold status\n")


# the changing script itself, run under sh with a stand-in apt-mark

@pytest.fixture
def apt_mark(tmp_path, monkeypatch):
    """A stand-in apt-mark on PATH that records its arguments; the record's path."""
    folder = tmp_path / "bin"
    folder.mkdir()
    (folder / "apt-mark").symlink_to(STUBS / "record-args")
    record = tmp_path / "apt-mark args"
    monkeypatch.setenv("PATH", f"{folder}:{os.environ['PATH']}")
    monkeypatch.setenv("CARD_TEST_RECORD", str(record))
    return record


def run_script(script):
    return subprocess.run(["sh", "-s"], input=script, capture_output=True, text=True, check=False)


def test_the_on_script_holds_each_name_and_writes_each_line_exactly_however_awkward(tmp_path, apt_mark):
    names = ["it's", "$HOME", "a b", "`echo no`"]
    lines = ['say "$x" and `y`', "back\\slash", "</script>", "é and ü", "  indented;"]
    path = tmp_path / "our dir" / "52server-tools-hold"
    path.parent.mkdir()
    done = run_script(serverhold.change_script("on", names, lines, str(path)))
    assert done.returncode == 0, done.stderr
    assert apt_mark.read_bytes().split(b"\0")[:-1] == [b"hold", b"--"] + [n.encode() for n in names]
    assert path.read_text(encoding="utf-8") == "".join(f"{line}\n" for line in lines)
    assert sorted(p.name for p in path.parent.iterdir()) == ["52server-tools-hold"]


def test_when_apt_mark_fails_the_script_fails_and_writes_no_file(tmp_path, apt_mark, monkeypatch):
    monkeypatch.setenv("CARD_TEST_EXIT", "100")
    path = tmp_path / "52server-tools-hold"
    done = run_script(serverhold.change_script("on", ["a"], ["x"], str(path)))
    assert done.returncode == 100
    assert list(tmp_path.glob("52server-tools-hold*")) == []


def test_the_off_script_unholds_and_removes_only_our_file(tmp_path, apt_mark):
    path = tmp_path / "52server-tools-hold"
    path.write_text("ours\n", encoding="utf-8")
    (tmp_path / "50unattended-upgrades").write_text("ubuntu's\n", encoding="utf-8")
    done = run_script(serverhold.change_script("off", ["a", "it's"], True, str(path)))
    assert done.returncode == 0, done.stderr
    assert apt_mark.read_bytes().split(b"\0")[:-1] == [b"unhold", b"--", b"a", b"it's"]
    assert not path.exists() and (tmp_path / "50unattended-upgrades").read_text(encoding="utf-8") == "ubuntu's\n"
