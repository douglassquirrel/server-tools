"""Tier 2: server-hours, the command: its settings, its one read-only question over the checked ssh, its words, its JSON and its refusals. The server is
invented; the stand-in ssh answers from a file, or runs the question here with a stand-in journalctl. PLAN.md, "server-hours"."""
import json
import os
import re
import shlex
import subprocess

import pytest
from conftest import STUBS, no_line, remove_setting, set_setting
from hours_example import NOW, RUNNING, USES, answer_text, at, boots_json, state_json, usage_text

from servertools import serverhours

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")
PROGRAM = str(STUBS.parent.parent / "server-hours")


def server_hours(*args):
    return serverhours.main(list(args))


@pytest.fixture
def answer(site, tmp_path, monkeypatch):
    """The server's whole answer, as the stand-in ssh will give it; the server costs 2.00 USD an hour, on Nebius."""
    path = tmp_path / "answer"
    path.write_text(answer_text(), encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWER", str(path))
    on_nebius(site)
    return path


def on_nebius(site, cost="2.00 USD"):
    for key, value in (("nebius_instance", "computeinstance-e00a1"), ("nebius_project", "project-e00a1"), ("nebius_secret", "example"),
                       ("hourly_cost", cost)):
        set_setting(site.settings, key, value)


# what it says

def test_the_whole_report_in_words(site, answer, capfd):
    assert server_hours() == 0
    said = capfd.readouterr()
    lines = said.out.splitlines()
    assert lines[0] == "server-hours: gex, 2027-01-13 22:00Z to 2027-01-15 08:00Z, at 2.00 USD for each hour up (days are UTC)"
    assert "total       33h00m  66.00  4h30m  9.00    0h45m  1.50  27h45m  55.50" in lines
    assert "alpha, beta     1  1h30m    0h30m  4.00               6%" in lines
    assert "Job 5 (voices) is running: counted to now." in lines
    assert said.err == ""


def test_the_whole_report_as_json(site, answer, capfd):
    assert server_hours("--json") == 0
    report = json.loads(capfd.readouterr().out)
    assert list(report)[:7] == ["server", "from", "to", "record_begins", "asked_from", "rate", "currency"]
    assert [report[key] for key in list(report)[:7]] == [
        "gex", "2027-01-13T22:00:00Z", "2027-01-15T08:00:00Z", "2027-01-13T22:00:00Z", None, 2.0, "USD"]
    assert report["total"] == {"up": 118800, "busy": 16200, "loading": 2700, "idle": 99900,
                               "cost": {"up": 66.0, "busy": 9.0, "loading": 1.5, "idle": 55.5}}
    assert [day["day"] for day in report["days"]] == ["2027-01-13", "2027-01-14", "2027-01-15"]
    assert report["projects"][1] == {"who": "film", "jobs": 2, "busy": 7200, "loading": 900, "cost": 4.5, "share": 0.0682}
    assert [service["service"] for service in report["services"]] == ["alpha, beta", "alpha", "no service", "not kept"]
    assert report["stopped"] == [["2027-01-14T03:00:00Z", "2027-01-14T04:00:00Z"]]
    assert (report["running"], report["loading_not_kept"], report["reserved"], report["unread"]) == ({"id": 5, "who": "voices"}, 1, 1800, 0)


def test_the_days_asked_for_are_whole_the_last_one_too(site, answer, capfd):
    assert server_hours("--since", "2027-01-14", "--until", "2027-01-14", "--json") == 0
    report = json.loads(capfd.readouterr().out)
    assert (report["asked_from"], report["from"], report["to"]) == ("2027-01-14T00:00:00Z", "2027-01-14T00:00:00Z", "2027-01-15T00:00:00Z")
    assert report["total"]["up"] == 23 * 3600


def test_a_day_before_the_record_is_said(site, answer, capfd):
    assert server_hours("--since", "2027-01-10") == 0
    assert "The server's record of its starts begins at 2027-01-13 22:00Z: its hours before that are not known.\n" in capfd.readouterr().out


def test_a_time_with_nothing_on_record_is_said_and_is_no_error(site, answer, capfd):
    assert server_hours("--until", "2027-01-10") == 0
    assert capfd.readouterr().out == (
        "server-hours: gex has nothing on record in that time: the record of its starts begins at 2027-01-13 22:00Z.\n")


def test_a_server_with_no_cost_in_its_settings_has_hours_only(site, answer, capfd):
    for key in ("nebius_instance", "nebius_project", "nebius_secret", "hourly_cost"):
        remove_setting(site.settings, key)
    assert server_hours() == 0
    said = capfd.readouterr().out
    assert "USD" not in said
    assert said.endswith("The server's settings have no hourly_cost: hours only.\n")
    assert server_hours("--json") == 0
    report = json.loads(capfd.readouterr().out)
    assert (report["rate"], report["currency"], report["total"]["cost"]) == (None, None, None)


# what it asks

def test_one_question_over_the_checked_ssh(site, answer, capfd):
    assert server_hours() == 0
    [call] = site.ssh_calls()
    assert call[-2] == "root@203.0.113.7"
    assert "StrictHostKeyChecking=yes" in call and "BatchMode=yes" in call
    assert shlex.quote(str(site.queue)) in call[-1]


def test_the_question_run_for_real_with_a_stand_in_journal(site, tmp_path, monkeypatch, capfd):
    boots = tmp_path / "boots"
    now = int(subprocess.run(["date", "+%s"], capture_output=True, text=True, check=True).stdout)
    boots.write_text(boots_json([(now - 7200, now - 60)]) + "\n", encoding="utf-8")
    monkeypatch.setenv("HOURS_TEST_BOOTS", str(boots))
    monkeypatch.setenv("PATH", f"{STUBS / 'hours'}:{os.environ['PATH']}")
    use = dict(USES[1], **{"from": now - 3600, "to": now - 1800, "taken": now - 4200})
    (site.queue / "usage.log").write_text(usage_text(use), encoding="utf-8")
    (site.queue / "state.json").write_text(state_json(), encoding="utf-8")
    before = sorted((path.name, path.read_bytes()) for path in site.queue.iterdir())
    assert server_hours("--json") == 0
    total = json.loads(capfd.readouterr().out)["total"]
    assert (total["busy"], total["loading"]) == (1800, 600)
    assert 7200 <= total["up"] <= 7260
    assert sorted((path.name, path.read_bytes()) for path in site.queue.iterdir()) == before


@pytest.mark.parametrize("files", [(), ("state.json",)])
def test_a_card_that_has_run_nothing_is_all_idle(site, tmp_path, monkeypatch, capfd, files):
    boots = tmp_path / "boots"
    boots.write_text(boots_json([(NOW - 700000000, NOW - 600000000)]) + "\n", encoding="utf-8")
    monkeypatch.setenv("HOURS_TEST_BOOTS", str(boots))
    monkeypatch.setenv("PATH", f"{STUBS / 'hours'}:{os.environ['PATH']}")
    for name in files:
        (site.queue / name).write_text(state_json(), encoding="utf-8")
    assert server_hours() == 0
    assert "\ncard ran no job in that time.\n" in capfd.readouterr().out


@pytest.mark.parametrize("name", ["usage.log", "state.json"])
def test_a_record_this_user_may_not_read_is_refused_for_real(site, tmp_path, monkeypatch, capfd, name):
    boots = tmp_path / "boots"
    boots.write_text(boots_json() + "\n", encoding="utf-8")
    monkeypatch.setenv("HOURS_TEST_BOOTS", str(boots))
    monkeypatch.setenv("PATH", f"{STUBS / 'hours'}:{os.environ['PATH']}")
    (site.queue / name).mkdir()        # a folder in its place: `cat` fails, as it does without the permission, whoever runs the tests
    assert server_hours() == 149
    assert capfd.readouterr().err == (f"server-hours: gex answered, but this user may not read card's record in {site.queue} there: nothing was "
                                      "counted\n")


def test_no_card_folder_on_the_server_for_real(site, tmp_path, monkeypatch, capfd):
    boots = tmp_path / "boots"
    boots.write_text(boots_json() + "\n", encoding="utf-8")
    monkeypatch.setenv("HOURS_TEST_BOOTS", str(boots))
    monkeypatch.setenv("PATH", f"{STUBS / 'hours'}:{os.environ['PATH']}")
    (site.queue / "card.conf").unlink()
    site.queue.rmdir()
    assert server_hours() == 149
    assert f"gex answered, but it has no folder {site.queue}, where card's record should be: nothing was counted\n" in capfd.readouterr().err


@pytest.mark.parametrize("form", ["{card} --dir {queue}", "{card} --dir={queue}", "sudo -n -u miao {card} --dir {queue}"])
def test_card_s_folder_is_read_from_the_card_line(site, answer, form, capfd):
    set_setting(site.settings, "card", form.format(card="/opt/card", queue="/data/queue"))
    assert server_hours() == 0
    assert "/data/queue" in site.ssh_calls()[0][-1]


# what it refuses

@pytest.mark.parametrize("line", ["/opt/card", "/opt/card --dir"])
def test_a_card_line_that_names_no_folder(site, answer, line, capfd):
    set_setting(site.settings, "card", line)
    assert server_hours() == 145
    assert capfd.readouterr().err == (f"server-hours: {site.settings}: [server gex]'s card line names no folder: give card's folder there, as "
                                      "card = /data/work/server-tools/current/card --dir /data/card-queue\n")
    assert site.ssh_calls() == []


def test_a_server_with_no_card_line(site, answer, capfd):
    remove_setting(site.settings, "card")
    assert server_hours() == 145
    assert capfd.readouterr().err == no_line("server-hours", site.settings, "card")


def test_a_cost_that_is_not_one(site, answer, capfd):
    set_setting(site.settings, "hourly_cost", "cheap")
    assert server_hours() == 145
    assert capfd.readouterr().err == (f"server-hours: {site.settings}: [server gex] hourly_cost 'cheap' is not a cost: write a number and a "
                                      "currency, such as 1.80 USD\n")
    assert site.ssh_calls() == []


def test_a_server_that_is_not_in_the_settings_is_not_reached(site, answer, capfd):
    assert server_hours("--server", "gpu") == 146
    assert capfd.readouterr().err == "server-hours: there is no server 'gpu' in the settings file: it has gex\n"
    assert site.ssh_calls() == []


def test_a_server_that_is_not_in_known_hosts_is_not_reached(site, answer, capfd):
    (site.project / "known_hosts").write_text("198.51.100.1 ssh-ed25519 AAAAother\n", encoding="utf-8")
    assert server_hours() == 146
    assert "server-hours: server gex (203.0.113.7) has no line in" in capfd.readouterr().err
    assert site.ssh_calls() == []


def test_a_key_that_cannot_be_read(site, answer, capfd):
    (site.project / "keys" / "id_example").unlink()
    assert server_hours() == 147
    assert "server-hours: the key " in capfd.readouterr().err


def test_no_settings_file(site, answer, capfd):
    assert server_hours("--settings", "nowhere.conf") == 145
    assert "server-hours: there is no settings file" in capfd.readouterr().err


def test_a_server_that_does_not_answer(site, capfd):
    on_nebius(site)
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    assert server_hours() == 148
    said = capfd.readouterr()
    assert said.err.endswith("server-hours: gex is not answering over ssh: it may be stopped, and its record is on it: ask again when it is up\n")
    assert said.out == ""


def test_a_server_that_hangs(site, capfd, monkeypatch):
    on_nebius(site)
    monkeypatch.setenv("AFTER_TEST_SSH_HANG", "1")
    monkeypatch.setattr(serverhours, "TIME_LIMIT", 0.3)
    assert server_hours() == 148
    assert "gex is not answering over ssh" in capfd.readouterr().err


def test_an_answer_cut_short(site, answer, capfd):
    answer.write_text(answer_text(end=""), encoding="utf-8")
    assert server_hours() == 149
    assert capfd.readouterr().err == "server-hours: gex answered, but its answer is cut short: nothing was counted\n"


def test_an_answer_that_is_not_text(site, answer, capfd):
    answer.write_bytes(b"\xff\xfe\x00")
    assert server_hours() == 149
    assert "its answer is cut short" in capfd.readouterr().err


@pytest.mark.parametrize(("args", "said"), [
    (["--since", "yesterday"], "--since 'yesterday' is not a date: give it as YYYY-MM-DD, such as 2026-12-07"),
    (["--until", "2027-13-01"], "--until '2027-13-01' is not a date: give it as YYYY-MM-DD, such as 2026-12-07"),
    (["--since", "2027-1-5"], "--since '2027-1-5' is not a date: give it as YYYY-MM-DD, such as 2026-12-07"),
    (["--since", "2027-01-15", "--until", "2027-01-14"], "--until 2027-01-14 is before --since 2027-01-15"),
])
def test_dates_that_cannot_be(site, answer, capfd, args, said):
    assert server_hours(*args) == 2
    assert capfd.readouterr().err == f"server-hours: {said}\n"
    assert site.ssh_calls() == []


@pytest.mark.parametrize("short", ["--sin", "--unt", "--serv", "--js", "--sett"])
def test_a_shortened_flag_is_refused(site, answer, capfd, short):
    assert server_hours(short, "2027-01-14") == 2
    assert site.ssh_calls() == []


# the program itself

def test_the_help_names_every_exit_code(capfd):
    assert server_hours("--help") == 0
    said = capfd.readouterr().out
    assert re.findall(r"^  (\d+) ", said, re.MULTILINE) == ["0", "2", "145", "146", "147", "148", "149"]


def test_the_program_runs(site, answer):
    done = subprocess.run([PROGRAM, "--json"], capture_output=True, text=True, check=False)
    assert (done.returncode, done.stderr) == (0, "")
    assert json.loads(done.stdout)["running"]["id"] == RUNNING["id"]


def test_the_time_of_the_period_is_utc_whatever_the_mac_s_zone(site, answer, capfd, monkeypatch):
    monkeypatch.setenv("TZ", "Asia/Kolkata")
    assert server_hours("--since", "2027-01-15") == 0
    assert "gex, 2027-01-15 00:00Z to 2027-01-15 08:00Z" in capfd.readouterr().out
    assert at("15 00:00") == NOW - 8 * 3600
