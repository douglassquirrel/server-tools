"""Tier 2: vmiao-server and ning-server once AWS or Nebius was asked to start or to stop a server that costs money: a lost answer is no refusal, every end says what is not known, and an unattended stop asks again."""
import errno
import json
import os
import signal
import subprocess

import pytest
from conftest import NING_ADDRESS, OLD_ADDRESS

from servertools import awsserver, nebiusserver

LOST = 'Could not connect to the endpoint URL: "https://example.invalid/"'
IDLE = {"reservation": None, "running": None, "waiting": [], "reservations_waiting": [], "memory": None, "ended": []}


class Vmiao:
    prog, name, provider, module = "vmiao-server", "aws", "AWS", awsserver
    looks = "describe-instances"

    def __init__(self, site):
        self.site = site
        self.states = {"off": "stopped", "starting": "pending", "on": ("running", OLD_ADDRESS), "stopping": "stopping"}
        self.answers = {
            "done": (0, ""),
            "lost": (255, f"\n{LOST}\n"),
            "server fault": (254, "\nAn error occurred (InternalError) when calling the StopInstances operation: An internal error has occurred\n"),
            "busy": (254, "\nAn error occurred (RequestLimitExceeded) when calling the StopInstances operation: Request limit exceeded.\n"),
            "refused": (254, "\nAn error occurred (UnauthorizedOperation) when calling the StartInstances operation: You are not authorized.\n")}

    def set(self, *states):
        self.site.describe(*(self.states[state] for state in states))

    def is_power(self, argv, verb):
        return os.path.basename(argv[0]) == "aws" and f"{verb}-instances" in argv


class Ning:
    prog, name, provider, module = "ning-server", "ning", "Nebius", nebiusserver
    looks = "compute-instance-get"

    def __init__(self, site):
        self.site = site
        self.states = {"off": "STOPPED", "starting": "STARTING", "on": ("RUNNING", NING_ADDRESS), "stopping": "STOPPING"}
        self.answers = {
            "done": (0, ""),
            "lost": (20, f"Error: rpc error: code = Unavailable desc = {LOST}\n"),
            "server fault": (5, "Error: rpc error: code = Internal desc = internal error\n"),
            "busy": (23, "Error: rpc error: code = ResourceExhausted desc = too many requests\n"),
            "refused": (15, "Error: rpc error: code = PermissionDenied desc = permission denied\n")}

    def set(self, *states):
        self.site.instance(*(self.states[state] for state in states))

    def is_power(self, argv, verb):
        return os.path.basename(argv[0]) == "nebius" and argv[argv.index("-p") + 2:][:3] == ["compute", "instance", verb] if "-p" in argv else False


@pytest.fixture(params=[Vmiao, Ning], ids=["vmiao", "ning"])
def rented(request, clock, monkeypatch, capfd):
    """One of the two commands on its invented server: `answer` says what each asking to start or stop gets, and what is so afterwards."""
    server = request.param(request.getfixturevalue({Vmiao: "aws_site", Ning: "ning_site"}[request.param]))
    real, server.asked, server.script = subprocess.run, [], []

    def run(argv, *args, **more):
        verb = next((verb for verb in ("start", "stop") if server.is_power(argv, verb)), None)
        if verb is None:
            return real(argv, *args, **more)
        server.asked.append(clock.now())
        what, afterwards = server.script[min(len(server.asked), len(server.script)) - 1]
        afterwards()
        if what == "timeout":
            raise subprocess.TimeoutExpired(argv, 300)
        code, err = server.answers[what]
        return subprocess.CompletedProcess(argv, code, "{}\n" if code == 0 else "", err)

    monkeypatch.setattr(subprocess, "run", run)

    def answer(*script):
        """Each a kind of answer and the states that are seen from then on (none: as they were), or a function to be run then."""
        for what, *states in script:
            server.script.append((what, states[0] if states and callable(states[0]) else (lambda states=states: server.set(*states)) if states else lambda: None))

    def go(*words):
        site = server.site
        site.dialog(out=f"button returned:{'Allow' if words[0] == 'allow-stop' else words[0].capitalize()}, gave up:false\n")
        try:
            code = server.module.main(list(words), clock=clock)
        except KeyboardInterrupt:          # it would end pytest itself
            pytest.fail("it ended in a traceback")
        server.out, server.err = capfd.readouterr()
        return code

    server.answer, server.go = answer, go
    return server


