"""Tier 2: card's `SANDBOX=SET` line in a service file (model-manager's Request 49, item 3; PLAN.md, "server-boot mount, server-boot add --sandbox,
card's SANDBOX= and run --no-output", and open question 119).

A service with the line is started in a transient systemd unit with the set's sandbox, not as a plain child or a SCOPE scope:
    systemd-run --quiet --collect --unit=card-svc-NAME -p Type=oneshot -p RemainAfterExit=yes -p PROPERTY ... -- START...
(Type=oneshot with RemainAfterExit=yes keeps the unit active while START's long-lived children live in its cgroup; the properties are
sandboxset.properties of the set read from sandboxset.SET_FOLDER/SET.conf, test_sandbox_set.py). Its STOP is `systemctl stop card-svc-NAME`
first, then the service's own STOP; a systemctl that fails (the unit is not there: the service was started another way) changes nothing. A set
with no file, or a wrong one, makes the service unusable, said at `card services`, `card services --check` and `card run --uses`. A start whose
memory disk is not mounted (cardload.is_mounted) is refused plainly, before anything is started.

systemd-run and systemctl are stand-ins (tests/stubs/sandbox, on PATH only here): systemd-run records its arguments and runs what follows its
`--`; systemctl writes its call into the log where the services' STOP also write, so that the order shows."""
import json
import os
import shlex

import pytest
from conftest import START, STUBS, card_main, read_state, write_state

from servertools import card, cardload, typed

SET = "MEMORY=/run/casual\nALLOW=/data/card-queue\n"
PROPERTIES = ["ProtectSystem=strict", "ProtectHome=read-only", "PrivateTmp=yes", "NoNewPrivileges=yes", "PrivateDevices=no",
              "ReadWritePaths=/run/casual /data/card-queue"]


def properties_words():
    return [word for prop in PROPERTIES for word in ("-p", prop)]


def transient(name):
    return ["--quiet", "--collect", f"--unit=card-svc-{name}", "-p", "Type=oneshot", "-p", "RemainAfterExit=yes", *properties_words(), "--"]


@pytest.fixture
def sets(tmp_path, monkeypatch):
    """A folder of set files in a place of the test's own, with casual in it, and /run/casual mounted."""
    from servertools import sandboxset
    path = tmp_path / "card-sandbox"
    path.mkdir()
    (path / "casual.conf").write_text(SET, encoding="utf-8")
    os.chmod(path / "casual.conf", 0o644)
    monkeypatch.setattr(sandboxset, "SET_FOLDER", path)
    monkeypatch.setattr(cardload, "is_mounted", lambda mount: True, raising=False)
    monkeypatch.setattr(cardload, "running_user", lambda: (0, "root"), raising=False)
    return path


@pytest.fixture
def marks(tmp_path):
    path = tmp_path / "marks"
    path.mkdir()
    return path


@pytest.fixture
def stubs(tmp_path, monkeypatch):
    """systemd-run and systemctl, the stand-ins; the call log and the order log are given back."""
    monkeypatch.setenv("CARD_TEST_SYSTEMD_RUN_LOG", str(tmp_path / "systemd-run calls"))
    monkeypatch.setenv("CARD_TEST_ORDER_LOG", str(tmp_path / "order"))
    monkeypatch.delenv("CARD_TEST_SYSTEMCTL_CODE", raising=False)
    monkeypatch.setenv("PATH", f"{STUBS / 'sandbox'}:{os.environ['PATH']}")
    return tmp_path


def calls(stubs):
    log = stubs / "systemd-run calls"
    if not log.exists():
        return []
    return [call.split("\0")[:-1] for call in log.read_bytes().decode("utf-8").split("\036")[:-1]]


def order(stubs):
    log = stubs / "order"
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def install(folder, marks, stubs, names=("alpha",), sandbox="casual", start=None):
    """One service for each name: START puts a mark HEALTH answers to, STOP takes it away and writes `STOP NAME` in the order log."""
    q = shlex.quote
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    for name in names:
        mark = q(str(marks / f"{name}.up"))
        log = q(str(stubs / "order"))
        start_line = start or "sh -c " + q("touch " + mark)
        stop_line = "sh -c " + q(f"echo STOP {name} >> {log}; rm -f {mark}")
        text = (f"START={start_line}\nSTOP={stop_line}\nHEALTH=test -e {mark}\nMAINTAINER=model-manager-tools\n"
                + (f"SANDBOX={sandbox}\n" if sandbox else ""))
        (path / f"{name}.conf").write_text(text, encoding="utf-8")
        os.chmod(path / f"{name}.conf", 0o644)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    write_state(folder)


