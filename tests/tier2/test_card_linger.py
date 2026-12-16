"""Tier 2: card turns linger on before it starts a service in a scope (Squirrel, 16 December 2026: "turn it on"; PLAN.md, Settled 140).

On virtual Miao a ComfyUI started by `server-card run` from the Mac died about 10 seconds after the job's ssh session ended
(Settled 139): tmux puts a pane into a scope of the user's own systemd manager, which stops when the last session of the user ends.
With `SCOPE=yes` card now asks `loginctl show-user UID --property=Linger --value` before it starts a service, and if the answer is not
yes (or there is none: the user has no manager) it runs `loginctl enable-linger UID` and says so; if that fails it says so and starts
the service all the same. No loginctl on the machine: nothing is said or done. loginctl is a stand-in (tests/stubs/scope), on PATH only
here, with systemd-run's: it records its calls and keeps the user's linger in a file."""
import os
import shutil

import pytest
from test_card_service_scope import calls, marks, memory, scope_log, set_scope  # noqa: F401
from test_card_start_needs_sum import install, start_used, started

UID = str(os.getuid())
SHOW = ["show-user", UID, "--property=Linger", "--value"]
ENABLE = ["enable-linger", UID]
TURNED_ON = (f"card: job 5: linger was off for {UID}: turned it on, so a service's tmux panes outlive the ssh sessions "
             f"(loginctl disable-linger {UID} undoes it).\n")


@pytest.fixture
def linger(tmp_path, monkeypatch):
    """The user's linger: a file the stand-in loginctl reads and writes; its calls are in `log`."""
    log = tmp_path / "loginctl calls"
    state = tmp_path / "linger"
    monkeypatch.setenv("CARD_TEST_LOGINCTL_LOG", str(log))
    monkeypatch.setenv("CARD_TEST_LINGER_FILE", str(state))
    return type("Linger", (), {"log": log, "state": state})


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_linger_on_nothing_is_done_or_said(clock, folder, marks, memory, scope_log, linger, capfd):  # noqa: F811
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "yes")
    linger.state.write_text("yes\n", encoding="utf-8")
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert calls(linger.log) == [SHOW]
    assert "linger" not in capfd.readouterr().err


@pytest.mark.parametrize("answer", ["no\n", "unknown\n", None])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_linger_off_or_no_user_manager_card_turns_it_on_and_says_so_before_the_start(
        clock, folder, marks, memory, scope_log, linger, capfd, answer):  # noqa: F811
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "yes")
    if answer is not None:
        linger.state.write_text(answer, encoding="utf-8")
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert calls(linger.log) == [SHOW, ENABLE]
    assert linger.state.read_text(encoding="utf-8") == "yes\n"
    err = capfd.readouterr().err
    assert TURNED_ON in err and "job 5: starting alpha." in err
    assert err.index(TURNED_ON) < err.index("job 5: starting alpha.")
    assert started(marks) == ["alpha"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_it_is_turned_on_once_for_two_services_of_one_job(clock, folder, marks, memory, scope_log, linger, capfd):  # noqa: F811
    install(folder, marks, {"alpha": "38G", "beta": "20G"})
    set_scope(folder, "yes")
    linger.state.write_text("no\n", encoding="utf-8")
    assert start_used(clock, folder, ["alpha", "beta"]) == ["alpha", "beta"]
    assert calls(linger.log) == [SHOW, ENABLE, SHOW]
    assert capfd.readouterr().err.count(TURNED_ON) == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_when_it_cannot_be_turned_on_card_says_so_and_starts_the_service_all_the_same(
        clock, folder, marks, memory, scope_log, linger, capfd, monkeypatch):  # noqa: F811
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "yes")
    linger.state.write_text("no\n", encoding="utf-8")
    monkeypatch.setenv("CARD_TEST_LINGER_ENABLE_EXIT", "1")
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert calls(linger.log) == [SHOW, ENABLE]
    assert (f"card: job 5: could not turn linger on for {UID} (Failed to enable linger: access denied): a service "
            "started with tmux may end with the last ssh session\n") in capfd.readouterr().err
    assert started(marks) == ["alpha"]


@pytest.mark.parametrize("value", ["no", None])
def test_without_scope_yes_loginctl_is_not_asked(clock, folder, marks, memory, scope_log, linger, value):  # noqa: F811
    install(folder, marks, {"alpha": "38G"})
    if value:
        set_scope(folder, value)
    linger.state.write_text("no\n", encoding="utf-8")
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert calls(linger.log) == []


def test_with_no_loginctl_on_the_machine_nothing_is_said_and_the_service_starts(
        clock, folder, marks, memory, tmp_path, monkeypatch, capfd):  # noqa: F811
    install(folder, marks, {"alpha": "38G"})
    set_scope(folder, "yes")
    programs = tmp_path / "some programs"
    programs.mkdir()
    for program in ("sh", "cat", "test", "touch", "rm"):
        (programs / program).symlink_to(shutil.which(program))
    (programs / "systemd-run").symlink_to(os.path.join(os.path.dirname(__file__), "..", "stubs", "scope", "systemd-run"))
    monkeypatch.setenv("CARD_TEST_SYSTEMD_RUN_LOG", str(tmp_path / "systemd-run calls"))
    monkeypatch.setenv("PATH", str(programs))
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert "linger" not in capfd.readouterr().err