def not_known(server, verb):
    return {
        "start": f"{server.prog}: it is not known whether {server.name} starts: it may be running, and costing: look with  {server.prog} state\n",
        "stop": f"{server.prog}: it is not known whether {server.name} stops: it may still be running, and costing: look with  {server.prog} state\n"}[verb]


def asked_and_not_seen(server, verb):
    return {
        "start": f"{server.prog}: {server.name} was asked to start: it may be running, and costing: look with  {server.prog} state\n",
        "stop": f"{server.prog}: {server.name} was asked to stop, and was not seen to: it may still be running, and costing: look with  {server.prog} state\n"}[verb]


def look_fails(server, *numbers):
    """Those looks (counted from the last time that the states were set) get no answer."""
    code, err = server.answers["lost"]
    for number in numbers:
        server.site.answer(server.looks, number, exit=code, err=err)


# --- the answer to the asking is lost

@pytest.mark.parametrize("how", ["lost", "server fault", "timeout"])
@pytest.mark.parametrize(("verb", "before"), [("start", "off"), ("stop", "on")])
def test_a_lost_answer_is_no_refusal_and_what_is_not_known_is_said(rented, verb, before, how):
    rented.set(before)
    rented.answer((how,))
    assert rented.go(verb) == 174
    first, *rest = rented.err.splitlines(keepends=True)
    assert first.startswith(f"{rented.prog}: {rented.provider} did not answer when it was asked to {verb} {rented.name} (")
    assert how != "timeout" or first.endswith("(no answer in 5 minutes)\n")
    assert "".join(rest) == not_known(rented, verb)
    assert "refused" not in rented.err + rented.site.log_text() and len(rented.asked) == 1


@pytest.mark.parametrize(("verb", "before", "after", "last"), [("start", "off", ("off", "starting", "on"), "running at"), ("stop", "on", ("on", "stopping", "off"), "stopped")])
def test_a_start_or_stop_that_was_taken_though_its_answer_was_lost_goes_on(rented, verb, before, after, last):
    rented.set(before)
    rented.answer(("lost", *after))
    assert rented.go(verb) == 0
    assert rented.err == "" and f"{rented.name}: {last}" in rented.out.replace(f"{rented.name} is {last}", f"{rented.name}: {last}")
    assert len(rented.asked) == 1


def test_a_refusal_is_said_as_one_and_nothing_is_left_open(rented):
    rented.set("off")
    rented.answer(("refused",))
    assert rented.go("start") == 174
    assert f"{rented.provider} refused to start" in rented.err and "not known" not in rented.err and rented.err.count("\n") == 1


@pytest.mark.parametrize("code", [1, 5, 6, 11, 12, 20, 51, 55, 60])
def test_a_code_of_nebius_that_does_not_say_whether_it_was_taken_is_no_refusal(ning_site, clock, capfd, code):
    ning_site.instance("STOPPED")
    ning_site.dialog()
    ning_site.fails("compute-instance-start", 1, code, "Odd desc = an odd thing")
    assert nebiusserver.main(["start"], clock=clock) == 174
    assert capfd.readouterr().err == ("ning-server: Nebius did not answer when it was asked to start ning (exit "
                                      f"{code}: rpc error: code = Odd desc = an odd thing)\n" + not_known(Ning, "start"))


