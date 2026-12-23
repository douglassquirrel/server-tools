"""Tier 2: server-card log JOB is card's own log on the server, so a job's kept output is read from the Mac at once, whether the
job waits, runs or has ended, with no login (open question 154; Squirrel, 23 December 2026)."""
import subprocess

import pytest
from conftest import STUBS, ended_job
from test_server_card import server_card

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")
SERVER_CARD = str(STUBS.parent.parent / "server-card")


def keep(site, number, data):
    folder = site.queue / "output"
    folder.mkdir(mode=0o700, exist_ok=True)
    (folder / f"{number}.log").write_bytes(data)


def test_log_prints_the_kept_output_as_it_was_kept(site):
    site.card_state(ended=[ended_job(7)])
    data = "a line with $HOME, 'quotes' and \u00e9\n".encode() + b"\xff\x00 not text\n"
    keep(site, 7, data)
    done = subprocess.run([SERVER_CARD, "log", "7"], capture_output=True, cwd=site.project, timeout=60, check=False)
    assert (done.returncode, done.stdout, done.stderr) == (0, data, b"")
    [call] = site.ssh_calls()
    assert call[-1].endswith(" log 7")


def test_a_job_that_is_not_there_is_cards_own_refusal(site, capfd):
    site.card_state()
    assert server_card("log", "7") == 125
    out, err = capfd.readouterr()
    assert out == "" and err.startswith("card: ") and "7" in err


def test_a_job_that_kept_no_output_is_cards_own_words(site, capfd):
    site.card_state(ended=[ended_job(7)])
    assert server_card("log", "7") == 0
    assert capfd.readouterr() == ("", "card: job 7 kept no output.\n")
