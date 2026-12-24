"""Tier 2: server-copy put, get, home and rm when the server does not answer at the start: they try again for two minutes, then fail as before
(Settled 239; film-director's mail of 24 December 2026: a cut falls as often just before a short copy as inside one). A removal is waited for only
before it begins: cut part-way it is never made again. Dry runs and ls ask once. The stand-in ssh fails the first calls; the clock is the test's."""
import pytest
from test_server_copy_again import Clock, clock, files, server_copy  # noqa: F401

from servertools import copyagain, copyhome, copyremove
from servertools.copybase import Refused

WAITS = pytest.mark.xfail(strict=True, reason="waiting for the code")
NOT_REACHED = ("server-copy: cannot reach server gex (ssh exit 255): it may be stopped, or this network not let in. server-copy never starts a "
               "server.\n")
TRYING = "server-copy: gex does not answer: trying again for up to 2m.\n"
STEPS = [5, 10, 20, 30, 30, 25]     # two minutes in all


def fails(site, times):
    site.ssh_fails.write_text(f"{times}\n", encoding="utf-8")


def ours(err):
    """What server-copy itself said, without ssh's own lines."""
    return "".join(line for line in err.splitlines(keepends=True) if line.startswith("server-copy: "))


def lost(code=153):
    return Refused(f"refused {code}", code)


class Asked:
    """ask(): raises or returns each of the answers given, in turn; `times` is how often it was called."""

    def __init__(self, *answers):
        self.answers, self.times = list(answers), 0

    def __call__(self):
        self.times += 1
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def link(monkeypatch):
    """link(ANSWER, ...): whether the server answers each quiet try; the last goes on."""
    def set_to(*answers):
        left = list(answers)

        def answers_now(settings, server, quiet=False):
            assert quiet
            return left.pop(0) if len(left) > 1 else left[0]
        monkeypatch.setattr(copyagain.servercardlink, "answers", answers_now)
    return set_to


GEX = {"name": "gex"}


# copyagain.at_start

def test_the_limit_is_two_minutes():
    assert copyagain.START_LIMIT == 120


def test_a_server_that_answers_is_asked_once_and_nothing_is_said(clock, capfd):  # noqa: F811
    ask = Asked("there")
    assert copyagain.at_start(ask, {}, GEX) == "there"
    assert (ask.times, clock.slept, capfd.readouterr()) == (1, [], ("", ""))


def test_a_server_back_at_the_third_try_is_asked_again(clock, link, capfd):  # noqa: F811
    link(False, False, True)
    ask = Asked(lost(), "there")
    assert copyagain.at_start(ask, {}, GEX) == "there"
    assert (ask.times, clock.slept) == (2, [5, 10, 20])
    assert capfd.readouterr() == ("", TRYING + "server-copy: gex answers, after 35s.\n")


def test_a_server_that_stays_away_is_given_up_after_two_minutes_with_the_failure_as_it_was(clock, link, capfd):  # noqa: F811
    link(False)
    failure = lost()
    ask = Asked(failure)
    with pytest.raises(Refused) as raised:
        copyagain.at_start(ask, {}, GEX)
    assert raised.value is failure
    assert (ask.times, clock.slept) == (1, STEPS)
    assert capfd.readouterr() == ("", TRYING)


def test_another_failure_is_not_tried_again(clock, capfd):  # noqa: F811
    ask = Asked(lost(155))
    with pytest.raises(Refused) as raised:
        copyagain.at_start(ask, {}, GEX)
    assert (raised.value.code, ask.times, clock.slept, capfd.readouterr().err) == (155, 1, [], "")


def test_a_server_lost_again_has_only_what_is_left_of_the_two_minutes(clock, link):  # noqa: F811
    link(True)
    ask = Asked(*[lost() for _ in range(100)])
    with pytest.raises(Refused):
        copyagain.at_start(ask, {}, GEX)
    assert sum(clock.slept) == 120 and set(clock.slept) == {5}


def test_the_time_a_try_itself_takes_counts(clock, link):  # noqa: F811
    link(False)

    def slow():
        clock.time += 100
        raise lost()
    with pytest.raises(Refused):
        copyagain.at_start(slow, {}, GEX)
    assert clock.slept == [5, 10, 5]


# server-copy: put, get, home, rm

