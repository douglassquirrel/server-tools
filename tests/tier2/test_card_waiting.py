"""Tier 2: card run waits its turn behind other card processes' jobs and reservations."""
from conftest import START, STUBS, card_main, end, other_job, read_state, write_state

RECORD = str(STUBS / "record-args")


def run_film(clock, folder, *extra):
    return card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h", *extra,
                     "--", RECORD)


def test_waits_while_another_job_runs_and_starts_when_its_process_has_gone(
        clock, folder, record, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process, who="voices")])
    clock.at(3, lambda: end(stand_in_process))
    assert run_film(clock, folder) == 0
    assert record.exists()
    err = capsys.readouterr().err.splitlines()
    assert err[2] == "card: job 2 waits: job 1 (voices) is running, since 07:59Z."
    assert err[3] == f"card: job 2 starts: {RECORD}"
    assert [(e["id"], e["how"]) for e in read_state(folder)["ended"]] == [(1, "gone"), (2, "ended")]


def test_says_why_it_waits_once_not_at_every_look(clock, folder, record, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process)])
    clock.at(10, lambda: end(stand_in_process))
    run_film(clock, folder)
    assert sum("waits" in line for line in capsys.readouterr().err.splitlines()) == 1


def test_waits_behind_a_job_that_goes_first(clock, folder, record, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process, who="ana", state="waiting")])
    clock.at(2, lambda: end(stand_in_process))
    assert run_film(clock, folder) == 0
    assert "card: job 2 waits: 1 job goes first." in capsys.readouterr().err.splitlines()


def test_waits_while_the_card_is_reserved_for_another_and_starts_when_it_runs_out(
        clock, folder, record, capsys):
    write_state(folder, reservation={"who": "ana", "until": START + 3600})
    assert run_film(clock, folder) == 0
    assert clock.now() >= START + 3600
    assert "card: job 1 waits: the card is reserved for ana until 09:00Z." in (
        capsys.readouterr().err.splitlines())


def test_the_reservations_holder_starts_at_once(clock, folder, record):
    write_state(folder, reservation={"who": "film", "until": START + 3600})
    clock.real_wait = 5  # a quick command: give it time to end, so the fake clock does not move
    assert run_film(clock, folder) == 0
    assert clock.now() == START


def test_no_wait_refuses_at_once_and_leaves_nothing_queued(clock, folder, record, stand_in_process,
                                                           capsys):
    write_state(folder, [other_job(1, stand_in_process)])
    assert run_film(clock, folder, "--no-wait") == 121
    assert capsys.readouterr().err == (
        "card: job 2 cannot start now: job 1 (film) is running, since 07:59Z. It was not queued.\n"
    )
    assert [job["id"] for job in read_state(folder)["jobs"]] == [1]
    assert not record.exists()


def test_no_wait_says_until_when_the_card_is_reserved(clock, folder, record, capsys):
    write_state(folder, reservation={"who": "ana", "until": START + 5400})
    assert run_film(clock, folder, "--no-wait") == 121
    assert capsys.readouterr().err == (
        "card: job 1 cannot start now: the card is reserved for ana until 09:30Z. "
        "It was not queued.\n"
    )


def test_no_wait_runs_at_once_when_the_card_is_free(clock, folder, record):
    assert run_film(clock, folder, "--no-wait") == 0
    assert record.exists()
