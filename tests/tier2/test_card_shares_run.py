"""Tier 2: `card run --shares SERVICE` (PLAN.md, "card run --shares SERVICE"; Settled 267): the flag and its refusals, a job that joins others (it starts and stops nothing), what is said, reservations, and,
with real processes, several at once on a service that is started once. The services are invented, as in test_card_gone.py: alpha may be shared by two, beta not at all."""
# ruff: noqa: F811  (fixtures imported from other test files are used as arguments)
import json
import shlex
import subprocess
import sys

import pytest
from conftest import CARD, START, STUBS, card_main, end, other_job, read_state, write_state
from test_card_gone import marks, service, services, write_service  # noqa: F401  (fixtures)
from test_card_scope_user import manager, scope_log  # noqa: F401  (fixtures)

from servertools import cardidle


@pytest.fixture
def shared(folder, services, marks, manager, scope_log, record):
    """card.conf with SCOPE=user, and alpha open to two jobs at once."""
    write_service(services, "alpha", service(marks, "alpha") + "SHARE=2\n")
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SCOPE=user\n")
    return folder


def run(clock, folder, *more, job=("true",)):
    return card_main(clock, "--dir", str(folder), "run", "--who", "film", "--name", "batch", "--limit", "10m", *more, "--", *job)


def sharing(number, process, **more):
    """A job of another card process that shares alpha and runs."""
    kept = {key: more.pop(key) for key in ("who", "limit", "state", "stoppable") if key in more}
    return {**other_job(number, process, **kept), "uses": ["alpha"], "keeps": [], "shares": "alpha", "share_most": 2, **more}


def beside(folder, marks, *jobs, answers=True):
    """The state in which these jobs run, alpha loaded by the first."""
    if answers:
        (marks / "alpha.up").touch()
    write_state(folder, jobs)
    state = read_state(folder)
    state["loaded"] = {"alpha": {"since": START - 60, "job": 1}, "beta": {"since": START - 50, "job": None}}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def said(capsys):
    return capsys.readouterr().err.splitlines()


# The flag, and what is refused at once

@pytest.mark.parametrize("more", [("--shares", "alpha"), ("--uses", "alpha", "--shares", "alpha")])
def test_the_job_keeps_what_it_shares_and_with_how_many_and_uses_it(clock, shared, marks, stand_in_process, more):
    beside(shared, marks, other_job(1, stand_in_process))
    seen = {}
    clock.at(3, lambda: seen.update(read_state(shared)["jobs"][1]))
    clock.at(4, lambda: end(stand_in_process))
    assert run(clock, shared, *more) == 0
    assert (seen["uses"], seen["shares"], seen["share_most"]) == (["alpha"], "alpha", 2)


def test_a_job_without_the_flag_has_nothing_of_it(clock, shared, marks, stand_in_process):
    beside(shared, marks, other_job(1, stand_in_process))
    seen = {}
    clock.at(3, lambda: seen.update(read_state(shared)["jobs"][1]))
    clock.at(4, lambda: end(stand_in_process))
    assert run(clock, shared, "--uses", "alpha") == 0
    assert seen["uses"] == ["alpha"] and not {"shares", "share_most", "preparing"} & set(seen)


@pytest.mark.parametrize("dry", [(), ("--dry-run",)])
@pytest.mark.parametrize("more, code, words", [
    (("--shares", "beta"), 121, "card: --shares beta: service beta may not be shared: its file has no SHARE= (how many jobs may share it at once)"),
    (("--shares", "gamma"), 121, "card: --shares gamma: there is no service 'gamma': the services are alpha and beta"),
    (("--shares", "alpha", "--uses", "beta"), 2, "card: --shares alpha: a job that shares a service uses that one only: leave out --uses beta"),
    (("--shares", "alpha", "--keeps", "alpha"), 2, "card: alpha is named by both --shares and --keeps: a job uses a service or keeps it, not both")])
def test_what_may_not_be_shared_is_refused_and_nothing_is_queued(clock, shared, record, capsys, dry, more, code, words):
    assert run(clock, shared, *more, *dry) == code
    assert said(capsys) == [words]
    assert not (shared / "state.json").exists()


