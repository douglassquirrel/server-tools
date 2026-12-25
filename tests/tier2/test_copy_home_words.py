"""Tier 2: what server-copy home says (PLAN.md, open question 71): sizes in KB, MB and GB, "1 file", a server path that is not there said so (155), and with --verbose each file that came.
The stand-in rsync (tests/stubs/rsync) answers in rsync's own words; the ones for a missing path are Ubuntu's rsync's, which is what runs on the server."""
import pytest
from test_copy_home import AGAIN, FIRST, SOURCE, home, rsync  # noqa: F401

from servertools import copyhome, servercopy
from servertools.copybase import Refused

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")
GONE = ('rsync: [sender] link_stat "{0}" failed: No such file or directory (2)\n'
        "rsync error: some files/attrs were not transferred (see previous errors) (code 23) at main.c(1865) [sender=3.2.7]\n"
        "rsync(1): warning: receiver has empty file list: exiting\n")


def stats(size, files=4, came=("results/a.txt", "results/sub/b.txt")):
    return "".join(f">f+++++++ {name}\n" for name in came) + f"\nNumber of files: {files}\nTotal transferred file size: {size} B\n"


# Sizes

@pytest.mark.parametrize("size, words", [
    (0, "0 B"), (999, "999 B"), pytest.param(1000, "1.0 KB", marks=waiting), pytest.param(61440, "61.4 KB", marks=waiting),
    pytest.param(1_000_000, "1.0 MB", marks=waiting), pytest.param(20_000_011, "20.0 MB", marks=waiting),
    pytest.param(1_500_000_000, "1.5 GB", marks=waiting), pytest.param(2_345_600_000_000, "2345.6 GB", marks=waiting)])
def test_the_size_that_came_is_said_as_a_person_says_it(site, rsync, tmp_path, capfd, size, words):  # noqa: F811
    rsync.answer(1, stats(size))
    local = tmp_path / "home"
    home(site, [SOURCE], local)
    assert capfd.readouterr() == (f"server-copy: home from gex: 2 files came ({words}) of 4 files and folders in {SOURCE}, into {local}\n", "")


def test_the_count_that_after_job_reads_stays_in_bytes():
    assert copyhome.read_output(stats(20_000_011))["bytes"] == 20_000_011


# One file

@waiting
def test_one_file_that_came_is_one_file(site, rsync, tmp_path, capfd):  # noqa: F811
    rsync.answer(1, stats(5, came=("results/a.txt",)))
    local = tmp_path / "home"
    home(site, [SOURCE], local)
    assert capfd.readouterr().out == f"server-copy: home from gex: 1 file came (5 B) of 4 files and folders in {SOURCE}, into {local}\n"


@waiting
def test_a_server_path_that_is_one_file_is_said_as_one(site, rsync, tmp_path, capfd):  # noqa: F811
    rsync.answer(1, stats(5, files=1, came=("a.txt",)))
    local = tmp_path / "home"
    home(site, [f"{SOURCE}/a.txt"], local)
    assert capfd.readouterr().out == f"server-copy: home from gex: 1 file came (5 B) of 1 file or folder in {SOURCE}/a.txt, into {local}\n"


@waiting
def test_a_dry_run_says_one_file_too(site, rsync, tmp_path, capfd):  # noqa: F811
    rsync.answer(1, stats(5, files=1, came=("a.txt",)))
    home(site, [f"{SOURCE}/a.txt"], tmp_path / "home", dry_run=True)
    assert capfd.readouterr().out == f"server-copy: would bring home from gex: 1 file of 1 file or folder in {SOURCE}/a.txt; nothing was copied\n"


# A server path that is not there

@waiting
@pytest.mark.parametrize("path", ["/data/work/x", "/data/work/it's a \"naïve\" $HOME dir", "/data/work/x/"])
def test_a_server_path_that_is_not_there_is_said_so_and_running_again_is_not_advised(site, rsync, tmp_path, path):  # noqa: F811
    rsync.answer(1, err=GONE.format("/data/work/x"), code=23)
    with pytest.raises(Refused) as refused:
        home(site, [path, SOURCE], tmp_path / "home")
    assert (refused.value.code, refused.value.message) == (155, f"server-copy: {path} is not on gex")
    assert len(rsync.calls()) == 1


