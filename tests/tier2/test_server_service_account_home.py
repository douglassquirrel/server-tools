"""Tier 2: server-setup service-account --home FOLDER (qiang's guidance of 21 December 2026, 22:35Z; Squirrel: "discuss with qiang and follow its guidance"):
the account gets a real home, so that a program run as it finds `~/.NAME.conf` there; the home is ROOT'S and cannot be written by the account (a stray cache or
history then fails loudly instead of collecting there), made by `install -d -o root -g root -m 755 FOLDER`. Without --home everything is as it was (home /nonexistent).

The machine is the invented /etc of test_server_service_account.py, with the stand-ins of tests/stubs/account (now also `install`). The seam for what a folder is
like is `serveraccount.folder_facts(path)`: None when the folder is not there, else (owner's uid, mode as an int such as 0o755)."""
import os

import pytest
from test_server_service_account import (
    CARD,
    FILE,
    LOGIN_ONLY_GROUP,
    MIAO_SHADOW,
    NOTHING,
    RULE,
    Machine,
    said,
)

from servertools import serveraccount

HOME = "/data/work/miao-home"
INSTALL = f"install -d -o root -g root -m 755 {HOME}"
USERADD = f"useradd --system --user-group --no-create-home --home-dir {HOME} --shell /usr/sbin/nologin miao"
HOME_MADE = f"home {HOME}: made (root's, mode 755: miao cannot write in it)"
WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


@pytest.fixture
def machine(tmp_path, monkeypatch):
    found = Machine(tmp_path, monkeypatch)
    found.folders = {"/data/work": (0, 0o755)}
    monkeypatch.setattr(serveraccount, "folder_facts", lambda path: found.folders.get(path), raising=False)
    return found


def run(home=HOME, dry_run=False):
    return serveraccount.service_account("miao", "miao-logs", "squirrel", CARD, dry_run, home=home)


def there(machine, miao_home):
    """The account, the group, the membership and the rule are there; the account's home is as given."""
    machine.append("passwd", f"miao:x:998:998::{miao_home}:/usr/sbin/nologin\n")
    machine.etc("group", LOGIN_ONLY_GROUP + "miao:x:998:\nmiao-logs:x:997:squirrel\n")
    machine.append("shadow", MIAO_SHADOW)
    (machine.root / FILE).write_text(RULE, encoding="utf-8")


@WAITING
def test_the_home_is_made_first_and_the_account_gets_it_on_a_machine_with_only_the_login(machine, capfd):
    assert run() == 0
    out = capfd.readouterr().out
    assert out.splitlines()[:2] == said(
        HOME_MADE, f"user miao: made (a system account: no password, no sign-in, the shell /usr/sbin/nologin, the home {HOME})").splitlines()
    assert out.splitlines()[-1].endswith("5 made")
    assert machine.calls()[:2] == [INSTALL, USERADD]


@WAITING
def test_an_account_that_has_no_home_is_given_one_and_the_folder_is_made(machine, capfd):
    there(machine, "/nonexistent")
    assert run() == 0
    assert machine.calls() == [INSTALL, f"usermod --home {HOME} miao"]
    assert capfd.readouterr().out == said(
        HOME_MADE, f"user miao: home changed from /nonexistent to {HOME}", "group miao-logs: there already",
        "squirrel: in the group miao-logs already", f"{'/' + FILE}: there already", "2 made, 3 there already")


@WAITING
def test_run_again_with_everything_there_it_changes_nothing(machine, capfd):
    there(machine, HOME)
    machine.folders[HOME] = (0, 0o755)
    assert run() == 0
    assert machine.calls() == []
    assert capfd.readouterr().out == said(
        f"home {HOME}: there already", "user miao: there already", "group miao-logs: there already", "squirrel: in the group miao-logs already",
        f"{'/' + FILE}: there already", "nothing to do: the account, the group, the membership and the rule are all there")


@WAITING
def test_a_home_folder_that_is_there_and_right_is_left_alone_while_the_account_is_changed(machine, capfd):
    there(machine, "/nonexistent")
    machine.folders[HOME] = (0, 0o755)
    assert run() == 0
    assert machine.calls() == [f"usermod --home {HOME} miao"]
    assert capfd.readouterr().out.splitlines()[:2] == said(
        f"home {HOME}: there already", f"user miao: home changed from /nonexistent to {HOME}").splitlines()


@WAITING
def test_dry_run_says_what_it_would_do_and_changes_nothing(machine, capfd):
    there(machine, "/nonexistent")
    assert run(dry_run=True) == 0
    assert capfd.readouterr().out == said(
        f"home {HOME}: would be made (root's, mode 755: miao cannot write in it)",
        f"user miao: home would be changed from /nonexistent to {HOME}", "group miao-logs: there already", "squirrel: in the group miao-logs already",
        f"{'/' + FILE}: there already", "--dry-run: nothing was changed")
    assert machine.calls() == []