def test_without_scope_it_is_refused_since_the_model_would_end_with_the_job_that_started_it(clock, folder, services, marks, capsys):
    write_service(services, "alpha", service(marks, "alpha") + "SHARE=2\n")
    assert run(clock, folder, "--shares", "alpha") == 121
    assert said(capsys) == ["card: --shares alpha: card.conf has no SCOPE, so a service ends with the job that started it, under the jobs that share it: add SCOPE=user"]


def test_without_a_services_folder_it_is_refused(clock, folder, capsys):
    assert run(clock, folder, "--shares", "alpha") == 121
    assert said(capsys) == ["card: --shares alpha: card.conf names no SERVICES folder"]


def test_the_flag_cannot_be_shortened(clock, shared):
    assert run(clock, shared, "--share", "alpha") == 2


def test_the_help_says_it(clock, capsys):
    card_main(clock, "run", "--help")
    assert "--shares NAME" in capsys.readouterr().out


def test_a_dry_run_says_what_it_would_share_and_beside_whom(clock, shared, marks, stand_in_process, capsys):
    assert run(clock, shared, "--shares", "alpha", "--dry-run") == 0
    assert capsys.readouterr().out == "card: would queue job 1 for film: true (limit 10m, cannot be stopped; shares alpha (at most 2 at once)); nothing ahead of it.\n"
    beside(shared, marks, sharing(1, stand_in_process))
    assert run(clock, shared, "--shares", "alpha", "--dry-run") == 0
    assert capsys.readouterr().out.endswith("; it would start beside job 1.\n")


def test_the_services_are_listed_with_how_many_may_share_them(clock, shared, capsys):
    assert card_main(clock, "--dir", str(shared), "services") == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines.count("  shared by: at most 2 jobs at once") == 1


# A job that joins

def test_it_starts_beside_the_other_and_starts_and_stops_nothing(clock, shared, marks, scope_log, stand_in_process, capsys):
    beside(shared, marks, sharing(1, stand_in_process))
    (marks / "beta.up").touch()      # loaded meanwhile, by hand: not this job's to stop
    assert run(clock, shared, "--shares", "alpha", "--no-wait") == 0
    lines = said(capsys)
    assert lines[:4] == ['card: job 2 "batch" (film) is queued.', "card: job 2 cannot be stopped: a reservation will wait for it to end, at most 10m.",
                         "card: job 2 shares alpha with job 1.", "card: job 2 starts: true"]
    assert not scope_log.exists() and not (marks / "stopped.log").exists()
    state = read_state(shared)
    assert [job["id"] for job in state["jobs"]] == [1] and state["loaded"]["alpha"] == {"since": START - 60, "job": 1}


def test_a_service_that_does_not_answer_is_never_started_again_under_the_others(clock, shared, marks, scope_log, stand_in_process, capsys):
    beside(shared, marks, sharing(1, stand_in_process), answers=False)
    assert run(clock, shared, "--shares", "alpha") == 130
    assert said(capsys)[-1] == "card: job 2: alpha does not answer, and job 1 shares it: it was not started again: the job is not run."
    assert not scope_log.exists() and not (marks / "stopped.log").exists()
    assert [job["id"] for job in read_state(shared)["jobs"]] == [1]


def test_a_service_that_is_only_slow_to_answer_is_asked_again(clock, shared, marks, scope_log, stand_in_process, capsys):
    beside(shared, marks, sharing(1, stand_in_process), answers=False)
    clock.at(8, (marks / "alpha.up").touch)
    assert run(clock, shared, "--shares", "alpha") == 0
    assert "card: job 2 shares alpha with job 1." in said(capsys) and not scope_log.exists()
    assert read_state(shared)["loaded"]["alpha"] == {"since": START - 60, "job": 1}


