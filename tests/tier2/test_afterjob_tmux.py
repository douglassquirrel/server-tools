"""Tier 2: after-job --tmux waits for a tmux session to go, then looks for the marker in the log."""
from conftest import COSTING, START

from servertools import afterjob

MARKER = "NIGHT 'QUEUE' $DONE"


def after(clock, *args):
    return afterjob.main(list(args), clock=clock)


def log_path(site):
    return site.server / "night log's.txt"


def tmux_args(site, *extra):
    return ("gex", "--tmux", "night run", "--log", str(log_path(site)),
            "--marker", MARKER, *extra)


def write_log(site, *lines):
    (site.server / "night log's.txt").write_text("".join(f"{line}\n" for line in lines),
                                                 encoding="utf-8")


def test_waits_until_the_session_has_gone_and_finds_the_marker_then_stops(clock, site, capsys):
    (site.tmux / "night run").write_text("", encoding="utf-8")
    write_log(site, "START coding", "END coding (0)", MARKER)
    clock.at(120, lambda: (site.tmux / "night run").unlink())
    site.card_state()
    assert after(clock, *tmux_args(site, "--stop")) == 0
    assert clock.now() == START + 120
    out = capsys.readouterr().out.splitlines()
    assert out[:2] == ["08:00:00Z gex: waiting for tmux session night run to end.",
                       "08:02:00Z gex: tmux session night run has gone."]
    assert out[-1] == "08:02:00Z gex: stopped gex after tmux session night run."
    assert site.stopped.exists()


def test_a_session_gone_without_the_marker_did_not_end_as_expected(clock, site, capsys):
    write_log(site, "START coding", "Traceback (most recent call last):")
    site.card_state()
    assert after(clock, *tmux_args(site, "--stop")) == 124
    assert capsys.readouterr().out.splitlines()[-1] == (
        f"08:00:00Z gex: not stopped: tmux session night run has gone, but \"{MARKER}\" is not in "
        f"the last lines of {log_path(site)}." + COSTING)
    assert not site.stopped.exists()


def test_only_the_last_five_lines_count(clock, site):
    write_log(site, MARKER, "1", "2", "3", "4", "5")
    assert after(clock, *tmux_args(site)) == 124


def test_without_stop_says_done(clock, site, capsys):
    write_log(site, MARKER)
    assert after(clock, *tmux_args(site)) == 0
    assert capsys.readouterr().out.splitlines()[-1] == (
        "08:00:00Z gex: done: tmux session night run ended as expected; nothing stopped (no --stop).")


def test_a_log_that_cannot_be_read_is_exit_124(clock, site, capsys):
    assert after(clock, *tmux_args(site)) == 124
    assert capsys.readouterr().out.splitlines()[-1] == (
        f"08:00:00Z gex: not stopped: the log {log_path(site)} on gex cannot be "
        "read (tail: exit 1)." + COSTING)


def test_a_tmux_that_fails_is_exit_124(clock, site, capsys, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_TMUX_EXIT", "127")
    write_log(site, MARKER)
    assert after(clock, *tmux_args(site)) == 124
    assert capsys.readouterr().out.splitlines()[-1] == (
        "08:00:00Z gex: not stopped: tmux on gex did not answer as expected (exit 127)." + COSTING)
