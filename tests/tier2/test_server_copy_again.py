"""Tier 2: server-copy put, get and home when the connection is lost: the copy is made again once the server answers (Request 17, part 3; film-director's
stops of 10 December 2026: "Connection reset by peer" during a copy, the server reachable again moments later). The stand-in ssh runs each command here, and loses
the connection for the calls the test names; the clock is the test's."""
import pytest

from servertools import copyagain, copyhome, servercopy
from servertools.copybase import Refused

TO_COME = pytest.mark.xfail(strict=True, reason="waiting for the code")
PACKING = " -cf - "        # what the server is asked for in a get
UNPACKING = " -xf -"       # and in a put
LOST = "server-copy: the connection to gex was lost: trying again in 5s.\n"
BACK = "server-copy: connected to gex again, after 5s.\n"
SECOND = "server-copy: copying again (copy 2 of 5).\n"


class Clock:
    """A clock that moves only when it is slept on."""

    time = 0.0
    slept = None

    @classmethod
    def now(cls):
        return cls.time

    @classmethod
    def sleep(cls, seconds):
        cls.slept.append(seconds)
        cls.time += seconds


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(Clock, "time", 0.0)
    monkeypatch.setattr(Clock, "slept", [])
    monkeypatch.setattr(copyagain, "Clock", Clock)
    return Clock


@pytest.fixture
def loses(site, monkeypatch):
    """loses(N, WHAT): the next N ssh calls whose command holds WHAT lose the connection, after 700 bytes."""
    def lose(times, what):
        monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", what)
        monkeypatch.setenv("AFTER_TEST_SSH_CUT_BYTES", "700")
        site.ssh_fails.write_text(f"{times}\n", encoding="utf-8")
    return lose


def server_copy(*args):
    return servercopy.main([str(arg) for arg in args])


def asked(site, what):
    return [call for call in site.ssh_calls() if what in call[-1]]