def up(marks, *names):
    for name in names:
        (marks / f"{name}.up").touch()


def start_used(clock, folder, uses):
    job = {"id": 5, "who": "model-manager-tools", "uses": list(uses), "keeps": []}
    return cardload.start_used(card.Folder(str(folder)), job, clock)


def stop_unused(clock, folder, uses=()):
    job = {"id": 5, "who": "model-manager-tools", "uses": list(uses), "keeps": []}
    return cardload.stop_unused(card.Folder(str(folder)), job, clock)


def record_loaded(folder, name):
    state = read_state(folder)
    state["loaded"] = {name: {"since": START - 3600, "job": 1}}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


# START

def test_a_sandboxed_service_starts_in_a_transient_unit_with_the_sets_properties(clock, folder, marks, stubs, sets):
    install(folder, marks, stubs)
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    [call] = calls(stubs)
    assert call[:len(transient("alpha"))] == transient("alpha")
    assert call[len(transient("alpha")):len(transient("alpha")) + 2] == ["sh", "-c"]
    assert (marks / "alpha.up").exists()


def test_the_set_is_read_afresh_at_each_start(clock, folder, marks, stubs, sets):
    install(folder, marks, stubs)
    (sets / "casual.conf").write_text("MEMORY=/run/casual\n", encoding="utf-8")
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    [call] = calls(stubs)
    assert call[call.index("--") - 1] == "ReadWritePaths=/run/casual"


def test_the_sandbox_wins_over_scope_yes(clock, folder, marks, stubs, sets):
    install(folder, marks, stubs)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SCOPE=yes\n")
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    [call] = calls(stubs)
    assert "--scope" not in call and "--unit=card-svc-alpha" in call


def test_a_service_with_no_sandbox_starts_as_before(clock, folder, marks, stubs):
    install(folder, marks, stubs, sandbox=None)
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert calls(stubs) == []
    assert (marks / "alpha.up").exists()


def test_a_memory_disk_that_is_not_mounted_refuses_the_start_plainly(clock, folder, marks, stubs, sets, monkeypatch):
    install(folder, marks, stubs)
    monkeypatch.setattr(cardload, "is_mounted", lambda mount: mount != "/run/casual")
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["alpha"])
    assert (caught.value.code, caught.value.message) == (
        130, f"card: job 5: alpha is sandboxed by casual, and /run/casual is not mounted ({typed.line('server-boot', '--here', 'mount', 'add', '--path', '/run/casual', '--size', 'SIZE', '--mode', 'MODE', '--owner', 'OWNER')} makes it): the job is not run.")
    assert calls(stubs) == [] and not (marks / "alpha.up").exists()
    assert order(stubs) == []
    assert "alpha" not in read_state(folder).get("loaded", {})


def test_a_set_that_went_missing_after_the_job_was_queued_refuses_the_start(clock, folder, marks, stubs, sets):
    install(folder, marks, stubs)
    (sets / "casual.conf").unlink()
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["alpha"])
    assert caught.value.code == 130
    assert caught.value.message == (f"card: job 5: sandbox set casual: there is no file {sets}/casual.conf: write one, with MEMORY=/run/NAME "
                                   "and an ALLOW=PATH line for each path that may be written besides: the job is not run.")
    assert calls(stubs) == [] and order(stubs) == []


def test_a_start_that_fails_stops_the_unit_first_and_then_the_service(clock, folder, marks, stubs, sets):
    install(folder, marks, stubs, start="sh -c 'exit 7'")
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["alpha"])
    assert (caught.value.code, caught.value.message) == (130, "card: job 5: alpha's START failed (exit 7): the job is not run.")
    assert order(stubs) == ["systemctl stop card-svc-alpha", "STOP alpha"]


# STOP

def test_the_unit_is_stopped_before_the_services_own_stop(clock, folder, marks, stubs, sets):
    install(folder, marks, stubs)
    up(marks, "alpha")
    record_loaded(folder, "alpha")
    assert stop_unused(clock, folder) == ["alpha"]
    assert order(stubs) == ["systemctl stop card-svc-alpha", "STOP alpha"]
    assert not (marks / "alpha.up").exists()
    assert "alpha" not in read_state(folder).get("loaded", {})


