"""Tier 2: server-setup inspect, check and baseline against an invented server (Miao task 61; Settled 93; PLAN.md
"server-setup", "Phase 1, read only"). The stand-in ssh answers from a file, fails or hangs; each verb makes one ssh
call whose command is the module's own text for it, and changes nothing on the server."""
import subprocess
import time

import pytest
from conftest import STUBS

from servertools import serverfacts, serversetup

SERVER_SETUP = str(STUBS.parent.parent / "server-setup")
START = 1_800_000_000.0   # 2027-01-15T08:00:00Z
CARD = "NVIDIA RTX PRO 6000 Blackwell Server Edition, 97887 MiB, 595.112.07, 600.00 W"
WHOLE = (f"@@smi@@ 0\n{CARD}\n@@licence@@\nDual MIT/GPL\n@@packages@@\nnvidia-utils-595-server hi \n"
         "libnvidia-compute-595-server hi \n@@kernel@@\n7.0.0-1021-aws\n595.112.07\n595.112.07\n@@reboot@@\n")
END = "@@window@@\n@@end@@\n"
INSPECTED = ("== system\nUbuntu 26.04.1 LTS\n7.0.0-1018-aws\n== drives\nNAME SIZE\nsda 1T\n== card\nno NVIDIA device seen\n== memory\nMem: 64\n"
             "== processor\nCPU(s): 8\n== held\n== reboot\nnone\n== space\n/dev/sda 1T\n")
RECORDED = ("== system\nUbuntu 26.04.1 LTS\n== kernel\nLinux gex 7.0.0\n== card\nnvidia-smi: not found\n== processor\nCPU(s): 8\n== memory\nMem: 64\n"
            "== drives\nsda 1T\n== cloud instance\nnot on AWS\n")
NOT_ANSWERING = ("server-setup: gex is not answering over ssh: it may be stopped, starting, or unreachable from here; "
                 "nothing was read.\n")


def setup(*args):
    return serversetup.main([str(arg) for arg in args], now=lambda: START)


@pytest.fixture
def answer(site, tmp_path, monkeypatch):
    """The server's answer, as the stand-in ssh will give it."""
    path = tmp_path / "answer"
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWER", str(path))
    return path


# inspect

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_inspect_prints_the_servers_answer_as_it_comes(site, answer, capfd):
    answer.write_text(INSPECTED + "@@end@@\n", encoding="utf-8")
    assert setup("inspect") == 0
    assert capfd.readouterr() == (INSPECTED, "")


@pytest.mark.parametrize("verb", ["inspect", "check"])
def test_each_verb_makes_one_ssh_call_with_its_own_command_over_the_checked_ssh(site, answer, capfd, verb):
    answer.write_text(WHOLE + END, encoding="utf-8")
    setup(verb)
    [call] = site.ssh_calls()
    assert call[-1] == serverfacts.COMMANDS[verb]
    assert call[-2] == "root@203.0.113.7"
    assert "StrictHostKeyChecking=yes" in call and "BatchMode=yes" in call


# check

def test_check_says_each_check_and_passes(site, answer, capfd):
    answer.write_text(WHOLE + END, encoding="utf-8")
    assert setup("check") == 0
    assert capfd.readouterr().out == (
        "server-setup: gex: ok: the card answers: NVIDIA RTX PRO 6000 Blackwell Server Edition, 97887 MiB, driver "
        "595.112.07\n"
        "server-setup: gex: ok: the open kernel module (Dual MIT/GPL)\n"
        "server-setup: gex: ok: all 2 installed NVIDIA packages are held\n"
        "server-setup: gex: ok: the next kernel, 7.0.0-1021-aws, has the NVIDIA module 595.112.07, as running\n"
        "server-setup: gex: check passed (4 of 4)\n")


def test_check_with_card_checks_its_name_too(site, answer, capfd):
    answer.write_text(WHOLE + END, encoding="utf-8")
    assert setup("check", "--card", "RTX PRO 6000") == 0
    out = capfd.readouterr().out
    assert "server-setup: gex: ok: the card's name has RTX PRO 6000\n" in out
    assert out.endswith("server-setup: gex: check passed (5 of 5)\n")


