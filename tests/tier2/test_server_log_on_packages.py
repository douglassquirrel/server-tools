"""Tier 2: `server-setup log on --packages FOLDER`: tlog and auditd installed from a folder of packages on the server (a drive plugged into it),
with no network (PLAN.md, "Packages from a drive"; Settled 219). After the read, and before the OK is asked, one more ssh call looks at the
folder: our own check, its code sent to the server's python3, then apt asked, with the folder as its only source, whether it could install each
missing package from it. Then the change installs from the folder alone. The folder's path goes to the server as an argument, never in a script.

The stand-in ssh answers each call in turn and keeps what each was sent (as in test_server_log_change.py). Two tests run the look itself, here,
against the stand-in apt-get of tests/stubs/packages and a folder of invented packages. The folder's path has a space, an apostrophe and a $."""
import importlib
import shlex
import subprocess
from pathlib import Path

import pytest
from conftest import STUBS
from test_server_log import (
    COMPLETE,
    COMPLETE_LINES,
    FILES,
    FRESH,
    PAM_ON,
    READ,
    SSHD,
    SSHD_ROOT,
    Answers,
    as_user,
    read_answer,
    said,
)
from test_server_log_change import CHANGED_ON, KEPT, PROVE, Dialog, on_script
from test_server_packages_check import DEBS, MANIFEST, index, write_sums

from servertools import (
    rootsown,
    serverlogchange,
    serverpackages,
    servers,
    serversetup,
)

FOLDER = "/mnt/t7/it's $HOME/packages"
NOT_LISTED, NOT_THERE = 188, 189
AS_LISTED = "65 packages as listed (resolute amd64, made 2027-01-15T08:00:00Z)"
LOOKED = f"server-setup: packages: {AS_LISTED}\n@@check@@ 0\n@@there@@ tlog\n@@there@@ auditd\n@@would@@ 65\n@@upgrades@@ 0\n"
NOTHING = "nothing was installed, nothing was changed"
ENDS = "SERVER_TOOLS_CHECK_ENDS"
# What every script that uses the folder begins with, once $packages is its path: apt's one source, through a link, with lists and a cache of its own.
SOURCE = [
    f'{rootsown.TREE_SH}packages=$(only_roots_tree "$packages") || exit 4',          # whose the folder is (test_roots_tree.py)
    "one=$(mktemp -d /tmp/server-tools-packages.XXXXXX)",
    "trap 'rm -rf \"$one\"' EXIT",
    'mkdir -p "$one/lists/partial" "$one/cache/archives/partial"',
    'ln -s "$packages" "$one/from"',
    'echo "deb [trusted=yes] file:$one/from ./" > "$one/only.list"',
    ('from="-o Dir::Etc::sourcelist=$one/only.list -o Dir::Etc::sourceparts=- -o Dir::State::lists=$one/lists -o Dir::Cache=$one/cache '
     '-o Acquire::Languages=none -o APT::Sandbox::User=root"'),
]
UPDATE = "apt-get $from -q -o APT::Update::Error-Mode=any update"


def look_script():
    code = Path(serverpackages.__file__).read_text(encoding="utf-8").rstrip("\n")
    lines = ["set -u", "packages=$1; shift", f'{rootsown.TREE_SH}said=$(only_roots_tree "$packages" 2>&1) || {{ printf \'@@whose@@ %s\\n\' "$said"; exit 0; }}', 'packages=$said', f"python3 -I - \"$packages\" <<'{ENDS}'", code, "sys.exit(check(sys.argv[1]))", ENDS, "checked=$?",
             'echo "@@check@@ $checked"', '[ "$checked" = 0 ] || exit 0', *SOURCE,
             f'if ! {UPDATE} >/dev/null 2>"$one/said"; then echo "@@index@@ $(tail -1 "$one/said")"; exit 0; fi',
             'for p in "$@"; do if apt-get $from -s install -- "$p" >/dev/null 2>&1; then echo "@@there@@ $p"; else echo "@@absent@@ $p"; fi; done',
             'echo "@@would@@ $(apt-get $from -s install -- "$@" 2>/dev/null | grep -c \'^Inst\')"',
             'echo "@@upgrades@@ $(apt-get $from -s full-upgrade 2>/dev/null | grep -c \'^Inst\')"']
    return "\n".join(lines) + "\n"


