"""Tier 2: the long-jobs window in card run, card window and card status (bernstein's Request 61; PLAN.md "card: long
jobs wait for a long-jobs window"). START is 08:00Z, so LONG_WINDOW=00:00-06:30 is shut and opens in 16 hours."""
import json
import shlex

import pytest
from conftest import START, card_main, end, other_job, read_state, write_state
from test_card_run_starts_used import service, write_service

TEN_TO_MIDNIGHT = 16 * 3600 - 600


def with_window(folder, hours="00:00-06:30"):
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"LONG_WINDOW={hours}\n")


def window(clock, folder, *args):
    return card_main(clock, "--dir", str(folder), "window", *args)


@pytest.fixture
def waits(folder, tmp_path):
    """A service alpha that takes 10m to load, by its WAIT, and answers at once."""
    marks = tmp_path / "marks"
    marks.mkdir()
    path = folder / "services"
    path.mkdir(mode=0o755)
    write_service(path, "alpha", service(marks, "alpha") + "WAIT=10m\n")
    (marks / "alpha.up").touch()
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    return marks


def state_while_waiting(clock, folder, process, seen):
    """At 1s, keep the state as it is while the job waits, then let job 1 (the stand-in) end."""
    clock.at(1, lambda: (seen.update(read_state(folder)), end(process)))


# A job's size, kept when it is queued

@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_job_is_queued_with_its_size_its_limit_and_the_wait_for_a_service_not_loaded(
        clock, folder, waits, stand_in_process, tmp_path):
    write_state(folder, [other_job(1, stand_in_process)])
    seen = {}
    state_while_waiting(clock, folder, stand_in_process, seen)
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "scene", "--limit", "2m",
                     "--uses", "alpha", "--", "true") == 0
    assert [job["size"] for job in seen["jobs"] if job["id"] == 2] == [720]


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_service_already_loaded_adds_nothing_to_a_jobs_size(clock, folder, waits, stand_in_process):
    write_state(folder, [other_job(1, stand_in_process)])
    state = read_state(folder)
    state["loaded"] = {"alpha": {"since": START - 60, "job": None}}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    seen = {}
    state_while_waiting(clock, folder, stand_in_process, seen)
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "scene", "--limit", "2m",
                     "--uses", "alpha", "--", "true") == 0
    assert [job["size"] for job in seen["jobs"] if job["id"] == 2] == [120]


# A held job waits for the window, and starts when it opens

def test_a_long_job_that_cannot_be_stopped_waits_for_the_window_and_starts_when_it_opens(
        clock, folder, tmp_path, capsys):
    with_window(folder, "08:01-09:00")
    ran = tmp_path / "ran"
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "render", "--limit", "31m",
                     "--", "touch", str(ran)) == 0
    assert ran.exists()
    assert "card: job 1 waits: held for the long-jobs window, 08:01Z to 09:00Z.\n" in capsys.readouterr().err
    [entry] = read_state(folder)["ended"]
    assert entry["started"] == START + 60


def test_with_no_wait_a_held_job_is_refused_saying_why(clock, folder, capsys):
    with_window(folder)
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "render", "--limit", "2h",
                     "--no-wait", "--", "true") == 121
    assert capsys.readouterr().err == (
        "card: job 1 cannot start now: held for the long-jobs window, 00:00Z to 06:30Z. It was not queued.\n")


# card window open|close