def test_a_failed_check_is_exit_204_saying_how_many_passed(site, answer, capfd):
    answer.write_text(WHOLE.replace("hi \n", "ii \n", 1) + END, encoding="utf-8")
    assert setup("check") == 204
    out = capfd.readouterr().out
    assert "server-setup: gex: FAIL: 1 installed NVIDIA package is not held: nvidia-utils-595-server\n" in out
    assert out.endswith("server-setup: gex: check failed (3 of 4 passed)\n")


def test_a_reboot_wanted_is_said_as_a_note_and_does_not_fail_the_check(site, answer, capfd):
    answer.write_text(WHOLE + "libc6\n" + END, encoding="utf-8")
    assert setup("check") == 0
    out = capfd.readouterr().out
    assert "server-setup: gex: note: a reboot is wanted, for libc6\n" in out
    assert out.endswith("check passed (4 of 4)\n")


def test_the_card_text_is_never_sent_to_the_server(site, answer, capfd):
    answer.write_text(WHOLE + END, encoding="utf-8")
    odd = "RTX 'six' $HOME `id` \"q\" é"
    setup("check", "--card", odd)
    [call] = site.ssh_calls()
    assert odd not in " ".join(call)
    assert f"without {odd}" in capfd.readouterr().out


# baseline

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_baseline_writes_the_record_on_the_mac_and_says_where(site, answer, capfd, tmp_path):
    answer.write_text(RECORDED + "@@end@@\n", encoding="utf-8")
    out_folder = tmp_path / "base lines"
    assert setup("baseline", "--out", out_folder) == 0
    written = out_folder / "baseline-gex-2027-01-15T0800Z.txt"
    assert written.read_text(encoding="utf-8") == RECORDED
    assert capfd.readouterr().out == f"server-setup: gex: baseline written to {written} (14 lines)\n"
    assert site.ssh_calls()[0][-1] == serverfacts.COMMANDS["baseline"]


def test_baseline_into_a_folder_whose_name_is_awkward(site, answer, capfd, tmp_path):
    answer.write_text(RECORDED + "@@end@@\n", encoding="utf-8")
    out_folder = tmp_path / "it's $HOME \"q\" é"
    assert setup("baseline", "--out", out_folder) == 0
    assert (out_folder / "baseline-gex-2027-01-15T0800Z.txt").exists()


def test_baseline_never_writes_over_a_record_and_asks_nothing_of_the_server(site, answer, capfd, tmp_path):
    answer.write_text("new\n", encoding="utf-8")
    (tmp_path / "out").mkdir()
    there = tmp_path / "out" / "baseline-gex-2027-01-15T0800Z.txt"
    there.write_text("old\n", encoding="utf-8")
    assert setup("baseline", "--out", tmp_path / "out") == 205
    assert capfd.readouterr().err == f"server-setup: {there} is there already: nothing was written over.\n"
    assert there.read_text(encoding="utf-8") == "old\n"
    assert site.ssh_calls() == []


def test_baseline_into_a_folder_that_cannot_be_made_is_205_before_ssh(site, answer, capfd, tmp_path):
    (tmp_path / "a file").write_text("x\n", encoding="utf-8")
    assert setup("baseline", "--out", tmp_path / "a file" / "out") == 205
    assert capfd.readouterr().err.startswith(f"server-setup: {tmp_path / 'a file' / 'out'} cannot be made: ")
    assert site.ssh_calls() == []


def test_baseline_needs_out(site, capfd):
    assert setup("baseline") == 2
    assert site.ssh_calls() == []


def test_a_server_that_does_not_answer_writes_no_baseline(site, capfd, tmp_path):
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    assert setup("baseline", "--out", tmp_path / "out") == 203
    assert capfd.readouterr().err == NOT_ANSWERING
    assert not (tmp_path / "out" / "baseline-gex-2027-01-15T0800Z.txt").exists()


# the server and its answer

@pytest.mark.parametrize("verb", ["inspect", "check"])
def test_a_server_that_does_not_answer_is_203(site, capfd, verb):
    site.ssh_fails.write_text("1\n", encoding="utf-8")
    assert setup(verb) == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)