def on_script_from_folder(missing=("tlog", "auditd"), user="root"):
    """Today's script, with its one apt line replaced by the folder as apt's only source and the install from it."""
    today = f"apt-get install -y -q {' '.join(missing)} >/dev/null\n"
    script = on_script(missing=missing, user=user)
    assert script.count(today) == 1
    ours = "\n".join(["packages=$1", *SOURCE, f"{UPDATE} >/dev/null", f"apt-get $from install -y -q {' '.join(missing)} >/dev/null"]) + "\n"
    return script.replace(today, ours)


def command(*words, user="root"):
    sent = "sh -s -- " + " ".join(shlex.quote(word) for word in words)
    return sent if user == "root" else f"sudo -n {sent}"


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


def run(site, dry_run=False, folder=FOLDER):
    settings = servers.read_settings(site.settings, "server-setup")
    server = servers.check_server(settings, "gex", "server-setup")
    return serverlogchange.log_on(settings, server, "gex", dry_run, folder)


def on_answers(answers, first=FRESH, looked=LOOKED, after=COMPLETE):
    answers.call(1, first)
    answers.call(2, looked)
    answers.call(3)
    answers.call(4, "@@kept@@\n")
    answers.call(5, after)


# The look, then the change from the folder alone.

def test_on_looks_at_the_folder_then_installs_from_it_alone(site, answers, dialog, capfd):
    on_answers(answers)
    assert run(site) == 0
    assert capfd.readouterr() == (said(f"log on: {FOLDER} on the server: {AS_LISTED}", CHANGED_ON, KEPT, *COMPLETE_LINES, "log complete (9 of 9)"), "")
    assert [call[-1] for call in site.ssh_calls()] == ["sh -s", command(FOLDER, "tlog", "auditd"), command(FOLDER), PROVE, "sh -s"]
    assert (answers.sent(1), answers.sent(2), answers.sent(3), answers.sent(5)) == (READ, look_script(), on_script_from_folder(), READ)
    assert len(dialog.calls()) == 1


def test_the_folders_path_is_in_no_script_only_an_argument(site, answers, dialog):
    on_answers(answers)
    assert run(site) == 0
    for number in (1, 2, 3, 5):
        assert "t7" not in answers.sent(number) and "$HOME" not in answers.sent(number)


def test_only_the_package_missing_is_looked_for_and_installed(site, answers, dialog):
    on_answers(answers, first=read_answer(packages=("tlog ii ", "auditd rc "), files={}, pam=tuple(PAM_ON)),
               looked=f"server-setup: packages: {AS_LISTED}\n@@check@@ 0\n@@there@@ auditd\n@@would@@ 3\n@@upgrades@@ 0\n")
    assert run(site) == 0
    assert site.ssh_calls()[1][-1] == command(FOLDER, "auditd")
    assert answers.sent(3) == on_script_from_folder(missing=("auditd",))


def test_with_both_installed_the_folder_is_not_looked_at_and_the_change_is_todays(site, answers, dialog, capfd):
    answers.call(1, read_answer(files={}, pam=tuple(PAM_ON)))
    answers.call(2)
    answers.call(3, "@@kept@@\n")
    answers.call(4, COMPLETE)
    assert run(site) == 0
    assert capfd.readouterr().out.startswith(said(f"log on: tlog and auditd are installed: nothing is taken from {FOLDER}"))
    assert [call[-1] for call in site.ssh_calls()] == ["sh -s", "sh -s", PROVE, "sh -s"]
    assert answers.sent(2) == on_script(missing=())


