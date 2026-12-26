"""Tier 2: `card-try` (PLAN.md, "card-try"; Request 78): a commit's files in a scratch folder on a server, one command there as a card job, and what it left back on the Mac. The stand-in ssh runs the server's part here; card is the real one,
on an invented queue, and its jobs are real, short programs; git is a stand-in that archives an invented tree."""
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time

import pytest
from conftest import CARD, FIRST, STUBS, set_setting

ID = FIRST[:12]
PROGRAM = CARD.parent / "card-try"


class Try:
    """An invented claw's folder and server for card-try."""

    def __init__(self, site, install, tmp_path):
        self.site, self.out = site, tmp_path / "home"
        self.work = install.parent
        self.folder = self.work / "film" / f"card-try-{ID}"
        (self.work / "film").mkdir(parents=True)
        self.git_calls = tmp_path / "git calls"
        self.words = ["--who", "film", "--name", "a try", "--limit", "1m", "--out", str(self.out)]

    def run(self, *words, clock=None):
        from servertools import cardtry
        return cardtry.main([*self.words, *words], clock=clock)

    def shell(self, script, *words, **more):
        return self.run(*words, "HEAD", "--", "sh", "-c", script, **more)

    def home(self):
        """The one folder that this try made on the Mac."""
        only, = self.out.iterdir()
        assert re.fullmatch(ID + r"-\d{8}T\d{6}Z", only.name)
        return only

    def brought(self):
        home = self.home()
        return sorted(str(path.relative_to(home)) for path in home.rglob("*") if path.is_file())

    def state(self):
        return json.loads((self.site.queue / "state.json").read_text(encoding="utf-8"))

    def sent(self):
        """Whether anything was made on the server."""
        return any("mkdir" in call[-1] for call in self.site.ssh_calls())

    def line(self, program, *words, run_as=()):
        """A line that a person is told to type, whole: from any folder, with nothing set."""
        return shlex.join([str(CARD.parent / program), "--settings", str(self.site.settings), "--server", "gex", *run_as, *words])

    def take_away(self, **more):
        return self.line("server-copy", "--who", "film", "rm", str(self.folder), **more)


@pytest.fixture
def trying(site, install, tmp_path, monkeypatch):
    from servertools import cardtry
    monkeypatch.setattr(cardtry, "DRIVE_OPEN", tmp_path / "miao open")
    return Try(site, install, tmp_path)


def test_the_commands_own_exit_its_output_and_what_it_kept_come_home_and_the_folder_goes(trying, capfd):
    code = trying.shell("cat servertools/card.py; mkdir out; echo pixel > out/a.png; echo no > other; echo said >&2; exit 3", "--keep", "out")
    heard = capfd.readouterr()
    assert code == 3
    assert heard.out == "VERSION = 1\n"
    assert trying.brought() == ["files/out/a.png", "output.log"]
    kept = (trying.home() / "output.log").read_text(encoding="utf-8")
    assert "VERSION = 1\n" in kept and "said\n" in kept and "ended with exit 3" in kept
    assert not trying.folder.exists() and list((trying.work / "film").iterdir()) == []
    assert heard.err.splitlines()[0].startswith(f"card-try: commit {FIRST}: ") and heard.err.splitlines()[0].endswith(f" to {trying.folder} on gex")
    assert "card: job 100 \"a try\" (film) is queued.\n" in heard.err
    assert heard.err.splitlines()[-3:] == [f"card-try: brought home: {trying.home()} (output.log and 1 file)", f"card-try: {trying.folder} on gex is taken away", "card-try: the command ended with exit 3"]


def test_the_job_is_stoppable_with_its_limit_and_what_else_card_was_told(trying):
    assert trying.shell(f"cat {shlex.quote(str(trying.site.queue / 'state.json'))} > state", "--expect", "30s", "--keep", "state") == 0
    job, = json.loads((trying.home() / "files" / "state").read_text(encoding="utf-8"))["jobs"]
    assert (job["who"], job["name"], job["limit"], job["expect"], job["stoppable"]) == ("film", "a try", 60, 30, True)


def test_git_is_asked_for_the_commit_so_that_a_change_not_committed_is_not_sent(trying):
    assert trying.shell("true") == 0
    calls = [call.split("\0")[:-1] for call in trying.git_calls.read_text(encoding="utf-8").split("\036")[:-1]]
    assert ["-C", ".", "rev-parse", "--verify", "HEAD^{commit}"] in calls and ["-C", ".", "archive", "--format=tar", FIRST] in calls


