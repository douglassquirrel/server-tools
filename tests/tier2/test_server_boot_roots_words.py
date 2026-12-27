"""Tier 2: what a program of root's may run is looked for in the whole of what it is given: in the line of an `sh -c`, after the = of a --flag=FILE, and in --env (gardener's reading of 7be9521, 27 December 2026, D M1; PLAN.md, Settled 324). `add` went on, root ran an account's file at each start, and `status`
printed no NOT SAFE, which reads as safe. The machine is test_server_boot's."""
import shlex

import pytest
from test_server_boot import PROGRAM, RUNNING, machine, page, said
from test_server_boot_roots_program import refused, runs

from servertools import commandwords, serverboot, serverbootroots

__all__ = ["machine"]
FILE = "/srv/lab/run.sh"


@pytest.fixture
def theirs(machine):
    """A file that another account may change, in a folder that is root's."""
    machine.write(FILE.lstrip("/"), "#!/bin/sh\n").chmod(0o666)
    machine.write("bin/sh", "").chmod(0o755)
    return machine


# A line for a shell is refused, whatever it holds: `cd FOLDER && ./run.sh` names no file by a path that can be looked at, nor do $D/run.sh, ~/run.sh and a pattern (gardener's reading of 37e7aa6, 27 December 2026; Settled 327)

LINE = ("it runs a line given to a shell (sh -c), and what such a line runs cannot all be told: another account's file may be run as root at each start. Put the line in a file in which only root can write, with #!/bin/sh as its first line, and add that file; "
        "or run it as another user")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("argv", [
    ["/bin/sh", "-c", "cd /srv/lab && ./run.sh"], ["/bin/sh", "-c", FILE], ["/usr/bin/bash", "-lc", "true"], ["/bin/bash", "-o", "pipefail", "-c", "true"], ["/bin/bash", "--norc", "-ec", "true"], ["/bin/bash", "--rcfile", "/root/rc", "-c", "true"],
    ["/usr/bin/env", "A=1", "sh", "-c", "true"], ["/usr/bin/nice", "-n", "5", "/bin/dash", "-c", "true"], ["/usr/bin/env", "-S", "sh -c 'cd /srv/lab && ./run.sh'"]])
def test_a_line_for_a_shell_is_refused(theirs, capfd, argv):
    theirs.write(argv[0].lstrip("/"), "").chmod(0o755)
    for dry_run in (True, False):
        assert serverboot.add(page(user="root", argv=argv), dry_run) == 247
        assert capfd.readouterr() == ("", said("add", f"{LINE}; nothing was changed"))
    assert not theirs.unit().exists() and theirs.calls() == []


@pytest.mark.parametrize("argv", [["/bin/sh", "/root/run.sh", "-c", "x.conf"], ["/bin/sh", "-e", "/root/run.sh"], [PROGRAM, "-c", "x.conf"], [PROGRAM, "sh"], [PROGRAM, "--shell=sh", "-c"], [PROGRAM, "it's one"]])
def test_a_shell_that_is_given_a_file_is_not_nor_a_program_with_a_c_of_its_own(machine, argv):
    machine.write("root/run.sh", "")
    machine.write("bin/sh", "").chmod(0o755)
    assert serverboot.add(page(user="root", argv=argv), False) == 0


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_says_it_of_a_unit_that_an_older_release_added(theirs, capfd, monkeypatch):
    with monkeypatch.context() as older:
        older.setattr(serverbootroots, "check", lambda *_args, **_more: None)
        assert serverboot.add(page(user="root", folder="/opt", argv=["/bin/sh", "-c", "cd /srv/lab && ./run.sh"]), False) == 0
    theirs.shows(RUNNING)
    capfd.readouterr()
    serverboot.status("in-house-tools", "page")
    assert said("status", f"NOT SAFE: {LINE}. Then remove it here and add it so") in capfd.readouterr().out


# Other programs that are given a line of words

@pytest.mark.parametrize("line", [f"{FILE} --port 1", f"A=1 {FILE}", f"/usr/bin/nice '{FILE} x'", f"it's {FILE} not a line"])
def test_a_file_in_a_line_of_words_counts(theirs, capfd, line):
    assert refused(theirs, capfd, FILE.lstrip("/"), runs(FILE), argv=[PROGRAM, "-S", line])


def test_one_that_is_named_from_the_folder_that_it_runs_in_counts_there_too(theirs, capfd):
    assert refused(theirs, capfd, FILE.lstrip("/"), runs(FILE), argv=[PROGRAM, "-S", "./run.sh --port 1"], folder="/srv/lab")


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
    given = page(user="root", argv=[PROGRAM, "-S", "/srv/lab/run.sh --config=/srv/lab/run.sh 'not there'"], env=["PYTHONPATH=/srv/lab:/not/there", "WORDS=it's one", "EMPTY="])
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
