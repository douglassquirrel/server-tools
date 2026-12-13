"""Tier 2: copyhome.bring, one server path copied home by one rsync and its count returned, saying nothing (Miao task
73a; Settled 110 (b); PLAN.md "server-copy home", "after-job's --copy by home"). after-job copies through it. The
stand-in rsync (tests/stubs/rsync) copies nothing: it records its arguments and the targets of the links its -e names."""
import os

import pytest
from conftest import STUBS

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import copyhome, servers
from servertools.copybase import Refused

SOURCE = "/data/work/trial/results"
FIRST = ("cd+++++++ results/\n>f+++++++ results/a.txt\ncd+++++++ results/sub/\n>f+++++++ results/sub/b.txt\n\n"
         "Number of files: 4\nNumber of files transferred: 2\nTotal file size: 5 B\nTotal transferred file size: 5 B\n")


class Rsync:
    """The stand-in rsync's answers, one for each call in turn, and the arguments each call was given."""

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


@pytest.fixture
def rsync(tmp_path, monkeypatch):
    folder = tmp_path / "rsync"
    folder.mkdir()
    monkeypatch.setenv("COPY_TEST_RSYNC", str(folder))
    monkeypatch.setattr(copyhome, "RSYNC", str(STUBS / "rsync"))
    return Rsync(folder)


def bring(site, source, local, **flags):
    settings = servers.read_settings(site.settings, "server-copy")
    server = servers.check_server(settings, "gex", "server-copy")
    return copyhome.bring(settings, server, "gex", source, str(local), **flags)


def ssh_folder(call):
    return os.path.dirname(call[call.index("-e") + 1].split(" -i ")[1].split(" ")[0])


def test_bring_makes_the_one_rsync_home_makes_and_returns_the_count_saying_nothing(site, rsync, tmp_path, capfd):
    rsync.answer(1, FIRST)
    local = tmp_path / "home"
    assert bring(site, SOURCE + "/", local) == {"came": ["results/a.txt", "results/sub/b.txt"], "files": 4,
                                                "bytes": 5}
    [call] = rsync.calls()
    folder = ssh_folder(call)
    assert call == ["-a", "--partial", "--itemize-changes", "--stats", "-e", copyhome.ssh_command(folder, {"port": 22}),
                    f"root@203.0.113.7:{SOURCE}", f"{local}/"]
    assert capfd.readouterr() == ("", "")
    assert not os.path.exists(folder)


def test_bring_passes_check_dry_run_and_excludes_on(site, rsync, tmp_path):
    rsync.answer(1, FIRST)
    bring(site, SOURCE, tmp_path / "home", excludes=["*.safetensors"], check=True, dry_run=True)
    assert rsync.calls()[0][:7] == ["-a", "--partial", "--itemize-changes", "--stats", "-c", "-n",
                                    "--exclude=*.safetensors"]


def test_bring_makes_no_folder_here(site, rsync, tmp_path):
    rsync.answer(1, FIRST)
    local = tmp_path / "not yet"
    bring(site, SOURCE, local)
    assert not local.exists()


def test_bring_refuses_a_source_not_from_the_root_before_any_rsync(site, rsync, tmp_path):
    with pytest.raises(Refused) as refused:
        bring(site, "results", tmp_path / "home")
    assert (refused.value.code, refused.value.message) == (
        2, "server-copy: results is not an absolute server path: give it from /")
    assert rsync.calls() == []


def test_bring_refuses_when_there_is_no_rsync_here(site, rsync, tmp_path, monkeypatch):
    monkeypatch.setattr(copyhome, "RSYNC", str(tmp_path / "no-rsync"))
    with pytest.raises(Refused) as refused:
        bring(site, SOURCE, tmp_path / "home")
    assert refused.value.code == 160


@pytest.mark.parametrize("exit_code, code", [(12, 153), (255, 153), (23, 161), (24, 161), (1, 162)])
def test_bring_judges_rsyncs_exit_as_home_does_and_leaves_no_link_folder(site, rsync, tmp_path, exit_code, code):
    rsync.answer(1, err="it went wrong\n", code=exit_code)
    with pytest.raises(Refused) as refused:
        bring(site, SOURCE, tmp_path / "home")
    assert refused.value.code == code
    assert "it went wrong" in refused.value.message
    assert not os.path.exists(ssh_folder(rsync.calls()[0]))