def test_only_some_paths_and_files_of_ones_own_are_sent(trying, tmp_path):
    own = tmp_path / "my settings $x.json"
    own.write_text("{}\n", encoding="utf-8")
    own.chmod(0o755)
    assert trying.shell("find . -type f | sort > list; test -x 'my settings $x.json'", "--only", "card", "--only", "servertools", "--with", str(own), "--keep", "list") == 0
    assert (trying.home() / "files" / "list").read_text(encoding="utf-8").splitlines() == ["./card", "./list", "./my settings $x.json", "./servertools/__init__.py", "./servertools/card.py"]


@pytest.mark.parametrize("name, why", [("card", "is in the commit too"), ("nowhere", "is not here, or is no plain file"), ("folder", "is not here, or is no plain file")])
def test_a_file_that_cannot_be_sent_beside_the_commit_is_refused(trying, tmp_path, capfd, name, why):
    (tmp_path / "own" / "folder").mkdir(parents=True)
    (tmp_path / "own" / "card").write_text("mine\n", encoding="utf-8")
    assert trying.shell("true", "--with", str(tmp_path / "own" / name)) == 220
    assert capfd.readouterr().err == f"card-try: --with {tmp_path / 'own' / name}: {why}. Nothing was sent\n"
    assert trying.site.ssh_calls() == []


def test_the_command_arrives_as_given(trying):
    word = "it's \"é\" $HOME `id` %h\n*"
    assert trying.run("--keep", "said", "HEAD", "--", sys.executable, "-c", "import sys; open('said', 'w', encoding='utf-8').write(sys.argv[1])", word) == 0
    assert (trying.home() / "files" / "said").read_text(encoding="utf-8") == word


def test_at_its_limit_the_output_so_far_comes_home_and_the_exit_is_no_exit_of_the_commands(trying, capfd):
    assert trying.shell("echo begun; echo x > left.txt; exec sleep 60", "--limit", "1s", "--keep", "*.txt") == 225
    assert "begun\n" in (trying.home() / "output.log").read_text(encoding="utf-8") and trying.brought() == ["files/left.txt", "output.log"]
    assert not trying.folder.exists()
    assert capfd.readouterr().err.splitlines()[-1] == "card-try: the command did not end by itself: stopped at limit"


@pytest.mark.parametrize("code", [220, 229])
def test_an_exit_that_is_one_of_card_trys_own_is_told_apart(trying, capfd, code):
    assert trying.shell(f"exit {code}") == 228
    assert capfd.readouterr().err.splitlines()[-1] == f"card-try: the command ended with exit {code}, which is one of card-try's own codes: so this ends with 228"


def test_a_job_that_card_does_not_take_leaves_nothing(trying, capfd):
    assert trying.shell("true", "--uses", "nothing-such") == 225
    err = capfd.readouterr().err
    assert err.splitlines()[-1] == "card-try: card did not take the job (its words are above): the command was not run"
    assert not trying.folder.exists() and list(trying.out.iterdir()) == []


@pytest.mark.parametrize("pattern", ["../*", "/etc/passwd", "a/../../b", "..", ""])
def test_a_pattern_that_reaches_outside_is_refused_before_anything_is_sent(trying, capfd, pattern):
    assert trying.shell("true", f"--keep={pattern}") == 2
    assert capfd.readouterr().err == f"card-try: --keep '{pattern}': give a file or a folder inside the scratch folder, such as '*.log' or out: no '..', and no / at its beginning\n"
    assert trying.site.ssh_calls() == [] and not trying.git_calls.exists()


def test_a_link_out_of_the_folder_is_not_brought_and_is_said(trying, tmp_path, capfd):
    (tmp_path / "secret").write_text("not ours\n", encoding="utf-8")
    assert trying.shell(f"ln -s '{tmp_path}/secret' one.log; echo x > two.log", "--keep", "*.log", "--keep", "*.gif") == 0
    assert trying.brought() == ["files/two.log", "output.log"]
    err = capfd.readouterr().err
    assert "card-try: not brought home, as links are not followed: one.log\n" in err and "card-try: nothing fits --keep '*.gif'\n" in err


