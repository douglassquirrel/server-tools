"""Tier 2: card refuses a job when WORK_DISK in card.conf names a folder that is not a disk of its own (qiang's Request 19, part 1; PLAN.md
open question 114). Without that line nothing changes (virtual Miao). A job already waiting is kept; nothing is started."""
import pytest
from conftest import STUBS, card_main, other_job, read_state, write_state

from servertools import cardstate

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
REFUSED = ("card: the job is not run: /data/work is not a disk of its own, so anything written there would be lost at the next restart: "
           "restart the machine so that its disk is mounted, or tell qiang. Nothing was started.\n")


@pytest.fixture
def disk(monkeypatch):
    """Whether the work disk is mounted, to be changed by the test."""
    found = {"mounted": True, "asked": []}

    def mounted(place, path=None):
        found["asked"].append(place)
        return found["mounted"]
    monkeypatch.setattr(cardstate, "work_disk_mounted", mounted, raising=False)
    return found


def with_setting(folder, line="WORK_DISK=/data/work"):
    with open(folder / "card.conf", "a", encoding="utf-8") as conf:
        conf.write(line + "\n")


def run(clock, folder, *more):
    return card_main(clock, "--dir", str(folder), "run", "--name", "a job", "--who", "ana", "--limit", "1m", *more,
                     "--", str(STUBS / "record-args"), "ran")


@WAITING
def test_a_job_is_refused_when_the_work_disk_is_not_mounted(clock, folder, disk, record, capsys):
    with_setting(folder)
    disk["mounted"] = False
    assert run(clock, folder) == 130
    assert capsys.readouterr().err == REFUSED
    assert not record.exists()
    assert read_state(folder)["jobs"] == []


@WAITING
def test_a_job_runs_when_the_work_disk_is_mounted(clock, folder, disk, record):
    with_setting(folder)
    assert run(clock, folder) == 0
    assert record.exists()
    assert disk["asked"] == ["/data/work"]


def test_without_the_setting_nothing_is_checked(clock, folder, disk, record):
    disk["mounted"] = False
    assert run(clock, folder) == 0
    assert record.exists()
    assert disk["asked"] == []


@WAITING
def test_the_folder_named_is_the_one_asked_after_and_named_in_the_message(clock, folder, disk, record, capsys):
    with_setting(folder, "WORK_DISK=/srv/scratch")
    disk["mounted"] = False
    assert run(clock, folder) == 130
    assert disk["asked"] == ["/srv/scratch"]
    assert capsys.readouterr().err == REFUSED.replace("/data/work", "/srv/scratch")


@WAITING
def test_a_refusal_with_no_wait_is_the_same_refusal(clock, folder, disk, record, capsys):
    with_setting(folder)
    disk["mounted"] = False
    assert run(clock, folder, "--no-wait") == 130
    assert capsys.readouterr().err == REFUSED


@WAITING
def test_a_job_already_waiting_is_kept_where_it_was(clock, folder, disk, record, stand_in_process):
    with_setting(folder)
    waiting = other_job(1, stand_in_process, state="waiting")
    write_state(folder, jobs=[waiting])
    disk["mounted"] = False
    assert run(clock, folder) == 130
    state = read_state(folder)
    assert [job["id"] for job in state["jobs"]] == [1]
    assert state["jobs"][0]["state"] == "waiting"
    assert state["next"] == 2


@WAITING
def test_the_next_job_runs_once_the_disk_is_back(clock, folder, disk, record):
    with_setting(folder)
    disk["mounted"] = False
    assert run(clock, folder) == 130
    disk["mounted"] = True
    assert run(clock, folder) == 0
    assert record.exists()
