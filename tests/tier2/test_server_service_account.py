"""Tier 2: server-setup service-account (qiang's Request 22; PLAN.md, "The service account miao", Settled 191 and 192): the service account (`miao`: a
system account, no password, no sign-in, a nologin shell, a home that does not exist), the group that may read its logs (`miao-logs`), one login
(`squirrel`) put in that group, and the sudoers rule that lets that login run card, and nothing else, as the account. At the machine itself, as root.

The machine is an invented /etc under a folder (passwd, group, shadow, sudoers.d); useradd, groupadd, usermod and visudo are stand-ins on PATH
(tests/stubs/account) that record their calls and change nothing, so what the command asks of them is what is asserted."""
import os
import stat

import pytest

from servertools import serveraccount

CARD = "/opt/server-tools/current/card"
FILE = "etc/sudoers.d/server-tools-service-account"
RULE = ("# server-tools' server-setup service-account: squirrel may run card as miao without a password. Remove this file to take it away.\n"
        f"squirrel ALL=(miao) NOPASSWD: {CARD}\n")
OLD_RULE = RULE.replace(CARD, "/old/card")
NOTHING = "; nothing was changed"

LOGIN_ONLY_PASSWD = "root:x:0:0:root:/root:/bin/bash\nsquirrel:x:1000:1000:Squirrel:/home/squirrel:/bin/bash\n"
LOGIN_ONLY_GROUP = "root:x:0:\nsquirrel:x:1000:\n"
LOGIN_ONLY_SHADOW = "root:*:20000:0:99999:7:::\nsquirrel:$6$hash:20000:0:99999:7:::\n"
MIAO_PASSWD = "miao:x:998:998::/nonexistent:/usr/sbin/nologin\n"
MIAO_SHADOW = "miao:!:20000:::::: \n"


