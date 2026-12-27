"""Tier 2: server-boot (in-house-tools' Request 23; PLAN.md, Settled 155): a program of a project's kept running from the machine's start. The machine is an
invented /etc, /proc, /data and /opt under a folder; systemctl is a stand-in (tests/stubs/boot), whose answers are as Ubuntu 26.04 gave them on 19 December 2026."""
import contextlib
import grp
import io
import json
import os
import shlex
import types

import pytest
from conftest import STUBS

from servertools import (
    serverboot,
    serverbootbase,
    serverbootlog,
    servernetworkoff,
    typed,
)

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


UNITS = "etc/systemd/system"
PAGE = "server-boot-in-house-tools.page.service"
PAGE_WORDS = ("--who", "in-house-tools", "--name", "page")
LOG = "data/work/in-house-tools/boot/page.log"
PROGRAM = "/opt/in-house-tools/current/page"
PLAIN = "/dev/vda1 / ext4 rw,relatime 0 0\n"
LAYER = "LiveOS_rootfs / overlay rw,relatime,lowerdir=/run/rootfsbase 0 0\n/dev/vda1 /run/rootfsbase ext4 ro,relatime 0 0\n"


def shown(active, sub, code=0, status=0, pid=0, restarts=0, since="@1800000000", enabled="enabled"):
    """What `systemctl show` prints, in systemd's own order."""
    return (f"ActiveState={active}\nSubState={sub}\nUnitFileState={enabled}\nActiveEnterTimestamp={since}\nMainPID={pid}\n"
            f"NRestarts={restarts}\nExecMainCode={code}\nExecMainStatus={status}\n")


RUNNING = shown("active", "running", pid=4321)
STOPPED = shown("inactive", "dead", since="")
ENDED = shown("activating", "auto-restart", code=1, status=3, since="")
KEPT_ENDING = shown("failed", "failed", code=1, status=1, restarts=5, since="")
SINCE = "running since 2027-01-15T08:00:00Z (process 4321)"


class Machine:
    def __init__(self, folder):
        self.folder, self.root = folder, folder / "root"
        self.slept, self.given, self.owners = [], [], {}
        for path in (UNITS, "data/work/in-house-tools", "data/work/film"):
            (self.root / path).mkdir(parents=True)
        self.write("proc/mounts", PLAIN)
        self.write(PROGRAM, "#!/bin/sh\n").chmod(0o755)
        (folder / "after-start").write_text(RUNNING, encoding="utf-8")
        (folder / "after-stop").write_text(STOPPED, encoding="utf-8")

    def write(self, path, text):
        file = self.root / path.lstrip("/")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        return file

    def give(self, handle, uid, gid):
        """In place of os.fchown: which file or folder was given to whom."""
        self.given.append((os.fstat(handle).st_ino, uid, gid))

    def owned(self, path, uid):
        """A file or folder that is there is this account's."""
        self.owners[(self.root / path).lstat().st_ino] = uid

    def facts(self, handle):
        """In place of os.fstat: what the tests' own user made is root's, until it was given away or a test says whose it is."""
        found = os.fstat(handle)
        gifts = [uid for number, uid, _ in self.given if number == found.st_ino]
        return types.SimpleNamespace(st_uid=self.owners.get(found.st_ino, gifts[-1] if gifts else 0), st_gid=0, st_mode=found.st_mode, st_nlink=found.st_nlink)

    def given_to(self, path):
        """Whom this path itself, not what it points to, was given to: (uid, gid) each time."""
        return [(uid, gid) for number, uid, gid in self.given if number == (self.root / path).lstat().st_ino]

    def unit(self, name=PAGE):
        return self.root / UNITS / name

    def starts_as(self, answer):
        (self.folder / "after-start").write_text(answer, encoding="utf-8")

    def shows(self, answer, name=PAGE):
        (self.folder / f"show.{name}").write_text(answer, encoding="utf-8")

    def fails(self, verb, words):
        (self.folder / f"{verb}.code").write_text("1", encoding="utf-8")
        (self.folder / f"{verb}.err").write_text(words + "\n", encoding="utf-8")

    def works_again(self, verb):
        (self.folder / f"{verb}.code").unlink()

    def calls(self):
        """The calls of systemctl since the last look, but for those that only read."""
        path = self.folder / "calls"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        path.write_text("", encoding="utf-8")
        return [line for line in lines if not line.startswith("show ")]


