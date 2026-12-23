"""Tier 2: `server-setup driver list` and `driver install` say what `ubuntu-drivers list` said when it failed (PLAN.md, "Four small mends", 2).
The read threw its stderr away, so a list that failed looked like a machine no driver is offered for. Now one run keeps the two apart with no
temporary file (tried under dash on a Lima machine and on a server, 23 December 2026: kept-scripts/ubuntu-drivers-list-said.sh): the drivers
go on as before, and only when the list's exit code is not 0 the read adds a line with the code and the last line it said. A warning beside a
list that worked (the real one warns a user who is not root) is passed over, as before.

One test runs the read's own line here, with the real sh, against the stand-in tests/stubs/driverslist/ubuntu-drivers."""
import os
import subprocess

import pytest
from conftest import STUBS
from test_server_driver import FRESH, OFFERED, Answers, Dialog, driver, read_answer, said

from servertools import serverdriver, serversetup

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")
LISTED = "ubuntu-drivers list --gpgpu 2>&1 1>&3"
LINE = ('{ said=$(' + LISTED + '); listed=$?; } 3>&1; [ "$listed" = 0 ] || echo "@@listfailed@@ $listed $(printf \'%s\\n\' "$said" | tail -1)"; ')
WORDS = "invented: this kernel is not one the list is made for"
FAILED = ("server-setup: gex: driver: ubuntu-drivers could not list the drivers on the server (exit 1): " + WORDS + ": so it is not known which "
          "drivers are offered; nothing was changed\n")
FOLDER = "/mnt/t7/it's $HOME/packages"


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


@pytest.fixture
def dialog(tmp_path, monkeypatch):
    folder = tmp_path / "dialog"
    folder.mkdir()
    monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(folder))
    return Dialog(folder)


def failed(code=1, words=WORDS, offered=()):
    """The read's answer when the list failed: its line comes where the drivers would."""
    answer = read_answer(offered=offered, **FRESH)
    return answer.replace("@@running@@", f"@@listfailed@@ {code} {words}".rstrip() + "\n@@running@@", 1)


def run_line(code):
    env = {**os.environ, "PATH": f"{STUBS / 'driverslist'}:/usr/bin:/bin", "DRIVERS_LIST_EXIT": str(code)}
    return subprocess.run(["sh", "-c", LINE], capture_output=True, text=True, env=env, check=False)


# the read

@WAITING
def test_the_read_lists_the_drivers_once_keeping_what_was_said_apart():
    assert serverdriver.READ.count(LINE) == 1
    assert serverdriver.READ.count("ubuntu-drivers list") == 1
    assert serverdriver.LISTED == LISTED


def test_the_line_run_here_passes_the_drivers_on_and_says_nothing_of_a_warning():
    done = run_line(0)
    assert (done.returncode, done.stdout, done.stderr) == (
        0, "nvidia-driver-620-server-open, (kernel modules provided by linux-modules-nvidia-620-server-open-generic)\n", "")


@pytest.mark.parametrize("code", [1, 2])
def test_the_line_run_here_says_the_code_and_the_last_line_of_a_list_that_failed(code):
    done = run_line(code)
    assert (done.stdout, done.stderr) == (f"@@listfailed@@ {code} {WORDS}\n", "")


@WAITING
@pytest.mark.parametrize("line, kept", [("@@listfailed@@ 1 " + WORDS, (1, WORDS)), ("@@listfailed@@ 2", (2, "")),
                                        ("@@listfailed@@ 1   two  words ", (1, "two  words"))])
def test_the_facts_keep_the_code_and_the_words(line, kept):
    facts = serverdriver.read_drivers(read_answer(offered=(), **FRESH).replace("@@running@@", line + "\n@@running@@", 1))
    assert (facts["list_failed"], facts["offered"]) == (kept, [])


def test_the_facts_say_nothing_of_it_when_the_list_worked():
    assert "list_failed" not in serverdriver.read_drivers(read_answer())
    assert "list_failed" not in serverdriver.read_drivers(read_answer(offered=(), **FRESH))


# the two verbs

@WAITING
@pytest.mark.parametrize("action", ["list", "install"])
def test_a_list_that_failed_is_said_with_its_words_and_nothing_is_chosen(site, answers, dialog, capfd, action):
    answers.call(1, failed())
    assert driver(site, action) == 210
    assert capfd.readouterr() == ("", FAILED)
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


@WAITING
def test_a_list_that_failed_saying_nothing_is_said_so(site, answers, dialog, capfd):
    answers.call(1, failed(code=3, words=""))
    assert driver(site, "list") == 210
    assert capfd.readouterr().err == FAILED.replace("(exit 1): " + WORDS, "(exit 3): it said nothing")


@WAITING
def test_drivers_listed_before_it_failed_are_not_offered(site, answers, dialog, capfd):
    answers.call(1, failed(offered=OFFERED))
    assert driver(site, "install", dry_run=True) == 210
    assert capfd.readouterr() == ("", FAILED)


@WAITING
def test_from_a_folder_too_it_is_said_before_the_folder_is_looked_at(site, answers, dialog, capfd):
    answers.call(1, failed())
    assert serversetup.main(["--settings", str(site.settings), "driver", "install", "--packages", FOLDER]) == 210
    assert capfd.readouterr() == ("", FAILED)
    assert (len(site.ssh_calls()), dialog.calls()) == (1, [])


def test_no_drivers_offered_by_a_list_that_worked_is_said_as_before(site, answers, dialog, capfd):
    answers.call(1, read_answer(offered=(), **FRESH))
    assert driver(site, "list") == 0
    assert capfd.readouterr() == (said("no driver is offered (ubuntu-drivers list --gpgpu gives none)",
                                       "driver install would choose none: no -server-open driver is offered: name one with --driver"), "")