def test_as_another_user_the_look_and_the_change_go_through_sudo(site, answers, dialog):
    as_user(site, "ana")
    files = dict(FILES)
    files[SSHD] = SSHD_ROOT.replace("User root", "User ana")
    on_answers(answers, after=read_answer(files=files))
    assert run(site) == 0
    calls = [call[-1] for call in site.ssh_calls()]
    assert calls[1:3] == [command(FOLDER, "tlog", "auditd", user="ana"), command(FOLDER, user="ana")]
    assert answers.sent(3) == on_script_from_folder(user="ana")


def test_dry_run_looks_at_the_folder_says_from_where_and_changes_nothing(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2, LOOKED)
    assert run(site, dry_run=True) == 0
    out, err = capfd.readouterr()
    assert out.startswith(said(f"log on: {FOLDER} on the server: {AS_LISTED}",
                               f"log on: would install: tlog, auditd, from {FOLDER} on the server alone (65 packages with what they need)"))
    assert out.endswith(said("--dry-run: nothing was changed")) and err == ""
    assert [call[-1] for call in site.ssh_calls()] == ["sh -s", command(FOLDER, "tlog", "auditd")]
    assert dialog.calls() == []


def test_dry_run_of_one_package_says_one(site, answers, dialog, capfd):
    answers.call(1, read_answer(packages=("tlog ii ",), files={}, pam=tuple(PAM_ON)))
    answers.call(2, f"server-setup: packages: {AS_LISTED}\n@@check@@ 0\n@@there@@ auditd\n@@would@@ 1\n@@upgrades@@ 0\n")
    assert run(site, dry_run=True) == 0
    assert said(f"log on: would install: auditd, from {FOLDER} on the server alone (1 package with what it needs)") in capfd.readouterr().out


# Refused after the look: nothing is installed, nothing is changed, and the OK is not asked.

def refused(site, dialog, capfd, *lines):
    out, err = capfd.readouterr()
    assert (out, err) == ("", "".join(f"server-setup: gex: {line}\n" for line in lines))
    assert len(site.ssh_calls()) == 2 and dialog.calls() == []
    return True


def test_a_folder_that_is_not_as_listed_is_refused_with_the_checks_own_words(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2, "@@check@@ 188\n", err=("server-setup: packages: tlog_14-2.1_amd64.deb is not the file listed: its SHA-256 is different\n"
                                           "server-setup: packages: NOT as listed: 1 problem: nothing from this folder is to be installed\n"))
    assert run(site) == NOT_LISTED
    assert refused(site, dialog, capfd, "log on: packages: tlog_14-2.1_amd64.deb is not the file listed: its SHA-256 is different",
                   "log on: packages: NOT as listed: 1 problem: nothing from this folder is to be installed",
                   f"log on: {FOLDER} on the server is not as listed: {NOTHING}")


def test_a_server_without_python_cannot_check_the_folder(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2, "@@check@@ 127\n", err="sh: 3: python3: not found\n")
    assert run(site) == NOT_LISTED
    assert refused(site, dialog, capfd, f"log on: python3 is not on the server, so {FOLDER} cannot be checked there: {NOTHING}")


def test_an_index_apt_cannot_read_is_refused_with_apts_last_words(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2, f"server-setup: packages: {AS_LISTED}\n@@check@@ 0\n@@index@@ E: Some index files failed to download.\n")
    assert run(site) == NOT_LISTED
    assert refused(site, dialog, capfd, f"log on: apt cannot read the index of {FOLDER} on the server (E: Some index files failed to download.): "
                                        f"{NOTHING}")


def test_a_package_that_is_not_in_the_folder_is_named(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2, f"server-setup: packages: {AS_LISTED}\n@@check@@ 0\n@@there@@ tlog\n@@absent@@ auditd\n@@would@@ 0\n@@upgrades@@ 0\n")
    assert run(site) == NOT_THERE
    assert refused(site, dialog, capfd, f"log on: not in {FOLDER} on the server, or something it needs is not: auditd: {NOTHING}; make the folder "
                                        "again with it (server-setup packages fetch)")


