"""Tier 2: card run, in this process, with a fake clock and real child commands."""
import unicodedata

from conftest import STUBS, card_main, read_state

RECORD = str(STUBS / "record-args")


def test_runs_the_command_and_exits_with_its_exit_code(clock, folder, record, monkeypatch):
    monkeypatch.setenv("CARD_TEST_EXIT", "3")
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h", "--",
                     RECORD, "one")
    assert code == 3
    assert record.read_bytes() == b"one\0"


def test_records_the_end_and_leaves_the_queue_empty(clock, folder, record, monkeypatch):
    monkeypatch.setenv("CARD_TEST_EXIT", "3")
    card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h", "--", RECORD)
    state = read_state(folder)
    assert state["jobs"] == []
    assert [(e["id"], e["who"], e["command"], e["exit"], e["how"]) for e in state["ended"]] == [
        (1, "film", [RECORD], 3, "ended")
    ]


def test_hands_every_argument_over_as_given_never_through_a_shell(clock, folder, record):
    nfd = unicodedata.normalize("NFD", "Zoë")
    awkward = ["it's \"quoted\"", "back\\slash", "new\nline", "$HOME `id`", "</script>", "Zoë", nfd,
               "a b", "", "--", "-x"]
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h", "--",
                     RECORD, *awkward)
    assert code == 0
    assert record.read_bytes().decode("utf-8").split("\0")[:-1] == awkward


def test_says_on_stderr_that_a_job_without_stoppable_cannot_be_stopped(clock, folder, record,
                                                                       capsys):
    clock.real_wait = 5  # a quick command: give it time to end, so the fake clock does not move
    card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "2h", "--", RECORD)
    err = capsys.readouterr().err.splitlines()
    assert err == [
        'card: job 1 "test job" (film) is queued.',
        "card: job 1 cannot be stopped: a reservation will wait for it to end, at most 2h.",
        f"card: job 1 starts: {RECORD}",
        "card: job 1 ended with exit 0 after 0s.",
    ]


def test_a_stoppable_job_says_nothing_about_stopping(clock, folder, record, capsys):
    card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "2h", "--stoppable",
              "--", RECORD)
    assert "cannot be stopped" not in capsys.readouterr().err


def test_numbers_jobs_one_after_another(clock, folder, record):
    for _ in range(2):
        card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h", "--", RECORD)
    assert [e["id"] for e in read_state(folder)["ended"]] == [1, 2]


def test_a_command_that_cannot_be_started_is_its_own_error(clock, folder, capsys, tmp_path):
    missing = str(tmp_path / "no such program")
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h", "--",
                     missing)
    assert code == 123
    assert capsys.readouterr().err.splitlines()[-1] == (
        f"card: job 1 could not start '{missing}': no such program. Check the command's name and path."
    )
    assert [(e["exit"], e["how"]) for e in read_state(folder)["ended"]] == [(None, "could not start")]
    assert read_state(folder)["jobs"] == []


def test_a_dry_run_says_what_it_would_do_and_changes_nothing(clock, folder, record, capsys):
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h",
                     "--dry-run", "--", RECORD, "a b")
    assert code == 0
    assert capsys.readouterr().out == (
        f"card: would queue job 1 for film: {RECORD} 'a b' (limit 1h, cannot be stopped); "
        "nothing ahead of it.\n"
    )
    assert not record.exists()
    assert not (folder / "state.json").exists()


def test_refuses_a_run_with_no_command(clock, folder, capsys):
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "1h")
    assert code == 2
    assert capsys.readouterr().err.splitlines()[-1] == (
        "card: give the command to run after --: card run --who NAME --name TEXT --limit DURATION -- COMMAND"
    )


def test_refuses_a_bad_limit_with_exit_2(clock, folder, capsys):
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "soon", "--",
                     RECORD)
    assert code == 2
    assert capsys.readouterr().err.splitlines()[-1] == (
        "card: 'soon' is not a duration: give a number and s, m or h, such as 90s, 45m or 2h"
    )


def test_a_dry_run_says_why_the_job_would_wait(clock, folder, record, stand_in_process, capsys):
    from conftest import other_job, write_state
    write_state(folder, [other_job(1, stand_in_process)])
    assert card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "voices", "--limit", "1h",
                     "--stoppable", "--dry-run", "--", RECORD) == 0
    assert capsys.readouterr().out == (
        f"card: would queue job 2 for voices: {RECORD} (limit 1h, can be stopped); "
        "it would wait: job 1 (film) is running, since 07:59Z.\n"
    )
