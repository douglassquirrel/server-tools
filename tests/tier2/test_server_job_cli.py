"""Tier 2: server-job's command line (Miao task 77c; Settled 115; PLAN.md "server-job"): its flags and their refusals,
the settings and the server checked first, each verb handed to serverjob or serverjobwait (here replaced by recorders),
and the help. What the verbs do is in test_server_job.py and test_server_job_wait.py."""
import subprocess

import pytest
from conftest import STUBS

from servertools import serverjob, serverjobcli, serverjobwait

SERVER_JOB = str(STUBS.parent.parent / "server-job")


@pytest.fixture
def calls(monkeypatch):
    """Each call made of the verbs: (function, the server's name, its arguments after the server's name, its flags);
    each returns 7."""
    made = []

    def recorder(label):
        def record(settings, server, name, *args, **flags):
            assert server["address"] == "203.0.113.7" and "known_hosts" in settings
            made.append((label, name, args, {k: v for k, v in flags.items() if k != "sleep"}))
            return 7
        return record

    for module, names in ((serverjob, ("start", "status", "output", "stop", "list_runs")), (serverjobwait, ("wait",))):
        for name in names:
            monkeypatch.setattr(module, name, recorder(name), raising=False)
    return made


def job(*args):
    return serverjobcli.main([str(arg) for arg in args], sleep=lambda seconds: None)


WHO = ("--who", "in-house-tools", "--name", "ctl")


@pytest.mark.parametrize("argv, call", [
    (("start", *WHO, "--limit", "2h", "--", "/usr/bin/python3", "-u", "ctl.py", "--film", "a b"),
     ("start", ("in-house-tools", "ctl", 7200, 30, ["/usr/bin/python3", "-u", "ctl.py", "--film", "a b"]),
      {"dry_run": False, "run_as": None})),
    (("start", *WHO, "--limit", "90s", "--grace", "2m", "--dry-run", "--", "/bin/true"),
     ("start", ("in-house-tools", "ctl", 90, 120, ["/bin/true"]), {"dry_run": True, "run_as": None})),
    (("status", *WHO), ("status", ("in-house-tools", "ctl"), {"as_json": False})),
    (("status", *WHO, "--json"), ("status", ("in-house-tools", "ctl"), {"as_json": True})),
    (("output", *WHO), ("output", ("in-house-tools", "ctl", 20), {})),
    (("output", *WHO, "--lines", "5"), ("output", ("in-house-tools", "ctl", 5), {})),
    (("output", *WHO, "--all"), ("output", ("in-house-tools", "ctl", "all"), {})),
    (("wait", *WHO), ("wait", ("in-house-tools", "ctl"), {"every": 30})),
    (("wait", *WHO, "--every", "5s"), ("wait", ("in-house-tools", "ctl"), {"every": 5})),
    (("stop", *WHO), ("stop", ("in-house-tools", "ctl"), {"dry_run": False})),
    (("stop", *WHO, "--dry-run"), ("stop", ("in-house-tools", "ctl"), {"dry_run": True})),
    (("list", "--who", "in-house-tools"), ("list_runs", ("in-house-tools",), {})),
])
def test_each_verb_reaches_its_module_for_the_checked_server_and_its_code_is_the_exit(site, calls, argv, call):
    assert job(*argv) == 7
    assert calls == [(call[0], "gex", call[1], call[2])]


def test_the_server_is_named_by_server_when_given(site, calls):
    assert job("--server", "gex", "list", "--who", "film") == 7
    assert calls == [("list_runs", "gex", ("film",), {})]


def test_the_programs_own_flags_after_the_double_dash_are_its_own(site, calls):
    job("start", *WHO, "--limit", "1m", "--", "/bin/sh", "-c", "echo --dry-run --who x", "--limit")
    assert calls[0][2][4] == ["/bin/sh", "-c", "echo --dry-run --who x", "--limit"]
    assert calls[0][3] == {"dry_run": False, "run_as": None}


