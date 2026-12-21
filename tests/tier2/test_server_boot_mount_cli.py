"""Tier 2: the flags of server-boot mount and of add --sandbox (model-manager's Request 49; PLAN.md, "server-boot mount, server-boot add
--sandbox, card's SANDBOX= and run --no-output"), handed to serverbootmount and serverboot. Like test_server_boot_cli.py: the functions
that would act are stand-ins that record what they are given."""
import pytest

from servertools import serverboot, serverbootcli

ADD = ["mount", "add", "--path", "/run/casual", "--size", "4G", "--mode", "0700", "--owner", "root"]


@pytest.fixture
def calls(monkeypatch):
    from servertools import serverbootmount
    found = []
    monkeypatch.setattr(serverbootmount, "add", lambda path, size, mode, owner, dry_run: found.append(("add", path, size, mode, owner, dry_run)) or 250)
    monkeypatch.setattr(serverbootmount, "remove", lambda path, dry_run: found.append(("remove", path, dry_run)) or 250)
    monkeypatch.setattr(serverbootmount, "status", lambda path: found.append(("status", path)) or 250)
    monkeypatch.setattr(serverbootmount, "list_all", lambda: found.append(("list_all",)) or 250)
    return found


def boot(*args):
    return serverbootcli.main(["--here", *args])


def test_mount_add_is_handed_over_whole(calls):
    assert boot(*ADD) == 250
    assert boot(*ADD, "--dry-run") == 250
    assert calls == [("add", "/run/casual", "4G", "0700", "root", False), ("add", "/run/casual", "4G", "0700", "root", True)]


def test_each_other_mount_verb_is_handed_over(calls):
    assert [boot("mount", "remove", "--path", "/run/casual"), boot("mount", "remove", "--path", "/run/chat_2", "--dry-run"),
            boot("mount", "status", "--path", "/run/casual"), boot("mount", "list")] == [250] * 4
    assert calls == [("remove", "/run/casual", False), ("remove", "/run/chat_2", True), ("status", "/run/casual"), ("list_all",)]


@pytest.mark.parametrize("flag, value, words", [
    ("--path", "/data/work", "--path /data/work: give /run/NAME, NAME of a-z, 0-9 and _"),
    ("--path", "/run/Casual", "--path /run/Casual: give /run/NAME, NAME of a-z, 0-9 and _"),
    ("--path", "/run/a/b", "--path /run/a/b: give /run/NAME, NAME of a-z, 0-9 and _"),
    ("--path", "/run/", "--path /run/: give /run/NAME, NAME of a-z, 0-9 and _"),
    ("--path", "run/casual", "--path run/casual: give /run/NAME, NAME of a-z, 0-9 and _"),
    ("--path", "/run/ca sual", "--path /run/ca sual: give /run/NAME, NAME of a-z, 0-9 and _"),
    ("--size", "4T", "--size 4T: give a size such as 512M or 4G (a whole number, then M or G)"),
    ("--size", "0G", "--size 0G: give a size such as 512M or 4G (a whole number, then M or G)"),
    ("--size", "4", "--size 4: give a size such as 512M or 4G (a whole number, then M or G)"),
    ("--size", "1.5G", "--size 1.5G: give a size such as 512M or 4G (a whole number, then M or G)"),
    ("--mode", "755", "--mode 755: give four octal digits, such as 0700"),
    ("--mode", "0789", "--mode 0789: give four octal digits, such as 0700"),
    ("--mode", "rwx", "--mode rwx: give four octal digits, such as 0700"),
    ("--owner", "A B", "--owner A B: give a user name (a-z, 0-9, _ and -)"),
    ("--owner", "", "--owner : give a user name (a-z, 0-9, _ and -)"),
    ("--owner", "root;ls", "--owner root;ls: give a user name (a-z, 0-9, _ and -)"),
])
def test_a_flag_that_is_wrong_is_refused_and_nothing_is_called(calls, capfd, flag, value, words):
    args = list(ADD)
    args[args.index(flag) + 1] = value
    assert boot(*args) == 2
    assert capfd.readouterr() == ("", f"server-boot: {words}\n")
    assert calls == []


@pytest.mark.parametrize("verb", ["remove", "status"])
def test_remove_and_status_refuse_a_path_that_is_not_a_memory_disk(calls, capfd, verb):
    assert boot("mount", verb, "--path", "/data/work") == 2
    assert capfd.readouterr() == ("", "server-boot: --path /data/work: give /run/NAME, NAME of a-z, 0-9 and _\n")
    assert calls == []