@pytest.fixture
def machine(tmp_path, monkeypatch):
    found = Machine(tmp_path)
    monkeypatch.setenv("BOOT_TEST_DIR", str(tmp_path))
    monkeypatch.setenv("PATH", f"{STUBS / 'boot'}:/usr/bin:/bin")
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(serverbootbase, "ROOT", found.root)
    monkeypatch.setattr(servernetworkoff, "ROOT", found.root)
    monkeypatch.setattr(os, "fchown", found.give)
    monkeypatch.setattr(serverbootlog, "facts_of", found.facts, raising=False)
    monkeypatch.setattr(serverboot, "sleep", found.slept.append, raising=False)
    return found


@pytest.fixture
def added(machine):
    """The machine with in-house-tools/page added and running, and nothing said or called yet."""
    with contextlib.redirect_stdout(io.StringIO()):
        assert serverboot.add(page(), False) == 0
    machine.calls()
    machine.slept.clear()
    return machine


def page(**changed):
    given = {"who": "in-house-tools", "name": "page", "user": "nobody", "folder": "/data/work/in-house-tools", "env": [], "stop_wait": 30,
             "argv": [PROGRAM, "--port", "8190"]}
    return serverboot.Program(**{**given, **changed})


def said(verb, *lines, name="in-house-tools/page"):
    return "".join(f"server-boot: {verb}: {name}: {line}\n" for line in lines)


# add

UNIT = r"""# server-boot {"who": "in-house-tools", "name": "page", "user": "nobody", "folder": "/data/work/in-house-tools", "program": ["/opt/in-house-tools/current/page", "--port", "8190"]}
# Written by server-tools' server-boot add: take it away with server-boot remove.
[Unit]
Description=server-boot: in-house-tools/page
RequiresMountsFor=/data/work
StartLimitIntervalSec=60
StartLimitBurst=5

[Service]
User=nobody
WorkingDirectory=/data/work/in-house-tools
Environment="SERVER_BOOT_LOG=/data/work/in-house-tools/boot/page.log"
ExecStart="/bin/sh" "-c" "log=$$SERVER_BOOT_LOG; unset SERVER_BOOT_LOG; if [ -n \"$$log\" ]; then exec >> \"$$log\" 2>&1 || exit 1; fi; exec \"$$@\"" "sh" "/opt/in-house-tools/current/page" "--port" "8190"
Restart=always
RestartSec=5
TimeoutStopSec=30
StandardOutput=journal
StandardError=inherit

[Install]
WantedBy=multi-user.target
"""


def test_add_writes_the_unit_starts_it_and_says_so(machine, capfd):
    assert serverboot.add(page(), False) == 0
    assert capfd.readouterr() == (said(
        "add", f"wrote /{UNITS}/{PAGE}: it starts with the machine, as nobody, in /data/work/in-house-tools: {PROGRAM} --port 8190",
        f"its output goes to /{LOG}", SINCE), "")
    assert machine.unit().read_text(encoding="utf-8") == UNIT
    assert machine.calls() == ["daemon-reload", f"enable --now {PAGE}"]
    assert (machine.root / LOG).parent.is_dir()
    assert machine.slept == [3]


def test_add_puts_every_argument_and_value_in_the_unit_as_data(machine, capfd):
    """systemd reads quotes, backslashes, % and $ in a command line, and a line's end ends it: each is written so that the program is given it as it was."""
    odd = [PROGRAM, "it's $HOME 100% \"q\" \\ é", ";", "", "two\nlines\tand \x1b"]
    assert serverboot.add(page(argv=odd, env=["WORDS=a b% \"q\" \\ $HOME\nx", "EMPTY="], folder="/data/work/film"), False) == 0
    lines = machine.unit().read_text(encoding="utf-8").splitlines()
    assert r'''ExecStart="/bin/sh" "-c" "log=$$SERVER_BOOT_LOG; unset SERVER_BOOT_LOG; if [ -n \"$$log\" ]; then exec >> \"$$log\" 2>&1 || exit 1; fi; exec \"$$@\"" "sh" "/opt/in-house-tools/current/page" "it's $$HOME 100%% \"q\" \\ é" ";" "" "two\nlines\tand \x1b"''' in lines
    assert r'''Environment="WORDS=a b%% \"q\" \\ $HOME\nx"''' in lines
    assert 'Environment="EMPTY="' in lines
    assert lines.index('Environment="EMPTY="') == lines.index(r'''Environment="WORDS=a b%% \"q\" \\ $HOME\nx"''') + 1
    assert json.loads(lines[0].partition("# server-boot ")[2])["program"] == odd
    assert "WORDS" not in lines[0]