@pytest.mark.parametrize("argv, message", [
    (("start", *WHO, "--limit", "1m"), "server-job: start needs the program to run, after --"),
    (("start", *WHO, "--", "/bin/true"), "server-job: start needs --limit DURATION"),
    (("start", *WHO, "--limit", "25h", "--", "/bin/true"),
     "server-job: --limit 25h is over 24h, the longest a run may have"),
    (("start", *WHO, "--limit", "1m", "--grace", "11m", "--", "/bin/true"),
     "server-job: --grace 11m is over 10m, the longest a run is given to end"),
    (("start", *WHO, "--limit", "soon", "--", "/bin/true"),
     "server-job: --limit soon is not a duration: give one such as 90s, 45m or 2h"),
    (("wait", *WHO, "--every", "0s"), "server-job: --every 0s is not a duration: give one such as 90s, 45m or 2h"),
    (("status", "--who", "In-House", "--name", "ctl"),
     "server-job: --who In-House: give 1 to 40 of a-z, 0-9 and -, beginning with a letter or digit"),
    (("status", "--who", "in-house-tools", "--name=-ctl"),
     "server-job: --name -ctl: give 1 to 40 of a-z, 0-9 and -, beginning with a letter or digit"),
    (("status", "--who", "in-house-tools", "--name", "a" * 41),
     f"server-job: --name {'a' * 41}: give 1 to 40 of a-z, 0-9 and -, beginning with a letter or digit"),
    (("output", *WHO, "--lines", "0"), "server-job: --lines 0: give a whole number of lines, 1 or more"),
    (("output", *WHO, "--lines", "²"), "server-job: --lines ²: give a whole number of lines, 1 or more"),
])
def test_bad_flags_are_refused_with_2_before_the_settings_are_read(site, calls, capfd, argv, message):
    site.settings.write_text("not a settings file\n", encoding="utf-8")
    assert job(*argv) == 2
    assert capfd.readouterr() == ("", message + "\n")
    assert calls == [] and site.ssh_calls() == []


@pytest.mark.parametrize("argv", [
    ("stat", *WHO), ("status", "--wh", "x", "--name", "y"), ("stop", *WHO, "--dry"), ("start", *WHO, "--lim", "1m",
                                                                                     "--", "/bin/true"),
    ("output", *WHO, "--lines", "5", "--all"), ("list",), ("status", "--who", "x"),
])
def test_no_flag_is_taken_from_its_first_letters_and_a_missing_one_is_refused(site, calls, argv):
    assert job(*argv) == 2
    assert calls == []


def test_a_server_not_in_known_hosts_is_refused_before_the_module(site, calls, capfd):
    (site.project / "known_hosts").write_text("198.51.100.1 ssh-ed25519 AAAAother\n", encoding="utf-8")
    assert job("status", *WHO) == 201
    assert "has no line in" in capfd.readouterr().err
    assert calls == []


def test_a_settings_file_that_cannot_be_read_is_200(site, calls, capfd):
    site.settings.write_text("not a settings file\n", encoding="utf-8")
    assert job("status", *WHO) == 200
    assert capfd.readouterr().err.startswith("server-job: ")
    assert calls == []


def test_a_server_not_in_the_settings_is_201(site, calls, capfd):
    assert job("--server", "nowhere", "status", *WHO) == 201
    assert calls == []


def test_help_gives_every_form_and_the_codes(capfd, monkeypatch):
    monkeypatch.setenv("COLUMNS", "300")
    assert job("--help") == 0
    out = capfd.readouterr().out
    for form in ("start --who WHO --name NAME --limit DURATION [--grace DURATION] [--run-as USER] [--dry-run] -- PROGRAM [ARG...]",
                 "status --who WHO --name NAME [--json]", "output --who WHO --name NAME [--lines N | --all]",
                 "wait --who WHO --name NAME [--every DURATION]", "stop --who WHO --name NAME [--dry-run]",
                 "list --who WHO"):
        assert f"server-job [--settings FILE] [--server NAME] {form}" in out
    for code in ("  240  start: a run of that name is going", "  241  the read or the change failed on the server",
                 "  242  no run of that name", "  243  wait: the server restarted while the run went, so its end is"):
        assert code in out


def test_as_a_program_it_runs_and_refuses_a_bad_flag_with_2(site):
    done = subprocess.run([SERVER_JOB, "status", "--who", "In-House", "--name", "ctl"], capture_output=True,
                          text=True, cwd=site.project, timeout=60, check=False)
    assert (done.returncode, done.stdout) == (2, "")
    assert done.stderr == ("server-job: --who In-House: give 1 to 40 of a-z, 0-9 and -, beginning with a letter or "
                           "digit\n")