def test_beside_an_open_private_drive_nothing_is_sent(trying, capfd):
    from servertools import cardtry
    cardtry.DRIVE_OPEN.write_text("c07\n", encoding="utf-8")
    assert trying.shell("true") == 223
    assert capfd.readouterr().err == "card-try: a private drive is open on gex: nothing is tried beside it. Nothing was sent\n"
    assert not trying.sent()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_left_from_before_is_refused_and_is_as_it_was(trying, capfd):
    trying.folder.mkdir()
    (trying.folder / "log").write_text("the one thing\n", encoding="utf-8")
    assert trying.shell("true") == 223
    assert capfd.readouterr().err == (f"card-try: {trying.folder} is on gex already, left by an earlier try or made by one that goes on: look at it, bring home what is wanted, then take it away: "
                                      f"{trying.take_away()}. Nothing was sent\n")
    assert (trying.folder / "log").exists() and not trying.sent()


def test_a_project_with_no_folder_there_is_refused(trying, capfd):
    (trying.work / "film").rmdir()
    assert trying.shell("true") == 223
    assert capfd.readouterr().err == f"card-try: {trying.work}/film is not on gex: --who names the project, whose folder that is. Nothing was sent\n"


def test_while_another_project_is_at_the_card_nothing_is_queued_unless_told_to_join(trying, capfd):
    trying.site.card_state(ended=[{"id": 9, "who": "lab", "command": ["x"], "exit": 0, "how": "ended", "started": time.time() - 90, "ended": time.time() - 60}])
    assert trying.shell("true") == 223
    assert capfd.readouterr().err.startswith("card-try: lab's job 9 ended at ") and not trying.sent()
    assert trying.shell("true", "--join") == 0


def test_a_card_that_does_not_say_what_goes_on_stops_it(trying, capfd):
    (trying.site.queue / "state.json").write_text("{", encoding="utf-8")
    assert trying.shell("true") == 223
    err = capfd.readouterr().err
    assert err.startswith("card-try: card on gex does not say what runs and waits (exit ") and err.endswith("). Nothing was sent\n") and not trying.sent()


# Without the card

def test_without_the_card_no_job_is_made_and_the_command_sees_no_card_at_the_lowest_priority(trying, capfd):
    before = (trying.site.queue / "state.json").read_bytes()
    assert trying.shell(f'echo "card:[$CUDA_VISIBLE_DEVICES]"; {sys.executable} -c "import os; print(os.nice(0))"; echo said >&2; echo x > a.log; exit 4', "--no-card", "--keep", "*.log") == 4
    assert capfd.readouterr().out == "card:[]\n19\nsaid\n"
    assert (trying.home() / "output.log").read_text(encoding="utf-8") == "card:[]\n19\nsaid\n" and trying.brought() == ["files/a.log", "output.log"]
    assert (trying.site.queue / "state.json").read_bytes() == before and not trying.folder.exists()


def test_without_the_card_the_limit_ends_the_command_and_all_that_it_started(trying, tmp_path, capfd):
    mark = tmp_path / "still"
    assert trying.shell(f"echo begun; (sleep 3; touch '{mark}') & sleep 60", "--no-card", "--limit", "1s") == 225
    assert capfd.readouterr().err.splitlines()[-1] == "card-try: the command did not end by itself: stopped at limit"
    time.sleep(2.5)
    assert not mark.exists()


@pytest.mark.parametrize("words", [("--uses", "x"), ("--expect", "1s"), ("--join",)])
def test_what_is_for_the_card_goes_not_with_no_card(trying, capfd, words):
    assert trying.shell("true", "--no-card", *words) == 2
    assert capfd.readouterr().err == f"card-try: {words[0]} is for a job on the card: leave it out with --no-card\n"


def test_a_program_that_is_not_there_is_said(trying, capfd):
    assert trying.run("--no-card", "HEAD", "--", "./no-such") == 225
    assert "card-try: the command did not end by itself: could not start (No such file or directory)" in capfd.readouterr().err


# When the connection is lost, or something cannot be brought home

class Clock:
    """A clock that goes on only when it is waited for."""

    def __init__(self):
        self.time = 0

    def now(self):
        return self.time

    def sleep(self, seconds):
        self.time += seconds


@pytest.fixture
def quick(monkeypatch):
    """No wait of server-copy's or server-card's is a real one."""
    from servertools import copyagain, servercardlink
    clock = Clock()
    monkeypatch.setattr(copyagain, "Clock", clock)
    monkeypatch.setattr(servercardlink, "Clock", clock)
    return clock