@pytest.mark.parametrize("code", [2, 13, 15, 17, 21, 22, 24])
def test_a_code_of_nebius_that_says_no_is_a_refusal(ning_site, clock, capfd, code):
    ning_site.instance("STOPPED")
    ning_site.dialog()
    ning_site.fails("compute-instance-start", 1, code, "Odd desc = an odd thing")
    assert nebiusserver.main(["start"], clock=clock) == 174
    err = capfd.readouterr().err
    assert err.startswith("ning-server: Nebius refused ") and "not known" not in err


# --- while it waits

@pytest.mark.parametrize(("verb", "before", "passing", "after"), [("start", "off", "starting", "on"), ("stop", "on", "stopping", "off")])
def test_a_look_that_fails_is_passed_over_and_said_once(rented, verb, before, passing, after):
    rented.set(before)
    rented.answer(("done", lambda: (rented.set(passing, passing, passing, passing, after), look_fails(rented, 2, 3))))
    assert rented.go(verb) == 0
    assert rented.err == ""
    assert [line for line in rented.out.splitlines() if "asking again" in line] == [
        line for line in rented.out.splitlines() if line.startswith(f"{rented.provider} could not be asked how {rented.name} is (")]
    assert rented.out.count("asking again") == 1


@pytest.mark.parametrize(("verb", "before", "passing"), [("start", "off", "starting"), ("stop", "on", "stopping")])
def test_looks_that_fail_to_the_end_say_what_is_not_known(rented, clock, verb, before, passing):
    rented.set(before)
    rented.answer(("done", lambda: (rented.set(passing), look_fails(rented, 1))))
    begun = clock.now()
    assert rented.go(verb) == 176
    first, *rest = rented.err.splitlines(keepends=True)
    assert first.startswith(f"{rented.prog}: {rented.provider} could not be asked how {rented.name} is, 10 minutes after it was asked to {verb} it: ")
    assert "".join(rest) == asked_and_not_seen(rented, verb)
    assert 600 <= clock.now() - begun < 620


@pytest.mark.parametrize(("verb", "before", "passing", "cost"), [("start", "off", "starting", "it may cost money once it runs"), ("stop", "on", "stopping", "it costs money until it has stopped")])
@pytest.mark.parametrize("rented", [Ning], indirect=True)          # vmiao-server says it since long: test_vmiao_server_start.py and _stop.py
def test_after_ten_minutes_ning_server_says_what_it_costs_too(rented, verb, before, passing, cost):
    rented.set(before)
    rented.answer(("done", passing))
    assert rented.go(verb) == 176
    assert rented.err == f"{rented.prog}: {rented.name} is still {passing} after 10 minutes: look with  {rented.prog} state; {cost}\n"


@pytest.mark.parametrize("how", ["ctrl-c", "the window closes"])
@pytest.mark.parametrize(("verb", "before", "passing"), [("start", "off", "starting"), ("stop", "on", "stopping")])
def test_ended_by_hand_while_it_waits_it_says_that_the_server_may_cost(rented, clock, verb, before, passing, how):
    def end():
        if how == "ctrl-c":
            raise KeyboardInterrupt
        handler = signal.getsignal(signal.SIGHUP)
        assert callable(handler), "a closed window would end it with nothing said"
        handler(signal.SIGHUP, None)

    handlers = [signal.getsignal(number) for number in (signal.SIGHUP, signal.SIGTERM)]
    rented.set(before)
    rented.answer(("done", passing))
    clock.at(12, end)
    assert rented.go(verb) == 130
    assert rented.err == (f"{rented.prog}: stopped before the end: what was asked of {rented.provider} may still go on: look with  {rented.prog} state\n"
                          + asked_and_not_seen(rented, verb))
    assert asked_and_not_seen(rented, verb).split(": ", 1)[1].strip() in rented.site.log_text()
    assert [signal.getsignal(number) for number in (signal.SIGHUP, signal.SIGTERM)] == handlers


