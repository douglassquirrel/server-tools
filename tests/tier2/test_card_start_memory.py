"""Tier 2: before card starts a service a job uses, it checks the service's NEEDS against the card's free memory, as
card.conf's MEMORY command says it, and starts nothing into a card that is too full (Miao task 48; Settled 79;
PLAN.md, "card services: after job 766": job 766's model was started into a card a ComfyUI held, and died at once).

The service is invented: START writes its name in a log and puts a mark that HEALTH answers to. MEMORY is `cat` of a
file the test writes in nvidia-smi's form, "USED MiB, TOTAL MiB". The clock is fake: card's waits of 2 seconds take
no real time, and memory given back comes at a fake time with clock.at."""
import os
import shlex

import pytest
from conftest import START, write_state

from servertools import card, cardload

FULL = "96508 MiB, 97887 MiB\n"      # 1379 MiB free: 1.3G
ROOMY = "1000 MiB, 97887 MiB\n"


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


@pytest.fixture
def memory(tmp_path, folder):
    """card.conf's MEMORY reads this file; the test writes what it says."""
    path = tmp_path / "memory now"
    path.write_text(FULL, encoding="utf-8")
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"MEMORY=cat {shlex.quote(str(path))}\n")
    return path


def install(folder, marks, needs="86G"):
    """alpha, not answering, in a SERVICES folder named in card.conf."""
    q = shlex.quote
    mark, started = q(str(marks / "alpha.up")), q(str(marks / "started.log"))
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    text = (f"START=sh -c {q(f'echo alpha >> {started}; touch {mark}')}\nSTOP=rm -f {mark}\nHEALTH=test -e {mark}\n"
            f"MAINTAINER=model-manager-tools\n" + (f"NEEDS={needs}\n" if needs else ""))
    (path / "alpha.conf").write_text(text, encoding="utf-8")
    os.chmod(path / "alpha.conf", 0o644)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    write_state(folder)


def job():
    return {"id": 5, "who": "model-manager-tools", "uses": ["alpha"], "keeps": []}


def start_used(clock, folder):
    return cardload.start_used(card.Folder(str(folder)), job(), clock)


def started(marks):
    log = marks / "started.log"
    return log.read_text(encoding="utf-8").split() if log.exists() else []


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 48)")
def test_a_card_too_full_for_the_service_starts_nothing_and_refuses_the_job(clock, folder, marks, memory):
    install(folder, marks)
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder)
    assert (caught.value.code, caught.value.message) == (
        130, "card: job 5: alpha needs 86G and the card has 1.3G free: the job is not run.")
    assert started(marks) == []
    assert clock.now() == START + 30


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 48)")
def test_memory_given_back_within_the_grace_lets_the_service_start(clock, folder, marks, memory):
    install(folder, marks)
    clock.at(6, lambda: memory.write_text(ROOMY, encoding="utf-8"))
    assert start_used(clock, folder) == ["alpha"]
    assert started(marks) == ["alpha"]
    assert START + 6 <= clock.now() <= START + 8


def test_a_card_with_room_starts_the_service_at_once(clock, folder, marks, memory):
    memory.write_text(ROOMY, encoding="utf-8")
    install(folder, marks)
    assert start_used(clock, folder) == ["alpha"]
    assert started(marks) == ["alpha"]
    assert clock.now() == START


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 48)")
@pytest.mark.parametrize("needs", ["a lot", "86", "86 GB", "-5G"])
def test_a_needs_that_is_no_size_is_not_checked_and_said_so(clock, folder, marks, memory, needs, capsys):
    install(folder, marks, needs=needs)
    assert start_used(clock, folder) == ["alpha"]
    assert (f"card: job 5: alpha's NEEDS '{needs}' is not a size such as 86G, so the card's memory was not checked."
            in capsys.readouterr().err)


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 48)")
@pytest.mark.parametrize("said", ["", "no card here\n", "96508, 97887\n"])
def test_a_memory_that_cannot_be_read_is_not_checked_and_said_so(clock, folder, marks, memory, said, capsys):
    memory.write_text(said, encoding="utf-8")
    install(folder, marks)
    assert start_used(clock, folder) == ["alpha"]
    assert ("card: job 5: the card's memory could not be read from MEMORY, so alpha's NEEDS was not checked."
            in capsys.readouterr().err)


def test_with_no_memory_setting_nothing_is_checked(clock, folder, marks, capsys):
    install(folder, marks)
    assert start_used(clock, folder) == ["alpha"]
    assert "memory" not in capsys.readouterr().err


def test_with_no_needs_nothing_is_checked(clock, folder, marks, memory, capsys):
    install(folder, marks, needs=None)
    assert start_used(clock, folder) == ["alpha"]
    assert "memory" not in capsys.readouterr().err


def test_a_service_already_answering_is_not_started_and_not_checked(clock, folder, marks, memory, capsys):
    install(folder, marks)
    (marks / "alpha.up").touch()
    assert start_used(clock, folder) == []
    assert started(marks) == []
    assert "memory" not in capsys.readouterr().err


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 48)")
def test_a_needs_over_the_whole_card_is_refused_at_once_saying_so(clock, folder, marks, memory):
    memory.write_text(ROOMY, encoding="utf-8")   # 95.6G in all: 97887 MiB
    install(folder, marks, needs="96G")
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder)
    assert (caught.value.code, caught.value.message) == (
        130, "card: job 5: alpha needs 96G, more than the card's whole 95.6G: the job is not run.")
    assert started(marks) == []
    assert clock.now() == START
