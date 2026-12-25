"""Tier 2: the log of a program that server-boot keeps running is opened by the program's own account, never by root (the reading of 25 December 2026; tried on a real systemd). Its folder is the account's,
which can put a link there, and systemd, which opens a log named in the unit as root, would follow it: the program ends, is started again, and what it says goes as root into any file of the machine. So the unit names no log: a few words of shell
open it as the account and become the program; and `add` hands the log and its folder over without following a link. The machine is that of test_server_boot.py."""
import json
import os
import pwd
import shlex
import subprocess

import pytest
from test_server_boot import LOG, PAGE, UNITS, machine, page, said
from test_server_boot_sandbox import MEMORY_LOG, sandboxed
from test_server_boot_sandbox import machine as sandbox_machine

from servertools import serverboot

__all__ = ["machine", "sandbox_machine"]
NOBODY = pwd.getpwnam("nobody")
BOOT = "data/work/in-house-tools/boot"
TAKEN_BACK = "; the unit was taken back, so nothing is changed"


def lines_of(machine):
    return machine.unit().read_text(encoding="utf-8").splitlines()


# The unit

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_unit_names_no_log_for_systemd_to_open(machine):
    assert serverboot.add(page(), False) == 0
    assert "append:" not in machine.unit().read_text(encoding="utf-8") and "StandardOutput=journal" in lines_of(machine)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_logs_path_comes_after_the_programs_own_variables_so_that_none_of_them_can_change_it(machine):
    assert serverboot.add(page(env=["SERVER_BOOT_LOG=/etc/passwd", "A=b"]), False) == 0
    variables = [line for line in lines_of(machine) if line.startswith("Environment=")]
    assert variables == ['Environment="SERVER_BOOT_LOG=/etc/passwd"', 'Environment="A=b"', f'Environment="SERVER_BOOT_LOG=/{LOG}"']


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_sandboxed_programs_log_is_opened_by_itself_too(sandbox_machine):
    assert serverboot.add(sandboxed(), False) == 0
    assert "append:" not in sandbox_machine.unit().read_text(encoding="utf-8")
    assert f'Environment="SERVER_BOOT_LOG=/{MEMORY_LOG}"' in lines_of(sandbox_machine)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_shell_words_are_one_argument_in_the_unit_and_the_programs_come_after(machine):
    assert serverboot.add(page(), False) == 0
    [line] = [line for line in lines_of(machine) if line.startswith("ExecStart=")]
    words = shlex.split(line[len("ExecStart="):].replace("$$", "$").replace("%%", "%"))
    assert words == ["/bin/sh", "-c", serverboot.IN_THE_LOG, "sh", "/opt/in-house-tools/current/page", "--port", "8190"]


# The words of shell themselves, run as systemd runs them

def started(log, *program):
    """What becomes of a program that these words start with this log; None: no such variable."""
    env = {"PATH": "/usr/bin:/bin", **({} if log is None else {"SERVER_BOOT_LOG": str(log)})}
    return subprocess.run(["/bin/sh", "-c", serverboot.IN_THE_LOG, "sh", *program], env=env, capture_output=True, text=True, check=False)


SAYS = ("/bin/sh", "-c", 'printf "%s|" "$@" "${SERVER_BOOT_LOG-gone}"; echo; echo wrong >&2; exit 7', "sh")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_program_gets_its_words_as_they_were_and_both_its_streams_go_to_the_end_of_the_log(tmp_path):
    log = tmp_path / "it's $HOME.log"
    log.write_text("before\n", encoding="utf-8")
    odd = ["it's $HOME 100% \"q\" \\ é", "", "two\nlines", ";"]
    done = started(log, *SAYS, *odd)
    assert (done.returncode, done.stdout, done.stderr) == (7, "", "")
    assert log.read_text(encoding="utf-8") == "before\n" + "|".join([*odd, "gone"]) + "|\nwrong\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_log_that_cannot_be_opened_keeps_the_program_from_running_and_says_so(tmp_path):
    done = started(tmp_path / "away/page.log", "/usr/bin/touch", str(tmp_path / "it ran"))
    assert done.returncode != 0 and "away/page.log" in done.stderr
    assert not (tmp_path / "it ran").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("log", ["", None])
def test_with_no_log_named_it_speaks_where_systemd_put_it(log):
    """As while a private drive is open: cleanroom has systemd open the log on the drive, whose folder is root's."""
    assert started(log, "/bin/echo", "to the drive").stdout == "to the drive\n"