@pytest.mark.parametrize("rented", [Vmiao, Ning], indirect=True)
def test_ended_by_hand_before_anything_was_asked_it_says_nothing_of_a_cost(rented, monkeypatch):
    def ends(_run):
        raise KeyboardInterrupt

    monkeypatch.setattr(rented.module.Run, "describe", ends)
    assert rented.go("state") == 130
    assert "costing" not in rented.err and rented.err.count("\n") == 1


@pytest.mark.parametrize(("verb", "before", "after"), [("start", "off", ("starting", "on")), ("stop", "on", ("stopping", "off"))])
def test_a_record_that_takes_nothing_once_it_was_asked_is_said_and_gone_on_without(rented, verb, before, after):
    def full():
        [record] = [path for path in rented.site.log.iterdir() if path.suffix == ".log"]
        record.chmod(0o400)
        rented.set(*after)

    rented.set(before)
    rented.answer(("done", full))
    assert rented.go(verb) == 0
    assert rented.err.endswith("cannot be written (Permission denied): going on without it\n") and rented.err.count("\n") == 1


def test_an_error_that_nobody_expected_once_it_was_asked_is_said_with_what_is_not_known(rented, monkeypatch):
    def odd(*_args, **_more):
        raise OSError(errno.EIO, "Input/output error")

    from servertools import serverpower
    monkeypatch.setattr(serverpower, "wait_for", odd)
    rented.set("off")
    rented.answer(("done", "starting"))
    assert rented.go("start") == 184
    assert rented.err == f"{rented.prog}: it failed itself (OSError: [Errno 5] Input/output error)\n" + asked_and_not_seen(rented, "start")


def test_a_server_that_goes_another_way_after_the_start_may_cost_too(rented):
    odd = {"AWS": "shutting-down", "Nebius": "ERROR"}[rented.provider]
    rented.states = {**rented.states, "odd": odd}
    rented.set("off")
    rented.answer(("done", "odd"))
    assert rented.go("start") == 176
    assert rented.err == (f"{rented.prog}: {rented.name} is {odd.lower()}, which was not expected: tell Squirrel\n" + asked_and_not_seen(rented, "start"))


# --- a stop that nobody is there for

def allowed(server):
    assert server.go("allow-stop") == 0
    server.set("on")


def ok_files(server):
    return sorted(path.name.partition("-stop-allowed.json")[2] for path in server.site.log.iterdir() if "stop-allowed" in path.name)


@pytest.mark.parametrize("how", ["lost", "timeout", "server fault", "busy"])
def test_an_unattended_stop_asks_again_under_the_same_ok(rented, clock, how):
    allowed(rented)
    rented.answer((how,), (how,), ("done", "stopping", "off"))
    assert rented.go("stop", "--unattended") == 0
    assert len(rented.asked) == 3 and rented.asked[1] - rented.asked[0] >= 60
    assert rented.out.endswith(f"asked {rented.provider} to stop {rented.name}\n{rented.name}: stopped\n") and rented.err == ""
    assert ok_files(rented) == [".used"]


def test_an_unattended_stop_whose_answer_was_lost_is_not_asked_again_once_the_server_is_seen_to_stop(rented):
    allowed(rented)
    rented.answer(("lost", "on", "stopping", "off"), ("refused",))
    assert rented.go("stop", "--unattended") == 0
    assert len(rented.asked) == 1 and rented.err == ""


def test_an_unattended_stop_that_is_refused_is_asked_once(rented):
    allowed(rented)
    rented.answer(("refused",))
    assert rented.go("stop", "--unattended") == 174
    first, *rest = rented.err.splitlines(keepends=True)
    assert len(rented.asked) == 1 and f"{rented.provider} refused to stop" in first
    assert "".join(rest) == f"{rented.prog}: {rented.name} was not stopped: it runs on, and costs\n"


