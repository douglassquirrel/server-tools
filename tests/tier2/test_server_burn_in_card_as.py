"""Tier 2: as whom accept's burn-in runs the card's load (finding 4 of the table of what runs as root, 25 December 2026; PLAN.md, Settled 302). It needs root for the rest, and the load is often an account's own program: root would have run whatever that account put there. So the load runs
as the account that --card-load-as names, which must always be given; as root only by that name, and only if nobody but root could change what the command names. The machine is that of test_server_burn_in.py; what the tests' own user makes counts as root's, until a test says otherwise."""
import os
import pwd

import pytest
from conftest import STUBS
from test_server_burn_in import box, burn_in, said, scratch  # noqa: F401

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
ME = pwd.getpwuid(os.getuid()).pw_name
AS_ROOT = ("--card-load-as", "root")
OUT = "and the card's load would run what that account puts there as root: give --card-load-as ACCOUNT, one that may use the card, such as the one whose program it is; nothing was started\n"


@pytest.fixture
def program(box):  # noqa: F811
    """A program at /opt/lab/burn.py that the machine's root alone could change."""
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
    assert argv == [str(STUBS / "setpriv" / "setpriv"), "--reuid", str(os.getuid()), "--regid", str(pwd.getpwuid(os.getuid()).pw_gid), "--groups", groups, "--", "sh", "-c", "card-load '/opt/lab/burn it.py'"]
    assert (more["cwd"], more["env"]["USER"], more["env"]["HOME"], more["start_new_session"]) == ("/", ME, "/home/lab", True)
    assert box.args("card-load") == [["/opt/lab/burn it.py"]] and (box.programs / "card-load.stopped").exists()


def test_roots_own_load_begins_at_the_top_so_that_no_word_is_a_file_of_the_folder_one_stands_in(box, program, capfd, monkeypatch):  # noqa: F811
    from servertools import serverburnload
    seen = []
    real = serverburnload.subprocess.Popen
    monkeypatch.setattr(serverburnload.subprocess, "Popen", lambda argv, **more: (seen.append((argv[-1], more.get("cwd"))), real(argv, **more))[1])
    assert burn_in("card", "--time", "60s", "--card-load", "card-load '/opt/lab/burn it.py'", *AS_ROOT) ==0
    assert ("card-load '/opt/lab/burn it.py'", "/") in seen


@pytest.mark.parametrize("command", ["card-load '/opt/lab/burn it.py'", "cd / && card-load --model=\"/opt/lab/burn it.py\"", "sh -c \"card-load '/opt/lab/burn it.py'\""])
@pytest.mark.parametrize("dry_run", [(), ("--dry-run",)])
def test_a_program_that_another_account_could_change_is_not_run_as_root(box, program, capfd, command, dry_run):  # noqa: F811
    program.chmod(0o666)
    assert burn_in("card", "--time", "60s", "--card-load", command, *AS_ROOT, *dry_run) == 237
    err = capfd.readouterr().err
    assert err.startswith("server-setup: here: accept: --card-load: /opt/lab/burn it.py can be changed by another account than root (") and err.endswith(OUT) and box.calls("card-load") == []


@pytest.mark.parametrize("path", ["opt", "opt/lab"])
def test_a_folder_above_it_counts_as_well(box, program, capfd, path):  # noqa: F811
    (box.root / path).chmod(0o777)
    assert burn_in("card", "--time", "60s", "--card-load", "card-load '/opt/lab/burn it.py'", *AS_ROOT) ==237
    assert capfd.readouterr().err.startswith(f"server-setup: here: accept: --card-load: /{path} can be changed by another account than root (")