def test_a_service_that_others_share_stays_on_the_record_when_it_is_silent_at_a_jobs_end(clock, shared, marks, stand_in_process, capsys):
    """Many jobs at once may keep a model too busy to answer for a moment: that is no sign that it is gone."""
    beside(shared, marks, sharing(1, stand_in_process))
    assert run(clock, shared, "--shares", "alpha", job=("rm", str(marks / "alpha.up"))) == 0
    assert not any("alpha is gone" in line for line in said(capsys))
    assert read_state(shared)["loaded"]["alpha"] == {"since": START - 60, "job": 1}


def test_when_the_others_have_ended_meanwhile_it_goes_on_as_a_job_alone_does(clock, shared, marks, scope_log, stand_in_process, capsys):
    beside(shared, marks, sharing(1, stand_in_process), answers=False)
    clock.at(8, lambda: end(stand_in_process))
    assert run(clock, shared, "--shares", "alpha") == 0
    lines = said(capsys)
    assert "card: job 2: starting alpha." in lines and not any("shares alpha with" in line for line in lines)


def test_while_it_gets_the_service_ready_it_is_marked_and_no_more_once_it_runs(clock, shared, marks, services, tmp_path):
    state, at_start = shlex.quote(str(shared / "state.json")), tmp_path / "at-start"
    text = service(marks, "alpha").replace("START=sh -c 'touch", f"START=sh -c 'cp \"{shared / 'state.json'}\" {at_start}; touch")
    write_service(services, "alpha", text + "SHARE=2\n")
    seen = tmp_path / "in-job"
    assert run(clock, shared, "--shares", "alpha", job=("sh", "-c", f"cp {state} {seen}")) == 0
    [starting], [running] = (json.loads(path.read_text(encoding="utf-8"))["jobs"] for path in (at_start, seen))
    assert starting["preparing"] is True and "preparing" not in running


def test_a_third_waits_until_one_of_two_has_ended(clock, shared, marks, stand_in_process, capsys):
    other = subprocess.Popen(["sleep", "300"])
    try:
        beside(shared, marks, sharing(1, stand_in_process), sharing(2, other))
        clock.at(20, lambda: end(stand_in_process))
        assert run(clock, shared, "--shares", "alpha") == 0
    finally:
        end(other)
    lines = said(capsys)
    assert "card: job 3 waits: alpha is shared by 2 jobs, the most that its file allows (SHARE=2)." in lines
    assert "card: job 3 shares alpha with job 2." in lines and clock.now() >= START + 20


# Reservations and status, with several running

@pytest.fixture
def two(shared, marks, stand_in_process):
    """film's job 1, which cannot be stopped, and voices' job 2, which can, share alpha."""
    beside(shared, marks, sharing(1, stand_in_process), sharing(2, stand_in_process, who="voices", stoppable=True))
    return shared


def card(clock, folder, *words):
    return card_main(clock, "--dir", str(folder), *words)


def test_a_reservation_says_what_becomes_of_each(clock, two, capsys):
    assert card(clock, two, "reserve", "15m", "--dry-run") == 0
    assert capsys.readouterr().out == (
        "card: would reserve for ana until 08:15Z. Job 1 (film) cannot be stopped: the reservation waits for it to end, by 08:59Z at the latest. "
        "Job 2 (voices) will be stopped and put back at the head of the queue.\n")


def test_a_reservation_after_the_current_jobs_waits_for_them_all(clock, two, capsys):
    assert card(clock, two, "reserve", "15m", "--after-current", "--dry-run") == 0
    assert capsys.readouterr().out == "card: would reserve for ana for 15m once jobs 1 (film) and 2 (voices) end; they are left to run.\n"
    assert card(clock, two, "reserve", "15m", "--after-current") == 0
    assert capsys.readouterr().out == "card: reserved for ana for 15m once jobs 1 (film) and 2 (voices) end; they are left to run, and end by 08:59Z at the latest.\n"
    assert read_state(two)["reservation"] == {"who": "ana", "until": None, "after_job": 1, "after_jobs": [1, 2], "duration": 900}
    assert card(clock, two, "status") == 0
    assert "Reserved: for ana for 15m once jobs 1 and 2 end." in capsys.readouterr().out.splitlines()