def test_add_writes_a_per_cent_sign_in_the_folder_as_data(machine):
    (machine.root / "data/work/film/100% done").mkdir()
    assert serverboot.add(page(folder="/data/work/film/100% done"), False) == 0
    assert "WorkingDirectory=/data/work/film/100%% done" in machine.unit().read_text(encoding="utf-8").splitlines()


def test_add_dry_run_shows_the_unit_and_changes_nothing(machine, capfd):
    assert serverboot.add(page(stop_wait=90), True) == 0
    assert capfd.readouterr() == (said("add", f"would write /{UNITS}/{PAGE}:") + UNIT.replace("StopSec=30", "StopSec=90")
                                  + said("add", "--dry-run: nothing was changed"), "")
    assert (machine.unit().exists(), machine.calls(), (machine.root / LOG).parent.exists()) == (False, [], False)


def test_add_of_a_program_that_ends_at_once_says_so_and_leaves_it_added(machine, capfd):
    machine.starts_as(ENDED)
    assert serverboot.add(page(), False) == 250
    out, err = capfd.readouterr()
    assert err == said("add", f"not running: it ended (exit 3), and is started again in a few seconds; its output: /{LOG}")
    assert "running since" not in out
    assert machine.unit().exists()


NOTHING = "; nothing was changed"


@pytest.mark.parametrize("change, why", [
    (lambda machine: {"user": "no-such-user-here"}, "there is no user no-such-user-here on this machine"),
    (lambda machine: {"who": "nobody-s"}, "there is no folder /data/work/nobody-s, where its output goes: make it first"),
    (lambda machine: {"folder": "/data/work/away"}, "there is no folder /data/work/away to run it in"),
    (lambda machine: {"argv": ["/opt/away"]}, "there is no program /opt/away that can be run"),
    (lambda machine: {"argv": ["/proc/mounts"]}, "there is no program /proc/mounts that can be run"),
    (lambda machine: {"argv": ["/opt"]}, "there is no program /opt that can be run"),
])
def test_add_is_refused_when_what_it_needs_is_not_there(machine, capfd, change, why):
    asked = page(**change(machine))
    assert serverboot.add(asked, False) == 247
    assert capfd.readouterr() == ("", said("add", why + NOTHING, name=f"{asked.who}/page"))
    assert (list((machine.root / UNITS).iterdir()), machine.calls()) == ([], [])


@WAITING
def test_add_of_one_that_is_there_is_refused(added, capfd):
    before = added.unit().read_text(encoding="utf-8")
    assert serverboot.add(page(user="root"), False) == 247
    assert capfd.readouterr() == ("", said(
        "add", f"it is there already: {typed.line('server-boot', '--here', 'restart', *PAGE_WORDS)} starts it anew; to change it, remove it first" + NOTHING))
    assert (added.unit().read_text(encoding="utf-8"), added.calls()) == (before, [])


def test_two_programs_whose_names_join_alike_do_not_meet(machine):
    for path in ("a", "a-b"):
        (machine.root / "data/work" / path).mkdir()
    assert serverboot.add(page(who="a", name="b-c", folder="/opt"), False) == 0
    assert serverboot.add(page(who="a-b", name="c", folder="/opt"), False) == 0
    assert sorted(file.name for file in (machine.root / UNITS).iterdir()) == ["server-boot-a-b.c.service", "server-boot-a.b-c.service"]


def test_add_that_systemd_refuses_is_taken_back(machine, capfd):
    machine.fails("enable", "Failed to enable unit: Access denied")
    assert serverboot.add(page(), False) == 248
    assert capfd.readouterr() == ("", said("add", "systemctl: Failed to enable unit: Access denied; the unit was taken back, so nothing is changed"))
    assert not machine.unit().exists()
    assert machine.calls() == ["daemon-reload", f"enable --now {PAGE}", f"disable --now {PAGE}", "daemon-reload"]


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")
def test_add_where_the_unit_cannot_be_written(machine, capfd):
    (machine.root / UNITS).chmod(0o555)
    assert serverboot.add(page(), False) == 248
    (machine.root / UNITS).chmod(0o755)
    assert capfd.readouterr() == ("", said("add", f"/{UNITS}/{PAGE} cannot be written: Permission denied; nothing was changed"))
    assert machine.calls() == []


def test_add_where_the_folder_of_its_output_cannot_be_made_is_taken_back(machine, capfd):
    machine.write("data/work/in-house-tools/boot", "a file in the way")
    assert serverboot.add(page(), False) == 248
    assert capfd.readouterr() == ("", said(
        "add", "/data/work/in-house-tools/boot cannot be made: File exists; the unit was taken back, so nothing is changed"))
    assert not machine.unit().exists()