def test_so_does_what_a_link_leads_to_and_a_python_of_an_environment_with_all_that_is_in_it(box, program, capfd):  # noqa: F811
    """A venv's python is a link to the machine's own; what it loads lies beside it."""
    (box.root / "opt/env/bin").mkdir(parents=True)
    (box.root / "opt/env/pyvenv.cfg").write_text("", encoding="utf-8")
    (box.root / "opt/env/lib").mkdir()
    (box.root / "opt/python3").write_text("", encoding="utf-8")
    (box.root / "opt/env/bin/python").symlink_to(box.root / "opt/python3")
    assert burn_in("card", "--time", "60s", "--card-load", "card-load /opt/env/bin/python", *AS_ROOT, "--dry-run") == 0
    (box.root / "opt/env/lib").chmod(0o777)
    capfd.readouterr()
    assert burn_in("card", "--time", "60s", "--card-load", "card-load /opt/env/bin/python", *AS_ROOT) == 237
    assert "/opt/env/lib can be changed by another account than root (" in capfd.readouterr().err


def test_a_file_named_from_the_folder_one_stands_in_is_to_be_named_whole(box, program, capfd, monkeypatch, tmp_path):  # noqa: F811
    (tmp_path / "burn.py").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert burn_in("card", "--time", "60s", "--card-load", "card-load burn.py", *AS_ROOT) == 237
    assert capfd.readouterr().err == "server-setup: here: accept: --card-load: burn.py: name it by its whole path, as the load does not run in this folder; nothing was started\n"


def test_an_account_that_is_not_there_and_root_by_name(box, program, capfd):  # noqa: F811
    assert burn_in("card", "--time", "60s", "--card-load", "card-load", "--card-load-as", "no-such-one") == 237
    assert capfd.readouterr().err == "server-setup: here: accept: --card-load-as no-such-one: there is no such account on this machine; nothing was started\n"
    program.chmod(0o666)
    assert burn_in("card", "--time", "60s", "--card-load", "card-load '/opt/lab/burn it.py'", "--card-load-as", "root") == 237


def test_a_dry_run_says_as_whom(box, program, capfd):  # noqa: F811
    assert burn_in("card", "--time", "60s", "--card-load", "card-load", "--card-load-as", ME, "--dry-run") == 0
    assert f"would run: card-load (as {ME})" in said(capfd)[0]


def test_a_dry_run_says_so_of_root_too(box, program, capfd):  # noqa: F811
    assert burn_in("card", "--time", "60s", "--card-load", "card-load", *AS_ROOT, "--dry-run") == 0
    assert "would run: card-load (as root)" in said(capfd)[0]


@pytest.mark.parametrize("part", ["card", "all"])
@pytest.mark.parametrize("dry_run", [(), ("--dry-run",)])
def test_a_load_without_an_account_is_refused(box, scratch, program, capfd, part, dry_run):  # noqa: F811
    """What root would run is not always seen from the command: a name that must be typed cannot be missed."""
    disks = ("--scratch", scratch) if part == "all" else ()
    assert burn_in(part, "--time", "60s", *disks, "--card-load", "card-load", *dry_run) == 2
    assert capfd.readouterr().err == ("server-setup: --card-load needs --card-load-as ACCOUNT: whom the program runs as, one that may use the card, "
                                      "such as the one whose program it is (root by its name too)\n")
    assert box.calls("card-load") == []


@pytest.mark.parametrize("words, why", [
    (("memory", "--card-load-as", "lab"), "--card-load-as is for --burn-in card and all"),
    (("card", "--card-load-as", "lab"), "--burn-in card needs --card-load COMMAND: a program that keeps the card busy")])
def test_the_flag_goes_with_the_load_alone(box, capfd, words, why):  # noqa: F811
    assert burn_in(*words) == 2
    assert capfd.readouterr().err == f"server-setup: {why}\n"


# The spellings that the first look passed over (gardener's reading of 96f943e, 26 December 2026, mend 1; Settled 308)

REFUSED = "server-setup: here: accept: --card-load: {} can be changed by another account than root ("


