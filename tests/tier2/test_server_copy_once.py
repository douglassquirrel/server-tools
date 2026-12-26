"""Tier 2: server-copy asked by another command of ours to try each thing once (`once`; PLAN.md, Settled 310): a lost connection is said, and nothing is waited for or made again. card-try asks so; no flag does."""
import pytest
from test_server_copy_first import words  # noqa: F401

from servertools import copyagain, servercopy


@pytest.fixture
def waits(monkeypatch):
    """How long was waited for, by a clock that goes on only then."""
    class Clock:
        time = 0

        def now(self):
            return self.time

        def sleep(self, seconds):
            self.time += seconds
    clock = Clock()
    monkeypatch.setattr(copyagain, "Clock", clock)
    return clock


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("what, where", [("get", ""), ("get", "-cf -"), ("put", ""), ("put", "-xf -"), ("rm", "")])
def test_once_a_lost_connection_is_the_end_of_it(site, words, waits, monkeypatch, capfd, what, where):  # noqa: F811
    monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", where)
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    assert servercopy.main(words[what], once=True) == 153
    assert waits.time == 0 and "again for up to" not in capfd.readouterr().err
    assert site.ssh_fails.read_text(encoding="utf-8") == "0\n"
