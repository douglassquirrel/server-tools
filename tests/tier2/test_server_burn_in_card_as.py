"""Tier 2: as whom accept's burn-in runs the card's load (finding 4 of the table of what runs as root, 25 December 2026; PLAN.md, Settled 302). It needs root for the rest, and the load is often an account's own program: root would have run whatever that account put there. So the load runs
as the account that --card-load-as names, which must always be given; as root only by that name, and only if nobody but root could change what the command names. The machine is that of test_server_burn_in.py; what the tests' own user makes counts as root's, until a test says otherwise."""
import os
import pwd

import pytest
from conftest import STUBS
from test_server_burn_in import box, burn_in, said, scratch  # noqa: F401

ME = pwd.getpwuid(os.getuid()).pw_name
WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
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


# As root: one whole path to a file that is root's all the way (gardener, 21:54Z, and product-manager, 22:03Z, 26 December 2026; Settled 309): what is allowed is said, and no spelling can be passed over

ONE_PATH = ("server-setup: here: accept: --card-load: as root it must be the whole path of one program, with no arguments and no signs of the shell's: write what it needs into a small script that is root's alone and name that, "
            "or give --card-load-as ACCOUNT, one that may use the card; nothing was started\n")


@pytest.fixture
def roots(box):  # noqa: F811
    """A program at /opt/lab/burn that the machine's root alone could change."""
    path = box.root / "opt/lab/burn"
    path.parent.mkdir(parents=True)
    path.write_text("", encoding="utf-8")
    return path


def as_root(command, *more):
    return burn_in("card", "--time", "60s", "--card-load", command, *AS_ROOT, *more)


def test_roots_own_program_is_run_as_root_from_the_top(box, roots, capfd, monkeypatch):  # noqa: F811
    from servertools import serverburnload
    seen = []
    real = serverburnload.subprocess.Popen
    monkeypatch.setattr(serverburnload.subprocess, "Popen", lambda argv, **more: (seen.append((argv, more.get("cwd"))), real(argv, **more))[1])
    assert as_root("/opt/lab/burn", "--dry-run") == 0
    assert "would run: /opt/lab/burn (as root)" in said(capfd)[0]
    as_root("/opt/lab/burn")          # it is not there for the real sh: that it was begun is seen
    assert (["sh", "-c", "/opt/lab/burn"], "/") in seen


@WAITING
@pytest.mark.parametrize("command", [
    "burn", "opt/lab/burn", "~/burn", "/opt/lab/burn --hot", "/opt/lab/burn; true", "PATH=/opt/lab:$PATH burn", "'/opt/lab/burn'", "/opt/lab/bur*", "/opt/l?b/burn", "$HOME/burn", "/opt/$X/burn", "cd /opt && lab/burn", "make -C/opt/lab burn",
    "sh -c /opt/lab/burn", "/opt/lab/burn > /dev/null", "/opt/lab/burn\n/opt/lab/burn", "/opt/lab/burn\n", " /opt/lab/burn", "`/opt/lab/burn`", "(/opt/lab/burn)", "/opt/lab/{burn,x}", "/opt/lab/burn\\"])
@pytest.mark.parametrize("dry_run", [(), ("--dry-run",)])
def test_anything_but_one_whole_path_is_not_run_as_root(box, roots, capfd, command, dry_run):  # noqa: F811
    assert as_root(command, *dry_run) == 237
    assert capfd.readouterr().err == ONE_PATH


@pytest.mark.parametrize("place", ["opt", "opt/lab", "opt/lab/burn"])
@pytest.mark.parametrize("dry_run", [(), ("--dry-run",)])
def test_a_program_that_another_account_could_change_is_not_run_as_root(box, roots, capfd, place, dry_run):  # noqa: F811
    (box.root / place).chmod(0o777)
    assert as_root("/opt/lab/burn", *dry_run) == 237
    err = capfd.readouterr().err
    assert err.startswith(f"server-setup: here: accept: --card-load: /{place} can be changed by another account than root (") and err.endswith(OUT)


def test_so_is_what_a_link_leads_to_and_a_program_of_a_python_environment_with_all_that_is_in_it(box, capfd):  # noqa: F811
    (box.root / "opt/env/bin").mkdir(parents=True)
    (box.root / "opt/env/pyvenv.cfg").write_text("", encoding="utf-8")
    (box.root / "opt/env/lib").mkdir()
    (box.root / "opt/other").mkdir()
    (box.root / "opt/other/train").write_text("", encoding="utf-8")
    (box.root / "opt/env/bin/train").symlink_to(box.root / "opt/other/train")
    assert as_root("/opt/env/bin/train", "--dry-run") == 0
    for place in ("opt/env/lib", "opt/other"):
        (box.root / place).chmod(0o777)
        capfd.readouterr()
        assert as_root("/opt/env/bin/train") == 237
        assert f"/{place} can be changed by another account than root (" in capfd.readouterr().err
        (box.root / place).chmod(0o755)


@WAITING
@pytest.mark.parametrize("path", ["/opt/lab/not-there", "/opt/lab", "/dev/null"])
def test_what_is_no_file_is_not_run_as_root(box, roots, capfd, path):  # noqa: F811
    assert as_root(path) == 237
    assert capfd.readouterr().err == f"server-setup: here: accept: --card-load: {path} is no file on this machine; nothing was started\n"


# Whoever it runs as

@pytest.mark.parametrize("who", ["me", "root"])
@pytest.mark.parametrize("part", ["card", "all"])
def test_a_file_named_from_the_folder_one_stands_in_is_refused_before_the_blank_disk_is_asked_for(box, becomes, capfd, monkeypatch, tmp_path, part, who):  # noqa: F811
    """In `all` it would end in its first second, and the disk be written over for an hour."""
    (tmp_path / "burn.py").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    box.put("lsblk.out", "nvme1n1 disk   \n")
    disks = ("--blank-disk", "/dev/nvme1n1") if part == "all" else ()
    assert burn_in(part, "--time", "60s", *disks, "--card-load", "card-load burn.py", "--card-load-as", ME if who == "me" else "root") == 237
    assert capfd.readouterr().err.endswith("; nothing was started\n") and box.asked == []


@pytest.mark.parametrize("command", ["card-load burn.py", "card-load --file=burn.py", "sh -c 'card-load burn.py'", "true; card-load burn.py"])
def test_in_whatever_word_it_stands(box, becomes, capfd, monkeypatch, tmp_path, command):  # noqa: F811
    (tmp_path / "burn.py").write_text("", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert burn_in("card", "--time", "60s", "--card-load", command, "--card-load-as", ME) == 237
    assert capfd.readouterr().err == "server-setup: here: accept: --card-load: burn.py: name it by its whole path, as the load does not run in this folder; nothing was started\n"


@WAITING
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
                                      "such as the one whose program it is (root by its name too)\n")
    assert box.calls("card-load") == []


@pytest.mark.parametrize("words, why", [
    (("memory", "--card-load-as", "lab"), "--card-load-as is for --burn-in card and all"),
    (("card", "--card-load-as", "lab"), "--burn-in card needs --card-load COMMAND: a program that keeps the card busy")])
def test_the_flag_goes_with_the_load_alone(box, capfd, words, why):  # noqa: F811
    assert burn_in(*words) == 2
    assert capfd.readouterr().err == f"server-setup: {why}\n"