def test_add_whose_look_afterwards_fails_does_not_say_that_nothing_changed(machine, capfd):
    machine.fails("show", "Failed to connect to system scope bus")
    assert serverboot.add(page(), False) == 248
    assert capfd.readouterr().err == said("add", "systemctl: Failed to connect to system scope bus; it was added: look again with status")
    assert machine.unit().exists()


# What needs root, and a system disk that keeps what is written

CHANGES = {"add": lambda: serverboot.add(page(), False), "stop": lambda: serverboot.stop("in-house-tools", "page"),
           "start": lambda: serverboot.start("in-house-tools", "page"), "restart": lambda: serverboot.restart("in-house-tools", "page"),
           "remove": lambda: serverboot.remove("in-house-tools", "page", False)}


@pytest.mark.parametrize("verb", CHANGES)
def test_what_changes_the_machine_needs_root(added, capfd, monkeypatch, verb):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert CHANGES[verb]() == 247
    assert capfd.readouterr() == ("", said(verb, "it needs root: run it with sudo in front" + NOTHING))
    assert added.calls() == []


@WAITING
@pytest.mark.parametrize("verb", ["add", "remove"])
def test_add_and_remove_are_refused_under_a_read_only_system_disk(added, capfd, verb):
    added.write("proc/mounts", LAYER)
    assert CHANGES[verb]() == 247
    assert capfd.readouterr() == ("", said(
        verb, "the system disk is read-only under a layer in memory, so this would be undone at the next start: "
        f"{typed.line('server-setup', 'read-only', 'off', '--here')} first, and restart" + NOTHING))
    assert (added.calls(), added.unit().exists()) == ([], True)


def test_the_rest_works_under_a_read_only_system_disk(added):
    added.write("proc/mounts", LAYER)
    assert [serverboot.restart("in-house-tools", "page"), serverboot.stop("in-house-tools", "page"), serverboot.start("in-house-tools", "page")] == [0, 0, 0]


# status

WHAT = f"starts with the machine, as nobody, in /data/work/in-house-tools: {PROGRAM} --port 8190"
OUTPUT = f"its output goes to /{LOG}"
AGAIN = typed.line("server-boot", "--here", "start", *PAGE_WORDS)