def test_a_unit_that_is_not_there_is_harmless(clock, folder, marks, stubs, sets, monkeypatch):
    monkeypatch.setenv("CARD_TEST_SYSTEMCTL_CODE", "5")
    install(folder, marks, stubs)
    up(marks, "alpha")
    record_loaded(folder, "alpha")
    assert stop_unused(clock, folder) == ["alpha"]
    assert order(stubs) == ["systemctl stop card-svc-alpha", "STOP alpha"]
    assert "alpha" not in read_state(folder).get("loaded", {})


def test_stop_service_without_a_job_stops_the_unit_first_too(folder, marks, stubs, sets):
    install(folder, marks, stubs)
    up(marks, "alpha")
    cardload.stop_service(card.parse_service((folder / "services" / "alpha.conf").read_text(encoding="utf-8"), "alpha"))
    assert order(stubs) == ["systemctl stop card-svc-alpha", "STOP alpha"]


def test_a_stop_needs_no_set_file(clock, folder, marks, stubs, sets):
    """The unit is stopped by its name: the set may have been taken away since the service started, and the service must still be stopped."""
    install(folder, marks, stubs)
    up(marks, "alpha")
    record_loaded(folder, "alpha")
    (sets / "casual.conf").unlink()
    assert stop_unused(clock, folder) == ["alpha"]
    assert order(stubs) == ["systemctl stop card-svc-alpha", "STOP alpha"]
    assert not (marks / "alpha.up").exists()
    assert "alpha" not in read_state(folder).get("loaded", {})


def test_a_service_with_no_sandbox_is_stopped_as_before(clock, folder, marks, stubs):
    install(folder, marks, stubs, sandbox=None)
    up(marks, "alpha")
    record_loaded(folder, "alpha")
    assert stop_unused(clock, folder) == ["alpha"]
    assert order(stubs) == ["STOP alpha"]


# card services, services --check, run --uses

def card_at(clock, folder, *args):
    return card_main(clock, "--dir", str(folder), *args)


def test_services_lists_the_sandbox_of_a_service(clock, folder, marks, stubs, sets, capsys):
    install(folder, marks, stubs)
    assert card_at(clock, folder, "services") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "alpha (model-manager-tools)"
    assert "  sandbox: casual" in out


def test_services_json_has_the_sandbox(clock, folder, marks, stubs, sets, capsys):
    install(folder, marks, stubs)
    assert card_at(clock, folder, "services", "--json") == 0
    assert json.loads(capsys.readouterr().out)["services"][0]["sandbox"] == "casual"


WHY = "sandbox set casual: there is no file {sets}/casual.conf: write one, with MEMORY=/run/NAME and an ALLOW=PATH line for each path that may be written besides"


def test_a_service_whose_set_has_no_file_cannot_be_used(clock, folder, marks, stubs, sets, capsys):
    install(folder, marks, stubs)
    (sets / "casual.conf").unlink()
    assert card_at(clock, folder, "services") == 129
    assert capsys.readouterr().out == "alpha: cannot be used: " + WHY.format(sets=sets) + "\n"


def test_a_service_whose_set_is_wrong_cannot_be_used_naming_the_line(clock, folder, marks, stubs, sets, capsys):
    install(folder, marks, stubs)
    (sets / "casual.conf").write_text("MEMORY=/run/casual\nCOLOUR=red\n", encoding="utf-8")
    assert card_at(clock, folder, "services") == 129
    assert capsys.readouterr().out == ("alpha: cannot be used: sandbox set casual: casual.conf line 2: unknown setting 'COLOUR': "
                                      "a set has MEMORY and ALLOW\n")


def test_a_set_other_than_casual_is_taken_when_its_file_is_there(clock, folder, marks, stubs, sets, capsys):
    install(folder, marks, stubs, sandbox="film")
    (sets / "film.conf").write_text("MEMORY=/run/film\n", encoding="utf-8")
    os.chmod(sets / "film.conf", 0o644)
    assert card_at(clock, folder, "services") == 0
    assert "  sandbox: film" in capsys.readouterr().out


def test_check_refuses_a_service_whose_set_has_no_file(clock, folder, marks, stubs, sets, capsys):
    install(folder, marks, stubs)
    (sets / "casual.conf").unlink()
    assert card_at(clock, folder, "services", "--check", "alpha") == 129
    assert capsys.readouterr().err == "card: service alpha: " + WHY.format(sets=sets) + "\n"


def test_check_of_a_service_with_its_set_is_right(clock, folder, marks, stubs, sets, capsys):
    install(folder, marks, stubs)
    assert card_at(clock, folder, "services", "--check", "alpha") == 0
    assert capsys.readouterr().out.startswith("card: service alpha: the file is right, and its programs are there")


