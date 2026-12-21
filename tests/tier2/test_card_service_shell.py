"""Tier 2: card runs a service's START, STOP and HEALTH with SHELL=/bin/sh when its own SHELL is a login shell that does not sign in (Settled 203; qiang's mail of
22:58Z, Squirrel: "do b, better to wait and do right"). Why: through `sudo -n -u miao` a job's SHELL is /usr/sbin/nologin, and tmux runs a one-string command through
$SHELL -c, so `tmux new-session -d -s NAME "command"` started nothing for miao and card waited five minutes for a port that never opened (21 December 2026).
Card's own environment and every other variable are left as they are; SHELL is changed only when it ends in /nologin or /false."""
import os
import shlex

import pytest
from conftest import STUBS, card_main, write_state

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
NOLOGIN = str(STUBS / "shells" / "nologin")
RECORD = str(STUBS / "record-args")


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


def write_service(folder, marks, name="alpha", start=None):
    q = shlex.quote
    log, mark = q(str(marks / "log")), q(str(marks / f"{name}.up"))
    start = start or f"sh -c {q(f'echo start $SHELL >> {log}; touch {mark}')}"
    stop = f"sh -c {q(f'echo stop $SHELL >> {log}; rm -f {mark}')}"
    health = f"sh -c {q(f'echo health $SHELL >> {log}; test -e {mark}')}"
    path = folder / "services"
    path.mkdir(exist_ok=True)
    (path / f"{name}.conf").write_text(
        f"START={start}\nSTOP={stop}\nHEALTH={health}\nMAINTAINER=film-director-tools\n", encoding="utf-8")
    os.chmod(path / f"{name}.conf", 0o644)
    os.chmod(path, 0o755)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    write_state(folder)


def run_job(clock, folder, *uses):
    uses_flags = [flag for name in uses for flag in ("--uses", name)]
    return card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h", *uses_flags, "--", RECORD)


def words(marks):
    return [line.split(" ", 1) for line in (marks / "log").read_text(encoding="utf-8").splitlines()]


@WAITING
@pytest.mark.parametrize("shell", ["/usr/sbin/nologin", "/sbin/nologin", "/bin/false", "/usr/bin/false"])
def test_start_health_and_stop_see_a_real_shell_when_card_is_run_by_a_user_who_cannot_sign_in(clock, folder, marks, record, monkeypatch, shell):
    monkeypatch.setenv("SHELL", shell)
    write_service(folder, marks)
    assert run_job(clock, folder, "alpha") == 0
    assert run_job(clock, folder) == 0   # a job that does not use alpha: card stops it
    seen = words(marks)
    assert [word for word, _ in seen if word == "start"] == ["start"]
    assert {shell_seen.strip() for _, shell_seen in seen} == {"/bin/sh"}
    assert [word for word, _ in seen][-1] == "stop"


@pytest.mark.parametrize("shell", ["/bin/bash", "/bin/zsh", "/bin/sh"])
def test_a_real_login_shell_is_left_as_it_is(clock, folder, marks, record, monkeypatch, shell):
    monkeypatch.setenv("SHELL", shell)
    write_service(folder, marks)
    assert run_job(clock, folder, "alpha") == 0
    assert {shell_seen.strip() for _, shell_seen in words(marks)} == {shell}


def test_cards_own_environment_and_the_other_variables_are_not_changed(clock, folder, marks, record, monkeypatch):
    monkeypatch.setenv("SHELL", NOLOGIN)
    monkeypatch.setenv("CARD_TEST_OTHER", "kept")
    q = shlex.quote
    log, up = q(str(marks / "log")), q(str(marks / "alpha.up"))
    write_service(folder, marks, start=f"sh -c {q(f'echo start $CARD_TEST_OTHER $HOME >> {log}; touch {up}')}")
    assert run_job(clock, folder, "alpha") == 0
    assert os.environ["SHELL"] == NOLOGIN
    [start_line] = [line for line in (marks / "log").read_text(encoding="utf-8").splitlines() if line.startswith("start")]
    assert start_line == f"start kept {os.environ.get('HOME', '')}".rstrip()


@WAITING
def test_a_one_string_tmux_start_works_for_a_user_whose_shell_is_nologin(clock, folder, marks, record, monkeypatch):
    """The fault of 21 December 2026, in a stand-in tmux: the string is run through $SHELL -c, and nologin never runs it."""
    monkeypatch.setenv("SHELL", NOLOGIN)
    monkeypatch.setenv("PATH", f"{STUBS / 'shell-tmux'}:{os.environ['PATH']}")
    q = shlex.quote
    up = q(str(marks / "alpha.up"))
    write_service(folder, marks, start=f"tmux new-session -d -s alpha {q(f'touch {up}')}")
    assert run_job(clock, folder, "alpha") == 0
    assert (marks / "alpha.up").exists()


def test_the_stand_in_tmux_does_fail_under_nologin_without_the_fix_in_the_service_file(marks, monkeypatch):
    """The stand-in itself: with the shell nologin and no fix, nothing is made (so the test above can fail as the real thing did)."""
    import subprocess
    monkeypatch.setenv("SHELL", NOLOGIN)
    monkeypatch.setenv("PATH", f"{STUBS / 'shell-tmux'}:{os.environ['PATH']}")
    done = subprocess.run(["tmux", "new-session", "-d", "-s", "x", f"touch {marks / 'made'}"], check=False)
    assert done.returncode == 0 and not (marks / "made").exists()