def test_the_holder_whose_own_job_runs_beside_anothers_waits_for_the_other(clock, shared, marks, stand_in_process):
    beside(shared, marks, sharing(1, stand_in_process, who="ana"), sharing(2, stand_in_process))
    assert card(clock, shared, "reserve", "15m", "--after-current") == 0
    assert read_state(shared)["reservation"] == {"who": "ana", "until": None, "after_job": 2, "duration": 900}


def test_status_shows_every_job_that_runs(clock, two, capsys):
    assert card(clock, two, "status") == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("Running")]
    assert lines == ["Running: job 1 (film) since 07:59Z, limit 1h, cannot be stopped; shares alpha (at most 2 at once): make video",
                     "Running: job 2 (voices) since 07:59Z, limit 1h, can be stopped; shares alpha (at most 2 at once): make video"]
    assert card(clock, two, "status", "--json") == 0
    found = json.loads(capsys.readouterr().out)
    assert (found["running"]["id"], [(job["id"], job["short"]) for job in found["running_beside"]]) == (1, [(2, False)])


def test_status_with_one_job_running_has_nothing_new(clock, shared, marks, stand_in_process, capsys):
    beside(shared, marks, other_job(1, stand_in_process))
    assert card(clock, shared, "status", "--json") == 0
    assert "running_beside" not in json.loads(capsys.readouterr().out)


# With real processes and the real clock

def test_three_at_once_two_share_and_the_service_is_started_once(shared, marks, services, scope_log, tmp_path):
    """Each job writes a line when it begins and one when it ends."""
    lines = tmp_path / "lines"
    write_service(services, "alpha", service(marks, "alpha") + "SHARE=2\n")
    main = f"import sys; sys.path.insert(0, {str(CARD.parent)!r}); from servertools import card, cardload; cardload.user_runtime_dir = lambda uid: {str(tmp_path)!r}; sys.exit(card.main(sys.argv[1:]))"
    job = ["sh", "-c", f"echo in >> {lines}; sleep 2; echo out >> {lines}"]
    runs = [subprocess.Popen([sys.executable, "-c", main, "--dir", str(shared), "run", "--who", "film", "--name", f"part {number}", "--limit", "1m", "--shares", "alpha", "--", *job],
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) for number in range(3)]
    heard = [each.communicate(timeout=50)[1] for each in runs]
    assert [each.returncode for each in runs] == [0, 0, 0], heard
    now = most = 0
    for line in lines.read_text(encoding="utf-8").split():
        now += 1 if line == "in" else -1
        most = max(most, now)
    assert (most, now) == (2, 0)
    assert "".join(heard).count(": starting alpha.") == 1 and not (marks / "stopped.log").exists()
    assert "alpha" in read_state(shared)["loaded"]


assert (STUBS / "userscope" / "systemd-run").exists()


# A job that is idle (gardener's Request 41): asked again once its check has answered, as that may take ten seconds

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_an_idle_sharer_goes_on_when_the_waiting_job_started_beside_it_during_the_check(clock, shared, marks, stand_in_process, tmp_path, monkeypatch):
    monkeypatch.setenv("CARD_TEST_MARK", str(tmp_path / "mark"))
    beside(shared, marks, sharing(1, stand_in_process))
    asked = []

    def rewrite(change):
        state = read_state(shared)
        state["jobs"] = change({job["id"]: job for job in state["jobs"]})
        (shared / "state.json").write_text(json.dumps(state), encoding="utf-8")

    def idle(job):
        """While the check runs job 1 ends and job 3 starts in its place."""
        asked.append(job["id"])
        rewrite(lambda jobs: [jobs[2], sharing(3, stand_in_process)])
        return True

    monkeypatch.setattr(cardidle, "says_idle", idle)
    clock.at(8, lambda: rewrite(lambda jobs: [*jobs.values(), sharing(3, stand_in_process, state="waiting", limit=120)]))
    job = (str(STUBS / "long-first-time"),)
    assert run(clock, shared, "--shares", "alpha", "--stoppable", "--idle-check", "check", "--limit", "30s", job=job) == 122
    assert asked == [2]
