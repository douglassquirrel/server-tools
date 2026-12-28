"""Tier 1: which runs of server-job go on a machine, by the control groups that systemd keeps for them (seen so on Ning, Ubuntu 26.04.1, x86_64, 28 December 2026)."""
import subprocess

import pytest

waits = pytest.mark.xfail(strict=True, reason="waiting for the code")
BOTH_KINDS = ["system.slice/server-job-film-night1.service", "user.slice/user-999.slice/user@999.service/app.slice/server-job-lab-look.service"]


@pytest.fixture
def groups(tmp_path, monkeypatch):
    """A folder in the place of /sys/fs/cgroup, with a machine's usual ones; `make` puts more there."""
    from servertools import serverjobruns
    root = tmp_path / "a cgroup"

    def make(*names):
        for name in names:
            (root / name).mkdir(parents=True)

    make("system.slice/ssh.service", "system.slice/server-jobs.service", "user.slice/user-1000.slice/user@1000.service/app.slice")
    monkeypatch.setattr(serverjobruns, "CGROUPS", str(root))
    return root, make


def asked_both_ways():
    """What a server's shell is asked and what is asked on the machine itself, which must be one answer."""
    from servertools import serverjobruns
    done = subprocess.run(serverjobruns.question(), capture_output=True, text=True, check=False)
    told, here = serverjobruns.told(done.returncode, done.stdout), serverjobruns.going()
    assert told == here
    return here


@waits
def test_a_run_is_seen_in_the_machines_own_systemd_and_in_an_accounts(groups):
    groups[1](*BOTH_KINDS)
    assert asked_both_ways() == ["film-night1", "lab-look"]


@waits
def test_a_machine_with_no_run_has_none(groups):
    assert asked_both_ways() == []


@waits
def test_a_file_of_such_a_name_is_no_run(groups):
    (groups[0] / "system.slice" / "server-job-film-x.service").write_text("", encoding="utf-8")
    assert asked_both_ways() == []


@waits
def test_a_machine_whose_control_groups_are_not_there_is_not_known_to_have_none(groups, monkeypatch, tmp_path):
    from servertools import serverjobruns
    monkeypatch.setattr(serverjobruns, "CGROUPS", str(tmp_path / "nothing"))
    assert asked_both_ways() is None


@waits
def test_an_answer_that_failed_is_not_known(groups):
    from servertools import serverjobruns
    assert serverjobruns.told(1, "server-job-film-night1.service\n") is None


@waits
@pytest.mark.parametrize("runs, words", [
    ([], ""),
    (["film-night1"], "a run of server-job goes on gex: film-night1"),
    (["film-night1", "lab-look"], "runs of server-job go on gex: film-night1, lab-look"),
    (None, "whether a run of server-job goes on gex cannot be told")])
def test_the_runs_in_words(runs, words):
    from servertools import serverjobruns
    assert serverjobruns.in_words(runs, " on gex") == words
