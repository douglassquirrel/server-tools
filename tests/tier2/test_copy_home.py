"""Tier 2: copyhome, server-copy home's copying by rsync (Miao task 72a; Settled 110; PLAN.md "server-copy home",
"How it is built"). The stand-in rsync (tests/stubs/rsync) copies nothing: it records its arguments and the targets of
the links its -e names, and answers each call in turn from a folder."""
import shlex
import tempfile
from pathlib import Path

import pytest
from conftest import STUBS

from servertools import copyhome, servers
from servertools.copybase import Refused

SOURCE = "/data/work/trial/results"
FIRST = ("cd+++++++ results/\n>f+++++++ results/a.txt\ncd+++++++ results/sub/\n>f+++++++ results/sub/b.txt\n\n"
         "sent 91 bytes  received 255 bytes  3460000 bytes/sec\ntotal size is 5  speedup is 0.01\n"
         "Number of files: 4\nNumber of files transferred: 2\nTotal file size: 5 B\nTotal transferred file size: 5 B\n"
         "Unmatched data: 5 B\nMatched data: 0 B\nFile list size: 114 B\nTotal sent: 95 B\nTotal received: 267 B\n")
AGAIN = ("\nsent 35 bytes  received 146 bytes  1810000 bytes/sec\ntotal size is 5  speedup is 0.03\n"
         "Number of files: 4\nNumber of files transferred: 0\nTotal file size: 5 B\nTotal transferred file size: 0 B\n")


class Rsync:
    """The stand-in rsync's answers, one for each call in turn, and the arguments each call was given (its own name
    not among them)."""

    def __init__(self, folder):
        self.folder = folder

    def answer(self, number, out="", err="", code=0):
        (self.folder / f"{number}.out").write_text(out, encoding="utf-8")
        (self.folder / f"{number}.err").write_text(err, encoding="utf-8")
        (self.folder / f"{number}.code").write_text(str(code), encoding="utf-8")

    def calls(self):
        count = int((self.folder / "count").read_text()) if (self.folder / "count").exists() else 0
        return [(self.folder / f"{n}.args").read_bytes().decode("utf-8").split("\0")[:-1]
                for n in range(1, count + 1)]

    def linked(self, number):
        return ((self.folder / f"{number}.key").read_text().strip(),
                (self.folder / f"{number}.known_hosts").read_text().strip())


@pytest.fixture
def rsync(tmp_path, monkeypatch):
    folder = tmp_path / "rsync"
    folder.mkdir()
    monkeypatch.setenv("COPY_TEST_RSYNC", str(folder))
    monkeypatch.setattr(copyhome, "RSYNC", str(STUBS / "rsync"))
    return Rsync(folder)


def server_of(site):
    settings = servers.read_settings(site.settings, "server-copy")
    return settings, servers.check_server(settings, "gex", "server-copy")


def home(site, sources, local, **flags):
    settings, server = server_of(site)
    return copyhome.home(settings, server, "gex", list(sources), str(local), **flags)


def ssh_folder(call):
    ssh = call[call.index("-e") + 1]
    return Path(ssh.split(" -i ")[1].split(" ")[0]).parent


def ssh_of(folder):
    return (f"ssh -F /dev/null -i {folder}/key -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes "
            f"-o UserKnownHostsFile={folder}/known_hosts -o GlobalKnownHostsFile=/dev/null -o ServerAliveInterval=30 "
            "-o ServerAliveCountMax=6 -o ConnectTimeout=30 -p 22")


def test_rsync_is_the_macs_own():
    assert copyhome.RSYNC == "/usr/bin/rsync"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_one_source_is_one_rsync_with_the_checked_ssh_and_says_what_came(site, rsync, tmp_path, capfd):
    rsync.answer(1, FIRST)
    local = tmp_path / "home results"
    assert home(site, [SOURCE], local) is None
    [call] = rsync.calls()
    folder = ssh_folder(call)
    assert call == ["-a", "--partial", "--itemize-changes", "--stats", f"--rsync-path={copyhome.asking()}", "-e", ssh_of(folder),
                    f"root@203.0.113.7:{SOURCE}", f"{local}/"]
    assert capfd.readouterr() == ((f"server-copy: home from gex: 2 files came (5 B) of 4 files and folders in {SOURCE}, "
                                  f"into {local}\n"), "")