def test_as_a_program_help_is_0(site):
    done = subprocess.run([SERVER_JOB, "--help"], capture_output=True, text=True, cwd=site.project, timeout=60,
                          check=False)
    assert done.returncode == 0 and "server-job [--settings FILE]" in done.stdout


# ---- the settings and the server, further ----

def test_with_several_servers_one_must_be_named(site, calls, capfd):
    text = site.settings.read_text(encoding="utf-8")
    site.settings.write_text(text + "\n[server desk]\naddress = 198.51.100.9\nuser = ana\nkey = keys/id_example\n"
                             "card = card\nprojects = /data/work\n", encoding="utf-8")
    assert job("status", *WHO) == 200
    assert capfd.readouterr().err == (
        "server-job: the settings file has more than one server: name one with --server (desk, gex)\n")
    assert job("--server", "gex", "status", *WHO) == 7
    assert calls == [("status", "gex", ("in-house-tools", "ctl"), {"as_json": False})]


def test_a_key_that_cannot_be_read_is_202(site, calls):
    (site.project / "keys" / "id_example").unlink()
    assert job("status", *WHO) == 202
    assert calls == [] and site.ssh_calls() == []


def test_no_settings_file_is_200(site, calls, capfd, tmp_path):
    assert job("--settings", tmp_path / "nowhere.conf", "status", *WHO) == 200
    assert capfd.readouterr().err.startswith("server-job: there is no settings file ")


def test_a_duration_with_a_fraction_is_passed_as_such(site, calls):
    job("wait", *WHO, "--every", "1.5s")
    assert calls == [("wait", "gex", ("in-house-tools", "ctl"), {"every": 1.5})]


def test_a_program_given_without_the_double_dash_is_passed_as_it_is(site, calls):
    job("start", *WHO, "--limit", "1m", "/bin/true")
    assert calls[0][2][4] == ["/bin/true"]


# --run-as USER (qiang's Request 22, the survey; Settled 191): the user a run goes as, in place of the login. Written by Miao (task 163).

def test_run_as_is_handed_to_start(site, calls):
    assert job("start", *WHO, "--limit", "2h", "--run-as", "miao", "--", "/bin/true") == 7
    assert calls[0][:3] == ("start", "gex", ("in-house-tools", "ctl", 7200, 30, ["/bin/true"]))
    assert calls[0][3] == {"dry_run": False, "run_as": "miao"}


@pytest.mark.parametrize("name", ["Mi ao", "-x", "miao;x", "$HOME", "a" * 32, "", "0miao", "é"])
def test_a_run_as_that_is_not_a_user_name_is_refused_with_2_before_the_settings_are_read(site, calls, capfd, name):
    site.settings.write_text("not a settings file\n", encoding="utf-8")
    assert job("start", *WHO, "--limit", "1m", f"--run-as={name}", "--", "/bin/true") == 2
    assert capfd.readouterr() == ("", f"server-job: --run-as {name}: give 1 to 31 of a-z, 0-9, _ and -, beginning with a letter\n")
    assert calls == []


def test_run_as_is_only_for_start(site, calls, capfd):
    assert job("status", *WHO, "--run-as", "miao") == 2
    assert "unrecognized arguments: --run-as miao" in capfd.readouterr().err
    assert calls == []


def test_help_gives_the_run_as_flag(capfd, monkeypatch):
    monkeypatch.setenv("COLUMNS", "300")
    assert job("--help") == 0
    assert ("start --who WHO --name NAME --limit DURATION [--grace DURATION] [--run-as USER] [--dry-run] -- PROGRAM [ARG...]"
            in capfd.readouterr().out)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_several_servers_the_default_is_used(site, calls, capfd):
    # PLAN.md "A default server in the settings file" (Settled 215)
    text = site.settings.read_text(encoding="utf-8")
    site.settings.write_text(text.replace("[project]\n", "[project]\ndefault = gex\n", 1) + "\n[server desk]\naddress = 198.51.100.9\nuser = ana\nkey = keys/id_example\ncard = card\nprojects = /data/work\n", encoding="utf-8")
    assert job("status", *WHO) == 7
    assert calls == [("status", "gex", ("in-house-tools", "ctl"), {"as_json": False})]