def test_status_of_one_that_runs(added, capfd, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    assert serverboot.status("in-house-tools", "page") == 0
    assert capfd.readouterr() == (said("status", SINCE, WHAT, OUTPUT), "")
    assert added.calls() == []


ODD = 'WORDS=a "b" $c %d\\e\tü\nend'
BESIDE = "to add it again as it is, give it too: "


def test_status_says_what_else_it_was_added_with_as_it_is_typed(machine, capfd):
    """The unit's first line does not tell of these: whoever removed a program and added it again lost them without a word."""
    group = grp.getgrgid(os.getgid()).gr_name
    assert serverboot.add(page(env=["PYTHONUNBUFFERED=1", ODD], stop_wait=10, log_group=group, not_if="/run/it is"), False) == 0
    capfd.readouterr()
    assert serverboot.status("in-house-tools", "page") == 0
    given = f"--env PYTHONUNBUFFERED=1 --env {shlex.quote(ODD)} --stop-wait 10s --log-group {group} --not-if-exists '/run/it is'"
    assert capfd.readouterr().out == said("status", SINCE, WHAT, f"{BESIDE}{given}", OUTPUT)


def test_status_says_the_condition_it_was_added_with(machine, capfd):
    assert serverboot.add(page(only_if="/run/miao/open"), False) == 0
    capfd.readouterr()
    assert serverboot.status("in-house-tools", "page") == 0
    assert f"{BESIDE}--only-if-exists /run/miao/open\n" in capfd.readouterr().out


def test_status_says_it_of_a_unit_that_an_older_release_wrote(added, capfd):
    old = UNIT.replace('Environment="SERVER_BOOT_LOG=/data/work/in-house-tools/boot/page.log"\n', 'Environment="PYTHONUNBUFFERED=1"\n')
    added.unit().write_text(old.replace("StandardOutput=journal", f"StandardOutput=append:/{LOG}"), encoding="utf-8")
    assert serverboot.status("in-house-tools", "page") == 0
    assert f"{BESIDE}--env PYTHONUNBUFFERED=1\n" in capfd.readouterr().out


@pytest.mark.parametrize("restarts, words", [(1, "once"), (2, "2 times")])
def test_status_says_how_often_it_was_started_again(added, capfd, restarts, words):
    added.shows(shown("active", "running", pid=4321, restarts=restarts, code=1, status=1))
    assert serverboot.status("in-house-tools", "page") == 0
    assert capfd.readouterr().out.splitlines()[0] == said("status", f"{SINCE}; it ended and was started again {words}").strip()


@pytest.mark.parametrize("answer, words", [
    (ENDED, "not running: it ended (exit 3), and is started again in a few seconds"),
    (shown("activating", "auto-restart", code=2, status=9), "not running: it ended (killed by SIGKILL), and is started again in a few seconds"),
    (shown("activating", "auto-restart", code=3, status=11), "not running: it ended (killed by SIGSEGV), and is started again in a few seconds"),
    (shown("activating", "auto-restart", code=1, status=203),
     "not running: it ended (exit 203: systemd could not run the program), and is started again in a few seconds"),
    (shown("activating", "auto-restart", code=1, status=200),
     "not running: it ended (exit 200: its user may not enter its folder), and is started again in a few seconds"),
    pytest.param(KEPT_ENDING, f"not running: it ended 5 times within a minute (the last time exit 1), and is left stopped: {AGAIN} tries again", marks=WAITING),
    pytest.param(STOPPED, f"not running: stopped, until the machine's next start or {AGAIN}", marks=WAITING),
    (shown("deactivating", "stop-sigterm", pid=4321), "not running: systemd says deactivating, stop-sigterm: look again in a moment"),
])
def test_status_of_one_that_does_not_run(added, capfd, answer, words):
    added.shows(answer)
    assert serverboot.status("in-house-tools", "page") == 250
    assert capfd.readouterr() == (said("status", words, WHAT, OUTPUT), "")


def test_status_says_one_that_will_not_start_with_the_machine(added, capfd):
    """Its unit disabled by hand: it runs now, and will not after the next start."""
    added.shows(shown("active", "running", pid=4321, enabled="disabled"))
    assert serverboot.status("in-house-tools", "page") == 250
    assert capfd.readouterr() == (said("status", SINCE, "does NOT start with the machine (systemd says disabled): remove it and add it again", OUTPUT), "")


def test_status_of_a_unit_that_is_not_as_it_was_written(added, capfd):
    added.unit().write_text("[Service]\nExecStart=/bin/true\n", encoding="utf-8")
    assert serverboot.status("in-house-tools", "page") == 248
    assert capfd.readouterr() == ("", said("status", f"/{UNITS}/{PAGE} is not as server-boot wrote it: remove it and add it again"))


def test_a_read_that_fails_is_said(added, capfd):
    added.fails("show", "Failed to connect to system scope bus")
    assert serverboot.status("in-house-tools", "page") == 248
    assert capfd.readouterr() == ("", said("status", "systemctl: Failed to connect to system scope bus"))


def test_a_machine_with_no_systemctl_is_said(added, capfd, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert serverboot.status("in-house-tools", "page") == 248
    assert capfd.readouterr() == ("", said("status", "systemctl: No such file or directory"))


BY_NAME = {"status": lambda: serverboot.status("film", "page"), "stop": lambda: serverboot.stop("film", "page"),
           "start": lambda: serverboot.start("film", "page"), "restart": lambda: serverboot.restart("film", "page"),
           "log": lambda: serverboot.log("film", "page", 20), "remove": lambda: serverboot.remove("film", "page", False)}


@WAITING
@pytest.mark.parametrize("verb", BY_NAME)
def test_a_program_that_is_not_there(added, capfd, verb):
    assert BY_NAME[verb]() == 249
    assert capfd.readouterr() == ("", said(verb, f"there is no such program: {typed.line('server-boot', '--here', 'list')} says what there is", name="film/page"))
    assert added.calls() == []


# list

@WAITING
def test_list_says_each_in_order_and_how_it_is(added, capfd):
    serverboot.add(page(who="film", name="a", folder="/opt"), False)
    added.shows(KEPT_ENDING, "server-boot-film.a.service")
    added.write(f"{UNITS}/ssh.service", "[Service]\n")
    capfd.readouterr()
    assert serverboot.list_all(None) == 0
    assert capfd.readouterr() == (
        said("list", f"not running: it ended 5 times within a minute (the last time exit 1), and is left stopped: {typed.line('server-boot', '--here', 'start', '--who', 'film', '--name', 'a')} tries again", name="film/a")
        + said("list", SINCE), "")
    assert serverboot.list_all("film") == 0
    assert capfd.readouterr().out.count("\n") == 1


@pytest.mark.parametrize("who, words", [(None, "no program is added"), ("film", "no program of film is added")])
def test_list_of_none(machine, capfd, who, words):
    assert serverboot.list_all(who) == 0
    assert capfd.readouterr() == (f"server-boot: list: {words}\n", "")


def test_list_that_cannot_be_read(added, capfd):
    added.fails("show", "Failed to connect to system scope bus")
    assert serverboot.list_all(None) == 248
    assert capfd.readouterr() == ("", said("list", "systemctl: Failed to connect to system scope bus"))


# stop, start and restart

@WAITING
def test_stop(added, capfd):
    assert serverboot.stop("in-house-tools", "page") == 0
    assert capfd.readouterr() == (said("stop", f"stopped, until the machine's next start or {AGAIN}"), "")
    assert added.calls() == [f"stop {PAGE}", f"reset-failed {PAGE}"]


@pytest.mark.parametrize("answer", [ENDED, KEPT_ENDING])
def test_stop_of_one_that_keeps_ending(added, answer):
    added.shows(answer)
    assert serverboot.stop("in-house-tools", "page") == 0
    assert added.calls() == [f"stop {PAGE}", f"reset-failed {PAGE}"]


def test_stop_of_one_that_is_stopped(added, capfd):
    added.shows(STOPPED)
    assert serverboot.stop("in-house-tools", "page") == 0
    assert capfd.readouterr() == (said("stop", "nothing to do: it is stopped already"), "")
    assert added.calls() == []


def test_stop_that_fails(added, capfd):
    added.fails("stop", "Failed to stop: timed out")
    assert serverboot.stop("in-house-tools", "page") == 248
    assert capfd.readouterr() == ("", said("stop", "systemctl: Failed to stop: timed out"))


def test_stop_that_has_nothing_to_reset_is_still_done(added):
    """systemd forgets a unit it has no more use for, and reset-failed then says it is not loaded."""
    added.fails("reset-failed", "Failed to reset failed state of unit: Unit not loaded.")
    assert serverboot.stop("in-house-tools", "page") == 0


@pytest.mark.parametrize("answer", [STOPPED, KEPT_ENDING, ENDED])
def test_start(added, capfd, answer):
    added.shows(answer)
    assert serverboot.start("in-house-tools", "page") == 0
    assert capfd.readouterr() == (said("start", SINCE), "")
    assert added.calls() == [f"reset-failed {PAGE}", f"start {PAGE}"]
    assert added.slept == [3]


def test_start_of_one_that_runs(added, capfd):
    assert serverboot.start("in-house-tools", "page") == 0
    assert capfd.readouterr() == (said("start", "nothing to do: it runs already"), "")
    assert (added.calls(), added.slept) == ([], [])


def test_restart(added, capfd):
    assert serverboot.restart("in-house-tools", "page") == 0
    assert capfd.readouterr() == (said("restart", SINCE), "")
    assert added.calls() == [f"reset-failed {PAGE}", f"restart {PAGE}"]


@pytest.mark.parametrize("verb", ["start", "restart"])
def test_a_start_of_one_that_ends_at_once_says_so(added, capfd, verb):
    added.shows(STOPPED)
    added.starts_as(ENDED)
    assert getattr(serverboot, verb)("in-house-tools", "page") == 250
    assert capfd.readouterr() == ("", said(verb, f"not running: it ended (exit 3), and is started again in a few seconds; its output: /{LOG}"))


@pytest.mark.parametrize("verb", ["start", "restart"])
def test_a_start_that_fails(added, capfd, verb):
    added.shows(STOPPED)
    added.fails(verb, "Failed to start: Unit has a bad setting")
    assert getattr(serverboot, verb)("in-house-tools", "page") == 248
    assert capfd.readouterr() == ("", said(verb, "systemctl: Failed to start: Unit has a bad setting"))


# log

def test_log_gives_the_last_lines_as_they_are(added, capfd, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 501)
    added.write(LOG, "one\ntwo é\nthree\n")
    assert serverboot.log("in-house-tools", "page", 2) == 0
    assert capfd.readouterr() == ("two é\nthree\n", "")


def test_log_of_bytes_that_are_no_text(added, capfdbinary):
    added.write(LOG, "").write_bytes(b"\xff\xfe\n")
    assert serverboot.log("in-house-tools", "page", 20) == 0
    assert capfdbinary.readouterr().out == b"\xff\xfe\n"


@pytest.mark.parametrize("there", [True, False])
def test_log_of_one_that_has_said_nothing(added, capfd, there):
    if there:
        added.write(LOG, "")
    assert serverboot.log("in-house-tools", "page", 20) == 0
    assert capfd.readouterr() == ("", said("log", "it has written nothing yet"))


@pytest.mark.skipif(os.geteuid() == 0, reason="root may read anything")
def test_log_that_cannot_be_read(added, capfd):
    added.write(LOG, "one\n").chmod(0)
    assert serverboot.log("in-house-tools", "page", 20) == 248
    assert capfd.readouterr() == ("", said("log", f"/{LOG} cannot be read: Permission denied"))


# remove

def test_remove_stops_it_for_good_and_keeps_its_output(added, capfd):
    added.write(LOG, "one\n")
    assert serverboot.remove("in-house-tools", "page", False) == 0
    assert capfd.readouterr() == (said(
        "remove", f"took away /{UNITS}/{PAGE}: it is stopped, and starts with the machine no more", f"its output is kept: /{LOG}"), "")
    assert added.calls() == [f"disable --now {PAGE}", "daemon-reload", f"reset-failed {PAGE}"]
    assert (added.unit().exists(), (added.root / LOG).read_text(encoding="utf-8")) == (False, "one\n")


def test_remove_dry_run(added, capfd):
    assert serverboot.remove("in-house-tools", "page", True) == 0
    assert capfd.readouterr() == (said(
        "remove", f"would take away /{UNITS}/{PAGE}: it would be stopped, and start with the machine no more", "--dry-run: nothing was changed"), "")
    assert (added.calls(), added.unit().exists()) == ([], True)


def test_remove_that_fails_keeps_the_unit(added, capfd):
    added.fails("disable", "Failed to disable unit: Access denied")
    assert serverboot.remove("in-house-tools", "page", False) == 248
    assert capfd.readouterr() == ("", said("remove", "systemctl: Failed to disable unit: Access denied; nothing was taken away"))
    assert added.unit().exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root may write anywhere")
def test_remove_whose_unit_cannot_be_taken_away(added, capfd):
    (added.root / UNITS).chmod(0o555)
    assert serverboot.remove("in-house-tools", "page", False) == 248
    (added.root / UNITS).chmod(0o755)
    assert capfd.readouterr() == ("", said(
        "remove", f"/{UNITS}/{PAGE} cannot be taken away: Permission denied; it is stopped, and starts with the machine no more"))


def test_remove_then_add_again(added):
    assert serverboot.remove("in-house-tools", "page", False) == 0
    assert serverboot.add(page(argv=[PROGRAM, "--port", "8191"]), False) == 0
    assert '"8191"' in added.unit().read_text(encoding="utf-8")


def test_add_as_another_user_is_refused_while_the_folder_of_the_log_is_the_first_ones(added, capfd):
    assert serverboot.remove("in-house-tools", "page", False) == 0
    capfd.readouterr()
    assert serverboot.add(page(user="daemon"), False) == 247
    assert "/data/work/in-house-tools/boot is there already and belongs to nobody, not to daemon" in capfd.readouterr().err


# add --only-if-exists PATH and --log-group GROUP (model-manager's and qiang's asks of 21 December 2026, Settled 191; qiang's Request 22, the survey, fix (d); PLAN.md, "The service
# account miao"): a program that must start only while a file is there (the private page: /run/miao/open, which cleanroom open makes) gets `ConditionPathExists=PATH`, so that
# systemd skips the start cleanly, with nothing failed and nothing flapping; add, start and status say `not started: PATH is not there: it is started once the file is
# there`, not "stopped" or "failed". A program whose logs a group may read gets `UMask=0027`, and its folder /data/work/WHO/boot the group and the mode 2750.
# Both are kept in the unit's first line (the meta) only when they are given. Written by Miao (task 168).

NOT_STARTED = "not started: /run/miao/open is not there: it is started once the file is there"
CONDITION_UNMET = shown("inactive", "dead", since="") + "ConditionResult=no\n"


def test_only_if_exists_puts_the_condition_in_the_unit_and_the_path_in_the_meta(machine, capfd):
    assert serverboot.add(page(only_if="/run/miao/open"), True) == 0
    lines = capfd.readouterr().out.splitlines()
    unit = lines[lines.index("[Unit]") - 1:]
    assert lines[1].endswith('"program": ["/opt/in-house-tools/current/page", "--port", "8190"], "only_if": "/run/miao/open"}')
    assert unit[unit.index("RequiresMountsFor=/data/work") + 1] == "ConditionPathExists=/run/miao/open"


def test_without_only_if_exists_the_unit_is_as_before(machine, capfd):
    assert serverboot.add(page(only_if=None, log_group=None), True) == 0
    assert UNIT in capfd.readouterr().out


def test_a_program_whose_condition_is_unmet_is_added_and_not_started_and_it_is_said_plainly(machine, capfd):
    machine.starts_as(CONDITION_UNMET)
    assert serverboot.add(page(only_if="/run/miao/open"), False) == 0
    out = capfd.readouterr().out.splitlines()
    assert out[-1] == f"server-boot: add: in-house-tools/page: {NOT_STARTED}"
    assert machine.calls() == ["daemon-reload", f"enable --now {PAGE}"]
    assert machine.unit().exists()


def test_status_and_list_say_not_started_for_a_condition_that_is_unmet(machine, capfd):
    machine.starts_as(CONDITION_UNMET)
    assert serverboot.add(page(only_if="/run/miao/open"), False) == 0
    capfd.readouterr()
    machine.shows(CONDITION_UNMET)
    assert serverboot.status("in-house-tools", "page") == 0
    assert capfd.readouterr().out.splitlines()[0] == said("status", NOT_STARTED).rstrip("\n")
    assert serverboot.list_all(None) == 0
    assert capfd.readouterr().out == said("list", NOT_STARTED)


def test_with_the_file_there_the_program_runs_as_any_other(machine, capfd):
    machine.starts_as(RUNNING + "ConditionResult=yes\n")
    assert serverboot.add(page(only_if="/run/miao/open"), False) == 0
    assert capfd.readouterr().out.splitlines()[-1].endswith(SINCE)


def test_a_program_that_stops_at_once_with_no_condition_is_a_failure_as_before(machine, capfd):
    machine.starts_as(shown("inactive", "dead", since="") + "ConditionResult=yes\n")
    assert serverboot.add(page(only_if="/run/miao/open"), False) == 250
    assert "not started" not in capfd.readouterr().err


def test_start_of_a_program_with_an_unmet_condition_says_not_started_and_is_0(machine, capfd):
    machine.starts_as(CONDITION_UNMET)
    serverboot.add(page(only_if="/run/miao/open"), False)
    capfd.readouterr()
    machine.shows(CONDITION_UNMET)
    assert serverboot.start("in-house-tools", "page") == 0
    assert capfd.readouterr().out.splitlines()[-1].endswith(NOT_STARTED)


@pytest.fixture
def group_calls(monkeypatch):
    import grp
    import types
    monkeypatch.setattr(grp, "getgrnam", lambda name: types.SimpleNamespace(gr_name=name, gr_gid=4242) if name == "miao-logs" else (_ for _ in ()).throw(KeyError(name)))


def test_a_log_group_gives_the_boot_folder_the_group_and_2750_and_the_unit_a_umask(machine, group_calls, capfd):
    assert serverboot.add(page(log_group="miao-logs"), False) == 0
    boot = "data/work/in-house-tools/boot"
    assert [gid for _, gid in machine.given_to(boot)] == [4242] and (machine.root / boot).stat().st_mode & 0o7777 == 0o2750
    text = machine.unit().read_text(encoding="utf-8")
    assert "UMask=0027" in text.splitlines()
    assert text.splitlines()[0].endswith('"log_group": "miao-logs"}')


def test_a_log_group_that_is_not_there_is_refused_and_nothing_is_written(machine, group_calls, capfd):
    assert serverboot.add(page(log_group="no-such-group"), False) == 247
    assert capfd.readouterr() == ("", said("add", "there is no group no-such-group on this machine; nothing was changed"))
    assert not machine.unit().exists() and machine.calls() == [] and machine.given == []


def test_a_dry_run_with_a_log_group_shows_the_umask_and_changes_nothing(machine, group_calls, capfd):
    assert serverboot.add(page(log_group="miao-logs"), True) == 0
    assert "UMask=0027" in capfd.readouterr().out and machine.given == [] and not machine.unit().exists()


def test_a_unit_file_that_is_not_as_it_was_written_does_not_stop_the_look_at_systemd_s_fields(machine):
    machine.write(f"etc/systemd/system/{PAGE}", "# server-boot not json\n")
    machine.shows(RUNNING)
    fields = serverboot._show_unit(PAGE)
    assert fields["ActiveState"] == "active" and "OnlyIf" not in fields
