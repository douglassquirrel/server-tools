"""Tier 2: the report of server-setup's box verbs (Settled 147; PLAN.md "server-setup at the box"): one line a check, saying what was looked at,
what was found, what was expected and whether it is ok, the same on screen and in a file that is never written over."""
import pytest

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")
NOW = 1_800_000_000.0  # 2027-01-15T08:00:00Z


def report():
    from servertools import serverreport
    return serverreport


def checks():
    check = report().Check
    return [check("the card", "RTX 9", "Example RTX 9", "ok"), check("the power limit", "600 W", "300 W", "not ok"),
            check("the release", "", "Ubuntu 26.04.1 LTS", "to note"), check("the disks", "", "none seen", "to note")]


def test_each_line_says_the_verdict_first():
    assert [report().line(check) for check in checks()] == [
        "ok: the card: Example RTX 9 (expected RTX 9)", "NOT OK: the power limit: 300 W (expected 600 W)",
        "to note: the release: Ubuntu 26.04.1 LTS", "to note: the disks: none seen"]


def test_a_found_text_of_several_lines_stays_one_line():
    assert report().line(report().Check("errors", "none", "a\n  b\tc\n", "not ok")) == "NOT OK: errors: a b c (expected none)"


@pytest.mark.parametrize("taken, words, passed", [
    (4, "accept NOT passed: 1 not ok, 1 ok, 2 to note", False), (1, "accept passed: 1 ok, 0 to note", True),
    (0, "accept NOT passed: nothing was looked at", False)])
def test_the_total(taken, words, passed):
    assert report().total("accept", checks()[:taken]) == (words, passed)


def test_the_report_is_a_file_named_by_the_place_and_the_time(tmp_path):
    path = report().write(tmp_path / "the stick" / "reports", "accept", "here", ["one", "two: °C"], NOW)
    assert path == tmp_path / "the stick" / "reports" / "accept-here-2027-01-15T080000Z.txt"
    assert path.read_text(encoding="utf-8") == "one\ntwo: °C\n"


def test_a_report_there_already_is_never_written_over(tmp_path):
    first = report().write(tmp_path, "accept", "here", ["one"], NOW)
    with pytest.raises(report().ReportError) as caught:
        report().write(tmp_path, "accept", "here", ["two"], NOW)
    assert str(caught.value) == f"{first} is there already: nothing was written over"
    assert first.read_text(encoding="utf-8") == "one\n"


def test_a_folder_that_cannot_be_written_is_said(tmp_path):
    (tmp_path / "file").write_text("", encoding="utf-8")
    with pytest.raises(report().ReportError) as caught:
        report().write(tmp_path / "file", "accept", "here", ["one"], NOW)
    assert str(caught.value).startswith(f"{tmp_path / 'file'} cannot be written: ")
