"""Tier 2: card keeps the boot's id with each job and each reservation waiting (Settled 143 (3); open question 55; PLAN.md "card: the boot's id"):
after a restart every job is gone, but another process may have its number, and must not keep it on the queue. A record with no boot id, from an
older card or a machine that has none, is judged by its process alone, as before."""
import os

import pytest
from conftest import START, card_main, other_job, read_state, write_state

from servertools import cardstate

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")

THIS, BEFORE = "11111111-2222-3333-4444-555555555555", "99999999-8888-7777-6666-555555555555"


@pytest.fixture
def boot(monkeypatch):
    """This boot's id, to be changed by the test."""
    found = {"id": THIS}
    monkeypatch.setattr(cardstate, "boot_id", lambda path=None: found["id"])
    return found


def look(clock, folder):
    """Any change to card's state clears what is gone."""
    assert card_main(clock, "--dir", str(folder), "run", "--name", "a look", "--who", "ana", "--limit", "1m", "--", "/usr/bin/true") == 0
    return read_state(folder)


def queued(process, **more):
    return {"who": "voices", "duration": 600, "pid": process.pid, "added": START - 10, **more}


def write_queue(folder, *entries):
    write_state(folder, reservation={"who": "ana", "until": START + 7200})
    state = read_state(folder)
    state["reserve_queue"] = list(entries)
    cardstate.Folder(folder)._write_state(state)


def test_the_boot_id_is_read_as_one_word(tmp_path):
    path = tmp_path / "boot_id"
    path.write_text(f"{THIS}\n", encoding="utf-8")
    assert cardstate.boot_id(path) == THIS


@pytest.mark.parametrize("text", [None, "", "\n"])
def test_a_machine_that_has_none_is_none(tmp_path, text):
    path = tmp_path / "boot_id"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    assert cardstate.boot_id(path) is None


def test_a_job_keeps_the_boot_it_was_queued_in(clock, folder, boot, tmp_path, monkeypatch):
    seen = []
    real = cardstate.record_end
    monkeypatch.setattr("servertools.cardjobs.record_end", lambda state, job, *rest: (seen.append(state["jobs"][0].get("boot")),
                                                                                     real(state, job, *rest)))
    look(clock, folder)
    assert seen == [THIS]


def test_a_waiting_reservation_keeps_the_boot_it_was_queued_in(clock, folder, boot):
    write_state(folder, reservation={"who": "ana", "until": START + 60})
    seen = []
    clock.at(5, lambda: seen.extend(read_state(folder)["reserve_queue"]))
    assert card_main(clock, "--dir", str(folder), "reserve", "10m", "--who", "film", "--wait") == 0
    assert [(entry["who"], entry["pid"], entry["boot"]) for entry in seen] == [("film", os.getpid(), THIS)]


@pytest.mark.parametrize("state", ["running", "waiting"])
def test_a_job_of_another_boot_is_gone_though_its_number_lives(clock, folder, boot, stand_in_process, state):
    write_state(folder, [{**other_job(1, stand_in_process, state=state), "boot": BEFORE}])
    after = look(clock, folder)
    assert ([job["id"] for job in after["jobs"]], [(end["id"], end["how"]) for end in after["ended"]]) == ([], [(1, "gone"), (2, "ended")])


def test_a_waiting_reservation_of_another_boot_is_taken_off(clock, folder, boot, stand_in_process):
    write_queue(folder, queued(stand_in_process, boot=BEFORE))
    assert look(clock, folder)["reserve_queue"] == []


def still_there(clock, folder, process, **more):
    """Whether a waiting job and a waiting reservation with these fields stay on the queue."""
    write_queue(folder, queued(process, **more))
    state = read_state(folder)
    state["jobs"], state["next"] = [{**other_job(1, process, state="waiting"), **more}], 2
    cardstate.Folder(folder)._write_state(state)
    after = look(clock, folder)
    return [job["id"] for job in after["jobs"]] == [1] and len(after["reserve_queue"]) == 1


def test_one_of_this_boot_stays(clock, folder, boot, stand_in_process):
    assert still_there(clock, folder, stand_in_process, boot=THIS)


def test_an_older_card_s_record_is_judged_by_its_process_alone(clock, folder, boot, stand_in_process):
    """A job still running under the older card while the new one is installed must not be dropped."""
    assert (still_there(clock, folder, stand_in_process), cardstate.boot_id()) == (True, THIS)


def test_a_record_with_no_boot_id_in_it_is_judged_by_its_process_alone(clock, folder, boot, stand_in_process):
    assert (still_there(clock, folder, stand_in_process, boot=None), cardstate.boot_id()) == (True, THIS)


def test_where_the_boot_is_not_known_now_nothing_is_dropped_for_it(clock, folder, boot, stand_in_process):
    boot["id"] = None
    assert still_there(clock, folder, stand_in_process, boot=BEFORE)


def test_a_job_s_end_does_not_keep_the_boot(clock, folder, boot):
    assert "boot" not in look(clock, folder)["ended"][0]