def files(folder):
    return {str(path.relative_to(folder)): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


# get and put

@TO_COME
def test_a_get_cut_once_is_made_again_and_is_whole(site, loses, clock, capfd, tmp_path):
    loses(1, PACKING)
    assert server_copy("get", site.results, tmp_path / "home") == 0
    said = capfd.readouterr()
    assert files(tmp_path / "home" / site.results.name) == files(site.results)
    assert said.err.endswith(LOST + BACK + SECOND)
    assert said.out.startswith("server-copy: copied 3 files, ") and said.out.count("\n") == 1
    assert len(asked(site, PACKING)) == 2 and clock.slept == [5]


@TO_COME
def test_a_put_cut_twice_is_made_again_twice(site, loses, clock, capfd, tmp_path):
    here = tmp_path / "clips it's"
    (here / "sub").mkdir(parents=True)
    (here / "a.bin").write_bytes(b"a" * 5000)
    (here / "sub" / "b.txt").write_text("b\n", encoding="utf-8")
    loses(2, UNPACKING)
    assert server_copy("put", here, site.server / "there") == 0
    assert files(site.server / "there" / here.name) == files(here)
    assert "(copy 2 of 5)" in (err := capfd.readouterr().err) and "(copy 3 of 5)" in err
    assert len(asked(site, UNPACKING)) == 3 and clock.slept == [5, 5]


@TO_COME
def test_a_check_after_the_copy_that_loses_the_connection_is_a_cut_too(site, loses, capfd, tmp_path):
    loses(1, '"files"')
    assert server_copy("get", site.results, tmp_path / "home") == 0
    assert len(asked(site, PACKING)) == 2


def test_five_copies_cut_off_are_enough(site, loses, capfd, tmp_path):
    loses(50, PACKING)
    assert server_copy("get", site.results, tmp_path / "home") == 153
    assert capfd.readouterr().err.splitlines()[-1] == (
        f"server-copy: the connection to gex was lost while copying {site.results}: the copy is not complete. Run it again with --replace once the server can "
        "be reached.")


@TO_COME
def test_five_copies_are_begun_and_no_more(site, loses, tmp_path):
    loses(50, PACKING)
    server_copy("get", site.results, tmp_path / "home")
    assert len(asked(site, PACKING)) == 5


@TO_COME
def test_a_server_gone_for_half_an_hour_ends_as_before(site, clock, monkeypatch, capfd, tmp_path):
    monkeypatch.setattr(copyagain.servercardlink, "answers", lambda settings, server, quiet=False: False)
    monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", PACKING)
    site.ssh_fails.write_text("50\n", encoding="utf-8")
    assert server_copy("get", site.results, tmp_path / "home") == 153
    lines = capfd.readouterr().err.splitlines()
    assert "server-copy: no connection to gex for 30m: giving up." in lines
    assert "the copy is not complete" in lines[-1]
    assert 1800 <= clock.time < 1830 and len(asked(site, PACKING)) == 1


def test_a_server_that_never_answered_is_said_at_once(site, clock, capfd, tmp_path):
    site.ssh_fails.write_text("50\n", encoding="utf-8")
    assert server_copy("get", site.results, tmp_path / "home") == 153
    assert "server-copy: cannot reach server gex (ssh exit 255)" in capfd.readouterr().err
    assert len(site.ssh_calls()) == 1 and clock.slept == []


@TO_COME
def test_a_put_with_replace_asks_first_whether_the_server_answers(site, clock, capfd, tmp_path):
    (tmp_path / "a.txt").write_text("a\n", encoding="utf-8")
    site.ssh_fails.write_text("50\n", encoding="utf-8")
    assert server_copy("--replace", "put", tmp_path / "a.txt", site.server / "there") == 153
    assert "server-copy: cannot reach server gex (ssh exit 255)" in capfd.readouterr().err
    assert [call[-1] for call in site.ssh_calls()] == ["true"] and clock.slept == []


@TO_COME
def test_a_put_with_replace_cut_once_is_made_again(site, loses, tmp_path):
    (tmp_path / "a.txt").write_text("new\n", encoding="utf-8")
    (site.server / "there").mkdir()
    (site.server / "there" / "a.txt").write_text("old\n", encoding="utf-8")
    loses(1, UNPACKING)
    assert server_copy("--replace", "put", tmp_path / "a.txt", site.server / "there") == 0
    assert (site.server / "there" / "a.txt").read_text(encoding="utf-8") == "new\n"


def test_any_other_failure_is_not_tried_again(site, clock, tmp_path):
    (site.results / "a.txt").chmod(0)
    try:
        assert server_copy("get", site.results, tmp_path / "home") == 156
    finally:
        (site.results / "a.txt").chmod(0o644)
    assert len(asked(site, PACKING)) == 1 and clock.slept == []


@TO_COME
def test_files_removed_after_a_get_are_removed_once_and_only_when_it_is_whole(site, loses, monkeypatch, tmp_path):
    removed = []
    monkeypatch.setattr(servercopy.copyremove, "own_folder", lambda server, who: str(site.server))
    monkeypatch.setattr(servercopy.copyremove, "_check_paths", lambda *args: None)
    monkeypatch.setattr(servercopy.copyremove, "remove", lambda *args: removed.append(files(tmp_path / "home" / site.results.name)))
    loses(1, PACKING)
    assert server_copy("--remove", "--who", "film", "get", site.results, tmp_path / "home") == 0
    assert removed == [files(site.results)]


@TO_COME
def test_a_dead_link_is_noticed_in_a_minute_while_copying(site, tmp_path):
    assert server_copy("get", site.results, tmp_path / "home") == 0
    [call] = asked(site, PACKING)
    assert "ServerAliveInterval=15" in call and "ServerAliveCountMax=4" in call
    assert "StrictHostKeyChecking=yes" in call


# home

@pytest.fixture
def homes(monkeypatch):
    """homes(ANSWER, ...): what each call of copyhome.home does: None for done, a code for a Refused."""
    called = []

    def write(*answers):
        def home(*args):
            called.append(args)
            code = answers[len(called) - 1]
            if code is not None:
                raise Refused(f"server-copy: rsync said {code}", code)
        monkeypatch.setattr(copyhome, "home", home)
        return called
    return write


@TO_COME
def test_a_home_cut_twice_carries_on(site, homes, clock, capfd, tmp_path):
    called = homes(153, 153, None)
    assert server_copy("home", site.results, tmp_path / "home") == 0
    assert len(called) == 3 and called[0] == called[1] == called[2]
    assert clock.slept == [5, 5]
    assert "rsync said" not in capfd.readouterr().err


@TO_COME
def test_a_home_from_a_server_that_does_not_answer_is_said_at_once(site, homes, clock, capfd, tmp_path):
    called = homes(None)
    site.ssh_fails.write_text("50\n", encoding="utf-8")
    assert server_copy("home", site.results, tmp_path / "home") == 153
    assert "server-copy: cannot reach server gex (ssh exit 255)" in capfd.readouterr().err
    assert called == [] and clock.slept == []


def test_a_home_that_fails_in_another_way_is_not_tried_again(site, homes, clock, capfd, tmp_path):
    called = homes(161, None)
    assert server_copy("home", site.results, tmp_path / "home") == 161
    assert len(called) == 1 and clock.slept == []


def test_a_dry_run_of_home_is_not_tried_again(site, homes, clock, tmp_path):
    called = homes(153, None)
    assert server_copy("--dry-run", "home", site.results, tmp_path / "home") == 153
    assert len(called) == 1 and clock.slept == []
