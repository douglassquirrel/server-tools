"""Tier 2: after-job --dry-run looks once and says what it would do; copies, stops and logs nothing."""
import pytest
from conftest import ended_job, other_job

from servertools import afterjob


def after(clock, *args):
    return afterjob.main(list(args), clock=clock)


def test_a_dry_run_looks_once_and_says_what_it_would_do(clock, site, stand_in_process, capsys):
    site.card_state([other_job(7, stand_in_process, who="local-llm-trial")])
    code = after(clock, "gex", "--card-job", "7", "--copy", str(site.results), str(site.home),
                 "--exclude", "*.safetensors", "--stop", "--dry-run")
    assert code == 0
    assert capsys.readouterr().out.splitlines() == [
        "dry run: gex is in the settings and in known_hosts, and its key can be read.",
        "dry run: job 7 (local-llm-trial) is running.",
        "dry run: would wait for it, asking every 1m, giving up after 1h without a connection.",
        f"dry run: would copy {site.results} to {site.home}, leaving out *.safetensors.",
        ("dry run: would stop gex if job 7 ends with exit 0 and every copy succeeds; as things are "
        "now, it would: card is otherwise idle and nobody is logged in."),
        "dry run: nothing copied, nothing stopped, no log written.",
    ]
    assert not site.home.exists()
    assert not site.stopped.exists()
    assert not (site.project / "server log").exists()
    assert len(site.ssh_calls()) == 2


def test_a_dry_run_says_why_it_would_not_stop_as_things_are(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    site.who.write_text("squirrel pts/0 2027-01-15 07:40 (198.51.100.4)\n", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7", "--stop", "--dry-run") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[1] == "dry run: job 7 (local-llm-trial) has ended: exit 0."
    assert out[2] == (
        "dry run: would stop gex if job 7 ends with exit 0 and every copy succeeds; as things are "
        "now, it would not: squirrel is logged in on gex.")


def test_a_dry_run_without_stop_says_it_would_not_stop(clock, site, capsys):
    site.card_state(ended=[ended_job(7)])
    assert after(clock, "gex", "--card-job", "7", "--dry-run") == 0
    assert "dry run: would not stop gex (no --stop)." in capsys.readouterr().out.splitlines()


def test_a_dry_run_for_a_tmux_session(clock, site, capsys):
    (site.tmux / "night").write_text("", encoding="utf-8")
    assert after(clock, "gex", "--tmux", "night", "--log", "/x.log", "--marker", "DONE",
                 "--dry-run") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[1] == "dry run: tmux session night is running."
    assert out[2] == ("dry run: would wait for it, asking every 1m, giving up after 1h without a "
                      "connection, then look for \"DONE\" in the last lines of /x.log.")


def test_a_dry_run_names_a_job_card_does_not_know(clock, site, capsys):
    site.card_state()
    assert after(clock, "gex", "--card-job", "7", "--dry-run") == 124
    assert capsys.readouterr().out.splitlines()[-1] == "dry run: card on gex does not know job 7."


def test_a_dry_run_with_no_connection_says_so_at_once(clock, site, capsys):
    site.ssh_fails.write_text("5\n", encoding="utf-8")
    assert after(clock, "gex", "--card-job", "7", "--dry-run") == 123
    assert capsys.readouterr().out.splitlines()[-1] == "dry run: no connection to gex (ssh exit 255)."
    assert not (site.project / "server log").exists()


# Several jobs at once on the card, by consent (gardener's Request 41)

@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("awaited, who, other", [(5, "bench", "4 (film)"), (4, "film", "5 (bench)")])
def test_a_dry_run_counts_every_job_that_runs(clock, site, stand_in_process, capsys, awaited, who, other):
    site.card_state([other_job(4, stand_in_process), other_job(5, stand_in_process, who="bench")])
    assert after(clock, "gex", "--card-job", str(awaited), "--stop", "--dry-run") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[1] == f"dry run: job {awaited} ({who}) is running."
    assert out[3] == (f"dry run: would stop gex if job {awaited} ends with exit 0 and every copy succeeds; as things are "
                      f"now, it would not: card on gex has job {other} running.")