# The log and its folder, handed over by add

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_folder_of_the_log_is_given_to_the_account(machine):
    assert serverboot.add(page(), False) == 0
    assert machine.given_to(BOOT) == [(NOBODY.pw_uid, NOBODY.pw_gid)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_log_that_an_older_release_left_is_handed_over_with_what_is_in_it(machine):
    machine.write(LOG, "an older line\n")
    assert serverboot.add(page(), False) == 0
    assert machine.given_to(LOG) == [(NOBODY.pw_uid, NOBODY.pw_gid)] and (machine.root / LOG).read_text(encoding="utf-8") == "an older line\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_log_in_memory_is_handed_over_and_the_memory_disk_itself_is_not(sandbox_machine):
    sandbox_machine.write(MEMORY_LOG, "an older line\n")
    assert serverboot.add(sandboxed(), False) == 0
    assert sandbox_machine.given_to(MEMORY_LOG) == [(NOBODY.pw_uid, NOBODY.pw_gid)] and sandbox_machine.given_to("run/casual") == []


@pytest.mark.parametrize("kind", ["link", "hard link", "folder"])
def test_what_lies_in_the_logs_place_and_is_no_plain_file_is_never_handed_over(machine, kind):
    other = machine.write("etc/shadow", "the machine's\n")
    place = machine.root / LOG
    place.parent.mkdir()
    {"link": lambda: place.symlink_to(other), "hard link": lambda: os.link(other, place), "folder": place.mkdir}[kind]()
    assert serverboot.add(page(), False) == 0
    assert machine.given_to("etc/shadow") == [] and machine.given_to(LOG) == []


@pytest.fixture
def groups(monkeypatch):
    import grp
    import types
    monkeypatch.setattr(grp, "getgrnam", lambda name: types.SimpleNamespace(gr_name=name, gr_gid=4242))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("group", [None, "miao-logs"])
def test_a_folder_boot_that_is_a_link_is_refused_and_what_it_points_to_is_as_it_was(machine, groups, capfd, group):
    other = machine.root / "etc/of the machine"
    other.mkdir()
    before = other.stat().st_mode
    (machine.root / BOOT).symlink_to(other)
    assert serverboot.add(page(log_group=group), False) == 248
    assert capfd.readouterr() == ("", said("add", f"/{BOOT} is a link: no log is kept through one: take it away{TAKEN_BACK}"))
    assert not machine.unit().exists() and machine.given == [] and other.stat().st_mode == before
    assert machine.calls() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_a_log_group_the_folder_and_an_older_log_get_the_group_and_no_others_may_read_them(machine, groups):
    machine.write(LOG, "an older line\n").chmod(0o644)
    assert serverboot.add(page(log_group="miao-logs"), False) == 0
    assert machine.given_to(BOOT) == machine.given_to(LOG) == [(NOBODY.pw_uid, 4242)]
    assert ((machine.root / BOOT).stat().st_mode & 0o7777, (machine.root / LOG).stat().st_mode & 0o7777) == (0o2750, 0o640)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_that_cannot_be_given_takes_the_unit_back(machine, capfd, monkeypatch):
    def fails(*_):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(os, "fchown", fails)
    assert serverboot.add(page(), False) == 248
    assert capfd.readouterr() == ("", said("add", f"/{BOOT} cannot be given to nobody: Operation not permitted{TAKEN_BACK}"))
    assert not machine.unit().exists()


# A program that runs as root itself

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.skipif(os.getuid() == 0, reason="the invented machine's folders belong to whoever runs the tests")
def test_a_program_of_roots_is_refused_where_the_folder_of_its_log_is_anothers(machine, capfd):
    me = pwd.getpwuid(os.getuid()).pw_name
    assert serverboot.add(page(user="root"), False) == 247
    assert capfd.readouterr() == ("", said("add", f"/data/work/in-house-tools belongs to {me}, who could put a link in the log's place, and this program would open it as root: "
                                                  "run it as another user, or give the folder to root; nothing was changed"))


# What an older release added

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_says_that_a_unit_of_an_older_release_has_its_log_opened_as_root(machine, capfd):
    meta = {"who": "in-house-tools", "name": "page", "user": "nobody", "folder": "/f", "program": ["/p"]}
    machine.write(f"{UNITS}/{PAGE}", f"# server-boot {json.dumps(meta)}\n[Service]\nStandardOutput=append:/{LOG}\n")
    machine.shows((machine.folder / "after-start").read_text(encoding="utf-8"))
    assert serverboot.status("in-house-tools", "page") == 0
    assert said("status", "its log is opened as root, as an older release had it, and a link in its place would be followed: remove it and add it again") in capfd.readouterr().out


def test_status_of_a_unit_as_it_is_written_now_says_nothing_of_root(machine, capfd):
    serverboot.add(page(), False)
    capfd.readouterr()
    assert serverboot.status("in-house-tools", "page") == 0 and "root" not in capfd.readouterr().out


# While a private drive is open

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_lines_that_cleanroom_puts_beside_the_unit_send_all_to_the_drive():
    """They are read after the unit's own, so theirs count: systemd opens the log, in a folder of root's on the drive, and the shell words are told of none."""
    from servertools import cleanroomsteps
    assert cleanroomsteps.OUTPUT_TEXT.format("/mnt/miao/c07/cleanroom/boot/x.log").endswith(
        "[Service]\nStandardOutput=append:/mnt/miao/c07/cleanroom/boot/x.log\nEnvironment=SERVER_BOOT_LOG=\n")
