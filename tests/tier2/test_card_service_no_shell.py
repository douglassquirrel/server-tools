"""Tier 2: card runs a service's START, STOP and HEALTH with SHELL=/bin/sh when card itself was given no SHELL at all, or an empty one
(model-manager-tools' Request 53, 23 December 2026). Why: a job started by systemd (server-job) has no SHELL; tmux then takes the user's login
shell, nologin for the service account, so ComfyUI never started for card job 164 and card waited its five minutes. The same fault with a
SHELL that names nologin is test_card_service_shell.py's."""
import os
import shlex

import pytest
from conftest import STUBS
from test_card_service_shell import marks, run_job, words, write_service  # noqa: F401

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")


@pytest.fixture(params=["not set", "empty"])
def no_shell(request, monkeypatch):
    if request.param == "empty":
        monkeypatch.setenv("SHELL", "")
    else:
        monkeypatch.delenv("SHELL", raising=False)


@waiting
def test_start_health_and_stop_see_a_real_shell_when_card_was_given_none(clock, folder, marks, record, no_shell):  # noqa: F811
    write_service(folder, marks)
    assert run_job(clock, folder, "alpha") == 0
    assert run_job(clock, folder) == 0   # a job that does not use alpha: card stops it
    seen = [(word, shell.strip()) for word, shell in ((line + [""])[:2] for line in words(marks))]
    assert {word for word, _ in seen} == {"start", "health", "stop"}
    assert {shell for _, shell in seen} == {"/bin/sh"}


@waiting
def test_a_one_string_tmux_start_works_when_card_was_given_no_shell(clock, folder, marks, record, no_shell, monkeypatch):  # noqa: F811
    monkeypatch.setenv("PATH", f"{STUBS / 'shell-tmux'}:{os.environ['PATH']}")
    up = shlex.quote(str(marks / "alpha.up"))
    write_service(folder, marks, start=f"tmux new-session -d -s alpha {shlex.quote(f'touch {up}')}")
    assert run_job(clock, folder, "alpha") == 0
    assert (marks / "alpha.up").exists()


def test_cards_own_environment_is_not_given_a_shell(clock, folder, marks, record, monkeypatch):  # noqa: F811
    monkeypatch.delenv("SHELL", raising=False)
    write_service(folder, marks)
    assert run_job(clock, folder, "alpha") == 0
    assert "SHELL" not in os.environ
