"""Tier 2: card status and card wait, which only read."""
import pytest  # noqa: I001  (commit-green: for the marks)

from conftest import START, card_main, end, other_job, read_state, write_state


def ended(number, who="film", how="ended", code=0, started=START - 2460, at=START - 60):
    return {"id": number, "who": who, "command": ["make", "it now"], "exit": code, "how": how,
            "started": started, "ended": at}


def status(clock, folder):
    return card_main(clock, "--dir", str(folder), "status")


def test_status_of_an_idle_card(clock, folder, capsys):
    assert status(clock, folder) == 0
    assert capsys.readouterr().out == (
        "Reserved: no.\nRunning: nothing.\nWaiting: nothing.\nEnded lately: nothing.\n"
    )


def test_status_shows_the_reservation_the_running_job_the_queue_in_turn_order_and_endings(
        clock, folder, stand_in_process, capsys):
    jobs = [other_job(1, stand_in_process, who="voices", stoppable=True),
            other_job(2, stand_in_process, who="film", state="waiting", limit=7200),
            other_job(3, stand_in_process, who="film", state="waiting", limit=600)]
    write_state(folder, jobs, reservation={"who": "ana", "until": START + 600},
                ended=[ended(7, how="gone", code=None, started=None),
                       ended(8, how="stopped at limit", code=143), ended(9)],
                next_number=10)
    assert status(clock, folder) == 0
    assert capsys.readouterr().out == (
        "Reserved: for ana until 08:10Z.\n"
        "Running: job 1 (voices) since 07:59Z, limit 1h, can be stopped: make video\n"
        "Waiting, in turn order:\n"
        "  job 3 (film), limit 10m, cannot be stopped: make video\n"
        "  job 2 (film), limit 2h, cannot be stopped: make video\n"
        "Ended lately:\n"
        "  job 7 (film) gone at 07:59Z, its card process ended: make 'it now'\n"
        "  job 8 (film) stopped at its limit at 07:59Z after 40m: make 'it now'\n"
        "  job 9 (film) ended at 07:59Z with exit 0 after 40m: make 'it now'\n"
    )


def test_status_shows_only_the_last_ten_endings(clock, folder, capsys):
    write_state(folder, ended=[ended(number) for number in range(1, 13)], next_number=13)
    status(clock, folder)
    lines = capsys.readouterr().out.splitlines()
    assert [line.split()[1] for line in lines[4:]] == [str(number) for number in range(3, 13)]


def test_status_shows_a_reservation_that_has_run_out_as_none(clock, folder, capsys):
    write_state(folder, reservation={"who": "ana", "until": START})
    status(clock, folder)
    assert capsys.readouterr().out.startswith("Reserved: no.\n")


def test_status_leaves_out_a_gone_job_and_changes_nothing(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process)])
    end(stand_in_process)
    before = (folder / "state.json").read_text(encoding="utf-8")
    status(clock, folder)
    out = capsys.readouterr().out
    assert "Running: nothing.\n" in out
    assert "job 1 (film) gone at 08:00Z" in out
    assert (folder / "state.json").read_text(encoding="utf-8") == before


def test_wait_for_a_job_that_has_ended_says_how_at_once(clock, folder, capsys):
    write_state(folder, ended=[ended(4, code=3)], next_number=5)
    assert card_main(clock, "--dir", str(folder), "wait", "4") == 3
    assert capsys.readouterr().out == "job 4 (film) ended at 07:59Z with exit 3 after 40m: make 'it now'\n"
    assert clock.now() == START


def test_wait_returns_when_the_job_ends(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process)])

    def finish():
        state = read_state(folder)
        write_state(folder, ended=[ended(1, at=clock.now())], next_number=state["next"])

    clock.at(30, finish)
    assert card_main(clock, "--dir", str(folder), "wait", "1") == 0
    assert clock.now() == START + 30
    assert capsys.readouterr().out == "job 1 (film) ended at 08:00Z with exit 0 after 41m: make 'it now'\n"


def test_wait_for_a_job_whose_card_process_has_gone_says_so(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process)])
    clock.at(5, lambda: end(stand_in_process))
    assert card_main(clock, "--dir", str(folder), "wait", "1") == 127
    assert capsys.readouterr().out == (
        "job 1 (film) gone at 08:00Z, its card process ended: make video\n"
    )


