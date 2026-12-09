"""Tier 2: a job still running at its limit is stopped, and killed if it will not stop."""
import time

from conftest import START, STUBS, card_main, read_state


def wait_for_file(path):
    """Really wait, up to five seconds, for a stand-in to say it is ready."""
    for _ in range(500):
        if path.exists():
            return
        time.sleep(0.01)
    raise AssertionError(f"{path} never appeared")


def test_a_job_still_running_at_its_limit_is_stopped_with_exit_122(clock, folder, capsys):
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "10s", "--",
                     "sleep", "300")
    assert code == 122
    assert START + 10 <= clock.now() < START + 12
    assert capsys.readouterr().err.splitlines()[-1] == (
        "card: job 1 was stopped at its limit of 10s."
    )
    assert [(e["how"], e["exit"]) for e in read_state(folder)["ended"]] == [("stopped at limit", 143)]


def test_a_job_that_ignores_the_stop_is_killed_after_the_grace_time(clock, folder, tmp_path,
                                                                     monkeypatch, capsys):
    ready = tmp_path / "ready"
    monkeypatch.setenv("CARD_TEST_READY", str(ready))
    clock.at(5, lambda: wait_for_file(ready))
    code = card_main(clock, "--dir", str(folder), "run", "--name", "test job", "--who", "film", "--limit", "10s", "--",
                     str(STUBS / "ignore-term"))
    assert code == 122
    assert clock.now() >= START + 10 + 5
    assert capsys.readouterr().err.splitlines()[-2:] == [
        "card: job 1 did not stop within 5s of being asked, so it was killed.",
        "card: job 1 was stopped at its limit of 10s.",
    ]
    assert [(e["how"], e["exit"]) for e in read_state(folder)["ended"]] == [("stopped at limit", 137)]