def test_a_server_that_hangs_past_the_time_limit_is_203(site, capfd, monkeypatch):
    monkeypatch.setenv("AFTER_TEST_SSH_HANG", "1")
    monkeypatch.setattr(serversetup, "TIME_LIMIT", 0.3)
    began = time.monotonic()
    assert setup("inspect") == 203
    assert time.monotonic() - began < 5
    assert capfd.readouterr().err == "server-setup: gex did not answer within 0.3 seconds: nothing was read.\n"


def test_a_server_not_in_the_settings_is_201_and_contacts_nothing(site, capfd):
    assert setup("--server", "gpu", "inspect") == 201
    assert capfd.readouterr().err == "server-setup: there is no server 'gpu' in the settings file: it has gex\n"
    assert site.ssh_calls() == []


def test_a_key_that_cannot_be_read_is_202(site, capfd):
    (site.project / "keys" / "id_example").unlink()
    assert setup("check") == 202
    assert site.ssh_calls() == []


def test_no_settings_file_is_200(site, capfd, tmp_path):
    assert setup("--settings", tmp_path / "nowhere.conf", "inspect") == 200
    assert capfd.readouterr().err.startswith("server-setup: there is no settings file ")


def test_with_several_servers_one_must_be_named(site, answer, capfd):
    answer.write_text(WHOLE + END, encoding="utf-8")
    text = site.settings.read_text(encoding="utf-8")
    site.settings.write_text(text + "\n[server desk]\naddress = 198.51.100.9\nuser = ana\nkey = keys/id_example\n"
                             "card = card\nprojects = /data/work\n", encoding="utf-8")
    assert setup("check") == 200
    assert capfd.readouterr().err == (
        "server-setup: the settings file has more than one server: name one with --server (desk, gex)\n")


# the command line

def test_help_names_each_verb_its_flags_and_every_exit_code(capfd):
    assert setup("--help") == 0
    out = capfd.readouterr().out
    for words in ("inspect", "check", "baseline", "--card", "--out", "--settings", "--server"):
        assert words in out
    for code in ("  0 ", "  2 ", "  200 ", "  201 ", "  202 ", "  203 ", "  204 ", "  205 "):
        assert f"\n{code}" in out, f"--help does not name exit code {code.strip()}"


@pytest.mark.parametrize("args", [(), ("mend",), ("check", "--colour"), ("inspect", "extra")])
def test_bad_arguments_are_exit_2(site, capfd, args):
    assert setup(*args) == 2
    assert site.ssh_calls() == []


def test_runs_as_a_program_from_a_project_folder(site, answer):
    answer.write_text(WHOLE + END, encoding="utf-8")
    done = subprocess.run([SERVER_SETUP, "check"], cwd=site.project, capture_output=True, text=True, check=False,
                          timeout=60)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.endswith("server-setup: gex: check passed (4 of 4)\n")


def test_with_several_servers_the_default_is_used(site, answer, capfd):
    # PLAN.md "A default server in the settings file" (Settled 215): as if --server gex were given
    answer.write_text(WHOLE + END, encoding="utf-8")
    text = site.settings.read_text(encoding="utf-8") + "\n[server desk]\naddress = 198.51.100.9\nuser = ana\nkey = keys/id_example\ncard = card\nprojects = /data/work\n"
    site.settings.write_text(text, encoding="utf-8")
    named = setup("--server", "gex", "check")
    named_out = capfd.readouterr().out
    site.settings.write_text(text.replace("[project]\n", "[project]\ndefault = gex\n", 1), encoding="utf-8")
    assert setup("check") == named
    assert capfd.readouterr().out == named_out


# a read that failed on the server is refused (gardener's Request 04)