def lose(trying, monkeypatch, where, times):
    """The connection fails at the server's commands that hold these words, so many times."""
    monkeypatch.setenv("AFTER_TEST_SSH_FAIL_IF", where)
    trying.site.ssh_fails.write_text(f"{times}\n", encoding="utf-8")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_what_cannot_be_brought_home_leaves_the_folder_and_says_where(trying, quick, monkeypatch, capfd):
    lose(trying, monkeypatch, "tar -C", 99)
    assert trying.shell("echo x > a.log; exit 3", "--keep", "*.log", clock=quick) == 226
    assert (trying.folder / "files" / "a.log").exists()
    assert capfd.readouterr().err.splitlines()[-1] == (f"card-try: the command ended with exit 3, but what it left could not be brought home (above): it stays in {trying.folder} on gex. "
                                                       f"Bring it home: {trying.line('server-copy', 'get', str(trying.folder), str(trying.out))}, then take it away: {trying.take_away()}")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_lines_to_type_do_what_they_say_from_any_folder_and_as_the_account_of_the_try(trying, monkeypatch, tmp_path, capfd):
    monkeypatch.setenv("RUNAS_TEST_SUDO_LOG", str(tmp_path / "sudo"))
    monkeypatch.setenv("PATH", f"{STUBS / 'sudo-as'}:{os.environ['PATH']}")
    from servertools import cardtry
    monkeypatch.setattr(cardtry.Trial, "bring_home", lambda *_: False)
    assert trying.shell("echo x > a.log; exit 3", "--run-as", "miao") == 226
    said = capfd.readouterr().err.splitlines()[-1]
    home, away = said.partition("Bring it home: ")[2].split(", then take it away: ")
    assert away == trying.take_away(run_as=("--run-as", "miao"))
    for line in (home, away):
        assert subprocess.run(line, shell=True, cwd=tmp_path, capture_output=True, check=False).returncode == 0
    assert (trying.out / trying.folder.name / "files" / "a.log").exists() and not trying.folder.exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_that_cannot_be_taken_away_is_said(trying, capfd):
    assert trying.shell("mkdir shut; echo x > shut/a; chmod 500 shut; exit 3") == 226
    (trying.folder / "files" / "shut").chmod(0o700)
    assert capfd.readouterr().err.splitlines()[-1] == f"card-try: the command ended with exit 3, but {trying.folder} on gex could not be taken away (above): {trying.take_away()}"
    assert (trying.home() / "output.log").exists()


def test_what_could_not_be_looked_into_was_not_brought_home(trying, capfd):
    assert trying.shell("mkdir -p out/shut; echo x > out/shut/a; chmod 0 out/shut", "--keep", "out") == 226
    (trying.folder / "files" / "out" / "shut").chmod(0o700)
    assert "card-try: could not be looked into: out/shut\n" in capfd.readouterr().err and (trying.home() / "output.log").exists()


def test_a_job_goes_on_when_the_connection_is_lost_and_its_end_comes_home(trying, quick, monkeypatch, capfd):
    lose(trying, monkeypatch, " run ", 1)
    monkeypatch.setenv("AFTER_TEST_SSH_CUT_BYTES", "9999")
    assert trying.shell("echo x > a.log; exit 3", "--keep", "*.log", clock=quick) == 3
    assert trying.brought() == ["files/a.log", "output.log"] and not trying.folder.exists()


def test_a_server_that_stays_away_leaves_the_job_and_says_how_to_go_on(trying, quick, monkeypatch, capfd):
    monkeypatch.setenv("AFTER_TEST_SSH_CUT_BYTES", "9999")
    lose(trying, monkeypatch, "", 999)
    trying.site.ssh_fails.write_text("0\n", encoding="utf-8")
    from servertools import cardtry
    look = cardtry.Trial.send

    def then_away(self, *words):
        look(self, *words)
        trying.site.ssh_fails.write_text("999\n", encoding="utf-8")
    monkeypatch.setattr(cardtry.Trial, "send", then_away)
    assert trying.shell("exit 3", clock=quick) == 227
    assert capfd.readouterr().err.splitlines()[-1].startswith(f"card-try: gex does not answer: how the command ended is not known, and it may go on. All of it stays in {trying.folder} there")