def test_the_ssh_names_links_to_the_key_and_known_hosts_in_a_folder_of_its_own_removed_after(site, rsync, tmp_path):
    rsync.answer(1, FIRST)
    # The settings read by a path relative to the working folder (the site's project folder), as a user gives
    # --settings: their known_hosts then comes back relative too. Both links must still lead to the files: a link to a
    # relative path would lead nowhere from the link's own folder (found on the test machine, 13 December 2026).
    settings = servers.read_settings(Path("servers.conf"), "server-copy")
    server = servers.check_server(settings, "gex", "server-copy")
    copyhome.home(settings, server, "gex", [SOURCE], str(tmp_path / "home"))
    folder = ssh_folder(rsync.calls()[0])
    assert rsync.linked(1) == (str(site.project / "keys" / "id_example"), str(site.project / "known_hosts"))
    assert folder.name.startswith("server-copy-home-")
    assert str(folder.parent) == str(Path(tempfile.gettempdir()))
    assert not folder.exists()


def test_the_link_folder_is_removed_when_the_copy_fails_too(site, rsync, tmp_path):
    rsync.answer(1, err="rsync: connection unexpectedly closed\n", code=12)
    with pytest.raises(Refused):
        home(site, [SOURCE], tmp_path / "home")
    assert not ssh_folder(rsync.calls()[0]).exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_check_dry_run_and_excludes_go_in_that_order(site, rsync, tmp_path, capfd):
    rsync.answer(1, ">f.s..... results/a.txt\n\nNumber of files: 4\nTotal transferred file size: 10 B\n")
    local = tmp_path / "home"
    home(site, [SOURCE], local, excludes=("*.safetensors", "big dir/"), check=True, dry_run=True)
    [call] = rsync.calls()
    assert call[0:7] == ["-a", "--partial", "--itemize-changes", "--stats", "-c", "-n", "--exclude=*.safetensors"]
    assert call[7:10] == ["--exclude=big dir/", f"--rsync-path={copyhome.asking()}", "-e"]
    assert capfd.readouterr().out == (f"server-copy: would bring home from gex: 1 file of 4 files and folders "
                                      f"in {SOURCE}; nothing was copied\n")
    assert not local.exists()


@pytest.mark.parametrize("source", ["/data/work/trial/it's a $HOME dir", "/data/work/a\"b\\c", "/data/work/naïve café"])
def test_a_server_path_reaches_the_servers_shell_quoted_whole(site, rsync, tmp_path, source):
    rsync.answer(1, AGAIN)
    home(site, [source], tmp_path / "home")
    assert rsync.calls()[0][-2] == f"root@203.0.113.7:{shlex.quote(source)}"


def test_a_trailing_slash_is_taken_off_so_the_named_folder_comes_whole(site, rsync, tmp_path):
    rsync.answer(1, AGAIN)
    home(site, [SOURCE + "/"], tmp_path / "home")
    assert rsync.calls()[0][-2] == f"root@203.0.113.7:{SOURCE}"


def test_two_sources_are_two_rsyncs_each_said(site, rsync, tmp_path, capfd):
    rsync.answer(1, FIRST)
    rsync.answer(2, AGAIN)
    local = tmp_path / "home"
    home(site, [SOURCE, "/data/work/trial/logs"], local)
    calls = rsync.calls()
    assert [call[-2] for call in calls] == [f"root@203.0.113.7:{SOURCE}", "root@203.0.113.7:/data/work/trial/logs"]
    assert capfd.readouterr().out == (
        f"server-copy: home from gex: 2 files came (5 B) of 4 files and folders in {SOURCE}, into {local}\n"
        f"server-copy: home from gex: 0 files came (0 B) of 4 files and folders in /data/work/trial/logs, into {local}\n")


