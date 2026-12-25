"""Tier 2: cleanroom asks card through a process of its own (finding 11 of the table of what runs as root; gardener's A5, C1 and C2 of 25 December 2026; PLAN.md, Settled 278a and 279).

card's folder is an account's. While cleanroom itself took that account's place for a moment, every process of the account could stop it (kill) or freeze it (SIGSTOP), with the drive open; and an account that kept card's lock
made it wait without end. So cleanroom stays root, and starts a process that is the account from its first instruction to its last, has a limit of time, and is ended when that is over. What it answers is an account's word: it is read
as data, and an answer that is none means that card cannot be asked.

Here the process is a real one, of the test user; what root gives it is looked at in the call that starts it."""
import contextlib
import fcntl
import json
import os
import signal
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from servertools import serverreadonly

QUEUE = "/data/work/card-queue"


@pytest.fixture
def apart():
    from servertools import cleanroomcard
    return cleanroomcard


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A machine with card's folder, and what may be written in it."""
    folder = tmp_path / QUEUE.lstrip("/")
    folder.mkdir(parents=True)
    monkeypatch.setattr(serverreadonly, "ROOT", tmp_path)
    monkeypatch.setenv("SECRET_OF_ROOTS", "s3cret")

    def write(name, text):
        (folder / name).write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
    write("card.conf", "OWNER=ana\n")
    return SimpleNamespace(folder=folder, write=write, read=lambda name: json.loads((folder / name).read_text(encoding="utf-8")))


def job(number, state="running", **more):
    return {"id": number, "who": "film", "state": state, "pid": os.getpid(), "command": ["true"], "limit": 60, "expect": None, "stoppable": False, "added": 1, "started": 2, "requeued": False, "name": None, **more}


def jobs(machine, *found):
    machine.write("state.json", {"next": 9, "jobs": list(found), "reservation": None, "ended": []})


def service(machine, name, stop):
    """A service of card's whose STOP is a script with these lines."""
    folder = machine.folder.parent / "services"
    folder.mkdir(exist_ok=True)
    script = folder / f"{name}.sh"
    script.write_text(f"#!/bin/sh\n{stop}\n", encoding="utf-8")
    script.chmod(0o700)
    (folder / f"{name}.conf").write_text(f"START=true\nSTOP={script}\nHEALTH=true\nMAINTAINER=us\n", encoding="utf-8")
    (folder / f"{name}.conf").chmod(0o600)
    machine.write("card.conf", f"OWNER=ana\nSERVICES={folder}\n")


