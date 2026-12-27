"""Tier 2: two paths of one command that have the same last name are refused before anything connects: the second was written over the first in the folder that they come to, and `get --remove` then removed both (gardener's reading of 7be9521, 27 December 2026, B5; PLAN.md, Settled 333). The Mac's disk takes `Out` and `out` for one name."""
import pytest

from servertools import afterjob, servercopy

SAME = "have the same last name, and the one would be written over the other: copy them into two folders, in two commands"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("one, other", [("run1/out.wav", "run2/out.wav"), ("run1/out/", "run2/out"), ("run1/Out.wav", "run2/out.WAV"), ("run1/Zo\u00eb", "run2/Zoe\u0308"), ("run 1/it's $x", "run2/it's $x")])
@pytest.mark.parametrize("words", [["get"], ["get", "--replace"], ["get", "--remove", "--who", "lab"], ["home"], ["put"], ["put", "--dry-run"]], ids="-".join)
def test_two_of_one_name_are_refused(site, tmp_path, capfd, words, one, other):
    top = str(tmp_path) if words[0] == "put" else "/data/work/lab"
    into = "/data/work/lab/new" if words[0] == "put" else str(tmp_path / "home")
    assert servercopy.main([*words, f"{top}/{one}", f"{top}/other.wav", f"{top}/{other}", into]) == 2
    assert capfd.readouterr() == ("", f"server-copy: {top}/{one} and {top}/{other} {SAME}\n")
    assert site.ssh_calls() == [] and not (tmp_path / "home").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_after_job_refuses_them_for_one_folder_before_it_waits(site, tmp_path, capfd):
    home, else_where = tmp_path / "home", tmp_path / "else"
    home.mkdir()
    else_where.mkdir()
    pairs = ["--copy", "/data/work/run1/out", str(home), "--copy", "/data/work/run2/out", f"{home}/."]
    assert afterjob.main(["gex", "--card-job", "3", *pairs]) == 2
    assert capfd.readouterr().err == f"after-job: --copy: /data/work/run1/out and /data/work/run2/out {SAME.split(':')[0]}: give each a folder of its own\n"
    assert site.ssh_calls() == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_into_two_folders_they_are_none_of_its_business(site, tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    args = afterjob.build_parser().parse_args(["gex", "--card-job", "3", "--copy", "/data/work/run1/out", str(tmp_path / "a"), "--copy", "/data/work/run2/out", str(tmp_path / "b")])
    assert afterjob.same_names(args.copy) is None