def test_an_unattended_stop_gives_up_after_ten_minutes_and_says_what_is_not_known(rented, clock):
    allowed(rented)
    rented.answer(("lost",))
    begun = clock.now()
    assert rented.go("stop", "--unattended") == 174
    assert 5 <= len(rented.asked) <= 11 and 480 <= clock.now() - begun <= 660
    first, *rest = rented.err.splitlines(keepends=True)
    assert first.startswith(f"{rented.prog}: {rented.provider} did not answer when it was asked to stop {rented.name} (")
    assert "".join(rest) == not_known(rented, "stop")


def test_a_refusal_that_passes_and_does_not_is_said_as_the_refusal_that_it_is(rented):
    allowed(rented)
    rented.answer(("busy",))
    assert rented.go("stop", "--unattended") == 174
    assert len(rented.asked) >= 5
    first, *rest = rented.err.splitlines(keepends=True)
    assert f"{rented.provider} refused to stop" in first and "".join(rest) == f"{rented.prog}: {rented.name} was not stopped: it runs on, and costs\n"


def test_work_that_began_between_two_askings_is_not_cut_off(rented):
    def work():
        (rented.site.test_dir / "answers" / "card.out").write_text(json.dumps(dict(IDLE, running={"id": 7, "who": "film"})), encoding="utf-8")

    allowed(rented)
    rented.answer(("lost", work), ("done", "stopping", "off"))
    assert rented.go("stop", "--unattended") == 181
    assert rented.err == (f"{rented.prog}: an unattended stop would cut off work on the card (job 7 running for film), which began while it was asked: not asked again; "
                          f"the OK given ahead is used\n" + not_known(rented, "stop"))
    assert len(rented.asked) == 1


@pytest.mark.parametrize("how", ["busy", "refused"])
def test_a_stop_by_hand_is_asked_once(rented, how):
    rented.set("on")
    rented.answer((how,))
    assert rented.go("stop") == 174
    assert len(rented.asked) == 1
    assert rented.err.splitlines()[-1] == f"{rented.prog}: {rented.name} was not stopped: it runs on, and costs"


def test_an_unattended_stop_is_not_asked_again_before_it_is_known_what_runs_there(rented, clock):
    """The look at the server fails for two minutes, and nobody can say what is on the card: asked again only once it can be told."""
    allowed(rented)
    rented.answer(("busy", lambda: (rented.set("on", "on", "on"), look_fails(rented, 1, 2))), ("done", "stopping", "off"))
    assert rented.go("stop", "--unattended") == 0
    assert len(rented.asked) == 2 and rented.asked[1] - rented.asked[0] >= 180


UNREACHED = {
    "no line": (lambda site: site.known_hosts.write_text("198.51.100.1 ssh-ed25519 AAAAother\n", encoding="utf-8"),
                "has no line in", "it has no line in known_hosts that can be read"),
    "no known_hosts": (lambda site: site.known_hosts.unlink(), "cannot be read", "it has no line in known_hosts that can be read"),
    "no key": (lambda site: (site.project / "keys" / "id_example").unlink(), "cannot be read", "its ssh key cannot be read"),
}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("missing", list(UNREACHED))
def test_a_stop_goes_on_without_what_only_ssh_needs_and_connects_to_nothing(rented, missing):
    take_away, why, problem = UNREACHED[missing]
    take_away(rented.site)
    rented.set("on", "stopping", "off")
    rented.answer(("done",))
    assert rented.go("stop") == 0
    assert rented.out == f"card: could not be asked ({problem}); whether a run of server-job goes cannot be told\nasked {rented.provider} to stop {rented.name}\n{rented.name}: stopped\n"
    assert rented.err.startswith(f"{rented.prog}: ") and why in rented.err
    assert rented.err.endswith(" (not needed to stop the server: going on)\n") and rented.err.count("\n") == 1
    assert "What is on the card could not be asked." in " ".join(rented.site.calls("osascript")[0])
    assert rented.site.calls("ssh") == []