def test_dry_run_refuses_a_missing_package_too(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2, f"server-setup: packages: {AS_LISTED}\n@@check@@ 0\n@@absent@@ tlog\n@@absent@@ auditd\n@@would@@ 0\n@@upgrades@@ 0\n")
    assert run(site, dry_run=True) == NOT_THERE
    assert refused(site, dialog, capfd, f"log on: not in {FOLDER} on the server, or something it needs is not: tlog, auditd: {NOTHING}; make the "
                                        "folder again with it (server-setup packages fetch)")


@pytest.mark.parametrize("answer", [
    "", "@@check@@ many\n", f"server-setup: packages: {AS_LISTED}\n@@check@@ 0\n@@there@@ tlog\n",
    f"server-setup: packages: {AS_LISTED}\n@@check@@ 0\n@@there@@ tlog\n@@there@@ auditd\n@@would@@ 65\n"])
def test_an_answer_that_does_not_say_all_it_should_is_refused(site, answers, dialog, capfd, answer):
    answers.call(1, FRESH)
    answers.call(2, answer)
    assert run(site) == NOT_LISTED
    assert refused(site, dialog, capfd, f"log on: the look at {FOLDER} on the server gave no answer that can be read: {NOTHING}")


def test_a_look_that_fails_on_the_server_is_a_read_that_failed(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2, "", err="sudo: a password is required\n", code=1)
    assert run(site) == 220
    assert refused(site, dialog, capfd, f"log on: the read failed (exit 1): sudo: a password is required: the look at {FOLDER}; {NOTHING}")


def test_a_server_that_stops_answering_at_the_look_is_203(site, answers, dialog, capfd):
    answers.call(1, FRESH)
    answers.call(2, "", err="ssh: connect to host 203.0.113.7 port 22: Connection refused\n", code=255)
    assert run(site) == 203
    assert len(site.ssh_calls()) == 2 and dialog.calls() == []


# The look itself, run here against the stand-in apt-get: the script's own shell is not only compared, it is run.

@pytest.fixture
def drive(tmp_path, monkeypatch):
    """A folder of invented packages as packages fetch leaves one, and the stand-in apt-get's world with a file in its pool for two of them."""
    world = tmp_path / "world"
    (world / "pool").mkdir(parents=True)
    folder = tmp_path / "drive it's $HOME" / "packages"
    folder.mkdir(parents=True)
    for name, data in DEBS.items():
        (folder / name).write_bytes(data)
    for name in ("tlog_14-2.1_amd64.deb", "libexample1_2.0-1_all.deb"):
        (world / "pool" / name).write_bytes(DEBS[name])
    (folder / "Packages").write_text(index(DEBS), encoding="utf-8")
    (folder / "MANIFEST").write_text(MANIFEST, encoding="utf-8")
    write_sums(folder)
    monkeypatch.setenv("PACKAGES_TEST_DIR", str(world))
    monkeypatch.setenv("PATH", f"{STUBS / 'packages'}:/usr/bin:/bin")
    return folder, world


def look_here(folder, *names):
    before = set(Path("/tmp").glob("server-tools-packages.*"))
    script = importlib.import_module("servertools.serverfromfolder").look_script()
    done = subprocess.run(["sh", "-s", "--", str(folder), *names], input=script, capture_output=True, text=True, check=False)
    assert set(Path("/tmp").glob("server-tools-packages.*")) == before         # its temporary folder is gone
    return done


def test_the_look_run_here_checks_the_folder_and_asks_apt_for_each_name(drive):
    folder, world = drive
    done = look_here(folder, "tlog", "cowsay", "libexample1")
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout == ("server-setup: packages: 3 packages as listed (resolute amd64, made 2027-01-15T08:00:00Z)\n@@check@@ 0\n"
                           "@@there@@ tlog\n@@absent@@ cowsay\n@@there@@ libexample1\n@@would@@ 0\n@@upgrades@@ 0\n")
    source = (world / "sources-seen").read_text(encoding="utf-8")
    assert source.startswith("deb [trusted=yes] file:/tmp/server-tools-packages.") and source.endswith("/from ./\n")
    assert str(folder) not in (world / "calls").read_text(encoding="utf-8")          # apt never sees the folder's own path