@WAITING
@pytest.mark.parametrize("command", [
    "PATH=/opt/lab:$PATH card-load", "PYTHONPATH=/usr/lib/x:/opt/lab/src card-load", "card-load --files=/opt/x,/opt/lab/it", "card-load /opt/lab/not-there.py",
    "card-load '/opt/lab/not there.py'; true", "card-load ~/not-there.py", "card-load --model=~/x", "sh -c 'card-load ~/x'", "card-load opt/lab/x.py", "card-load /opt/lab/burn*.py"])
def test_a_folder_of_an_accounts_is_seen_in_every_spelling(box, program, capfd, monkeypatch, command):  # noqa: F811
    program.parent.chmod(0o777)
    monkeypatch.setenv("HOME", "/opt/lab")
    assert burn_in("card", "--time", "60s", "--card-load", command, *AS_ROOT, "--dry-run") == 237
    err = capfd.readouterr().err
    assert err.startswith(REFUSED.format("/opt/lab")) and err.endswith(OUT)


@WAITING
@pytest.mark.parametrize("command", ["card-load '/opt/lab/burn it.py'; true", "card-load '/opt/lab/burn it.py'&& true", "card-load /opt/lab/burn*.py", "card-load /opt/*/burn*", "card-load /opt/l?b/[b]urn*py", "card-load 'opt/lab/burn it.py'",
                                     "(card-load '/opt/lab/burn it.py')", "card-load x#'/opt/lab/burn it.py'"])
def test_a_file_of_an_accounts_in_a_folder_of_roots_is_seen_in_every_spelling(box, program, capfd, command):  # noqa: F811
    program.chmod(0o666)
    assert burn_in("card", "--time", "60s", "--card-load", command, *AS_ROOT, "--dry-run") == 237
    assert capfd.readouterr().err.startswith(REFUSED.format("/opt/lab/burn it.py"))


@pytest.mark.parametrize("command", ["card-load > /dev/null 2>&1", "card-load 2> /dev/stderr < /dev/fd/0", "card-load /opt/lab/not-there.py", "card-load /opt/lab/b*.py > /opt/lab/out.log", "card-load http://example.org/x:/y", "card-load \"it's",
                                     "sh -c '/usr/bin/python3 -c \"" + "x" * 300 + "\"'"])
def test_what_no_other_account_could_change_is_run_as_root(box, program, command):  # noqa: F811
    assert burn_in("card", "--time", "60s", "--card-load", command, *AS_ROOT, "--dry-run") == 0


def test_a_device_is_no_program_of_an_accounts():
    """On this machine itself: everybody may write to /dev/null."""
    from servertools import serverburncard
    assert serverburncard.why_not_as_root("true > /dev/null 2> /dev/stderr") is None


@WAITING
@pytest.mark.parametrize("part", ["card", "all"])
def test_a_file_named_from_the_folder_one_stands_in_is_refused_for_every_account_before_the_blank_disk_is_asked_for(box, becomes, capfd, monkeypatch, tmp_path, part):  # noqa: F811
    """In `all` it would end in its first second, and the disk be written over for an hour."""
    (tmp_path / "burn.py").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    box.put("lsblk.out", "nvme1n1 disk   \n")
    disks = ("--blank-disk", "/dev/nvme1n1") if part == "all" else ()
    assert burn_in(part, "--time", "60s", *disks, "--card-load", "card-load burn.py", "--card-load-as", ME) == 237
    assert capfd.readouterr().err.endswith("--card-load: burn.py: name it by its whole path, as the load does not run in this folder; nothing was started\n") and box.asked == []


@pytest.mark.parametrize("command", ["PATH=$PATH:/opt/lab card-load", "PATH=\"/a b:/opt/lab\" card-load", "card-load; cd /opt/lab"])
def test_the_spellings_that_were_seen_before_still_are(box, program, capfd, command):  # noqa: F811
    program.parent.chmod(0o777)
    assert burn_in("card", "--time", "60s", "--card-load", command, *AS_ROOT, "--dry-run") == 237
    assert capfd.readouterr().err.startswith(REFUSED.format("/opt/lab"))
