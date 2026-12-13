"""Tier 2: before card starts a service a job uses, it also adds up the NEEDS of the services loaded and the new one's,
against the card's whole memory (MEMORY's total), and refuses the job when they pass it, however much is free at that
moment (Miao task 78b; Request 04 from model-manager-tools, Settled 116; PLAN.md "card: the NEEDS of the loaded
services"). The services are invented, as in test_card_start_memory.py: START writes the name in a log and puts a mark
that HEALTH answers to; MEMORY is `cat` of a file the test writes. The clock is fake."""
import os
import shlex

import pytest
from conftest import START, write_state

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import card, cardload

ROOMY = "1000 MiB, 97887 MiB\n"      # 95.6G in all, nearly all of it free


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


@pytest.fixture
def memory(tmp_path, folder):
    path = tmp_path / "memory now"
    path.write_text(ROOMY, encoding="utf-8")
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"MEMORY=cat {shlex.quote(str(path))}\n")
    return path


def install(folder, marks, needs):
    """One service for each NAME: NEEDS in needs (a NEEDS of None writes no line), none answering yet."""
    q = shlex.quote
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    started = q(str(marks / "started.log"))
    for name, size in needs.items():
        mark = q(str(marks / f"{name}.up"))
        text = (f"START=sh -c {q(f'echo {name} >> {started}; touch {mark}')}\nSTOP=rm -f {mark}\nHEALTH=test -e {mark}\n"
                f"MAINTAINER=model-manager-tools\n" + (f"NEEDS={size}\n" if size else ""))
        (path / f"{name}.conf").write_text(text, encoding="utf-8")
        os.chmod(path / f"{name}.conf", 0o644)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    write_state(folder)


def loaded(marks, *names):
    """These services answer their HEALTH: loaded, as card counts it."""
    for name in names:
        (marks / f"{name}.up").write_text("", encoding="utf-8")


def start_used(clock, folder, uses, keeps=()):
    job = {"id": 5, "who": "model-manager-tools", "uses": list(uses), "keeps": list(keeps)}
    return cardload.start_used(card.Folder(str(folder)), job, clock)


def started(marks):
    log = marks / "started.log"
    return log.read_text(encoding="utf-8").split() if log.exists() else []


def test_a_service_whose_needs_with_a_loaded_ones_pass_the_card_is_refused_at_once(clock, folder, marks, memory):
    install(folder, marks, {"alpha": "38G", "beta": "58G"})
    loaded(marks, "alpha")
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["beta"], keeps=["alpha"])
    assert (caught.value.code, caught.value.message) == (
        130, ("card: job 5: beta needs 58G, and the services loaded need alpha (38G): together 96.0G, more than the "
              "card's whole 95.6G: the job is not run."))
    assert started(marks) == []
    assert clock.now() == START


def test_two_whose_needs_fit_together_start(clock, folder, marks, memory):
    install(folder, marks, {"alpha": "37G", "beta": "58G"})
    loaded(marks, "alpha")
    assert start_used(clock, folder, ["beta"], keeps=["alpha"]) == ["beta"]
    assert started(marks) == ["beta"]


def test_a_job_using_both_starts_the_first_and_refuses_at_the_second(clock, folder, marks, memory):
    install(folder, marks, {"alpha": "38G", "beta": "58G"})
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["alpha", "beta"])
    assert caught.value.message == (
        "card: job 5: beta needs 58G, and the services loaded need alpha (38G): together 96.0G, more than the card's "
        "whole 95.6G: the job is not run.")
    assert started(marks) == ["alpha"]


def test_every_loaded_service_is_named_in_name_order(clock, folder, marks, memory):
    install(folder, marks, {"gamma": "4G", "beta": "56G", "alpha": "38G"})
    loaded(marks, "beta", "alpha")
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["gamma"], keeps=["alpha", "beta"])
    assert caught.value.message == (
        "card: job 5: gamma needs 4G, and the services loaded need alpha (38G), beta (56G): together 98.0G, more than "
        "the card's whole 95.6G: the job is not run.")


def test_a_loaded_service_with_no_needs_counts_as_nothing(clock, folder, marks, memory):
    install(folder, marks, {"alpha": None, "beta": "90G"})
    loaded(marks, "alpha")
    assert start_used(clock, folder, ["beta"], keeps=["alpha"]) == ["beta"]


def test_a_service_not_loaded_is_not_counted(clock, folder, marks, memory):
    install(folder, marks, {"alpha": "60G", "beta": "58G"})
    assert start_used(clock, folder, ["beta"]) == ["beta"]


def test_with_memory_unreadable_the_sum_is_not_checked(clock, folder, marks, memory, capsys):
    memory.write_text("not a size\n", encoding="utf-8")
    install(folder, marks, {"alpha": "38G", "beta": "58G"})
    loaded(marks, "alpha")
    assert start_used(clock, folder, ["beta"], keeps=["alpha"]) == ["beta"]
    assert "could not be read from MEMORY" in capsys.readouterr().err


def test_with_no_memory_setting_nothing_is_summed(clock, folder, marks):
    install(folder, marks, {"alpha": "38G", "beta": "58G"})
    loaded(marks, "alpha")
    assert start_used(clock, folder, ["beta"], keeps=["alpha"]) == ["beta"]
