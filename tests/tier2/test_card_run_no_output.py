"""Tier 2: card run --no-output (model-manager's Request 49, item 3; PLAN.md, "server-boot mount, server-boot add --sandbox, card's SANDBOX= and
run --no-output"): the job's stdout and stderr go to /dev/null, so nothing of them is kept in output/N.log and nothing is copied to card's own
streams. Card's own lines about the job (queued, starts, ended) are said and kept as for any job, so output/N.log is made and holds only those,
and the job's end is recorded as for any job. For jobs that serve chats, whose words must land nowhere."""
import pytest
from conftest import card_main, read_state

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")

SAY = ["sh", "-c", 'x=words; echo "${x}-out"; echo "${x}-err" >&2; exit 3']
LINES = [
    'card: job 1 "chat job" (model-manager-tools) is queued.',
    "card: job 1 cannot be stopped: a reservation will wait for it to end, at most 1h.",
    "card: job 1 starts: sh -c 'x=words; echo \"${x}-out\"; echo \"${x}-err\" >&2; exit 3'",
    "card: job 1 ended with exit 3 after 0s.",
]


def run(clock, folder, *flags, command=SAY):
    clock.real_wait = 5  # a quick command: give it time to end, so the fake clock does not move
    return card_main(clock, "--dir", str(folder), "run", "--name", "chat job", "--who", "model-manager-tools", "--limit", "1h", *flags, "--",
                     *command)


@WAITING
def test_with_no_output_nothing_of_the_job_reaches_card_s_streams(clock, folder, capfd):
    assert run(clock, folder, "--no-output") == 3
    captured = capfd.readouterr()
    assert captured.out == ""
    assert captured.err.splitlines() == LINES


@WAITING
def test_with_no_output_nothing_of_the_job_is_kept_but_card_s_own_lines_are(clock, folder):
    assert run(clock, folder, "--no-output") == 3
    kept = (folder / "output" / "1.log").read_text(encoding="utf-8")
    assert "words-" not in kept
    assert kept.splitlines() == LINES


@WAITING
def test_with_no_output_the_end_is_recorded_as_for_any_job(clock, folder):
    assert run(clock, folder, "--no-output") == 3
    state = read_state(folder)
    assert state["jobs"] == []
    assert [(e["id"], e["who"], e["exit"], e["how"]) for e in state["ended"]] == [(1, "model-manager-tools", 3, "ended")]


def test_without_the_flag_the_output_is_kept_and_copied_as_before(clock, folder, capfd):
    assert run(clock, folder) == 3
    captured = capfd.readouterr()
    assert "words-out" in captured.out and "words-err" in captured.err
    kept = (folder / "output" / "1.log").read_text(encoding="utf-8")
    assert "words-out\n" in kept and "words-err\n" in kept


@WAITING
def test_card_wait_output_of_a_job_with_no_output_gives_its_code_and_none_of_its_words(clock, folder, capfd):
    assert run(clock, folder, "--no-output") == 3
    capfd.readouterr()
    assert card_main(clock, "--dir", str(folder), "wait", "1", "--output") == 3
    captured = capfd.readouterr()
    assert captured.out.splitlines() == LINES
    assert "words-" not in captured.out


@WAITING
def test_dry_run_with_no_output_changes_nothing(clock, folder, capfd):
    assert run(clock, folder, "--no-output", "--dry-run") == 0
    assert capfd.readouterr().out.startswith("card: would queue job 1 for model-manager-tools: ")
    assert not (folder / "output").exists()


@WAITING
def test_a_job_that_cannot_start_with_no_output_says_so_as_before(clock, folder, capfd):
    assert run(clock, folder, "--no-output", command=["/nonexistent/program"]) == 123
    assert "could not start '/nonexistent/program': no such program" in capfd.readouterr().err