def test_a_connection_lost_before_anything_is_there_is_said(trying, capfd):
    trying.site.ssh_fails.write_text("9\n", encoding="utf-8")
    assert trying.shell("true") == 222
    assert capfd.readouterr().err.splitlines()[-1] == "card-try: cannot reach server gex (ssh exit 255): it may be stopped, or this network not let in. Nothing was sent. card-try never starts a server."


def test_a_sending_cut_off_leaves_nothing_there(trying, monkeypatch, capfd):
    monkeypatch.setenv("AFTER_TEST_GIT_GARBAGE", "1")
    assert trying.shell("true") == 220
    assert not trying.sent()


def test_files_that_cannot_be_unpacked_leave_nothing_there(trying, monkeypatch, capfd):
    from servertools import cardtry
    monkeypatch.setattr(cardtry.gzip, "compress", lambda _data, *_more: b"no archive")
    assert trying.shell("true") == 224
    assert capfd.readouterr().err.splitlines()[-1].startswith("card-try: the commit could not be unpacked on gex (exit ") and not trying.folder.exists()


# Stopped by hand

def started(trying, *words):
    child = subprocess.Popen([str(PROGRAM), *trying.words, *words], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, env=os.environ)
    return child


def heard_until(child, words):
    said = []
    for line in child.stderr:
        said.append(line)
        if words in line:
            return said
    raise AssertionError(said)


@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM])
def test_stopped_by_hand_the_job_is_stopped_its_output_comes_home_and_the_folder_goes(trying, number):
    child = started(trying, "HEAD", "--", "sh", "-c", "echo begun; exec sleep 60")
    heard_until(child, "starts:")
    child.send_signal(number)
    rest = child.stderr.read().splitlines()
    assert child.wait() == 229
    assert rest[-1] == "card-try: stopped by hand: the command was ended before its end: stopped by card stop"
    assert trying.state()["jobs"] == [] and not trying.folder.exists() and trying.brought() == ["output.log"]


def test_stopped_by_hand_while_it_waits_the_job_is_off_the_queue(trying):
    trying.site.card_state(reservation={"who": "ana", "since": time.time(), "until": time.time() + 600})
    child = started(trying, "--join", "HEAD", "--", "true")
    heard_until(child, "reserved for ana")
    child.send_signal(signal.SIGINT)
    child.stderr.read()
    assert child.wait() == 229
    assert trying.state()["jobs"] == [] and not trying.folder.exists()


def test_stopped_by_hand_without_the_card_the_command_ends(trying, tmp_path):
    mark = tmp_path / "still"
    child = started(trying, "--no-card", "HEAD", "--", "sh", "-c", f"echo begun; sleep 3; touch '{mark}'")
    heard_until(child, "runs on gex without the card")
    time.sleep(0.5)
    child.send_signal(signal.SIGINT)
    child.stderr.read()
    assert child.wait() == 229 and not trying.folder.exists()
    time.sleep(3)
    assert not mark.exists()


# The arguments, the settings, the help

def test_a_dry_run_looks_and_sends_nothing(trying, capfd):
    assert trying.shell("true", "--dry-run", "--keep", "*.log") == 0
    out = capfd.readouterr().out
    assert out.startswith(f"card-try: would send commit {FIRST}: ") and out.endswith(f" to {trying.folder} on gex, and run there as a job of card: sh -c true. Nothing was sent\n")
    assert not trying.sent() and not trying.out.exists()


@pytest.mark.parametrize("words", [["HEAD"], ["HEAD", "--"], ["--", "true"], ["HEAD", "more", "--", "true"], ["--kee", "x", "HEAD", "--", "true"], ["--limit", "soon", "HEAD", "--", "true"], ["--expect", "2m", "HEAD", "--", "true"],
                                   ["--name", "", "HEAD", "--", "true"], ["--who", "fi lm", "HEAD", "--", "true"], ["--run-as", "-x", "HEAD", "--", "true"], ["--only", "-x", "HEAD", "--", "true"], ["--only", ":x", "HEAD", "--", "true"]])
def test_arguments_that_cannot_be_are_refused_before_anything(trying, capfd, words):
    assert trying.run(*words) == 2
    assert capfd.readouterr().err and trying.site.ssh_calls() == []


def test_out_is_needed(trying, capfd):
    from servertools import cardtry
    assert cardtry.main(["--who", "film", "--name", "a", "--limit", "1m", "HEAD", "--", "true"]) == 2
    assert "--out" in capfd.readouterr().err