# What card is asked, and what it answers

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_jobs_come_from_a_process_of_its_own(machine, apart):
    jobs(machine, job(7), job(8, "waiting", name="tip"))
    assert apart.jobs_of(QUEUE) == [{"id": 7, "who": "film", "state": "running", "name": None}, {"id": 8, "who": "film", "state": "waiting", "name": "tip"}]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_card_is_reserved_and_released(machine, apart):
    assert apart.reserve(QUEUE, "24h") is True and machine.read("state.json")["reservation"] is not None
    assert apart.release(QUEUE) is True and machine.read("state.json")["reservation"] is None


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_is_asked_to_stop(machine, apart):
    jobs(machine, job(7), job(8, "waiting"))
    apart.ask_stop(QUEUE, 7)
    apart.ask_stop(QUEUE, 8)
    [left] = machine.read("state.json")["jobs"]
    assert (left["id"], left["stop"]) == (7, True)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_notes_that_cannot_be_written_are_told_in_words(machine, apart):
    (machine.folder / "state.json.new").mkdir()
    with pytest.raises(apart.Unwritten, match="^Is a directory$"):
        apart.reserve(QUEUE, "24h")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_whether_the_lock_is_free(machine, apart):
    assert apart.lock_is_free(QUEUE)
    with open(machine.folder / "lock", "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        assert not apart.lock_is_free(QUEUE)
    assert apart.lock_is_free(QUEUE)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_card_conf_is_read_with_its_rights(machine, apart):
    (machine.folder / "card.conf").write_bytes(b"OWNER=\xff\n")
    (machine.folder / "card.conf").chmod(0o640)
    assert apart.conf_of(QUEUE) == (b"OWNER=\xff\n", 0o640)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("what", ["a link", "a pipe", "a folder"])
def test_a_card_conf_that_is_no_plain_file_is_not_read(machine, apart, tmp_path, what):
    conf = machine.folder / "card.conf"
    conf.unlink()
    if what == "a link":
        conf.symlink_to(tmp_path / "elsewhere")
    elif what == "a pipe":
        os.mkfifo(conf)
    else:
        conf.mkdir()
    with pytest.raises(serverreadonly.Failed, match="it is not a plain file"):
        apart.conf_of(QUEUE)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_state_that_is_not_cards_is_told_with_the_machines_own_path(machine, apart):
    machine.write("state.json", "7")
    with pytest.raises(serverreadonly.Failed, match=f"^{QUEUE}/state.json cannot be read: move it aside") as told:
        apart.jobs_of(QUEUE)
    assert not isinstance(told.value, apart.CardUnusable)


# A state of the wrong kinds inside: not known is not "none", and no fault of cleanroom's own

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("wrong", [{"jobs": [job(7, pid="x")]}, {"jobs": [job("7")]}, {"jobs": [job(7, who=3)]}, {"jobs": [job(7, state="gone")]}, {"jobs": [], "stop_after": 3}])
def test_a_state_with_the_wrong_kinds_in_it_means_that_card_cannot_be_asked(machine, apart, wrong):
    machine.write("state.json", {"next": 9, "reservation": None, "ended": [], **wrong})
    with pytest.raises(apart.CardUnusable, match="^card cannot be asked"):
        apart.jobs_of(QUEUE)


# The services

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_services_are_stopped_and_named_as_they_stop(machine, apart):
    service(machine, "talk", "true")
    service(machine, "voice", "true")
    stopped = []
    apart.stop_services(QUEUE, stopped)
    assert stopped == ["talk", "voice"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_nothing_of_roots_environment_goes_to_a_program_of_the_accounts(machine, apart, tmp_path):
    service(machine, "talk", f"env > {tmp_path}/env; pwd > {tmp_path}/pwd; umask > {tmp_path}/umask")
    apart.stop_services(QUEUE, [])
    found = (tmp_path / "env").read_text(encoding="utf-8")
    assert "SECRET_OF_ROOTS" not in found and "\nPATH=/usr/local/sbin:" in f"\n{found}"
    assert (tmp_path / "pwd").read_text(encoding="utf-8") == "/\n" and int((tmp_path / "umask").read_text(encoding="utf-8"), 8) == 0o022


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_service_that_cannot_be_stopped_is_told_and_those_before_it_are_known(machine, apart):
    service(machine, "talk", "true")
    service(machine, "voice", "exit 4")
    stopped = []
    with pytest.raises(serverreadonly.Failed, match=r"^voice's STOP failed \(exit 4\)$"):
        apart.stop_services(QUEUE, stopped)
    assert stopped == ["talk"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_service_that_card_has_loaded_and_cannot_stop_is_told(machine, apart):
    service(machine, "talk", "true")
    machine.write("state.json", {"next": 9, "jobs": [], "reservation": None, "ended": [], "loaded": {"odd": {"since": 1}}})
    with pytest.raises(apart.ServicesLeft, match="^card has odd loaded, and cannot stop it: there is no odd.conf$"):
        apart.stop_services(QUEUE, [])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_services_folder_that_is_not_there_is_told(machine, apart):
    machine.write("card.conf", "OWNER=ana\nSERVICES=/nowhere/services\n")
    with pytest.raises(apart.ServicesUnlistable):
        apart.stop_services(QUEUE, [])


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_after_a_stop_by_hand_it_is_known_which_services_were_stopped_and_nothing_is_left_running(machine, apart, tmp_path):
    service(machine, "talk", "true")
    service(machine, "voice", f"touch {tmp_path}/begun; exec sleep 20")
    stopped, began = [], time.monotonic()

    def by_hand():
        while not (tmp_path / "begun").exists() and time.monotonic() < began + 15:
            time.sleep(0.02)
        os.kill(os.getpid(), signal.SIGINT)
    hand = threading.Thread(target=by_hand)
    hand.start()
    with pytest.raises(KeyboardInterrupt):
        apart.stop_services(QUEUE, stopped)
    hand.join()
    assert stopped == ["talk"] and time.monotonic() < began + 15


# The time that it has

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_account_that_keeps_cards_lock_holds_nobody_for_ever(machine, apart, monkeypatch):
    """gardener's A5: it takes the lock between the look at it and the asking."""
    monkeypatch.setattr(apart, "ANSWERS_WITHIN", 1.5)
    with open(machine.folder / "lock", "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(apart.CardUnusable, match="^card cannot be asked: it gave no answer within 1.5 seconds, and was ended$"):
            apart.release(QUEUE)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_each_sign_of_life_gives_the_services_their_time_again(machine, apart, monkeypatch):
    monkeypatch.setattr(apart, "SERVICES_WITHIN", 2)
    monkeypatch.setattr(apart, "START", "import time\nfor n in range(4): time.sleep(0.7); print('{\"stopped\": \"s%d\"}' % n, flush=True)\nprint('{\"done\": null}')")
    stopped = []
    apart.stop_services(QUEUE, stopped)
    assert stopped == ["s0", "s1", "s2", "s3"]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_signs_of_life_for_ever_are_no_answer_either(machine, apart, monkeypatch):
    monkeypatch.setattr(apart, "AT_MOST", 1)
    monkeypatch.setattr(apart, "START", "import time\nwhile True: time.sleep(0.1); print('{\"at\": \"s\"}', flush=True)")
    with pytest.raises(apart.CardUnusable, match="no answer within 1 seconds"):
        apart.stop_services(QUEUE, [])


# Whatever it answers

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("answers", [
    "", "print('words')", "print('[]')", "print('{}')", "print('{\"done\": 3}')", "print('{\"done\": [{\"id\": true, \"who\": \"a\", \"state\": \"running\", \"name\": null}]}')",
    "print('{\"told\": 3}')", "print('{\"told\": [\"nothing known\", \"words\"]}')", "print('{\"done\": []}'); raise SystemExit(3)", "import os; os.kill(os.getpid(), 9)", "raise ValueError('x')",
    "import sys; sys.stdout.buffer.write(b'\\xff\\xfe\\n')", "print('[' * 100000)", "while True: print('x' * 65536)"])
def test_an_answer_that_is_none_means_that_card_cannot_be_asked(machine, apart, monkeypatch, answers):
    monkeypatch.setattr(apart, "START", answers)
    with pytest.raises(apart.CardUnusable, match="^card cannot be asked: "):
        apart.jobs_of(QUEUE)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_words_of_an_account_write_nothing_else_on_the_screen(machine, apart, monkeypatch):
    monkeypatch.setattr(apart, "START", "import json; print(json.dumps({'told': ['fault', 'a\\x1b[2Jb\\nc\\u202ed' + 'e' * 5000]}))")
    with pytest.raises(serverreadonly.Failed) as told:
        apart.jobs_of(QUEUE)
    assert str(told.value).startswith("a?[2Jb?c?d") and len(str(told.value)) <= 1000


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_name_that_an_account_gave_a_job_writes_nothing_else_on_the_screen(machine, apart):
    jobs(machine, job(7, name="a\x1b]0;b\x07"))
    [found] = apart.jobs_of(QUEUE)
    assert found["name"] == "a?]0;b?"


# Whom it is

@pytest.fixture
def started(machine, apart, monkeypatch):
    """As root, with card's folder another's: how the process is started. It is the account's from its first instruction: what root's own process says or does is nothing that the account can stop."""
    found = SimpleNamespace(calls=[], owner=1001, changeable=None)
    real = subprocess.Popen

    def popen(argv, **how):
        found.calls.append((argv, how))
        return real(argv, **{key: value for key, value in how.items() if key not in ("user", "group", "extra_groups")})
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(apart.subprocess, "Popen", popen)
    monkeypatch.setattr(apart, "owner_of", lambda _folder: found.owner)
    monkeypatch.setattr(apart.cardowner.pwd, "getpwuid", lambda uid: SimpleNamespace(pw_name="miao", pw_uid=uid, pw_gid=1002, pw_dir="/home/miao"))
    monkeypatch.setattr(os, "getgrouplist", lambda name, gid: [gid, 44])
    monkeypatch.setattr(apart.cardowner, "not_roots", lambda _paths: found.changeable)
    for name in ("setuid", "seteuid", "setresuid", "setgid", "setresgid", "setgroups"):
        monkeypatch.setattr(os, name, lambda *_args, name=name: pytest.fail(f"cleanroom itself called {name}"), raising=False)
    return found


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_root_starts_it_as_the_account_with_its_groups_and_in_a_session_of_its_own(started, apart):
    apart.jobs_of(QUEUE)
    [(argv, how)] = started.calls
    assert (how["user"], how["group"], how["extra_groups"]) == (1001, 1002, [1002, 44])
    assert how["start_new_session"] is True and how["cwd"] == "/" and how["umask"] == 0o022 and how["stdin"] == subprocess.DEVNULL
    assert (how["env"]["HOME"], how["env"]["USER"], how["env"]["LOGNAME"]) == ("/home/miao", "miao", "miao") and "SECRET_OF_ROOTS" not in how["env"]
    assert argv[1] == "-I"                                       # nothing of the account's is imported from where it stands, or from its home


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_queue_of_roots_alone_is_asked_as_root(started, apart):
    started.owner = 0
    with contextlib.suppress(serverreadonly.Failed):            # the process itself is the test user, whose queue it is not
        apart.jobs_of(QUEUE)
    [(_, how)] = started.calls
    assert "user" not in how and how["start_new_session"] is True


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_queue_of_roots_that_another_could_change_is_not_asked(started, apart):
    started.owner, started.changeable = 0, f"{QUEUE}: root miao drwxrwxr-x"
    with pytest.raises(apart.CardUnusable, match="another account could change it"):
        apart.jobs_of(QUEUE)
    assert started.calls == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_queue_whose_owner_cannot_be_told_is_not_asked_as_root(started, apart, monkeypatch):
    """as_owner went on as root there."""
    def gone(_folder):
        raise OSError(5, "Input/output error")
    monkeypatch.setattr(apart, "owner_of", gone)
    with pytest.raises(apart.CardUnusable, match=f"^card cannot be asked: whose {QUEUE} is cannot be told \\(Input/output error\\)$"):
        apart.jobs_of(QUEUE)
    assert started.calls == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_account_that_the_machine_does_not_know_is_not_asked_as_root(started, apart, monkeypatch):
    def unknown(uid):
        raise KeyError(uid)
    monkeypatch.setattr(apart.cardowner.pwd, "getpwuid", unknown)
    with pytest.raises(apart.CardUnusable, match="belongs to user 1001, whom this machine does not know"):
        apart.jobs_of(QUEUE)
    assert started.calls == []


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_process_that_cannot_be_started_is_told(started, apart, monkeypatch):
    def refused(*_args, **_how):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(apart.subprocess, "Popen", refused)
    with pytest.raises(apart.CardUnusable, match="^card cannot be asked: no process of miao's could be started \\(Operation not permitted\\)$"):
        apart.jobs_of(QUEUE)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_cleanroom_has_no_way_left_to_take_an_accounts_place():
    from servertools import cleanroomsteps
    assert not hasattr(cleanroomsteps, "as_owner")
