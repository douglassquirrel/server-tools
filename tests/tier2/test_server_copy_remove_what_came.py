"""Tier 2: `server-copy get --remove` removes what came home and nothing else: a file that a job wrote, or wrote on, between the
check of the copy and the removal keeps everything where it is. The change is made here in the wait before the removal, which
may take two minutes with a real server."""
import pytest

from servertools import copyagain, copyremove, servercopy, servers
from servertools.copybase import Refused

SAID = ("server-copy: not removed, as it is new on gex, or was written again there since it was copied: {}; nothing was removed. "
        "What came home is whole; for the rest, get again with --replace --remove\n")


@pytest.fixture
def early(monkeypatch):
    """What happens on the server just before the removal's own call: of a get, the first wait is before its copy and the second before its removal."""
    def then(change):
        calls = []

        def at_start(ask, _settings, _server):
            calls.append(ask)
            if len(calls) == 2:
                change()
            return ask()
        monkeypatch.setattr(copyagain, "at_start", at_start)
        return calls
    return then


def get(*paths):
    return servercopy.main(["--remove", "--who", "film", "get", *map(str, paths)])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("change, named", [
    (lambda j: (j / "out" / "b.png").write_text("late\n"), "J1/out/b.png"),
    (lambda j: (j / "out" / "a.png").write_text("pixels and more\n"), "J1/out/a.png"),
    (lambda j: (j / "job.json").write_text(""), "J1/job.json"),
])
def test_what_is_new_or_of_another_size_keeps_all_of_it(site, disk, early, capfd, tmp_path, change, named):
    jobs, _clips, _other = disk
    calls = early(lambda: change(jobs / "J1"))
    assert get(jobs / "J1", tmp_path / "home") == 157
    assert len(calls) == 2
    assert (jobs / "J1" / "job.json").exists() and (jobs / "J1" / "out" / "a.png").exists()
    assert (tmp_path / "home" / "J1" / "out" / "a.png").read_text(encoding="utf-8") == "pixels\n"
    out = capfd.readouterr()
    assert out.err.endswith(SAID.format(named))
    assert "removed /" not in out.out


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_path_that_changed_keeps_the_other_too(site, disk, early, capfd, tmp_path):
    jobs, clips, _other = disk
    early(lambda: (jobs / "J2" / "new.txt").write_text("n\n"))
    assert get(clips / "c1.mp4", jobs / "J2", tmp_path / "home") == 157
    assert (clips / "c1.mp4").exists() and (jobs / "J2" / "in.txt").exists()
    assert capfd.readouterr().err.endswith(SAID.format("J2/new.txt"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_single_file_that_grew_stays(site, disk, early, capfd, tmp_path):
    _jobs, clips, _other = disk
    early(lambda: (clips / "c1.mp4").write_text("a longer clip\n"))
    assert get(clips / "c1.mp4", tmp_path / "home") == 157
    assert (clips / "c1.mp4").read_text(encoding="utf-8") == "a longer clip\n"
    assert capfd.readouterr().err.endswith(SAID.format("c1.mp4"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_of_many_new_files_ten_are_named_and_the_rest_counted(site, disk, early, capfd, tmp_path):
    jobs, _clips, _other = disk
    early(lambda: [(jobs / "J2" / f"n{i:02}").write_text("n\n") for i in range(12)])
    assert get(jobs / "J2", tmp_path / "home") == 157
    assert capfd.readouterr().err.endswith(SAID.format(", ".join(f"J2/n{i:02}" for i in range(10)) + " and 2 more"))


def test_a_folder_that_cannot_be_looked_through_again_stays(site, disk, early, capfd, tmp_path):
    jobs, _clips, _other = disk
    early(lambda: (jobs / "J1" / "out").chmod(0))
    try:
        assert get(jobs / "J1", tmp_path / "home") == 157
        assert (jobs / "J1" / "job.json").exists()
    finally:
        (jobs / "J1" / "out").chmod(0o755)
    assert capfd.readouterr().err.endswith(
        f"server-copy: {jobs / 'J1'} on gex could not be looked through again (Permission denied); nothing was removed. What came home is whole\n")


def test_what_is_gone_there_by_itself_is_no_hindrance(site, disk, early, capfd, tmp_path):
    jobs, _clips, _other = disk
    early(lambda: (jobs / "J1" / "job.json").unlink())
    assert get(jobs / "J1", tmp_path / "home") == 0
    assert not (jobs / "J1").exists()


def test_a_link_and_an_awkward_name_that_came_home_are_removed(site, disk, capfd, tmp_path):
    jobs, _clips, _other = disk
    (jobs / "J1" / "latest").symlink_to("job.json")
    (jobs / "J1" / "it's \"$HOME\" `id`\n%").write_text("odd\n", encoding="utf-8")
    assert get(jobs / "J1", tmp_path / "home") == 0
    assert not (jobs / "J1").exists()


def test_a_list_too_long_for_a_command_line_still_reaches_the_server(site, disk, capfd, tmp_path):
    """Linux takes 128 KB in one word of a command, and the list of a long render's frames is longer."""
    jobs, _clips, _other = disk
    deep = jobs / "J2" / ("a" * 200) / ("b" * 200)
    deep.mkdir(parents=True)
    for i in range(400):
        (deep / f"frame{i:04}.png").write_text("x")
    assert get(jobs / "J2", tmp_path / "home") == 0
    assert not (jobs / "J2").exists()
    assert max(len(word) for call in site.ssh_calls() for word in call) < 100_000


def test_rm_asks_for_no_list(site, disk, capfd):
    jobs, _clips, _other = disk
    assert servercopy.main(["--who", "film", "rm", str(jobs / "J1")]) == 0
    assert not (jobs / "J1").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_name_with_an_accent_is_compared_as_the_server_spells_it(site, disk, capfd):
    """Not by a copy: the stand-in for the server's tar is the Mac's, which spells such a name anew."""
    jobs, _clips, _other = disk
    (jobs / "J2" / "Zoë").write_text("odd\n", encoding="utf-8")
    settings = servers.read_settings(site.settings, "server-copy")
    server = dict(servers.check_server(settings, "gex", "server-copy"), name="gex")
    came = [["J2/in.txt", 3, (jobs / "J2" / "in.txt").stat().st_mtime_ns], ["J2/Zoë", 4, (jobs / "J2" / "Zoë").stat().st_mtime_ns]]
    with pytest.raises(Refused, match="J2/Zoë; nothing was removed"):
        copyremove.remove(settings, server, "film", [str(jobs / "J2")], False, came[:1])
    copyremove.remove(settings, server, "film", [str(jobs / "J2")], False, came)
    assert not (jobs / "J2").exists()


# The same size with other content: a checkpoint that a training writes over itself (gardener, 27 December 2026)

def again(path):
    """Written again, as many bytes as before."""
    path.write_text("x" * len(path.read_text(encoding="utf-8")), encoding="utf-8")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_file_that_was_written_again_at_the_same_size_stays(site, disk, early, capfd, tmp_path):
    jobs, _clips, _other = disk
    early(lambda: again(jobs / "J1" / "job.json"))
    assert get(jobs / "J1", tmp_path / "home") == 157
    assert (jobs / "J1" / "job.json").exists() and capfd.readouterr().err.endswith(SAID.format("J1/job.json"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_that_was_written_again_while_it_was_copied_stays(site, disk, monkeypatch, capfd, tmp_path):
    """Its time is asked before its copy begins: which of the two came home nobody knows."""
    jobs, _clips, _other = disk
    real = servercopy.pipe

    def pipe(*args):
        again(jobs / "J1" / "job.json")
        return real(*args)
    monkeypatch.setattr(servercopy, "pipe", pipe)
    assert get(jobs / "J1", tmp_path / "home") == 157
    assert (jobs / "J1" / "job.json").exists() and capfd.readouterr().err.endswith(SAID.format("J1/job.json"))


def test_a_get_that_removes_nothing_asks_the_server_no_more_than_before(site, disk, tmp_path):
    jobs, _clips, _other = disk
    assert servercopy.main(["get", str(jobs / "J1"), str(tmp_path / "home")]) == 0
    assert len(site.ssh_calls()) == 3