class Machine:
    def __init__(self, folder, monkeypatch):
        self.root = folder / "root"
        (self.root / "etc/sudoers.d").mkdir(parents=True)
        self.etc("passwd", LOGIN_ONLY_PASSWD)
        self.etc("group", LOGIN_ONLY_GROUP)
        self.etc("shadow", LOGIN_ONLY_SHADOW)
        self.log = folder / "calls"
        monkeypatch.setattr(os, "geteuid", lambda: 0)
        monkeypatch.setattr(serveraccount, "ROOT", self.root)
        monkeypatch.setenv("ACCOUNT_TEST_LOG", str(self.log))
        monkeypatch.delenv("ACCOUNT_TEST_FAIL", raising=False)
        stubs = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stubs", "account")
        monkeypatch.setenv("PATH", f"{os.path.abspath(stubs)}:{os.environ['PATH']}")

    def etc(self, name, text):
        (self.root / "etc" / name).write_text(text, encoding="utf-8")

    def append(self, name, text):
        with (self.root / "etc" / name).open("a", encoding="utf-8") as handle:
            handle.write(text)

    def all_there(self):
        self.append("passwd", MIAO_PASSWD)
        self.etc("group", LOGIN_ONLY_GROUP + "miao:x:998:\nmiao-logs:x:997:squirrel\n")
        self.append("shadow", MIAO_SHADOW)
        (self.root / FILE).write_text(RULE, encoding="utf-8")

    def calls(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def rule(self):
        path = self.root / FILE
        return path.read_text(encoding="utf-8") if path.exists() else None


@pytest.fixture
def machine(tmp_path, monkeypatch):
    return Machine(tmp_path, monkeypatch)


def run(user="miao", group="miao-logs", login="squirrel", card=CARD, dry_run=False):
    return serveraccount.service_account(user, group, login, card, dry_run)


def said(*lines):
    return "".join(f"server-setup: here: service-account: {line}\n" for line in lines)


MAKE = ["useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin miao",
        "groupadd --system miao-logs",
        "usermod --append --groups miao-logs squirrel"]
MADE = ["user miao: made (a system account: no password, no sign-in, the shell /usr/sbin/nologin, the home /nonexistent)",
        "group miao-logs: made",
        "squirrel: put in the group miao-logs",
        f"{'/' + FILE}: written (squirrel may run {CARD} as miao, with no password, and nothing else as root)"]


# What it makes

def test_everything_is_made_on_a_machine_with_only_the_login(machine, capfd):
    assert run() == 0
    assert capfd.readouterr() == (said(*MADE, "4 made"), "")
    assert machine.calls()[:3] == MAKE
    assert machine.rule() == RULE
    assert stat.S_IMODE((machine.root / FILE).stat().st_mode) == 0o440


def test_visudo_is_shown_the_rule_before_it_is_put_in_place_and_the_temporary_file_is_gone(machine):
    run()
    [visudo] = [call for call in machine.calls() if call.startswith("visudo")]
    assert visudo.startswith("visudo -c -f ") and not visudo.endswith(FILE)
    assert (machine.log.parent / "calls.saw").read_text(encoding="utf-8") == RULE
    assert sorted(path.name for path in (machine.root / "etc/sudoers.d").iterdir()) == ["server-tools-service-account"]


def test_run_again_it_changes_nothing(machine, capfd):
    machine.all_there()
    assert run() == 0
    assert capfd.readouterr() == (said("user miao: there already", "group miao-logs: there already", "squirrel: in the group miao-logs already",
                                       f"{'/' + FILE}: there already", "nothing to do: the account, the group, the membership and the rule are all there"), "")
    assert machine.calls() == []


def test_only_what_is_missing_is_made(machine, capfd):
    machine.all_there()
    machine.etc("group", LOGIN_ONLY_GROUP + "miao:x:998:\nmiao-logs:x:997:\n")
    assert run() == 0
    assert machine.calls() == ["usermod --append --groups miao-logs squirrel"]
    assert capfd.readouterr().out == said("user miao: there already", "group miao-logs: there already", "squirrel: put in the group miao-logs",
                                          f"{'/' + FILE}: there already", "1 made, 3 there already")


def test_a_rule_that_differs_is_replaced_and_said(machine, capfd):
    machine.all_there()
    (machine.root / FILE).write_text(OLD_RULE, encoding="utf-8")
    assert run() == 0
    assert machine.rule() == RULE
    assert f"{'/' + FILE}: written, in place of one that said something else (squirrel may run {CARD} as miao, with no password, and nothing else as root)" in capfd.readouterr().out


# --dry-run

def test_dry_run_says_what_it_would_do_and_does_nothing(machine, capfd):
    assert run(dry_run=True) == 0
    assert capfd.readouterr() == (said("user miao: would be made (a system account: no password, no sign-in, the shell /usr/sbin/nologin, the home /nonexistent)",
                                       "group miao-logs: would be made", "squirrel: would be put in the group miao-logs",
                                       f"{'/' + FILE}: would be written (squirrel may run {CARD} as miao, with no password, and nothing else as root)",
                                       "--dry-run: nothing was changed"), "")
    assert machine.calls() == [] and machine.rule() is None


def test_dry_run_with_everything_there_says_there_is_nothing_to_do(machine, capfd):
    machine.all_there()
    assert run(dry_run=True) == 0
    assert capfd.readouterr().out.endswith("nothing to do: the account, the group, the membership and the rule are all there\n")


# Refusals: exit 229, nothing changed

def test_it_needs_root(machine, monkeypatch, capfd):
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    assert run() == 229
    assert capfd.readouterr() == ("", f"server-setup: here: service-account: it needs root: run it with sudo in front{NOTHING}\n")
    assert machine.calls() == [] and machine.rule() is None


@pytest.mark.parametrize("flags, words", [
    ({"user": "Miao"}, "the account name 'Miao' is not a name for a system account (small letters, digits, _ and -, starting with a letter)"),
    ({"user": "mi ao"}, "the account name 'mi ao' is not a name for a system account (small letters, digits, _ and -, starting with a letter)"),
    ({"group": "m$IAO"}, "the group name 'm$IAO' is not a name for a group (small letters, digits, _ and -, starting with a letter)"),
    ({"login": "sq\nuirrel"}, "the login name 'sq\\nuirrel' is not a name for a login (small letters, digits, _ and -, starting with a letter)"),
    ({"user": "root"}, "the account cannot be root"),
    ({"login": "root"}, "the login cannot be root"),
    ({"login": "miao"}, "the account and the login are the same, miao: the login is yours, the account is the service's"),
    ({"group": "squirrel"}, "the group name squirrel is the login's own group: pick another"),
    ({"group": "miao"}, "the group name miao is the account's own group: pick another"),
])
def test_a_wrong_name_is_refused(machine, capfd, flags, words):
    assert run(**flags) == 229
    assert capfd.readouterr() == ("", f"server-setup: here: service-account: {words}{NOTHING}\n")
    assert machine.calls() == [] and machine.rule() is None


@pytest.mark.parametrize("card", ["card", "/opt/my card", "/opt/card; rm -rf /", "/opt/$HOME/card", "/opt/card\n", "/opt/../card", "//opt/card", ""])
def test_a_card_path_that_is_not_a_plain_whole_path_is_refused(machine, capfd, card):
    assert run(card=card) == 229
    err = capfd.readouterr().err
    assert err.startswith("server-setup: here: service-account: the card path ") and err.endswith(
        f" is not a whole path of plain characters (letters, digits, _ . + - and /), such as /data/work/server-tools/current/card{NOTHING}\n")
    assert machine.calls() == [] and machine.rule() is None


def test_a_login_that_has_no_account_here_is_refused(machine, capfd):
    machine.etc("passwd", "root:x:0:0:root:/root:/bin/bash\n")
    assert run() == 229
    assert capfd.readouterr() == ("", ("server-setup: here: service-account: the login squirrel has no account on this machine: make it first, "
                                      f"and run this again{NOTHING}\n"))
    assert machine.calls() == []


@pytest.mark.parametrize("passwd, shadow, why", [
    ("miao:x:998:998::/nonexistent:/bin/bash\n", MIAO_SHADOW, "it has the shell /bin/bash, which signs in"),
    (MIAO_PASSWD, "miao:$6$hash:20000:::::: \n", "it has a password"),
    ("miao:x:0:0::/nonexistent:/usr/sbin/nologin\n", MIAO_SHADOW, "it is root's own number, 0"),
    ("miao:x:998:998::/home/miao:/usr/sbin/nologin\n", MIAO_SHADOW, "its home is /home/miao, not /nonexistent"),
])
def test_an_account_there_that_is_not_a_service_account_is_refused_and_not_touched(machine, capfd, passwd, shadow, why):
    machine.append("passwd", passwd)
    machine.append("shadow", shadow)
    assert run() == 229
    assert capfd.readouterr() == ("", (f"server-setup: here: service-account: the account miao is there, but {why}: it is not changed; "
                                      f"mend it by hand or pick another name{NOTHING}\n"))
    assert machine.calls() == []


def test_an_account_with_the_shell_false_is_a_service_account_too(machine):
    machine.append("passwd", "miao:x:998:998::/nonexistent:/bin/false\n")
    machine.append("shadow", MIAO_SHADOW)
    assert run() == 0
    assert "useradd --system" not in " ".join(machine.calls())


# Failures: exit 230, what was done before is kept

def test_a_useradd_that_fails_stops_it_there(machine, monkeypatch, capfd):
    monkeypatch.setenv("ACCOUNT_TEST_FAIL", "useradd")
    assert run() == 230
    assert capfd.readouterr() == ("", ("server-setup: here: service-account: the account miao could not be made (useradd: it said no): nothing "
                                      "else was done; run it again\n"))
    assert machine.calls() == [MAKE[0]] and machine.rule() is None


def test_a_usermod_that_fails_keeps_what_was_made(machine, monkeypatch, capfd):
    monkeypatch.setenv("ACCOUNT_TEST_FAIL", "usermod")
    assert run() == 230
    assert capfd.readouterr().err == ("server-setup: here: service-account: squirrel could not be put in the group miao-logs (usermod: it said no): "
                                      "what was made before is kept, the rule is not written; run it again\n")
    assert machine.rule() is None


def test_a_visudo_that_does_not_accept_the_rule_leaves_the_old_rule_and_no_temporary_file(machine, monkeypatch, capfd):
    machine.all_there()
    (machine.root / FILE).write_text(OLD_RULE, encoding="utf-8")
    monkeypatch.setenv("ACCOUNT_TEST_FAIL", "visudo")
    assert run() == 230
    assert capfd.readouterr().err == ("server-setup: here: service-account: visudo did not accept the rule (visudo: it said no): the rule in place "
                                      "is as it was; run it again\n")
    assert machine.rule() == OLD_RULE
    assert sorted(path.name for path in (machine.root / "etc/sudoers.d").iterdir()) == ["server-tools-service-account"]


def test_a_program_that_is_not_there_is_said_plainly(machine, monkeypatch, capfd):
    monkeypatch.setenv("PATH", "/nonexistent-folder")
    assert run() == 230
    assert capfd.readouterr().err == ("server-setup: here: service-account: the account miao could not be made (useradd could not be started: "
                                      "No such file or directory): nothing else was done; run it again\n")


# Arguments are data

def test_odd_names_and_paths_never_reach_a_program(machine):
    for flags in ({"user": "a'b"}, {"group": "$(touch x)"}, {"login": "`x`"}, {"card": "/opt/a'b"}):
        assert run(**flags) == 229
    assert machine.calls() == []


# --read-journal: the login is also put in the group systemd-journal, which reads the journal (the command log's own group is --log-group of log-folders; Request 22, fix (d)).

JOURNAL_GROUP = "systemd-journal:x:990:\n"


def test_read_journal_also_puts_the_login_in_the_journal_group(machine, capfd):
    machine.append("group", JOURNAL_GROUP)
    assert serveraccount.service_account("miao", "miao-logs", "squirrel", CARD, False, read_journal=True) == 0
    assert machine.calls()[3] == "usermod --append --groups systemd-journal squirrel"
    lines = capfd.readouterr().out.splitlines()
    assert lines[-3] == "server-setup: here: service-account: squirrel: put in the group systemd-journal, so that it reads the journal"
    assert lines[-1] == "server-setup: here: service-account: 5 made"


def test_read_journal_with_the_login_in_the_group_already_changes_nothing(machine, capfd):
    machine.all_there()
    machine.append("group", "systemd-journal:x:990:squirrel\n")
    assert serveraccount.service_account("miao", "miao-logs", "squirrel", CARD, False, read_journal=True) == 0
    assert machine.calls() == [] and "in the group systemd-journal already" in capfd.readouterr().out


def test_read_journal_with_no_journal_group_on_the_machine_is_refused(machine, capfd):
    assert serveraccount.service_account("miao", "miao-logs", "squirrel", CARD, False, read_journal=True) == 229
    assert capfd.readouterr().err == f"server-setup: here: service-account: there is no group systemd-journal on this machine{NOTHING}\n"
    assert machine.calls() == []


def test_a_dry_run_with_read_journal_says_it(machine, capfd):
    machine.append("group", JOURNAL_GROUP)
    assert serveraccount.service_account("miao", "miao-logs", "squirrel", CARD, True, read_journal=True) == 0
    assert "squirrel: would be put in the group systemd-journal, so that it reads the journal" in capfd.readouterr().out and machine.calls() == []


# --any-command (Request 24 round 2: qiang's question of 21 December 2026, Squirrel: "widen squirrel's rule to run any command as miao"): the rule names no program

ANY_RULE = ("# server-tools' server-setup service-account: squirrel may run any command as miao without a password. Remove this file to take it away.\n"
            "squirrel ALL=(miao) NOPASSWD: ALL\n")


def run_any(dry_run=False):
    return serveraccount.service_account("miao", "miao-logs", "squirrel", CARD, dry_run, any_command=True)


def test_any_command_writes_a_rule_that_lets_the_login_run_any_command_as_the_account(machine, capfd):
    assert run_any() == 0
    assert machine.rule() == ANY_RULE
    assert stat.S_IMODE((machine.root / FILE).stat().st_mode) == 0o440
    assert (machine.log.parent / "calls.saw").read_text(encoding="utf-8") == ANY_RULE
    assert capfd.readouterr().out.splitlines()[-2] == (f"server-setup: here: service-account: {'/' + FILE}: written (squirrel may run any command as miao, "
                                                      "with no password, and nothing else as root)")
    assert machine.calls()[:3] == MAKE


def test_any_command_run_again_changes_nothing(machine, capfd):
    machine.all_there()
    (machine.root / FILE).write_text(ANY_RULE, encoding="utf-8")
    assert run_any() == 0
    assert machine.calls() == [] and "nothing to do" in capfd.readouterr().out


def test_the_card_only_rule_is_replaced_by_the_wider_one_and_said(machine, capfd):
    machine.all_there()
    assert machine.rule() == RULE
    assert run_any() == 0
    assert machine.rule() == ANY_RULE
    assert (f"{'/' + FILE}: written, in place of one that said something else (squirrel may run any command as miao, with no password, and nothing else as root)"
            in capfd.readouterr().out)


def test_run_without_any_command_puts_the_card_only_rule_back_and_says_so(machine, capfd):
    machine.all_there()
    (machine.root / FILE).write_text(ANY_RULE, encoding="utf-8")
    assert run() == 0
    assert machine.rule() == RULE
    assert "in place of one that said something else" in capfd.readouterr().out


def test_a_dry_run_with_any_command_says_it_and_changes_nothing(machine, capfd):
    machine.all_there()
    assert run_any(dry_run=True) == 0
    assert "would be written, in place of one that said something else (squirrel may run any command as miao" in capfd.readouterr().out
    assert machine.rule() == RULE and machine.calls() == []


# Whose the card is that the rule lets the login run as the account, and what the account may do besides (finding 14 of the table of what runs as root)

@pytest.fixture
def a_card(machine):
    """A card on the machine, reached by the link `current`, all root's; and a way to say of one path that it is another account's."""
    release = machine.root / "opt/server-tools/releases/abc"
    release.mkdir(parents=True)
    (release / "card").write_text("", encoding="utf-8")
    (machine.root / "opt/server-tools/current").symlink_to("releases/abc")

    def open_to_others(path):
        (machine.root / path).chmod(0o777)
    return open_to_others


def test_a_card_that_only_root_could_change_is_right(machine, a_card):
    assert run() == 0


@pytest.mark.parametrize("path, named", [("opt", "opt"), ("opt/server-tools", "opt/server-tools"), ("opt/server-tools/releases", "opt/server-tools/releases"),
                                         ("opt/server-tools/releases/abc", "opt/server-tools/current"), ("opt/server-tools/releases/abc/card", "opt/server-tools/current/card")])
def test_a_card_that_another_account_could_change_is_refused(machine, a_card, capfd, path, named):
    a_card(path)
    assert run() == 229
    err = capfd.readouterr().err
    assert err.startswith(f"server-setup: here: service-account: /{named} can be changed by another account than root (") and err.endswith(
        f"rwxrwxrwx), who could put another program in the place of {CARD}, which squirrel would run as miao: sudo chown root:root /{named}; sudo chmod go-w /{named}{NOTHING}\n")
    assert machine.calls() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("target", ["/data/lab/tools", "../data/lab/tools"])
def test_a_link_that_leads_to_another_accounts_link_is_followed_step_by_step(machine, a_card, capfd, target):
    """The folder that holds the second link is neither above the path as it is named nor above its end (gardener's I1 of its reading of 76beb6e, 26 December 2026)."""
    (machine.root / "data/lab").mkdir(parents=True)
    (machine.root / "data/lab/tools").symlink_to(machine.root / "opt/server-tools/releases/abc")
    (machine.root / "data/lab").chmod(0o777)
    (machine.root / "opt/tools").symlink_to(str(machine.root) + target if target.startswith("/") else target)
    assert run(card="/opt/tools/card") == 229
    assert capfd.readouterr().err.startswith("server-setup: here: service-account: /data/lab can be changed by another account than root (")


def test_links_that_lead_round_and_round_are_refused(machine, capfd):
    (machine.root / "opt").mkdir()
    (machine.root / "opt/card").symlink_to("other")
    (machine.root / "opt/other").symlink_to("card")
    assert run(card="/opt/card") == 229
    assert "/opt/card can be changed by another account than root (whose it is cannot be read (" in capfd.readouterr().err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_no_line_takes_a_home_from_who_lives_in_it(machine, capfd):
    """Her login could write nothing in it any more, and the card would still be hers (I2)."""
    machine.append("passwd", "ana:x:1007:1007::/home/ana:/bin/bash\n")
    (machine.root / "home/ana/server-tools").mkdir(parents=True)
    (machine.root / "home/ana/server-tools/card").write_text("", encoding="utf-8")
    (machine.root / "home/ana").chmod(0o777)
    assert run(card="/home/ana/server-tools/card") == 229
    err = capfd.readouterr().err
    assert err.startswith("server-setup: here: service-account: /home/ana can be changed by another account than root (") and "chown" not in err
    assert err.endswith(f"which squirrel would run as miao: it lies in a login's home: install card where only root can write, and give that one as --card{NOTHING}\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_account_in_libvirts_group_is_as_good_as_root_too(machine, capfd):
    """Its members can start a machine that has this one's disks."""
    test_an_account_that_is_in_a_group_as_good_as_root_is_refused(machine, capfd, "libvirt", "libvirt:x:119:miao\n")


def test_a_card_that_is_not_there_yet_is_no_hindrance(machine):
    assert run() == 0


def test_with_any_command_allowed_the_card_is_not_asked_about(machine, a_card):
    a_card("opt/server-tools")
    assert run_any() == 0


@pytest.mark.parametrize("group, line", [("docker", "docker:x:990:ana,miao\n"), ("sudo", "sudo:x:27:miao\n"), ("disk", "disk:x:998:\n")])
def test_an_account_that_is_in_a_group_as_good_as_root_is_refused(machine, capfd, group, line):
    """disk here is the account's own first group: its number is that of the account's entry."""
    machine.append("passwd", MIAO_PASSWD)
    machine.append("shadow", MIAO_SHADOW)
    machine.append("group", line)
    assert run() == 229
    assert f"the account miao is there, but it is in the group {group}, which is as good as root: it is not changed" in capfd.readouterr().err and machine.calls() == []
