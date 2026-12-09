"""Tier 2: reserve and release, and what a reservation does to the job running."""
import time

from conftest import START, STUBS, card_main, end, other_job, read_state, write_state


def reserve(clock, folder, *args):
    return card_main(clock, "--dir", str(folder), "reserve", *args)


def test_reserves_for_the_owner_by_default(clock, folder, capsys):
    assert reserve(clock, folder, "2h") == 0
    assert read_state(folder)["reservation"] == {"who": "ana", "until": START + 7200}
    assert capsys.readouterr().out == "card: reserved for ana until 10:00Z. Nothing is running.\n"


def test_reserves_for_another_name(clock, folder):
    assert reserve(clock, folder, "30m", "--who", "film") == 0
    assert read_state(folder)["reservation"] == {"who": "film", "until": START + 1800}


def test_says_a_running_job_that_cannot_be_stopped_is_waited_for(clock, folder, stand_in_process,
                                                                capsys):
    write_state(folder, [other_job(1, stand_in_process)])
    assert reserve(clock, folder, "2h") == 0
    assert capsys.readouterr().out == (
        "card: reserved for ana until 10:00Z. Job 1 (film) cannot be stopped: the reservation "
        "waits for it to end, by 08:59Z at the latest.\n"
    )


def test_says_a_running_stoppable_job_will_be_stopped_and_put_back(clock, folder, stand_in_process,
                                                                  capsys):
    write_state(folder, [other_job(1, stand_in_process, stoppable=True)])
    assert reserve(clock, folder, "2h") == 0
    assert capsys.readouterr().out == (
        "card: reserved for ana until 10:00Z. Job 1 (film) will be stopped and put back at the "
        "head of the queue.\n"
    )


def test_refuses_to_reserve_while_another_name_holds_the_card(clock, folder, capsys):
    write_state(folder, reservation={"who": "film", "until": START + 1800})
    assert reserve(clock, folder, "1h") == 121
    assert capsys.readouterr().err == (
        "card: the card is reserved for film until 08:30Z: it cannot be reserved for ana as well. "
        "Queue with --wait, or ask for it to be released.\n"
    )
    assert read_state(folder)["reservation"] == {"who": "film", "until": START + 1800}


def test_the_holder_reserving_again_replaces_the_reservation(clock, folder):
    write_state(folder, reservation={"who": "ana", "until": START + 1800})
    assert reserve(clock, folder, "10m") == 0
    assert read_state(folder)["reservation"] == {"who": "ana", "until": START + 600}


def test_a_dry_run_reservation_changes_nothing(clock, folder, capsys):
    assert reserve(clock, folder, "2h", "--dry-run") == 0
    assert capsys.readouterr().out == "card: would reserve for ana until 10:00Z. Nothing is running.\n"
    assert not (folder / "state.json").exists()


def test_refuses_a_reservation_with_a_bad_duration(clock, folder, capsys):
    assert reserve(clock, folder, "all day") == 2
    assert "is not a duration" in capsys.readouterr().err


def test_release_ends_the_reservation(clock, folder, capsys):
    write_state(folder, reservation={"who": "ana", "until": START + 1800})
    assert card_main(clock, "--dir", str(folder), "release") == 0
    assert read_state(folder)["reservation"] is None
    assert capsys.readouterr().out == "card: the reservation for ana is ended.\n"


def test_release_when_nothing_is_reserved_says_so(clock, folder, capsys):
    assert card_main(clock, "--dir", str(folder), "release") == 0
    assert capsys.readouterr().out == "card: the card is not reserved.\n"


def test_a_dry_run_release_changes_nothing(clock, folder, capsys):
    write_state(folder, reservation={"who": "ana", "until": START + 1800})
    assert card_main(clock, "--dir", str(folder), "release", "--dry-run") == 0
    assert capsys.readouterr().out == "card: would end the reservation for ana.\n"
    assert read_state(folder)["reservation"] == {"who": "ana", "until": START + 1800}


def test_a_stoppable_job_is_stopped_for_a_reservation_and_runs_again_after(clock, folder, tmp_path,
                                                                           monkeypatch, capsys):
    mark = tmp_path / "mark"
    monkeypatch.setenv("CARD_TEST_MARK", str(mark))

    def reserve_once_it_has_begun_then_wait_longer_for_the_quick_second_run():
        # A stand-in macOS has not run from this path before takes a moment to start; stopped
        # before it has written its mark, its second run would be a long one too.
        deadline = time.monotonic() + 20
        while not mark.exists():
            assert time.monotonic() < deadline, "the job did not begin within the time"
            time.sleep(0.01)
        reserve(clock, folder, "1m")
        clock.real_wait = 5

    clock.at(3, reserve_once_it_has_begun_then_wait_longer_for_the_quick_second_run)
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h",
                     "--stoppable", "--", str(STUBS / "long-first-time"))
    assert code == 0
    assert clock.now() >= START + 60
    err = [line for line in capsys.readouterr().err.splitlines() if line.startswith("card: job")]
    assert err[1:] == [
        f"card: job 1 starts: {STUBS / 'long-first-time'}",
        "card: job 1 is stopped for ana's reservation until 08:01Z; it will start again after it.",
        "card: job 1 waits: the card is reserved for ana until 08:01Z.",
        f"card: job 1 starts: {STUBS / 'long-first-time'}",
        "card: job 1 ended with exit 0 after 0s.",
    ]
    assert [(e["id"], e["how"]) for e in read_state(folder)["ended"]] == [(1, "ended")]


def test_a_job_not_marked_stoppable_runs_on_through_a_reservation(clock, folder, tmp_path,
                                                                  monkeypatch, capsys):
    monkeypatch.setenv("CARD_TEST_MARK", str(tmp_path / "mark"))
    clock.at(3, lambda: reserve(clock, folder, "1m"))
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "10s", "--",
                     str(STUBS / "long-first-time"))
    assert code == 122
    assert "is stopped for" not in capsys.readouterr().err


def test_the_holders_own_stoppable_job_is_not_stopped(clock, folder, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CARD_TEST_MARK", str(tmp_path / "mark"))
    clock.at(3, lambda: reserve(clock, folder, "1m", "--who", "film"))
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "10s",
                     "--stoppable", "--", str(STUBS / "long-first-time"))
    assert code == 122
    assert "is stopped for" not in capsys.readouterr().err


def test_a_reservation_takes_no_notice_of_a_gone_job(clock, folder, stand_in_process, capsys):
    write_state(folder, [other_job(1, stand_in_process)])
    end(stand_in_process)
    assert reserve(clock, folder, "2h") == 0
    assert capsys.readouterr().out.endswith("Nothing is running.\n")