@pytest.mark.parametrize("err", [
    'rsync: [sender] link_stat "/data/work/x" failed: Permission denied (13)\n',                       # it may be there: it cannot be seen
    'rsync: [sender] send_files failed to open "/data/work/x/a": Permission denied (13)\n',
    'rsync: [receiver] mkstemp "/Users/me/home/x/.a.1" failed: No such file or directory (2)\n'])      # this Mac's side, not the server's
def test_any_other_reason_for_a_copy_not_complete_is_161_as_before(site, rsync, tmp_path, err):  # noqa: F811
    rsync.answer(1, err=err, code=23)
    with pytest.raises(Refused) as refused:
        home(site, ["/data/work/x"], tmp_path / "home")
    assert (refused.value.code, refused.value.message) == (
        161, f"server-copy: the copy of /data/work/x from gex is not complete (rsync exit 23): {err.strip()}; run it again to carry on")


def test_the_words_of_a_missing_path_with_a_lost_connection_are_a_lost_connection(site, rsync, tmp_path):  # noqa: F811
    rsync.answer(1, err=GONE.format("/data/work/x"), code=255)
    with pytest.raises(Refused) as refused:
        home(site, ["/data/work/x"], tmp_path / "home")
    assert refused.value.code == 153


# --verbose

@waiting
def test_verbose_says_each_file_that_came_before_the_count(site, rsync, tmp_path, capfd):  # noqa: F811
    rsync.answer(1, FIRST)
    rsync.answer(2, AGAIN)
    local = tmp_path / "home"
    home(site, [SOURCE, "/data/work/trial/logs"], local, verbose=True)
    assert capfd.readouterr() == (("server-copy: came: results/a.txt\nserver-copy: came: results/sub/b.txt\n"
                                  f"server-copy: home from gex: 2 files came (5 B) of 4 files and folders in {SOURCE}, into {local}\n"
                                  f"server-copy: home from gex: 0 files came (0 B) of 4 files and folders in /data/work/trial/logs, into {local}\n"), "")


@waiting
def test_verbose_with_a_dry_run_says_what_would_come(site, rsync, tmp_path, capfd):  # noqa: F811
    rsync.answer(1, FIRST)
    home(site, [SOURCE], tmp_path / "home", dry_run=True, verbose=True)
    assert capfd.readouterr().out == ("server-copy: would come: results/a.txt\nserver-copy: would come: results/sub/b.txt\n"
                                      f"server-copy: would bring home from gex: 2 files of 4 files and folders in {SOURCE}; nothing was copied\n")


def test_without_verbose_no_file_is_named(site, rsync, tmp_path, capfd):  # noqa: F811
    rsync.answer(1, FIRST)
    home(site, [SOURCE], tmp_path / "home")
    assert "a.txt" not in capfd.readouterr().out


# The command line

@pytest.fixture
def asked(monkeypatch):
    """What the command hands to copyhome.home."""
    made = []
    monkeypatch.setattr(copyhome, "home", lambda *args, **more: made.append((args, more)))
    return made


@waiting
@pytest.mark.parametrize("flags, verbose", [((), False), (("--verbose",), True)])
def test_the_command_hands_verbose_on(site, asked, tmp_path, flags, verbose):
    assert servercopy.main(["home", *flags, "/data/work/a", str(tmp_path / "home")]) == 0
    [(args, more)] = asked
    assert more.get("verbose", args[8] if len(args) > 8 else None) is verbose


@waiting
@pytest.mark.parametrize("words", [("get", "/data/work/a", "here"), ("put", "a", "/data/work"), ("ls", "/data/work"), ("--who", "film", "rm", "/data/work/a")])
def test_verbose_is_for_home_only(site, asked, capfd, words):
    assert servercopy.main(["--verbose", *words]) == 2
    assert capfd.readouterr().err == "server-copy: --verbose is for home\n"
    assert site.ssh_calls() == [] and asked == []


@waiting
def test_the_help_gives_verbose(capfd):
    assert servercopy.main(["--help"]) == 0
    assert "--verbose with home: name each file that came, a line each" in " ".join(capfd.readouterr().out.split())


def test_verbose_is_not_taken_from_its_first_letters(site, asked, tmp_path, capfd):
    assert servercopy.main(["--verb", "home", "/data/work/a", str(tmp_path / "home")]) == 2
    assert "unrecognized arguments: --verb" in capfd.readouterr().err
    assert asked == []
