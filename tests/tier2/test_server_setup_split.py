"""Tier 2: serversetup.py hands its read-only phase's commands, reading and judging to serverfacts and keeps no copy of
them (Miao task 76b; Settled 113: a module given to Miao is kept under about 400 lines). What the verbs do and say is
unchanged, and pinned in test_server_setup.py; here only that serversetup uses serverfacts' own definitions."""
import os
from pathlib import Path

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serverfacts, serversetup

MOVED = ("PACKAGES", "COMMANDS", "split_answer_parts", "build_facts", "read_check", "check_card_answers",
         "check_card_name", "check_licence", "check_packages", "check_next_kernel", "check_reboot", "judge")
WHOLE = ("@@smi@@ 0\nNVIDIA Example Card, 97887 MiB, 595.112.07, 600.00 W\n@@licence@@\nDual MIT/GPL\n@@packages@@\n"
         "nvidia-utils-595-server hi \n@@kernel@@\n7.0.0-1021-aws\n595.112.07\n595.112.07\n@@reboot@@\n")


@pytest.fixture
def answer(site, tmp_path, monkeypatch):
    path = tmp_path / "answer"
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWER", str(path))
    return path


def setup(*args):
    return serversetup.main([str(arg) for arg in args], now=lambda: 1_800_000_000.0)


@pytest.mark.parametrize("name", MOVED)
def test_serversetup_keeps_no_copy_of_what_moved_to_serverfacts(name):
    assert hasattr(serverfacts, name)
    assert not hasattr(serversetup, name)


def test_serversetup_is_under_400_lines():
    lines = Path(serversetup.__file__).read_text(encoding="utf-8").count("\n")
    assert lines < 400


def test_check_reads_and_judges_with_serverfacts(site, answer, monkeypatch, capfd):
    answer.write_text(WHOLE, encoding="utf-8")
    seen = []

    def judge(facts, card=None):
        seen.append((facts["licence"], card))
        return [("ok", "judged by serverfacts")]

    monkeypatch.setattr(serverfacts, "judge", judge)
    assert setup("check", "--card", "Example") == 0
    assert seen == [("Dual MIT/GPL", "Example")]
    assert capfd.readouterr().out == ("server-setup: gex: ok: judged by serverfacts\n"
                                      "server-setup: gex: check passed (1 of 1)\n")


@pytest.mark.parametrize("verb", ["inspect", "check", "baseline"])
def test_each_verb_sends_serverfacts_command(site, answer, monkeypatch, tmp_path, verb):
    answer.write_text(WHOLE, encoding="utf-8")
    monkeypatch.setitem(serverfacts.COMMANDS, verb, f"echo the {verb} of serverfacts")
    setup(verb, *(["--out", tmp_path / "out"] if verb == "baseline" else []))
    assert site.ssh_calls()[0][-1] == f"echo the {verb} of serverfacts"