def test_the_look_run_here_counts_what_would_be_installed(drive):
    folder, _ = drive
    assert look_here(folder, "tlog", "libexample1").stdout.endswith("@@there@@ tlog\n@@there@@ libexample1\n@@would@@ 2\n@@upgrades@@ 0\n")


def test_the_look_run_here_stops_at_a_folder_that_is_not_as_listed_before_apt_is_asked(drive):
    folder, world = drive
    (folder / "tlog_14-2.1_amd64.deb").write_bytes(b"tlog, inventeD\n")
    done = look_here(folder, "tlog")
    assert (done.returncode, done.stdout) == (0, "@@check@@ 188\n")
    assert done.stderr == ("server-setup: packages: tlog_14-2.1_amd64.deb is not the file listed: its SHA-256 is different\n"
                           "server-setup: packages: NOT as listed: 1 problem: nothing from this folder is to be installed\n")
    assert not (world / "calls").exists()


def test_the_look_run_here_says_when_apt_cannot_read_the_index(drive):
    folder, world = drive
    (world / "update.code").write_text("100", encoding="utf-8")
    (world / "update.err").write_text("E: Failed to fetch the index\nE: Some index files failed to download.\n", encoding="utf-8")
    assert look_here(folder, "tlog").stdout.endswith("@@check@@ 0\n@@index@@ E: Some index files failed to download.\n")


# The command line.

@pytest.fixture
def handed(site, monkeypatch):
    found = []
    monkeypatch.setattr(serverlogchange, "log_on", lambda *args: found.append(args[2:]) or 0)
    monkeypatch.setattr(serverlogchange, "log_off", lambda *args: found.append(("off", *args[2:])) or 0)
    return found


def setup(*args):
    return serversetup.main(list(args), now=lambda: 1_800_000_000.0)


def test_log_on_hands_the_folder_over(handed):
    assert setup("log", "on", "--packages", FOLDER, "--dry-run") == 0
    assert handed == [("gex", True, FOLDER)]


def test_log_on_without_the_flag_is_as_today(handed):
    assert setup("log", "on") == 0
    assert handed == [("gex", False, None)]


@pytest.mark.parametrize("action", ["off", "status"])
def test_the_folder_is_for_log_on_only(handed, capfd, action):
    assert setup("log", action, "--packages", FOLDER) == 2
    assert handed == []
    assert capfd.readouterr().err == "server-setup: --packages is for log on\n"


@pytest.mark.parametrize("folder", ["packages", "./packages", "~/packages", ""])
def test_a_folder_that_is_not_a_whole_path_on_the_server_is_refused(handed, capfd, folder):
    assert setup("log", "on", "--packages", folder) == 2
    assert handed == []
    assert capfd.readouterr().err == "server-setup: --packages FOLDER is the folder's path on the server: it begins with /\n"


def test_a_shortened_flag_is_refused(handed):
    assert setup("log", "on", "--pack", FOLDER) == 2
    assert handed == []


def test_the_help_names_the_flag_and_its_exit_codes(capfd):
    assert setup("--help") == 0
    out = capfd.readouterr().out
    assert "server-setup [--settings FILE] [--server NAME] log status|on|off [--dry-run]\n" in out
    assert "server-setup [--settings FILE] [--server NAME] log on --packages FOLDER [--dry-run]\n" in out
    assert "  188  packages check, or --packages FOLDER: the folder of packages is not as listed, or cannot be checked\n" in out
    assert "  189  --packages FOLDER: a package wanted is not in the folder, or something it needs is not\n" in out


def test_the_look_run_here_counts_what_a_full_upgrade_from_the_folder_would_change(drive):
    folder, world = drive
    (world / "upgrades").write_text("Inst libc6 [2.43-2] (2.43-3 stand-in)\nInst tzdata [2026a] (2026b stand-in)\nConf libc6\n", encoding="utf-8")
    assert look_here(folder, "tlog").stdout.endswith("@@there@@ tlog\n@@would@@ 1\n@@upgrades@@ 2\n")