@pytest.fixture
def note(tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("a\n", encoding="utf-8")
    return path


@pytest.fixture
def homes(monkeypatch):
    called = []
    monkeypatch.setattr(copyhome, "home", lambda *args: called.append(args))
    return called


@WAITS
def test_a_get_begun_while_the_link_is_down_waits_and_is_whole(site, clock, capfd, tmp_path):  # noqa: F811
    fails(site, 3)
    assert server_copy("get", site.results, tmp_path / "home") == 0
    assert files(tmp_path / "home" / site.results.name) == files(site.results)
    assert clock.slept == [5, 10, 20]
    assert ours(capfd.readouterr().err).startswith(TRYING + "server-copy: gex answers, after 35s.\n")


@WAITS
@pytest.mark.parametrize("flags", [(), ("--replace",)])
def test_a_put_begun_while_the_link_is_down_waits_and_is_whole(site, clock, note, flags):  # noqa: F811
    fails(site, 2)
    assert server_copy(*flags, "put", note, site.server / "there") == 0
    assert (site.server / "there" / "a.txt").read_text(encoding="utf-8") == "a\n"
    assert clock.slept == [5, 10]


@WAITS
def test_a_home_begun_while_the_link_is_down_waits(site, clock, homes, tmp_path):  # noqa: F811
    fails(site, 2)
    assert server_copy("home", site.results, tmp_path / "home") == 0
    assert len(homes) == 1 and clock.slept == [5, 10]


@WAITS
def test_a_removal_asked_for_while_the_link_is_down_waits_and_is_made_once(site, disk, clock, capfd):  # noqa: F811
    jobs, _clips, _other = disk
    fails(site, 2)
    assert server_copy("--who", "film", "rm", jobs / "J1") == 0
    assert not (jobs / "J1").exists() and clock.slept == [5, 10]
    assert capfd.readouterr().out == f"server-copy: removed {jobs / 'J1'} on gex (a folder: 2 files, 10 bytes)\n"


def test_a_removal_cut_part_way_is_never_made_again(site, disk, clock, capfd, monkeypatch):  # noqa: F811
    jobs, _clips, _other = disk
    monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", "rmtree")
    fails(site, 1)
    assert server_copy("--who", "film", "rm", jobs / "J1") == 153
    assert capfd.readouterr().err.endswith(NOT_REACHED)
    assert len([call for call in site.ssh_calls() if "rmtree" in call[-1]]) == 1 and clock.slept == []


@WAITS
@pytest.mark.parametrize("verb", ["get", "put", "put --replace", "home", "rm"])
def test_each_fails_as_before_when_two_minutes_have_passed(site, disk, clock, homes, note, capfd, tmp_path, verb):  # noqa: F811
    jobs, _clips, _other = disk
    fails(site, 500)
    words = {"get": ("get", site.results, tmp_path / "home"), "put": ("put", note, site.server / "there"),
             "put --replace": ("--replace", "put", note, site.server / "there"), "home": ("home", site.results, tmp_path / "home"),
             "rm": ("--who", "film", "rm", jobs / "J1")}[verb]
    assert server_copy(*words) == 153
    said = capfd.readouterr()
    assert (said.out, ours(said.err)) == ("", TRYING + NOT_REACHED)
    assert clock.slept == STEPS
    assert homes == [] and (jobs / "J1").exists() and not (tmp_path / "home").exists() and not (site.server / "there").exists()


@pytest.mark.parametrize("words", ["get", "put", "home", "rm"])
def test_a_dry_run_asks_once(site, disk, clock, note, tmp_path, monkeypatch, words):  # noqa: F811
    jobs, _clips, _other = disk

    def home(*args):
        raise lost()
    monkeypatch.setattr(copyhome, "home", home)
    fails(site, 500)
    args = {"get": (site.results, tmp_path / "home"), "put": (note, site.server / "there"), "home": (site.results, tmp_path / "home"),
            "rm": ("--who", "film", jobs / "J1")}[words]
    assert server_copy("--dry-run", words, *args) == 153
    assert clock.slept == []


def test_ls_asks_once(site, clock):  # noqa: F811
    fails(site, 500)
    assert server_copy("ls", site.results) == 153
    assert clock.slept == []


@pytest.mark.parametrize("words, code", [
    (("put", "/no/such/file", "/data/work/film"), 155),
    (("--replace", "put", "/no/such/file", "/data/work/film"), 155),
    (("--who", "film", "rm", "/etc/passwd"), 158),
])
def test_what_the_mac_can_refuse_is_refused_before_any_waiting(site, disk, clock, words, code):  # noqa: F811
    fails(site, 500)
    assert server_copy(*words) == code
    assert site.ssh_calls() == [] and clock.slept == []


@WAITS
def test_a_get_that_removes_waits_before_its_removal_too(site, disk, clock, monkeypatch, tmp_path):  # noqa: F811
    jobs, _clips, _other = disk
    real, seen = copyremove.remove, []

    def asked_then(ask, settings, server):
        seen.append(ask())
    monkeypatch.setattr(copyagain, "at_start", asked_then)
    monkeypatch.setattr(copyremove, "remove", lambda *args: (seen.append("remove"), real(*args)))
    assert server_copy("--remove", "--who", "film", "get", jobs / "J1", tmp_path / "home") == 0
    assert len(seen) == 3 and seen[-1] == "remove"
    assert not (jobs / "J1").exists()


def test_a_home_cut_part_way_still_waits_far_longer_than_two_minutes(site, clock, monkeypatch, capfd, tmp_path):  # noqa: F811
    called = []

    def home(*args):
        called.append(clock.time)
        if len(called) == 1:
            raise lost()
    monkeypatch.setattr(copyhome, "home", home)
    monkeypatch.setattr(copyagain.servercardlink, "answers", lambda settings, server, quiet=False: not called or clock.time >= 600)
    assert server_copy("home", site.results, tmp_path / "home") == 0
    assert len(called) == 2 and called[1] >= 600
    assert "server-copy: the connection to gex was lost: trying again in 5s.\n" in capfd.readouterr().err
