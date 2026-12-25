"""Tier 2: card called by root on an account's queue becomes that account, for good, before it reads anything of it (gardener's M4 of 25 December 2026, findings 2, 3 and 9 of what-runs-as-root; PLAN.md, Settled 278).
Everything in the folder is the account's to write: card.conf names commands (MEMORY, HOLDERS, FREE, SHUTDOWN), state.json names files that card deletes, SERVICES names more. Root would run and delete what they say.
The seams: os.geteuid, and the three calls by which a process becomes another, which only write down that they were made; from then on geteuid says the account's number."""
import errno
import json
import os
import pwd

import pytest
from conftest import other_job, read_state, write_state
from test_card_stop_told import calls, card, planned, shutdown  # noqa: F401  (shutdown is a fixture)

from servertools import card as card_module

ME = pwd.getpwuid(os.getuid())


def card_owner():
    from servertools import cardowner
    return cardowner


@pytest.fixture
def as_root(monkeypatch):
    """This process is root to card, and card's folder the test user's, as it is an account's on a server. What was done, in order."""
    done, now, folder_class = [], {"uid": 0}, card_module.Folder

    def became(uid):
        done.append(("user", uid))
        now["uid"] = uid
    monkeypatch.setattr(os, "geteuid", lambda: now["uid"])
    monkeypatch.setattr(os, "setgroups", lambda groups: done.append(("groups", set(groups))))
    monkeypatch.setattr(os, "setgid", lambda gid: done.append(("group", gid)))
    monkeypatch.setattr(os, "setuid", became)
    monkeypatch.setattr(card_module, "Folder", lambda path: (done.append(("read", os.fspath(path))), folder_class(path))[1])
    monkeypatch.setattr(card_owner(), "leave_roots_things", lambda account: done.append(("left", account.pw_name)))
    return Root(done, now)


class Root:
    def __init__(self, done, now):
        self.done, self.now = done, now

    def comes_back(self):
        """A new command of root's."""
        self.done.clear()
        self.now["uid"] = 0