@WAITING
def test_a_home_folder_that_belongs_to_someone_else_is_refused_and_nothing_is_changed(machine, capfd):
    machine.folders[HOME] = (998, 0o755)
    assert run() == 229
    assert capfd.readouterr().err == (
        f"server-setup: here: service-account: the home folder {HOME} belongs to user 998, not root: it is not changed; mend it by hand{NOTHING}\n")
    assert machine.calls() == [] and machine.rule() is None


@WAITING
@pytest.mark.parametrize("mode", [0o775, 0o757, 0o777, 0o722])
def test_a_home_folder_that_others_can_write_is_refused(machine, capfd, mode):
    machine.folders[HOME] = (0, mode)
    assert run() == 229
    assert capfd.readouterr().err == (
        f"server-setup: here: service-account: the home folder {HOME} can be written by others than root (mode {mode:o}): it is not changed; "
        f"mend it by hand{NOTHING}\n")
    assert machine.calls() == []


@WAITING
def test_an_account_with_another_home_is_refused_and_the_words_name_both(machine, capfd):
    there(machine, "/home/miao")
    assert run() == 229
    assert capfd.readouterr().err == (
        f"server-setup: here: service-account: the account miao is there, but its home is /home/miao, not {HOME}: it is not changed; "
        f"mend it by hand or pick another name{NOTHING}\n")
    assert machine.calls() == []


@WAITING
@pytest.mark.parametrize("home", ["data/work/miao-home", "/data/work/miao home", "/data//work", "/data/../work", "/data/work/", "/data/$HOME", "", "/nonexistent"])
def test_a_home_that_is_not_a_whole_plain_path_is_refused(machine, capfd, home):
    assert run(home=home) == 229
    assert capfd.readouterr().err == (
        f"server-setup: here: service-account: the home {home!r} is not a whole path of plain characters (letters, digits, _ . + - and /), "
        f"such as {HOME}{NOTHING}\n")
    assert machine.calls() == []


@WAITING
def test_the_root_folder_is_not_a_home(machine, capfd):
    assert run(home="/") == 229
    assert capfd.readouterr().err == f"server-setup: here: service-account: the home cannot be /{NOTHING}\n"


@WAITING
def test_a_folder_that_cannot_be_made_is_said_and_nothing_else_is_done(machine, capfd, monkeypatch):
    monkeypatch.setenv("ACCOUNT_TEST_FAIL", "install")
    assert run() == 230
    assert capfd.readouterr().err == (
        f"server-setup: here: service-account: the home folder {HOME} could not be made (install: it said no): nothing else was done; run it again\n")
    assert machine.calls() == [INSTALL]


@WAITING
def test_an_account_whose_home_cannot_be_changed_is_said(machine, capfd, monkeypatch):
    there(machine, "/nonexistent")
    monkeypatch.setenv("ACCOUNT_TEST_FAIL", "usermod")
    assert run() == 230
    assert capfd.readouterr().err == (
        "server-setup: here: service-account: the home of miao could not be changed (usermod: it said no): "
        "what was made before is kept; run it again\n")


def test_without_home_the_account_is_made_as_before(machine, capfd):
    assert serveraccount.service_account("miao", "miao-logs", "squirrel", CARD, False) == 0
    assert machine.calls()[0] == ("useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin miao")
    assert "home /" not in capfd.readouterr().out.replace("the home /nonexistent", "")


def test_the_stand_in_install_is_on_the_path(machine):
    assert os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stubs", "account", "install"))


# The home's parent (Lima, 21 December 2026, kept-scripts/lima-sticky-rename-try.sh: an account that OWNS the parent can rename a full root-owned child
# in it, sticky bit or not; only a parent of root's that others cannot write, or a root-owned sticky 1777 one as /tmp is, stops it)

@WAITING
@pytest.mark.parametrize("mode", [0o755, 0o1755])
def test_a_home_whose_parent_belongs_to_someone_else_is_refused_sticky_bit_or_not(machine, capfd, mode):
    machine.folders["/data/work"] = (998, mode)
    assert run() == 229
    assert capfd.readouterr().err == (
        "server-setup: here: service-account: the folder /data/work that holds the home belongs to user 998, not root: its owner could rename the home "
        f"and put one of its own in its place; pick a home under a folder of root's{NOTHING}\n")
    assert machine.calls() == []


@WAITING
def test_a_home_whose_parent_others_can_write_without_the_sticky_bit_is_refused(machine, capfd):
    machine.folders["/data/work"] = (0, 0o777)
    assert run() == 229
    assert capfd.readouterr().err == (
        "server-setup: here: service-account: the folder /data/work that holds the home can be written by others than root (mode 777): "
        f"they could rename the home and put one of their own in its place; pick a home under a folder of root's that others cannot write{NOTHING}\n")


@WAITING
def test_a_home_whose_parent_is_a_root_owned_sticky_folder_like_tmp_is_accepted(machine):
    machine.folders["/data/work"] = (0, 0o1777)
    assert run() == 0


@WAITING
def test_a_home_whose_parent_is_not_there_is_refused(machine, capfd):
    machine.folders.clear()
    assert run() == 229
    assert capfd.readouterr().err == (
        f"server-setup: here: service-account: the folder /data/work that should hold the home is not there: make it first, or pick another home{NOTHING}\n")