def test_the_help_says_every_code_and_what_it_is_not_for(capfd):
    from servertools import cardtry
    assert cardtry.main(["--help"]) == 0
    out = capfd.readouterr().out
    assert all(f"  {code}  " in out for code in range(220, 230)) and "invented material only" in out


def test_as_another_account_every_command_there_goes_through_sudo(trying, tmp_path, monkeypatch):
    monkeypatch.setenv("RUNAS_TEST_SUDO_LOG", str(tmp_path / "sudo"))
    monkeypatch.setenv("PATH", f"{STUBS / 'sudo-as'}:{os.environ['PATH']}")
    assert trying.shell("exit 3", "--run-as", "miao") == 3
    assert all(call[-1].startswith("sudo -n -u miao -- ") for call in trying.site.ssh_calls() if call[-1] != "true")


def test_a_commit_or_a_checkout_that_git_does_not_know_is_refused(trying, monkeypatch, capfd):
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", "")
    assert trying.shell("true") == 220
    assert capfd.readouterr().err == "card-try: no commit HEAD here (git exit 128): fatal: Needed a single revision. Nothing was sent\n"
    monkeypatch.setenv("AFTER_TEST_GIT_PREFIX", "docs/")
    assert trying.shell("true") == 220
    assert capfd.readouterr().err == "card-try: this is docs/ in a checkout: run it from the checkout's own folder. Nothing was sent\n"
    assert trying.site.ssh_calls() == []


def test_a_server_not_in_the_settings_and_settings_that_are_not_there(trying, capfd):
    assert trying.shell("true", "--server", "other") == 221
    assert trying.shell("true", "--settings", "/no/such") == 220
    set_setting(trying.site.settings, "key", "keys/none")
    assert trying.shell("true") == 221
    assert trying.site.ssh_calls() == [] and "Traceback" not in capfd.readouterr().err


def test_a_folder_here_that_cannot_be_made_is_said_before_anything_is_sent(trying, capfd):
    trying.out.write_text("a file\n", encoding="utf-8")
    assert trying.shell("true") == 220
    assert capfd.readouterr().err == f"card-try: --out {trying.out}: the folder cannot be made (File exists). Nothing was sent\n" and not trying.sent()


def test_a_gathering_that_fails_leaves_all_there_and_says_why(trying, capfd):
    assert trying.shell("chmod 500 ..; exit 3") == 227
    trying.folder.chmod(0o755)
    assert capfd.readouterr().err.splitlines()[-1].startswith(f"card-try: on gex: {trying.folder}/{ID}-") and (trying.folder / "files").exists()


@pytest.mark.parametrize("where, code, words", [
    ("send", 229, "card-try: stopped by hand while the files were sent: the server takes away what had arrived. If "),
    ("bring_home", 226, "card-try: stopped by hand before all was home: what there is stays in ")])
def test_stopped_by_hand_at_another_moment_what_is_left_is_said(trying, monkeypatch, capfd, where, code, words):
    from servertools import cardtry

    def interrupted(*_args, **_more):
        raise KeyboardInterrupt
    if where == "send":
        real = subprocess.run
        monkeypatch.setattr(cardtry.subprocess, "run", lambda argv, **more: interrupted() if "mkdir" in argv[-1] else real(argv, **more))
    else:
        monkeypatch.setattr(cardtry.Trial, where, interrupted)
    assert trying.shell("true") == code
    assert capfd.readouterr().err.splitlines()[-1].startswith(words)


def test_a_command_that_had_ended_when_it_was_stopped_is_told_with_its_exit(trying, monkeypatch, capfd):
    from servertools import cardtry
    run = cardtry.Trial.run

    def then_stopped(self):
        run(self)
        raise KeyboardInterrupt
    monkeypatch.setattr(cardtry.Trial, "run", then_stopped)
    assert trying.shell("exit 3") == 229
    assert capfd.readouterr().err.splitlines()[-1] == "card-try: stopped by hand: the command had ended with exit 3"


def test_without_the_card_what_the_command_left_running_ends_with_it(trying, tmp_path):
    begun = time.monotonic()
    assert trying.shell("sleep 50 & echo begun", "--no-card") == 0
    assert time.monotonic() - begun < 20 and (trying.home() / "output.log").read_text(encoding="utf-8") == "begun\n"