BECAME = [("groups", set(os.getgrouplist(ME.pw_name, ME.pw_gid))), ("group", ME.pw_gid), ("user", ME.pw_uid), ("left", ME.pw_name)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("verb", [["status"], ["status", "--json"], ["usage"], ["release"], ["reserve", "10m", "--who", "ana"], ["hold", "--who", "ana", "--for", "1m", "a look"], ["cancel-stop"],
                                  ["free"], ["log"], ["services"]])
def test_root_becomes_the_queues_account_before_anything_is_read(clock, folder, as_root, verb):
    write_state(folder)
    card(clock, folder, *verb)
    assert as_root.done[:5] == [*BECAME, ("read", str(folder))]
    assert os.geteuid() == ME.pw_uid


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_command_of_an_accounts_card_conf_is_run_as_the_account(clock, folder, as_root, capsys):
    (folder / "card.conf").write_text("OWNER=ana\nMEMORY=/bin/sh -c 'echo $PPID'\n", encoding="utf-8")
    assert card(clock, folder, "status") == 0
    assert f"Memory in use: {os.getpid()}\n" in capsys.readouterr().out          # started by this very process, which is the account by now
    assert as_root.done[:4] == BECAME


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_planned_stop_runs_as_the_account_and_says_so(clock, folder, shutdown, stand_in_process, capsys, as_root):  # noqa: F811
    write_state(folder, [other_job(5, stand_in_process)], next_number=6)
    for more in (["--dry-run"], []):
        as_root.comes_back()
        assert card(clock, folder, "stop-after", "5", "--who", "lab", *more) == 0
        assert capsys.readouterr().out.splitlines()[1] == (
            f"card: SHUTDOWN will run as {ME.pw_name}, whose queue this is, not as root: that account must be allowed to stop the server (such as SHUTDOWN=sudo -n shutdown -h +10, and a "
            "sudo rule for it).")
    stand_in_process.kill()
    stand_in_process.wait()
    as_root.comes_back()
    card(clock, folder, "release")
    assert calls(shutdown) == ["stop shutdown -h +10"] and as_root.done[:4] == BECAME


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_account_is_what_it_is(clock, folder, as_root, shutdown, stand_in_process, capsys):  # noqa: F811
    as_root.now["uid"] = ME.pw_uid
    planned(clock, folder, stand_in_process)
    assert "SHUTDOWN will run as" not in capsys.readouterr().out
    assert [step for step in as_root.done if step[0] != "read"] == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_whoever_calls_card_from_inside_has_settled_that_itself(clock, folder, as_root):
    """cleanroom is card's owner for the time of a call, and must be root again after it."""
    write_state(folder)
    assert card_module.main(["--dir", str(folder), "release"], clock=clock, own_signals=False) == 0
    assert as_root.done == [("read", str(folder))]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_run_refuses_root_and_becomes_nobody(clock, folder, as_root, capsys):
    write_state(folder)
    assert card(clock, folder, "run", "--who", "film", "--name", "b", "--limit", "1m", "--", "/usr/bin/true") == 134
    assert "a job started by root runs as root" in capsys.readouterr().err
    assert as_root.done == [] and read_state(folder)["jobs"] == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_dry_run_of_run_is_made_as_the_account(clock, folder, as_root):
    write_state(folder)
    assert card(clock, folder, "run", "--who", "film", "--name", "b", "--limit", "1m", "--dry-run", "--", "/usr/bin/true") == 0
    assert as_root.done[:4] == BECAME


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_queue_of_an_account_that_the_machine_does_not_know_is_refused(clock, folder, as_root, monkeypatch, capsys):
    from servertools import cardjobs
    monkeypatch.setattr(cardjobs, "queue_owner", lambda path: (4242, None))
    assert card(clock, folder, "status") == 134
    assert capsys.readouterr().err == f"card: the queue in {folder} belongs to user 4242, whom this machine does not know, and root does not use it as root: give it to an account\n"
    assert as_root.done == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_account_that_cannot_be_become_is_refused(clock, folder, as_root, monkeypatch, capsys):
    def refused(_uid):
        raise OSError(errno.EPERM, "Operation not permitted")
    monkeypatch.setattr(os, "setuid", refused)
    assert card(clock, folder, "status") == 134
    assert capsys.readouterr().err == f"card: root could not become {ME.pw_name}, whose queue {folder} is (Operation not permitted): nothing of it was read\n"


# The words are those of the file whose owner is asked: a name can be given to another file in between

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_card_conf_that_is_neither_the_accounts_nor_roots_is_refused(clock, folder, as_root, monkeypatch, capsys):
    """An account swaps its folder, or the file, for a link: it would have its words run as the account whose folder stood there a moment before."""
    monkeypatch.setattr(card_owner(), "owner_of_open", lambda file: ME.pw_uid + 1)
    assert card(clock, folder, "status") == 134
    assert capsys.readouterr().err == f"card: {folder / 'card.conf'} is neither {ME.pw_name}'s, whose queue this is, nor root's: nothing in it is run\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_card_conf_of_roots_in_an_accounts_folder_is_used_as_the_account(clock, folder, as_root, monkeypatch):
    monkeypatch.setattr(card_owner(), "owner_of_open", lambda file: 0)
    assert card(clock, folder, "status") == 0
    assert as_root.done[:4] == BECAME


# A queue of root's own

@pytest.fixture
def roots_queue(monkeypatch):
    from servertools import cardjobs
    monkeypatch.setattr(cardjobs, "queue_owner", lambda path: (0, "root"))
    monkeypatch.setattr(card_owner(), "owner_of_open", lambda file: 0)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_root_stays_root_on_a_queue_that_is_its_own_alone(clock, folder, as_root, roots_queue, monkeypatch):
    asked = []
    monkeypatch.setattr(card_owner(), "not_roots", lambda paths: asked.extend(map(str, paths)))
    write_state(folder)
    assert card(clock, folder, "status") == 0
    assert as_root.done == [("read", str(folder))]
    real = os.path.realpath(folder)
    assert asked[0] == "/" and asked[-2:] == [real, f"{real}/card.conf"] and os.path.dirname(real) in asked


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_queue_of_roots_that_another_account_could_change_is_refused(clock, folder, as_root, roots_queue, capsys):
    assert card(clock, folder, "status") == 134                         # the folder is the test user's: not root's alone
    err = capsys.readouterr().err
    assert err.startswith(f"card: the queue in {folder} is root's, but another account could change it, or put another in its place (") and err.endswith(
        "): root runs nothing from it: give the queue to the account that uses it (sudo chown -R NAME FOLDER), or make each folder above it root's alone\n")
    assert as_root.done == []


# What an account's own state says of card's own work

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_files_that_the_state_names_as_forgotten_are_not_deleted(clock, folder, tmp_path):
    other = tmp_path / "another.log"
    other.write_text("kept\n", encoding="utf-8")
    write_state(folder)
    state = read_state(folder)
    state.update(_forgotten=[str(other)[:-len(".log")]], _uses=[{"kind": "job"}])
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    assert card(clock, folder, "release") == 0
    assert other.exists() and not (folder / "usage.log").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nothing_of_roots_goes_with_it(monkeypatch, tmp_path):
    monkeypatch.setattr(os, "environ", {"PATH": "/root/bin", "SECRET": "roots", "HOME": "/root", "LANG": "en_GB.UTF-8", "TERM": "xterm"})
    monkeypatch.chdir(tmp_path)
    card_owner().leave_roots_things(ME)
    assert os.environ == {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "SHELL": "/bin/sh", "HOME": ME.pw_dir, "USER": ME.pw_name, "LOGNAME": ME.pw_name,
                          "LANG": "en_GB.UTF-8", "TERM": "xterm"}
    assert os.getcwd() == "/"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_named_from_where_root_stands_is_found_after_it_has_moved(clock, folder, as_root, monkeypatch):
    write_state(folder)
    monkeypatch.chdir(folder.parent)
    assert card(clock, folder.name, "status") == 0
    assert as_root.done[4] == ("read", os.path.join(os.getcwd(), folder.name))