def test_wait_for_no_such_job_is_its_own_error(clock, folder, capsys):
    write_state(folder, ended=[ended(4)], next_number=5)
    assert card_main(clock, "--dir", str(folder), "wait", "9") == 125
    assert capsys.readouterr().err == (
        "card: there is no job 9: card status lists the jobs waiting, running and ended lately.\n"
    )


def test_wait_refuses_a_job_that_is_not_a_number(clock, folder, capsys):
    assert card_main(clock, "--dir", str(folder), "wait", "first") == 2
    assert "invalid int value: 'first'" in capsys.readouterr().err


def test_status_names_a_job_that_could_not_start_or_was_stopped_with_card(clock, folder, capsys):
    write_state(folder, ended=[ended(1, how="could not start", code=None, started=None),
                               ended(2, how="card stopped", code=143)], next_number=3)
    status(clock, folder)
    assert capsys.readouterr().out.splitlines()[4:] == [
        "  job 1 (film) could not start at 07:59Z: make 'it now'",
        "  job 2 (film) stopped with card at 07:59Z after 40m: make 'it now'",
    ]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_as_json_gives_the_same_facts_for_programs(clock, folder, stand_in_process, capsys):
    import json
    running = other_job(1, stand_in_process, who="voices", stoppable=True)
    long_wait = other_job(2, stand_in_process, state="waiting", limit=7200)
    short_wait = other_job(3, stand_in_process, state="waiting", limit=600)
    write_state(folder, [running, long_wait, short_wait],
                reservation={"who": "ana", "until": START + 600},
                ended=[ended(number) for number in range(1, 13)], next_number=13)
    assert card_main(clock, "--dir", str(folder), "status", "--json") == 0
    assert json.loads(capsys.readouterr().out) == {
        "reservation": {"who": "ana", "until": START + 600},
        "running": dict(running, short=False),   # its limit, 1h, against card's own SHORT, 30m (Request 68)
        "waiting": [dict(short_wait, short=True), dict(long_wait, short=False)],
        "ended": [ended(number) for number in range(3, 13)],
        "reservations_waiting": [],
        "memory": None,
        "stop_after": None,
        "stop_over": None, "stop_line": None,
        "holds": [],
        "short": 1800,
    }


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_status_as_json_of_an_idle_card(clock, folder, capsys):
    import json
    card_main(clock, "--dir", str(folder), "status", "--json")
    assert json.loads(capsys.readouterr().out) == {
        "reservation": None, "running": None, "waiting": [], "ended": [],
        "reservations_waiting": [], "memory": None, "stop_after": None, "stop_over": None, "stop_line": None, "holds": [], "short": 1800}


def test_status_lists_a_job_that_never_started_and_every_ending_after_it(clock, folder, capsys):
    """film-director's request 07: a job taken off the queue before it started, when card itself was stopped, has no
    start time; status crashed on it and left out every ending after it."""
    never = ended(6, how="card stopped", code=None, started=None)
    no_key = {key: value for key, value in ended(7, how="stopped at limit", code=None).items() if key != "started"}
    write_state(folder, ended=[ended(5), never, no_key, ended(8)], next_number=9)
    assert status(clock, folder) == 0
    assert capsys.readouterr().out.endswith(
        "Ended lately:\n"
        "  job 5 (film) ended at 07:59Z with exit 0 after 40m: make 'it now'\n"
        "  job 6 (film) taken off at 07:59Z before it started, as card itself was stopped: make 'it now'\n"
        "  job 7 (film) stopped at its limit at 07:59Z, with no start time recorded: make 'it now'\n"
        "  job 8 (film) ended at 07:59Z with exit 0 after 40m: make 'it now'\n"
    )


def test_wait_for_a_job_that_never_started_says_so(clock, folder, capsys):
    write_state(folder, ended=[ended(6, how="card stopped", code=None, started=None)], next_number=7)
    card_main(clock, "--dir", str(folder), "wait", "6")
    assert capsys.readouterr().out == (
        "job 6 (film) taken off at 07:59Z before it started, as card itself was stopped: make 'it now'\n")