@pytest.mark.parametrize("err, words", [("sh: 1: cannot fork\nsh: lscpu: Killed\n\n", "sh: lscpu: Killed"), ("", "it said nothing")])
@pytest.mark.parametrize("verb, more", [("inspect", ()), ("check", ()), ("baseline", ("--out",))])
def test_a_read_that_fails_on_the_server_is_220_and_not_used(site, tmp_path, monkeypatch, capfd, verb, more, err, words):
    folder = tmp_path / "answers"
    folder.mkdir()
    (folder / "1").write_text(WHOLE, encoding="utf-8")
    (folder / "1.err").write_text(err, encoding="utf-8")
    (folder / "1.code").write_text("1", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    out = tmp_path / "out"
    assert setup(verb, *more, *([out] if more else [])) == 220
    assert capfd.readouterr() == ("", f"server-setup: gex: {verb}: the read failed on the server (exit 1): {words}; what it had read is not used.\n")
    assert not list(out.glob("*"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_inspect_ends_well_on_a_server_with_no_data_folder():
    command = serverfacts.COMMANDS["inspect"]
    assert command.endswith("df -h / /data 2>/dev/null; echo @@end@@")
    done = subprocess.run(["sh", "-c", command[command.index("echo '== space'"):].replace("/data", "/no-such-folder")],
                          capture_output=True, text=True, check=False)
    assert (done.returncode, done.stdout.splitlines()[0]) == (0, "== space")


def test_help_says_what_215_216_and_220_mean_now(capfd):
    assert setup("--help") == 0
    out = capfd.readouterr().out
    assert "\n  215  update: the upgrade failed (the message says whether the hold was put back)\n" in out
    assert "\n  216  update: the next kernel's NVIDIA module is not the driver's (not rebooted; the message says whether the hold was put back)\n" in out
    assert "\n  220  inspect, check, baseline or log: the read failed on the server (sudo refused, say)\n" in out


# an answer that is not whole is refused, though ssh ended well (gardener's Request 14, part B)

ANSWERS = {"inspect": INSPECTED, "check": WHOLE + "@@window@@\n", "baseline": RECORDED}


def refused(site, answer, capfd, tmp_path, verb, text, why):
    answer.write_text(text, encoding="utf-8")
    out = tmp_path / "out"
    assert setup(verb, *(["--out", out] if verb == "baseline" else [])) == 220
    assert capfd.readouterr() == ("", f"server-setup: gex: {verb}: the read failed on the server: {why}; what it had read is not used.\n")
    assert not list(out.glob("*"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("verb", ["inspect", "check", "baseline"])
def test_an_answer_with_no_end_mark_is_cut_short(site, answer, capfd, tmp_path, verb):
    refused(site, answer, capfd, tmp_path, verb, ANSWERS[verb], "its answer is cut short")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("verb", ["inspect", "check", "baseline"])
def test_no_answer_at_all_is_cut_short(site, answer, capfd, tmp_path, verb):
    refused(site, answer, capfd, tmp_path, verb, "", "its answer is cut short")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("verb, gone, why", [
    ("inspect", ["Ubuntu 26.04.1 LTS\n7.0.0-1018-aws\n"], "it says nothing under system"),
    ("inspect", ["NAME SIZE\nsda 1T\n", "Mem: 64\n"], "it says nothing under drives and memory"),
    ("inspect", ["NAME SIZE\nsda 1T\n", "Mem: 64\n", "CPU(s): 8\n"], "it says nothing under drives, memory and processor"),
    ("baseline", ["Linux gex 7.0.0\n"], "it says nothing under kernel"),
    ("check", ["7.0.0-1021-aws\n595.112.07\n595.112.07\n"], "it says nothing under kernel"),
])
def test_a_part_that_must_be_there_and_is_empty_is_named(site, answer, capfd, tmp_path, verb, gone, why):
    text = ANSWERS[verb]
    for part in gone:
        assert part in text
        text = text.replace(part, "\n" * part.count("\n"))
    refused(site, answer, capfd, tmp_path, verb, text + "@@end@@\n", why)


def test_an_inspect_with_nothing_held_and_no_card_is_whole(site, answer, capfd):
    answer.write_text(INSPECTED + "@@end@@\n", encoding="utf-8")
    assert setup("inspect") == 0


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("verb", ["inspect", "check", "baseline"])
def test_each_command_ends_with_the_mark(verb):
    assert serverfacts.COMMANDS[verb].endswith("; echo @@end@@")
