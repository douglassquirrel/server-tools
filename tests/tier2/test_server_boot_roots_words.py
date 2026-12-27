"""Tier 2: what a program of root's may run is looked for in the whole of what it is given: in the line of an `sh -c`, after the = of a --flag=FILE, and in --env (gardener's reading of 7be9521, 27 December 2026, D M1; PLAN.md, Settled 324). `add` went on, root ran an account's file at each start, and `status`
printed no NOT SAFE, which reads as safe. The machine is test_server_boot's."""
import shlex

import pytest
from test_server_boot import PROGRAM, RUNNING, machine, page, said
from test_server_boot_roots_program import refused, runs

from servertools import commandwords, serverboot

__all__ = ["machine"]
FILE = "/srv/lab/run.sh"


@pytest.fixture
def theirs(machine):
    """A file that another account may change, in a folder that is root's."""
    machine.write(FILE.lstrip("/"), "#!/bin/sh\n").chmod(0o666)
    machine.write("bin/sh", "").chmod(0o755)
    return machine


@pytest.mark.parametrize("line", [f"{FILE} --port 1", f"cd /; {FILE}", f"exec {FILE}>/dev/null 2>&1", f"A=1 {FILE}&", f"echo $({FILE})", f". {FILE}", f"sh -c '{FILE} --port 1'", f"/usr/bin/env -S '{FILE} x'", f"it's {FILE} not a line"])
def test_a_file_in_the_line_of_a_shell_counts(theirs, capfd, line):
    assert refused(theirs, capfd, FILE.lstrip("/"), runs(FILE), argv=["/bin/sh", "-c", line])


def test_one_that_is_named_from_the_folder_that_it_runs_in_counts_there_too(theirs, capfd):
    assert refused(theirs, capfd, FILE.lstrip("/"), runs(FILE), argv=["/bin/sh", "-c", "exec ./run.sh --port 1"], folder="/srv/lab")


@pytest.mark.parametrize("word", [f"--config={FILE}", f"-Dfile={FILE}", f"--models=a,{FILE}"])
def test_a_file_after_an_equals_sign_counts(theirs, capfd, word):
    assert refused(theirs, capfd, FILE.lstrip("/"), runs(FILE), argv=[PROGRAM, word])


@pytest.mark.parametrize("value", [FILE, f"/usr/lib:{FILE}"])
def test_a_file_that_a_variable_names_counts(theirs, capfd, value):
    assert refused(theirs, capfd, FILE.lstrip("/"), runs(FILE), env=["PORT=8190", f"BASH_ENV={value}"])


def test_a_folder_that_a_variable_names_counts_too(theirs, capfd):
    """PYTHONPATH: what lies in it is run."""
    (theirs.root / "srv/lab").chmod(0o777)
    assert refused(theirs, capfd, "srv/lab", runs("/srv/lab"), env=["PYTHONPATH=/srv/lab"])


def test_what_is_roots_alone_is_no_hindrance_in_any_of_them(machine):
    machine.write("srv/lab/run.sh", "")
    machine.write("bin/sh", "").chmod(0o755)
    given = page(user="root", argv=["/bin/sh", "-c", "cd /srv/lab; ./run.sh --config=/srv/lab/run.sh 'not there'"], env=["PYTHONPATH=/srv/lab:/not/there", "WORDS=it's one", "EMPTY="])
    assert serverboot.add(given, False) == 0


def test_a_place_for_scratch_files_is_no_hindrance(machine):
    """/tmp may be written in by all, and is every program's default."""
    (machine.root / "tmp").mkdir()
    (machine.root / "tmp").chmod(0o1777)
    assert serverboot.add(page(user="root", env=["TMPDIR=/tmp"]), False) == 0


def test_status_looks_at_the_variables_of_a_unit_that_is_there(machine, capfd):
    machine.write("srv/lab/it's 100%.py", "")
    assert serverboot.add(page(user="root", folder="/opt", env=["PYTHONSTARTUP=/srv/lab/it's 100%.py"]), False) == 0
    machine.shows(RUNNING)
    capfd.readouterr()
    assert serverboot.status("in-house-tools", "page") == 0
    assert "NOT SAFE" not in capfd.readouterr().out
    (machine.root / "srv/lab").chmod(0o777)
    serverboot.status("in-house-tools", "page")
    out = capfd.readouterr().out
    assert said("status", "NOT SAFE: /srv/lab can be changed by another account than root (").rstrip("\n") in out and runs(shlex.quote("/srv/lab/it's 100%.py")) in out


def test_an_accounts_own_program_is_asked_none_of_this(theirs):
    assert serverboot.add(page(argv=["/bin/sh", "-c", FILE], env=[f"BASH_ENV={FILE}"]), False) == 0


@pytest.mark.parametrize("command, some", [("a 'b c' d", ["a", "b c", "b", "c", "d"]), ("x --y=/z", ["--y=/z", "/z"]), ("a;b&&c|d", ["a", "b", "c", "d"]), ("it's /x y", ["/x"]), ("P=/a:/b", ["/a", "/b", "/a:/b"])])
def test_the_words_of_a_command(command, some):
    assert set(some) <= set(commandwords.within(command, pieces=True))