@pytest.mark.parametrize("missing", list(UNREACHED))
def test_an_unattended_stop_that_cannot_ask_the_card_for_want_of_them_keeps_the_ok(rented, missing):
    allowed(rented)
    UNREACHED[missing][0](rented.site)
    assert rented.go("stop", "--unattended") == 181
    assert f"cannot tell what is on the card ({UNREACHED[missing][2]}): not stopped; the OK given ahead is kept" in rented.err
    assert rented.asked == [] and ok_files(rented) == [""] and rented.site.calls("ssh") == []


@pytest.mark.parametrize("verb", ["start", "state", "allow-stop"])
@pytest.mark.parametrize("missing", list(UNREACHED))
def test_every_other_verb_is_still_refused_without_them(rented, missing, verb):
    UNREACHED[missing][0](rented.site)
    assert rented.go(verb) == 171
    assert UNREACHED[missing][1] in rented.err and rented.asked == []


# --- what a reader of the first form found

FRONT = "\nAn error occurred ({}) when calling the StopInstances operation (reached max retries: 2): Service Unavailable\n"


@pytest.mark.parametrize("code", ["500", "502", "503", "504", "ServerInternal"])
@pytest.mark.parametrize("rented", [Vmiao], indirect=True)
def test_a_fault_of_awss_front_that_comes_with_no_code_of_its_own_is_no_refusal(rented, code):
    rented.answers["front"] = (254, FRONT.format(code))
    allowed(rented)
    rented.answer(("front",), ("done", "stopping", "off"))
    assert rented.go("stop", "--unattended") == 0
    assert len(rented.asked) == 2 and "refused" not in rented.site.log_text()


@pytest.mark.parametrize("code", [3, 7])
def test_a_code_of_nebius_that_a_further_call_may_have_is_looked_at_before_it_is_believed(ning_site, clock, capfd, code):
    ning_site.instance("STOPPED", "STOPPED", "STARTING", "RUNNING")
    ning_site.dialog()
    ning_site.fails("compute-instance-start", 1, code, "Odd desc = an odd thing")
    assert nebiusserver.main(["start"], clock=clock) == 0
    ning_site.instance("STOPPED")
    ning_site.fails("compute-instance-start", 2, code, "Odd desc = an odd thing")
    capfd.readouterr()
    assert nebiusserver.main(["start"], clock=clock) == 174
    err = capfd.readouterr().err
    assert err.startswith("ning-server: Nebius refused ") and err.endswith(not_known(Ning, "start"))


@pytest.fixture
def logins(tmp_path, monkeypatch):
    """Who is logged in on the server: `logins(line, ...)`, or None where it cannot be told."""
    path = tmp_path / "logged in"
    monkeypatch.setenv("AFTER_TEST_WHO", str(path))
    path.write_text("squirrel pts/0 2027-01-15 07:00 (203.0.113.99)\n", encoding="utf-8")

    def more(*lines):
        path.write_text(path.read_text(encoding="utf-8") + "".join(f"{line}\n" for line in lines), encoding="utf-8")
    return more


def test_an_unattended_stop_is_not_asked_again_once_somebody_has_logged_in(rented, logins):
    """The login of before, which whoever gave the order knew of, is none; a second one of the same account is."""
    allowed(rented)
    rented.answer(("busy",), ("busy", lambda: logins("squirrel pts/1 2027-01-15 08:01 (203.0.113.98)")), ("done", "stopping", "off"))
    assert rented.go("stop", "--unattended") == 181
    assert len(rented.asked) == 2
    assert rented.err.splitlines()[0] == (f"{rented.prog}: an unattended stop would cut off a login (squirrel pts/1), which began while it was asked: "
                                          "not asked again; the OK given ahead is used")


