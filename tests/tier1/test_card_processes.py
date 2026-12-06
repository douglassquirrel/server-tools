"""Tier 1: card's small helpers about processes and the real clock."""
import signal
import subprocess

from servertools import card


def test_a_process_of_another_user_counts_as_alive():
    assert card.is_alive(1) is True


def test_signalling_a_group_that_has_gone_is_not_an_error():
    child = subprocess.Popen(["true"], start_new_session=True)
    child.wait()
    assert card.signal_group(child, signal.SIGTERM) is None


def test_the_real_clock_returns_a_childs_exit_code_or_none_after_waiting():
    clock = card.Clock()
    before = clock.now()
    quick = subprocess.Popen(["sh", "-c", "exit 7"])
    assert clock.wait_for(quick, 5) == 7
    slow = subprocess.Popen(["sleep", "5"])
    try:
        assert clock.wait_for(slow, 0.01) is None
    finally:
        slow.kill()
        slow.wait()
    clock.sleep(0)
    assert clock.now() >= before


def test_after_jobs_real_clock_tells_the_time_and_sleeps():
    from servertools import afterjob
    clock = afterjob.Clock()
    before = clock.now()
    clock.sleep(0)
    assert clock.now() >= before