def test_run_refuses_a_job_that_uses_a_service_whose_set_has_no_file(clock, folder, marks, stubs, sets, capsys):
    install(folder, marks, stubs)
    (sets / "casual.conf").unlink()
    assert card_at(clock, folder, "run", "--who", "film", "--name", "t", "--limit", "1m", "--uses", "alpha", "--", "true") == 121
    assert capsys.readouterr().err == "card: --uses alpha: service alpha cannot be used: " + WHY.format(sets=sets) + "\n"
    assert read_state(folder)["jobs"] == []


def test_a_service_with_no_sandbox_needs_no_set_folder(clock, folder, marks, stubs, capsys, monkeypatch, tmp_path):
    from servertools import sandboxset
    install(folder, marks, stubs, sandbox=None)
    monkeypatch.setattr(sandboxset, "SET_FOLDER", tmp_path / "no such folder")
    assert card_at(clock, folder, "services") == 0


# A card run by a user who is not root (qiang's Request 22, item 3; PLAN.md, Settled 191). systemd lets only root start a transient system unit
# (polkit refuses `systemd-run` to anyone else), so card run by `miao` cannot start a service with a `SANDBOX=` line: it says why, before anything
# is started, and what to do (the sandbox comes from server-boot). The user is cardload.running_user() -> (uid, name), asked at each start; a
# service with no `SANDBOX=` line is never refused. Written by Miao (task 161).

NOT_ROOT = ("card: job 5: alpha is sandboxed by casual, and card runs as miao, not root: systemd lets only root start such a unit. "
            f"Start the service with server-boot ({typed.line('server-boot', '--here', 'add', '--who', 'WHO', '--name', 'NAME', '--user', 'miao', '--sandbox', 'casual', '--', 'PROGRAM')}), not with card: the job is not run.")


def test_card_run_by_a_user_who_is_not_root_refuses_a_sandboxed_service_plainly(clock, folder, marks, stubs, sets, monkeypatch):
    install(folder, marks, stubs)
    monkeypatch.setattr(cardload, "running_user", lambda: (1001, "miao"))
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["alpha"])
    assert (caught.value.code, caught.value.message) == (130, NOT_ROOT)
    assert calls(stubs) == [] and not (marks / "alpha.up").exists()
    assert order(stubs) == []
    assert "alpha" not in read_state(folder).get("loaded", {})


def test_the_not_root_message_names_the_user_the_service_and_the_set(clock, folder, marks, stubs, sets, monkeypatch):
    install(folder, marks, stubs, names=("beta",), sandbox="casual")
    monkeypatch.setattr(cardload, "running_user", lambda: (501, "claude-test"))
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["beta"])
    assert caught.value.message == (NOT_ROOT.replace("alpha", "beta").replace("runs as miao", "runs as claude-test")
                                    .replace("--user miao", "--user claude-test"))


def test_root_starts_a_sandboxed_service_as_before(clock, folder, marks, stubs, sets, monkeypatch):
    install(folder, marks, stubs)
    monkeypatch.setattr(cardload, "running_user", lambda: (0, "root"))
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert len(calls(stubs)) == 1 and (marks / "alpha.up").exists()


def test_a_service_with_no_sandbox_is_never_refused_for_the_user(clock, folder, marks, stubs, monkeypatch):
    install(folder, marks, stubs, sandbox=None)
    monkeypatch.setattr(cardload, "running_user", lambda: (1001, "miao"), raising=False)
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
    assert calls(stubs) == [] and (marks / "alpha.up").exists()


def test_a_set_that_is_missing_is_found_first_whoever_runs_card(clock, folder, marks, stubs, sets, monkeypatch):
    install(folder, marks, stubs)
    (sets / "casual.conf").unlink()
    monkeypatch.setattr(cardload, "running_user", lambda: (1001, "miao"))
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["alpha"])
    assert caught.value.code == 130 and caught.value.message.startswith("card: job 5: sandbox set casual: there is no file ")


def test_the_user_is_asked_at_each_start_and_not_remembered(clock, folder, marks, stubs, sets, monkeypatch):
    install(folder, marks, stubs)
    users = iter([(1001, "miao"), (0, "root")])
    monkeypatch.setattr(cardload, "running_user", lambda: next(users))
    with pytest.raises(card.CardError):
        start_used(clock, folder, ["alpha"])
    assert start_used(clock, folder, ["alpha"]) == ["alpha"]
