"""Tier 2: after-job's --copy by rsync, through copyhome.bring (Miao task 73b; Settled 110 (b); PLAN.md "server-copy
home", "after-job's --copy by home"). The copies are real: the stand-in rsync-over-ssh sends copyhome's rsync through
the stand-in ssh to the Mac's own rsync, the server's disk being a folder here."""
import os

import pytest
from conftest import COSTING, ended_job

from servertools import afterjob, copyhome


def after(clock, *args):
    return afterjob.main(list(args), clock=clock)


def copy_lines(capsys):
    return [line for line in capsys.readouterr().out.splitlines() if " gex: copied " in line]


def test_a_second_run_brings_nothing_already_home(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home)) == 0
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home)) == 0
    assert copy_lines(capsys) == [f"08:00:00Z gex: copied {site.results} to {site.home}: 3 files came, 20 bytes.",
                                  f"08:00:00Z gex: copied {site.results} to {site.home}: 0 files came, 0 bytes."]


def test_only_what_is_missing_or_part_copied_comes(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    copied = site.home / "results it's"
    (copied / "sub").mkdir(parents=True)
    (copied / "sub" / "b.txt").write_text("beta", encoding="utf-8")   # cut short
    os.utime(copied / "sub" / "b.txt", (1_000_000_000, 1_000_000_000))
    for name in ("a.txt", "model.safetensors"):                       # already home, whole and as old as there
        (copied / name).write_bytes((site.results / name).read_bytes())
        stamp = (site.results / name).stat().st_mtime
        os.utime(copied / name, (stamp, stamp))
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home)) == 0
    assert (copied / "sub" / "b.txt").read_text(encoding="utf-8") == "beta beta\n"
    assert copy_lines(capsys) == [f"08:00:00Z gex: copied {site.results} to {site.home}: 1 file came, 10 bytes."]


def test_the_patterns_left_out_reach_rsync(clock, site):
    site.card_state(ended=[ended_job(7)])
    after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home),
          "--exclude", "*.safetensors", "--exclude", "sub/")
    copy_call = site.ssh_calls()[-1]
    assert "'--exclude=*.safetensors' '--exclude=sub/'" in copy_call[-1]
    copied = sorted(p.name for p in (site.home / "results it's").rglob("*"))
    assert copied == ["a.txt"]


def test_a_lost_connection_through_the_give_up_time_while_copying_is_123(clock, site, monkeypatch, capsys):
    site.card_state(ended=[ended_job(7)])
    monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", "/usr/bin/rsync")
    site.ssh_fails.write_text("1000\n", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home), "--give-up", "5m",
                 "--stop") == 123
    assert capsys.readouterr().out.splitlines()[-1] == (
        "08:05:00Z gex: not stopped: no connection for 5m, so after-job gave up. The server may still be running, and "
        "costing: stop it by hand.")
    assert not site.stopped.exists()


def test_no_rsync_here_is_125_and_nothing_stopped(clock, site, monkeypatch, tmp_path, capsys):
    site.card_state(ended=[ended_job(7)])
    monkeypatch.setattr(copyhome, "RSYNC", str(tmp_path / "no-rsync"))
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home), "--stop") == 125
    assert capsys.readouterr().out.splitlines()[-1] == (
        f"08:00:00Z gex: not stopped: there is no rsync at {tmp_path / 'no-rsync'} on this Mac: it comes with macOS; "
        "nothing was copied." + COSTING)
    assert not site.stopped.exists()


def test_beside_a_private_drive_nothing_comes_and_nothing_is_stopped(clock, site, monkeypatch, tmp_path, capsys):
    """Unattended, perhaps hours later: the results stay on the server, and it is said (gardener, 27 December 2026)."""
    from servertools import afterjob, drivemarks
    site.card_state(ended=[ended_job(7)])
    monkeypatch.setattr(drivemarks, "MARKS", [str(tmp_path / "open")])
    real = afterjob.Run.copy
    monkeypatch.setattr(afterjob.Run, "copy", lambda *args: ((tmp_path / "open").write_text("c07\n", encoding="utf-8"), real(*args)))          # opened just after the job's end was seen
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home), "--stop") == 125
    assert capsys.readouterr().out.splitlines()[-1] == (f"08:00:00Z gex: not stopped: nothing of {site.results} is copied from gex now: a private drive ({tmp_path / 'open'} is there, or cannot be looked at): "
                                                        "nothing is done beside it." + COSTING)
    assert not site.stopped.exists() and not (site.home / site.results.name).exists()


def test_a_server_path_not_from_the_root_is_refused_before_connecting(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--copy", "results", str(site.home)) == 2
    assert capsys.readouterr().err == (
        "after-job: --copy: results is not an absolute server path: give it from /\n")
    assert site.ssh_calls() == []


def test_a_local_folder_that_is_a_file_is_refused_before_connecting(clock, site, tmp_path, capsys):
    site.card_state(ended=[ended_job(7)])
    a_file = tmp_path / "a file"
    a_file.write_text("x", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(a_file)) == 2
    assert capsys.readouterr().err == f"after-job: --copy: {a_file} is not a folder\n"
    assert site.ssh_calls() == []


@pytest.mark.parametrize("args, short", [(("--card", "7"), "--card"), (("--card-job", "7", "--dry"), "--dry"),
                                         (("--card-job", "7", "--exc", "*.x"), "--exc")])
def test_no_flag_is_taken_from_its_first_letters(clock, site, capsys, args, short):
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", *args) == 2
    assert f"unrecognized arguments: {short}" in capsys.readouterr().err
    assert site.ssh_calls() == []