@pytest.mark.parametrize("args", [["mount"], ["mount", "add"], ["mount", "add", "--path", "/run/casual"], ["mount", "remove"], ["mount", "status"],
                                  ["mount", "list", "--path", "/run/casual"], ["mount", "mend"]])
def test_a_mount_verb_with_flags_missing_or_too_many_is_refused(calls, args):
    assert boot(*args) == 2
    assert calls == []


def test_a_shortened_flag_is_refused(calls):
    assert boot("mount", "add", "--pa", "/run/casual", "--size", "4G", "--mode", "0700", "--owner", "root") == 2
    assert boot("mount", "add", "--path", "/run/casual", "--size", "4G", "--mode", "0700", "--own", "root") == 2
    assert calls == []


def test_mount_needs_here_like_every_verb(calls, capfd):
    assert serverbootcli.main(ADD) == 2
    assert capfd.readouterr() == ("", "server-boot: it runs at the machine itself: give --here there, before the verb\n")
    assert calls == []


def test_the_usage_names_the_mount_verbs():
    usage = serverbootcli.build_parser().format_usage()
    for line in ("server-boot --here mount add --path /run/NAME --size SIZE --mode MODE --owner USER [--dry-run]",
                 "server-boot --here mount remove --path /run/NAME [--dry-run]",
                 "server-boot --here mount status --path /run/NAME",
                 "server-boot --here mount list"):
        assert line in usage
    assert "--sandbox SET" in usage


# add --sandbox

@pytest.fixture
def adds(monkeypatch):
    found = []
    monkeypatch.setattr(serverboot, "add", lambda program, dry_run: found.append((program, dry_run)) or 250)
    return found


SANDBOXED = ["add", "--who", "model-manager-tools", "--name", "page", "--user", "root", "--sandbox", "casual", "--", "/opt/page", "--port", "8082"]


def test_add_hands_over_the_sandbox_it_is_given(adds):
    assert boot(*SANDBOXED) == 250
    [(program, dry_run)] = adds
    assert (program.sandbox, program.argv, dry_run) == ("casual", ["/opt/page", "--port", "8082"], False)


def test_add_without_sandbox_hands_over_none(adds):
    assert boot("add", "--who", "film", "--name", "page", "--user", "root", "--", "/opt/page") == 250
    assert adds[0][0].sandbox is None


@pytest.mark.parametrize("value", ["Casual", "a b", "a/b", "x" * 41, "a_b", ""])
def test_a_sandbox_that_is_no_set_name_is_refused(adds, capfd, value):
    args = list(SANDBOXED)
    args[args.index("casual")] = value
    assert boot(*args) == 2
    assert capfd.readouterr() == ("", f"server-boot: --sandbox {value}: give 1 to 40 of a-z, 0-9 and -, beginning with a letter or digit\n")
    assert adds == []


# --group GROUP for mount add (qiang's Request 22, the survey; fix (d)). Waiting for Miao (task 167).

import os

waiting_for_miao = pytest.mark.skipif(os.environ.get("LMT_MIAO_TESTS") != "1", reason="waiting for Miao")


@waiting_for_miao
def test_a_group_is_handed_over_as_a_keyword_and_without_it_the_call_is_as_before(monkeypatch):
    from servertools import serverbootmount
    found = []
    monkeypatch.setattr(serverbootmount, "add", lambda *args, **kw: found.append((args, kw)) or 250)
    assert boot(*ADD, "--group", "miao-logs") == 250
    assert boot(*ADD) == 250
    assert found == [(("/run/casual", "4G", "0700", "root", False), {"group": "miao-logs"}), (("/run/casual", "4G", "0700", "root", False), {})]


@waiting_for_miao
@pytest.mark.parametrize("name", ["A B", "", "miao;ls", "$X", "-x"])
def test_a_group_that_is_not_a_name_is_refused_with_2(name, capfd):
    assert boot(*ADD, f"--group={name}") == 2
    assert capfd.readouterr().err.endswith(f"--group {name}: give a group name (a-z, 0-9, _ and -)\n")


@waiting_for_miao
def test_the_group_flag_is_for_mount_add_only(capfd):
    assert boot("mount", "remove", "--path", "/run/casual", "--group", "miao-logs") == 2
    assert "unrecognized arguments" in capfd.readouterr().err


@waiting_for_miao
def test_help_names_the_group_flag(capfd):
    assert boot("--help") == 0
    assert "server-boot --here mount add --path /run/NAME --size SIZE --mode MODE --owner USER [--group GROUP] [--dry-run]" in capfd.readouterr().out
