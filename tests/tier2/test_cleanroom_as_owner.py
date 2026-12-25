"""Tier 2: cleanroom runs card as the owner of card's queue folder (qiang's Request 22, the survey; Settled 191 and 192). On the real Miao card and its folder are
`miao`'s: card, run by root, would refuse the services folder (it must be owned by card's own user: error 129) and make `lock` and `usage.log` root's in miao's folder,
so that miao's own card could not write them later. `cleanroomsteps.as_owner(folder)` makes the process that owner for the length of a `with` block (setgroups, then
setresgid, then setresuid), and root again after, also after an exception; where the folder is root's, or the process is not root, it changes nothing.
The system calls are recorded, not made (setresuid is not on every system the tests run on)."""
import os

import pytest

from servertools import cleanroomclose, cleanroomsteps


@pytest.fixture
def calls(monkeypatch, tmp_path):
    found = []
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(os, "getgroups", lambda: [0, 4], raising=False)
    for name in ("setgroups", "setresgid", "setresuid"):
        monkeypatch.setattr(os, name, lambda *args, name=name: found.append((name, *args)), raising=False)
    monkeypatch.setattr(cleanroomsteps, "owner_of", lambda folder: (1001, 1002), raising=False)
    return found


def test_the_process_becomes_the_owner_and_is_root_again_after(calls):
    with cleanroomsteps.as_owner("/data/work/card-queue"):
        assert calls == [("setgroups", [1002]), ("setresgid", 1002, 1002, 0), ("setresuid", 1001, 1001, 0)]
    assert calls[3:] == [("setresuid", 0, 0, 0), ("setresgid", 0, 0, 0), ("setgroups", [0, 4])]


def test_it_is_root_again_after_an_exception_too(calls):
    with pytest.raises(ValueError), cleanroomsteps.as_owner("/q"):
        raise ValueError("x")
    assert calls[-3:] == [("setresuid", 0, 0, 0), ("setresgid", 0, 0, 0), ("setgroups", [0, 4])]


def test_a_folder_that_is_roots_changes_nothing(calls, monkeypatch):
    monkeypatch.setattr(cleanroomsteps, "owner_of", lambda folder: (0, 0))
    with cleanroomsteps.as_owner("/q"):
        pass
    assert calls == []


def test_a_process_that_is_not_root_changes_nothing(calls, monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    with cleanroomsteps.as_owner("/q"):
        pass
    assert calls == []


def test_a_folder_that_cannot_be_looked_at_changes_nothing(calls, monkeypatch):
    def gone(folder):
        raise OSError(2, "No such file or directory")
    monkeypatch.setattr(cleanroomsteps, "owner_of", gone)
    with cleanroomsteps.as_owner("/q"):
        pass
    assert calls == []


def test_the_owner_of_a_folder_is_its_user_and_group(tmp_path):
    assert cleanroomsteps.owner_of(tmp_path) == (tmp_path.stat().st_uid, tmp_path.stat().st_gid)


def _recording(monkeypatch):
    order = []

    class Context:
        def __enter__(self):
            order.append("enter")

        def __exit__(self, *exc):
            order.append("exit")
    monkeypatch.setattr(cleanroomsteps, "as_owner", lambda folder: Context() if order.append(f"for {folder}") is None else None, raising=False)
    return order


def test_card_is_asked_as_the_owner_of_its_folder(monkeypatch):
    order = _recording(monkeypatch)
    monkeypatch.setattr(cleanroomclose.card, "main", lambda argv, own_signals: order.append(("card", argv)) or 0)
    closing = object.__new__(cleanroomclose._Closing)
    closing.card = "/data/card-queue"
    assert closing._ask_card("release") == 0
    assert order[0].startswith("for ") and order[1] == "enter" and order[2][0] == "card" and order[3] == "exit"


def test_the_services_are_stopped_as_the_owner_of_the_folder(monkeypatch):
    order = _recording(monkeypatch)
    monkeypatch.setattr(cleanroomsteps, "get_services_list", lambda folder: order.append("services") or ([], [], None))
    monkeypatch.setattr(cleanroomsteps, "looking", lambda folder, now: {})
    monkeypatch.setattr(cleanroomsteps, "Folder", lambda path: path)
    stopped = []
    cleanroomsteps.stop_services("/data/card-queue", stopped)
    assert order[1:] == ["enter", "services", "exit"] and stopped == []


def test_a_stop_half_way_into_the_owner_leaves_root_behind(calls, monkeypatch):
    """What is left to do is to lock the drive, which only root can."""
    change = os.setresgid

    def stopped(*args):
        change(*args)
        if args[0]:
            raise KeyboardInterrupt
    monkeypatch.setattr(os, "setresgid", stopped)
    with pytest.raises(KeyboardInterrupt), cleanroomsteps.as_owner("/q"):
        pass
    assert calls[-3:] == [("setresuid", 0, 0, 0), ("setresgid", 0, 0, 0), ("setgroups", [0, 4])]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_cards_lock_is_looked_at_as_the_owner_of_its_folder(monkeypatch, tmp_path):
    order = _recording(monkeypatch)
    (tmp_path / "lock").write_text("", encoding="utf-8")
    monkeypatch.setattr(cleanroomclose, "at", lambda path: tmp_path)
    monkeypatch.setattr(cleanroomclose.fcntl, "flock", lambda *_args: order.append("lock"))
    closing = object.__new__(cleanroomclose._Closing)
    closing.card = "/data/card-queue"
    assert closing._card_can_be_asked() and order == [f"for {tmp_path}", "enter", "lock", "exit"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_machines_card_conf_is_read_as_the_owner_of_its_folder(monkeypatch, tmp_path):
    order = _recording(monkeypatch)
    (tmp_path / "data/work/q").mkdir(parents=True)
    (tmp_path / "data/work/q/card.conf").write_text("OWNER=ana\n", encoding="utf-8")
    monkeypatch.setattr(cleanroomsteps, "at", lambda path: tmp_path / str(path).lstrip("/"))
    monkeypatch.setattr(os, "setxattr", lambda *_args: None, raising=False)
    cleanroomsteps.bring_card_conf("/data/work/q", "/mnt/c07")
    assert order == [f"for {tmp_path / 'data/work/q'}", "enter", "exit"]
    assert (tmp_path / "mnt/c07/cleanroom/work-upper/q/card.conf").read_text(encoding="utf-8") == "OWNER=ana\n"
