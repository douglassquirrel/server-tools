"""Tier 2: a program that server-boot keeps running as root itself (finding 8 of the table of what runs as root, 25 December 2026; PLAN.md, Settled 278a): what it runs, where it runs and where its log goes are root's alone, or the add is refused. Else whoever could change
one of them would have root run something of theirs at each start. The machine is that of test_server_boot.py; what the tests' own user makes counts as root's, until a test says otherwise."""
import os
import shlex

import pytest
from test_server_boot import PROGRAM, RUNNING, machine, page, said

from servertools import rootsown, serverboot

__all__ = ["machine"]
WHO = "data/work/in-house-tools"
NOTHING = "; nothing was changed"


def refused(machine, capfd, path, why, **changed):
    """Whether add, tried and for real, names this path and changes nothing."""
    for dry_run in (True, False):
        assert serverboot.add(page(user="root", **changed), dry_run) == 247
        out, err = capfd.readouterr()
        assert out == "" and err.startswith(said("add", f"/{path} can be changed by another account than root (").rstrip("\n")) and err.endswith(f"), {why}{NOTHING}\n")
    return not machine.unit().exists() and machine.calls() == []


def runs(named):
    """named: what the program runs, as it was given. The folder that can be changed may be somebody's home: no line of ours takes it away from them (gardener's I4 of its reading of da5126d, 26 December 2026)."""
    return ("and this program would run what that account puts there as root: run it as another user, "
            f"or, if you know what is in {named}, copy it, with what it needs, to where only root can write, and add it from there: sudo cp -R {named} /root/")


LOG = "who could put a link in the log's place, and this program would open it as root: run it as another user, or give the folder to root"


def test_a_program_of_roots_where_all_is_roots_alone_is_added(machine):
    assert serverboot.add(page(user="root"), False) == 0
    assert "User=root" in machine.unit().read_text(encoding="utf-8")


@pytest.mark.parametrize("path", ["opt", "opt/in-house-tools", "opt/in-house-tools/current", PROGRAM.lstrip("/")])
def test_a_program_or_a_folder_above_it_that_others_may_write_in_is_refused(machine, capfd, path):
    (machine.root / path).chmod(0o775)
    assert refused(machine, capfd, path, runs(PROGRAM))


def test_the_program_that_a_link_leads_to_counts_with_the_folders_above_it(machine, capfd):
    machine.write("srv/real/page", "#!/bin/sh\n").chmod(0o755)
    (machine.root / "srv/real").chmod(0o777)
    (machine.root / "opt/page").symlink_to(machine.root / "srv/real/page")
    assert refused(machine, capfd, "srv/real", runs("/opt/page"), argv=["/opt/page"])


def test_a_file_among_its_arguments_counts_as_the_program_may_run_it(machine, capfd):
    """/usr/bin/python3 /somewhere/page.py: the program is root's, and what it runs may not be."""
    machine.write("srv/page.py", "").chmod(0o666)
    assert refused(machine, capfd, "srv/page.py", runs("/srv/page.py"), argv=[PROGRAM, "/srv/page.py"])


@pytest.mark.parametrize(("word", "path"), [("page.py", "srv/lab/page.py"), ("./page.py", "srv/lab/page.py"), ("more/it's one.py", "srv/lab/more/it's one.py"), ("../page.py", "srv/page.py")])
def test_a_file_that_is_named_from_the_folder_that_it_runs_in_counts_too(machine, capfd, word, path):
    """python3 page.py, in a folder of root's: the file may be another's (gardener's I3 of its reading of da5126d, 26 December 2026)."""
    machine.write("srv/lab/more/kept.py", "")
    machine.write(path, "").chmod(0o666)
    assert refused(machine, capfd, path, runs(shlex.quote(f"/{path}")), argv=[PROGRAM, word], folder="/srv/lab")


def test_one_that_is_roots_alone_is_no_hindrance(machine):
    machine.write("srv/lab/page.py", "")
    assert serverboot.add(page(user="root", argv=[PROGRAM, "page.py", "not there.py", "--port", "8190"], folder="/srv/lab"), False) == 0


def test_an_argument_that_names_no_file_is_no_hindrance(machine):
    (machine.root / "srv").mkdir(mode=0o777)
    (machine.root / "srv").chmod(0o777)
    assert serverboot.add(page(user="root", argv=[PROGRAM, "--port", "8190", "/srv", "/not/there"]), False) == 0


def test_the_folder_that_it_runs_in_counts(machine, capfd):
    """python3 -m NAME takes NAME from there."""
    (machine.root / "data/work/film").chmod(0o775)
    assert refused(machine, capfd, "data/work/film", runs("/data/work/film"), folder="/data/work/film")


@pytest.mark.parametrize("path", [WHO, f"{WHO}/boot"])
def test_a_folder_of_the_log_that_others_may_write_in_is_refused(machine, capfd, path):
    (machine.root / path).mkdir(exist_ok=True)
    (machine.root / path).chmod(0o775)
    assert refused(machine, capfd, path, LOG, folder="/opt")


def test_another_accounts_own_folder_is_refused(machine, capfd, monkeypatch):
    monkeypatch.setattr(rootsown, "ours", lambda: os.getuid() + 1)
    assert serverboot.add(page(user="root"), False) == 247
    assert " can be changed by another account than root (" in capfd.readouterr().err


def test_a_program_of_an_accounts_is_asked_none_of_this(machine):
    (machine.root / "opt/in-house-tools").chmod(0o777)
    assert serverboot.add(page(), False) == 0


def test_a_word_too_long_for_a_name_names_no_file(machine):
    """`sh -c` with a long piece: Python up to 3.12 raised "File name too long" for it, and `add` ended in a traceback."""
    assert serverboot.add(page(user="root", argv=[PROGRAM, "-c", "echo " + "x" * 300]), False) == 0


# A unit that is there already (what Settled 283 left): `status` looks again

def there(machine):
    assert serverboot.add(page(user="root"), False) == 0
    machine.shows(RUNNING)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("path, why", [("opt/in-house-tools", runs(PROGRAM)), (WHO, LOG)])
def test_status_says_of_a_unit_that_is_there_that_what_it_runs_is_no_longer_roots_alone(machine, capfd, path, why):
    there(machine)
    capfd.readouterr()
    assert serverboot.status("in-house-tools", "page") == 0
    assert "can be changed" not in capfd.readouterr().out
    (machine.root / path).chmod(0o775)
    assert serverboot.status("in-house-tools", "page") == 0          # it runs, and starts with the machine: what its exit code says is a promise
    line, = [line for line in capfd.readouterr().out.splitlines() if "can be changed" in line]
    assert line.startswith(said("status", f"NOT SAFE: /{path} can be changed by another account than root (").rstrip("\n")) and line.endswith(f"), {why}. Then remove it here and add it so")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_status_asked_by_another_than_root_says_that_it_did_not_look(machine, capfd, monkeypatch):
    """What is that account's own would count as ours."""
    there(machine)
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    capfd.readouterr()
    assert serverboot.status("in-house-tools", "page") == 0
    assert said("status", "it runs as root: asked by root, this says whether another account could change what it runs").rstrip("\n") in capfd.readouterr().out


def test_a_status_of_an_accounts_own_program_is_as_it_was(machine, capfd):
    assert serverboot.add(page(), False) == 0
    machine.shows(RUNNING)
    (machine.root / "opt/in-house-tools").chmod(0o777)
    capfd.readouterr()
    assert serverboot.status("in-house-tools", "page") == 0
    out = capfd.readouterr().out
    assert "can be changed" not in out and "runs as root" not in out