@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_the_owner_opens_the_window_until_its_hours_begin(clock, folder, capsys):
    with_window(folder)
    assert window(clock, folder, "open") == 0
    assert read_state(folder)["window"] == {"open": True, "until": START + 16 * 3600, "who": "ana"}
    assert capsys.readouterr().out == (
        "Long-jobs window: 00:00Z to 06:30Z, open: opened by ana until 00:00Z, then by its hours.\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_the_owner_shuts_the_window_inside_its_hours_until_they_end(clock, folder, capsys):
    with_window(folder)
    clock.time = START + 17 * 3600
    assert window(clock, folder, "close", "--who", "ana") == 0
    assert read_state(folder)["window"] == {"open": False, "until": START + 22.5 * 3600, "who": "ana"}
    assert capsys.readouterr().out == (
        "Long-jobs window: 00:00Z to 06:30Z, shut: shut by ana until 06:30Z, then by its hours.\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_a_job_held_for_the_window_starts_once_the_owner_opens_it(clock, folder, tmp_path, capsys):
    with_window(folder)
    clock.at(30, lambda: window(clock, folder, "open"))
    clock.at(120, lambda: card_main(clock, "--dir", str(folder), "stop", "1"))  # so that it cannot wait for ever
    ran = tmp_path / "ran"
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "render", "--limit", "20h",
                     "--", "touch", str(ran)) == 0
    assert ran.exists()
    assert read_state(folder)["ended"][0]["started"] == START + 30


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_only_the_owner_may_open_or_shut_the_window(clock, folder, capsys):
    with_window(folder)
    assert window(clock, folder, "open", "--who", "film") == 121
    assert capsys.readouterr().err == (
        "card: only ana, the card's owner, may open or shut the long-jobs window: it is unchanged.\n")
    assert not (folder / "state.json").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_card_window_without_long_window_is_refused(clock, folder, capsys):
    assert window(clock, folder, "open") == 121
    assert capsys.readouterr().err == (
        "card: card.conf has no LONG_WINDOW: add a line LONG_WINDOW=HH:MM-HH:MM (UTC), such as 00:00-06:30.\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_card_window_takes_open_or_close_only(clock, folder, capsys):
    with_window(folder)
    assert window(clock, folder, "wide") == 2
    assert "invalid choice: 'wide'" in capsys.readouterr().err


# card status

@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_status_shows_the_window_and_why_a_long_job_is_held(clock, folder, stand_in_process, capsys):
    with_window(folder)
    write_state(folder, [other_job(1, stand_in_process, who="voices", limit=600),
                         other_job(2, stand_in_process, state="waiting", limit=7200),
                         other_job(3, stand_in_process, state="waiting", limit=600)])
    assert card_main(clock, "--dir", str(folder), "status") == 0
    assert capsys.readouterr().out == (
        "Reserved: no.\n"
        "Long-jobs window: 00:00Z to 06:30Z, shut (opens in 16h).\n"
        "Running: job 1 (voices) since 07:59Z, limit 10m, cannot be stopped: make video\n"
        "Waiting, in turn order:\n"
        "  job 3 (film), limit 10m, cannot be stopped: make video\n"
        "  job 2 (film), held for the long-jobs window, 00:00Z to 06:30Z; limit 2h, cannot be stopped: make video\n"
        "Ended lately: nothing.\n"
    )


@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_status_json_gives_the_window_and_each_held_jobs_reason(clock, folder, stand_in_process, capsys):
    with_window(folder)
    write_state(folder, [other_job(2, stand_in_process, state="waiting", limit=7200),
                         other_job(3, stand_in_process, state="waiting", limit=600, who="voices")])
    clock.time = START + TEN_TO_MIDNIGHT
    assert card_main(clock, "--dir", str(folder), "status", "--json") == 0
    out = json.loads(capsys.readouterr().out)
    assert out["long_window"] == {"hours": "00:00Z to 06:30Z", "open": False, "next_edge": START + 16 * 3600,
                                  "set_by": None}
    assert [(job["id"], job["held"]) for job in out["waiting"]] == [
        (3, None), (2, "held for the long-jobs window, 00:00Z to 06:30Z")]


def test_status_without_long_window_has_no_window_line(clock, folder, capsys):
    assert card_main(clock, "--dir", str(folder), "status") == 0
    assert "Long-jobs window" not in capsys.readouterr().out


# A long job running by day gives way to a short one

@pytest.mark.xfail(strict=True, reason="waiting for the code (Request 61)")
def test_by_day_a_long_stoppable_job_gives_way_to_a_short_one_and_starts_again_after(
        clock, folder, stand_in_process, tmp_path, capsys):
    with_window(folder)
    mark = tmp_path / "ran once"
    command = f"test -e {shlex.quote(str(mark))} && exit 0; touch {shlex.quote(str(mark))}; exec sleep 300"
    short = other_job(2, stand_in_process, state="waiting", limit=120)
    seen = {}

    def a_short_job_comes():
        state = read_state(folder)
        state["jobs"].append(short)
        state["next"] = 3
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")

    def mark_to_stop():
        """As card stop marks a running job, without waiting for it to end."""
        state = read_state(folder)
        for job in state["jobs"]:
            job["stop"] = job["id"] == 1
        (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")

    clock.at(5, a_short_job_comes)
    clock.at(20, lambda: (seen.update(read_state(folder)), end(stand_in_process)))
    clock.at(60, mark_to_stop)  # so that it cannot run for 2h
    assert card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "render", "--limit", "2h",
                     "--stoppable", "--", "sh", "-c", command) == 0
    err = capsys.readouterr().err
    assert ("card: job 1 is stopped for job 2, a short job, outside the long-jobs window; it will start again when "
            "no short job waits.\n") in err
    assert [(job["state"], job["requeued"]) for job in seen["jobs"] if job["id"] == 1] == [("waiting", False)]
    assert read_state(folder)["ended"][-1]["how"] == "ended"
