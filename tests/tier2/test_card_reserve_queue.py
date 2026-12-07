"""Tier 2: card reserve --wait queues a reservation for the next turn (Settled 20)."""
import os
import signal

from conftest import START, card_main, end, read_state, write_state


def reserve(clock, folder, *args):
    return card_main(clock, "--dir", str(folder), "reserve", *args)


def queued(who, process, duration=3600):
    """A reservation of another card process waiting in the queue; `process` stands in for it."""
    return {"who": who, "duration": duration, "pid": process.pid, "added": START - 10}


def write_queue(folder, reservation, queue):
    write_state(folder, reservation=reservation)
    state = read_state(folder)
    state["reserve_queue"] = queue
    (folder / "state.json").write_text(__import__("json").dumps(state), encoding="utf-8")


def test_waits_for_the_reservation_to_run_out_then_takes_the_card(clock, folder, capsys):
    write_state(folder, reservation={"who": "ana", "until": START + 1800})
    assert reserve(clock, folder, "1h", "--who", "film", "--wait") == 0
    assert clock.now() == START + 1800
    assert read_state(folder)["reservation"]["who"] == "film"
    assert read_state(folder)["reservation"]["until"] == START + 1800 + 3600
    assert read_state(folder)["reserve_queue"] == []
    out, err = capsys.readouterr()
    assert err == "card: film waits for the card: it is reserved for ana until 08:30Z.\n"
    assert out == "card: reserved for film until 09:30Z. Nothing is running.\n"


def test_takes_the_card_as_soon_as_the_holder_releases_it(clock, folder):
    write_state(folder, reservation={"who": "ana", "until": START + 7200})
    clock.at(120, lambda: card_main(clock, "--dir", str(folder), "release"))
    assert reserve(clock, folder, "1h", "--who", "film", "--wait") == 0
    assert clock.now() == START + 120


def test_waits_behind_a_reservation_queued_first(clock, folder, stand_in_process, capsys):
    write_queue(folder, {"who": "ana", "until": START + 60}, [queued("voices", stand_in_process)])
    clock.at(300, lambda: end(stand_in_process))
    assert reserve(clock, folder, "1h", "--who", "film", "--wait") == 0
    assert clock.now() == START + 300
    assert capsys.readouterr().err.splitlines() == [
        "card: film waits for the card: it is reserved for ana until 08:01Z.",
        "card: film waits for the card: 1 reservation waits ahead.",
    ]


def test_the_owners_reservation_goes_to_the_head_of_the_queue(clock, folder, stand_in_process):
    write_queue(folder, {"who": "voices", "until": START + 60}, [queued("film", stand_in_process)])
    assert reserve(clock, folder, "1h", "--wait") == 0
    assert clock.now() == START + 60
    assert read_state(folder)["reservation"]["who"] == "ana"
    assert [entry["who"] for entry in read_state(folder)["reserve_queue"]] == ["film"]


def test_without_wait_a_free_card_with_a_queue_is_refused_saying_so(clock, folder,
                                                                    stand_in_process, capsys):
    write_queue(folder, None, [queued("voices", stand_in_process)])
    assert reserve(clock, folder, "1h", "--who", "film") == 121
    assert capsys.readouterr().err == (
        "card: 1 reservation waits ahead: it cannot be reserved for film as well. Queue with "
        "--wait, or ask for it to be released.\n")


def test_a_queued_reservation_whose_process_has_gone_is_taken_off(clock, folder, stand_in_process):
    write_queue(folder, None, [queued("voices", stand_in_process)])
    end(stand_in_process)
    assert reserve(clock, folder, "1h", "--who", "film") == 0
    assert read_state(folder)["reserve_queue"] == []


def test_stopping_card_while_it_waits_takes_it_out_of_the_queue(clock, folder, capsys):
    write_state(folder, reservation={"who": "ana", "until": START + 7200})
    clock.at(120, lambda: os.kill(os.getpid(), signal.SIGTERM))
    assert reserve(clock, folder, "1h", "--who", "film", "--wait") == 124
    assert read_state(folder)["reserve_queue"] == []
    assert capsys.readouterr().err.splitlines()[-1] == (
        "card: film is out of the queue for the card, as card itself was stopped (SIGTERM).")


def test_a_dry_run_with_wait_says_it_would_wait(clock, folder, capsys):
    write_state(folder, reservation={"who": "ana", "until": START + 1800})
    assert reserve(clock, folder, "1h", "--who", "film", "--wait", "--dry-run") == 0
    assert capsys.readouterr().out == (
        "card: would wait for the card for film: it is reserved for ana until 08:30Z.\n")
    assert "reserve_queue" not in read_state(folder)


def test_status_lists_the_reservations_waiting(clock, folder, stand_in_process, capsys):
    write_queue(folder, {"who": "ana", "until": START + 60},
                [queued("voices", stand_in_process, 7200), queued("film", stand_in_process, 1800)])
    card_main(clock, "--dir", str(folder), "status")
    assert capsys.readouterr().out.splitlines()[:2] == [
        "Reserved: for ana until 08:01Z.",
        "Reservations waiting, in turn order: voices (2h), film (30m).",
    ]


def test_a_dry_run_without_wait_while_another_holds_is_refused(clock, folder, capsys):
    write_state(folder, reservation={"who": "ana", "until": START + 1800})
    assert reserve(clock, folder, "1h", "--who", "film", "--dry-run") == 121
    assert capsys.readouterr().err.startswith("card: the card is reserved for ana until 08:30Z:")
