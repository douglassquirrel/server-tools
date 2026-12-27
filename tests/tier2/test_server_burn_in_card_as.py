"""Tier 2: as whom accept's burn-in runs the card's load (finding 4 of the table of what runs as root, 25 December 2026; PLAN.md, Settled 302). It needs root for the rest, and the load is often an account's own program: root would have run whatever that account put there. So the load runs
as the account that --card-load-as names, which must always be given, and which is never root (Settled 311; test_server_burn_in_watch.py). The machine is that of test_server_burn_in.py."""
import os
import pwd

import pytest
from conftest import STUBS
from test_server_burn_in import blank, box, burn_in, said, scratch  # noqa: F401

ME = pwd.getpwuid(os.getuid()).pw_name


@pytest.fixture
def program(box):  # noqa: F811
    """A program at /opt/lab/burn it.py."""
    path = box.root / "opt/lab/burn it.py"
    path.parent.mkdir(parents=True)
    path.write_text("", encoding="utf-8")
    box.lasts("card-load", until=100000)
    return path


@pytest.fixture
def becomes(monkeypatch):
    from servertools import cardapart
    monkeypatch.setattr(cardapart, "SETPRIV", str(STUBS / "setpriv" / "setpriv"))


def test_the_load_runs_as_the_account_that_is_named(box, program, becomes, capfd, monkeypatch):  # noqa: F811
    started = []
    from servertools import serverburnload
    real = serverburnload.subprocess.Popen
    monkeypatch.setattr(serverburnload.subprocess, "Popen", lambda argv, **more: (started.append((argv, more)), real(argv, **more))[1])
    program.chmod(0o666)
    environment = {"BURNIN_TEST_DIR": str(box.programs), "PATH": os.environ["PATH"], "HOME": "/home/lab"}
    monkeypatch.setattr("servertools.cardowner.environment", lambda account: {**environment, "USER": account.pw_name})
    assert burn_in("card", "--time", "60s", "--card-load", "card-load '/opt/lab/burn it.py'", "--card-load-as", ME) == 0
    lines, _ = said(capfd)
    assert "ok: the card's load: ran for 1m (expected to run for 1m)" in lines
    argv, more = next((argv, more) for argv, more in started if argv[-1].startswith("card-load"))
    groups = ",".join(map(str, os.getgrouplist(ME, os.getgid())))
    assert argv[argv.index("120"):] == ["120", str(STUBS / "setpriv" / "setpriv"), "--reuid", str(os.getuid()), "--regid", str(pwd.getpwuid(os.getuid()).pw_gid), "--groups", groups, "--", "sh", "-c", "card-load '/opt/lab/burn it.py'"]
    assert (more["cwd"], more["env"]["USER"], more["env"]["HOME"], more["start_new_session"]) == ("/", ME, "/home/lab", True)
    assert box.args("card-load") == [["/opt/lab/burn it.py"]] and (box.programs / "card-load.stopped").exists()


@pytest.mark.parametrize("who", ["me", "root"])
@pytest.mark.parametrize("part", ["card", "all"])
def test_a_file_named_from_the_folder_one_stands_in_is_refused_before_the_blank_disk_is_asked_for(box, becomes, capfd, monkeypatch, tmp_path, part, who):  # noqa: F811
    """In `all` it would end in its first second, and the disk be written over for an hour."""
    (tmp_path / "burn.py").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    blank(box)
    disks = ("--blank-disk", "/dev/nvme1n1") if part == "all" else ()
    assert burn_in(part, "--time", "60s", *disks, "--card-load", "card-load burn.py", "--card-load-as", ME if who == "me" else "root") == 237
    why = "--card-load: burn.py: name it by its whole path" if who == "me" else "--card-load-as root: "
    err = capfd.readouterr().err
    assert err.startswith(f"server-setup: here: accept: {why}") and err.endswith("; nothing was started\n") and box.asked == []


@pytest.mark.parametrize("command", ["card-load burn.py", "card-load --file=burn.py", "sh -c 'card-load burn.py'", "true; card-load burn.py"])
def test_in_whatever_word_it_stands(box, becomes, capfd, monkeypatch, tmp_path, command):  # noqa: F811
    (tmp_path / "burn.py").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert burn_in("card", "--time", "60s", "--card-load", command, "--card-load-as", ME) == 237
    assert capfd.readouterr().err == "server-setup: here: accept: --card-load: burn.py: name it by its whole path, as the load does not run in this folder; nothing was started\n"


def test_a_piece_of_a_quoted_name_is_no_name(box, program, becomes, capfd, monkeypatch, tmp_path):  # noqa: F811
    (tmp_path / "it.py").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert burn_in("card", "--time", "60s", "--card-load", "card-load '/opt/lab/burn it.py'", "--card-load-as", ME, "--dry-run") == 0


def test_an_account_that_is_not_there(box, capfd):  # noqa: F811
    assert burn_in("card", "--time", "60s", "--card-load", "card-load", "--card-load-as", "no-such-one") == 237
    assert capfd.readouterr().err == "server-setup: here: accept: --card-load-as no-such-one: there is no such account on this machine; nothing was started\n"


def test_a_dry_run_says_as_whom(box, program, capfd):  # noqa: F811
    assert burn_in("card", "--time", "60s", "--card-load", "card-load", "--card-load-as", ME, "--dry-run") == 0
    assert f"would run: card-load (as {ME})" in said(capfd)[0]


@pytest.mark.parametrize("part", ["card", "all"])
@pytest.mark.parametrize("dry_run", [(), ("--dry-run",)])
def test_a_load_without_an_account_is_refused(box, scratch, program, capfd, part, dry_run):  # noqa: F811
    """What root would run is not always seen from the command: a name that must be typed cannot be missed."""
    disks = ("--scratch", scratch) if part == "all" else ()
    assert burn_in(part, "--time", "60s", *disks, "--card-load", "card-load", *dry_run) == 2
    assert capfd.readouterr().err == ("server-setup: --card-load needs --card-load-as ACCOUNT: whom the program runs as, one that may use the card, "
                                      "such as the one whose program it is\n")
    assert box.calls("card-load") == []


@pytest.mark.parametrize("words, why", [
    (("memory", "--card-load-as", "lab"), "--card-load-as is for --burn-in card and all"),
    (("card", "--card-load-as", "lab"), "--burn-in card needs --card-load COMMAND: a program that keeps the card busy")])
def test_the_flag_goes_with_the_load_alone(box, capfd, words, why):  # noqa: F811
    assert burn_in(*words) == 2
    assert capfd.readouterr().err == f"server-setup: {why}\n"