@pytest.mark.parametrize("rented", [Vmiao], indirect=True)
def test_an_unattended_stop_is_not_asked_again_of_a_server_that_was_started_anew(rented):
    def anew():
        rented.site.answer("describe-instances", 1, out=json.dumps({"State": "running", "PublicIpAddress": OLD_ADDRESS, "LaunchTime": "2027-01-15T08:00:30+00:00"}) + "\n")
        for number in range(2, 9):
            rented.site.answer("describe-instances", number, out=json.dumps({"State": "running", "PublicIpAddress": OLD_ADDRESS, "LaunchTime": "2027-01-15T08:00:30+00:00"}) + "\n")

    allowed(rented)
    rented.answer(("busy", lambda: (rented.set("on"), anew())), ("done", "stopping", "off"))
    assert rented.go("stop", "--unattended") == 181
    assert len(rented.asked) == 1 and "would cut off a new start of the server, which began while it was asked" in rented.err


def test_a_closed_window_is_not_heard_under_nohup(rented, clock):
    before = signal.signal(signal.SIGHUP, signal.SIG_IGN)
    try:
        rented.set("off")
        rented.answer(("done", "starting", "starting", "starting", "on"))
        clock.at(12, lambda: signal.raise_signal(signal.SIGHUP))
        assert rented.go("start") == 0
        assert signal.getsignal(signal.SIGHUP) is signal.SIG_IGN
    finally:
        signal.signal(signal.SIGHUP, before)


@pytest.mark.parametrize("rented", [Vmiao, Ning], indirect=True)
def test_a_server_that_runs_without_an_address_is_said_to_cost(rented):
    rented.states = {**rented.states, "bare": (rented.states["on"][0], None)}
    rented.set("off")
    rented.answer(("done", "starting", "bare"))
    assert rented.go("start") == 176
    assert rented.err == f"{rented.prog}: {rented.name} runs, and costs, but had no public address after 10 minutes: look with  {rented.prog} state\n"


@pytest.mark.parametrize(("verb", "before", "passing", "after"), [("start", "off", "starting", "on"), ("stop", "on", "stopping", "off")])
def test_a_first_look_that_still_shows_the_old_state_does_not_end_the_wait(rented, verb, before, passing, after):
    rented.set(before)
    rented.answer(("done", before, before, passing, after))
    assert rented.go(verb) == 0
    assert rented.err == ""


@pytest.mark.parametrize(("verb", "before"), [("start", "off"), ("stop", "on")])
def test_a_server_that_stays_as_it_was_ends_the_wait_after_half_a_minute(rented, clock, verb, before):
    rented.set(before)
    rented.answer(("done", before))
    begun = clock.now()
    assert rented.go(verb) == 176
    assert "which was not expected" in rented.err and 30 <= clock.now() - begun <= 40


def test_a_second_signal_while_it_ends_takes_no_word_of_the_end(rented, clock, monkeypatch):
    """A window that closes may say so twice: the second one came before the record's line, or before the key's folder was gone."""
    let_go = rented.module.Run.let_go
    monkeypatch.setattr(rented.module.Run, "let_go", lambda run: (signal.raise_signal(signal.SIGHUP), let_go(run)))
    rented.set("on")
    rented.answer(("done", "stopping"))
    clock.at(12, lambda: signal.raise_signal(signal.SIGHUP))
    assert rented.go("stop") == 130
    assert "ended (130): " in rented.site.log_text().splitlines()[-1]


def test_a_screen_that_is_gone_ends_neither_the_asking_nor_the_wait(rented, monkeypatch, capfd):
    class Gone:
        def write(self, _text):
            raise BrokenPipeError(errno.EPIPE, "Broken pipe")

        def fileno(self):
            raise OSError(errno.EBADF, "Bad file descriptor")

        def flush(self):
            self.write("")

    allowed(rented)
    rented.answer(("busy",), ("done", "stopping", "off"))
    monkeypatch.setattr("sys.stdout", Gone())
    assert rented.go("stop", "--unattended") == 0
    assert len(rented.asked) == 2 and rented.site.log_text().splitlines()[-1].endswith("stop: stopped")