def test_the_local_folder_is_made_if_missing(site, rsync, tmp_path):
    rsync.answer(1, AGAIN)
    local = tmp_path / "new" / "home"
    home(site, [SOURCE], local)
    assert local.is_dir()


def test_a_local_path_that_is_a_file_is_155_before_any_rsync(site, rsync, tmp_path):
    local = tmp_path / "a file"
    local.write_text("x", encoding="utf-8")
    with pytest.raises(Refused) as refused:
        home(site, [SOURCE], local)
    assert (refused.value.code, refused.value.message) == (155, f"server-copy: {local} is not a folder")
    assert rsync.calls() == []


def test_a_source_not_absolute_is_2_before_any_rsync(site, rsync, tmp_path):
    with pytest.raises(Refused) as refused:
        home(site, [SOURCE, "results"], tmp_path / "home")
    assert (refused.value.code, refused.value.message) == (
        2, "server-copy: results is not an absolute server path: give it from /")
    assert rsync.calls() == []


def test_no_rsync_on_the_mac_is_160(site, rsync, tmp_path, monkeypatch):
    monkeypatch.setattr(copyhome, "RSYNC", str(tmp_path / "no-rsync"))
    with pytest.raises(Refused) as refused:
        home(site, [SOURCE], tmp_path / "home")
    assert (refused.value.code, refused.value.message) == (
        160, (f"server-copy: there is no rsync at {tmp_path / 'no-rsync'} on this Mac: it comes with macOS; nothing "
             "was copied"))


def test_a_copy_not_complete_is_161_and_the_next_source_is_not_tried(site, rsync, tmp_path):
    rsync.answer(1, err='rsync: [sender] send_files failed to open "/data/work/x/a": Permission denied (13)\n'
                        "rsync error: some files/attrs were not transferred (code 23)\n", code=23)
    with pytest.raises(Refused) as refused:
        home(site, ["/data/work/x", SOURCE], tmp_path / "home")
    assert (refused.value.code, refused.value.message) == (
        161, ("server-copy: the copy of /data/work/x from gex is not complete (rsync exit 23): rsync error: "
             "some files/attrs were not transferred (code 23); run it again to carry on"))
    assert len(rsync.calls()) == 1


def test_files_vanished_on_the_server_is_161_too(site, rsync, tmp_path):
    rsync.answer(1, err="file has vanished\n", code=24)
    with pytest.raises(Refused) as refused:
        home(site, [SOURCE], tmp_path / "home")
    assert refused.value.code == 161


@pytest.mark.parametrize("code", [12, 255])
def test_a_server_not_reached_or_lost_is_153(site, rsync, tmp_path, code):
    rsync.answer(1, err="ssh: connect to host 203.0.113.7 port 22: Connection timed out\n", code=code)
    with pytest.raises(Refused) as refused:
        home(site, [SOURCE], tmp_path / "home")
    assert (refused.value.code, refused.value.message) == (
        153, (f"server-copy: cannot reach server gex, or the connection was lost (rsync exit {code}): ssh: connect to "
             f"host 203.0.113.7 port 22: Connection timed out; server-copy never starts a server; run it again to "
             "carry on"))


def test_another_rsync_failure_is_162_with_its_words(site, rsync, tmp_path):
    rsync.answer(1, code=1)
    with pytest.raises(Refused) as refused:
        home(site, [SOURCE], tmp_path / "home")
    assert (refused.value.code, refused.value.message) == (
        162, f"server-copy: rsync failed copying {SOURCE} from gex (exit 1): it said nothing")


def test_read_output_counts_files_that_came_and_reads_the_stats():
    assert copyhome.read_output(FIRST) == {"came": ["results/a.txt", "results/sub/b.txt"], "files": 4, "bytes": 5}
    assert copyhome.read_output(AGAIN) == {"came": [], "files": 4, "bytes": 0}
    assert copyhome.read_output("") == {"came": [], "files": 0, "bytes": 0}
