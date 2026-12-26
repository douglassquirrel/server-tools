"""Tier 1: what card-try's part on the server gathers to be brought home, and what it says that it could not (gardener's reading of 5138ef8, 26 December 2026, mends 6 and 10, points 2 to 4; PLAN.md, Settled 305). In this process, on
invented folders; the runner of a command without the card in a process of its own, with a shorter patience."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_card_try_there import JOB, OURS, brought, card, ended, folder, gather, there  # noqa: F401

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")
FOUND = {"how": "ended", "exit": 0, "number": None, "links": [], "others": [], "unseen": [], "not_kept": [], "nothing_fits": [], "not_whole": None}


@pytest.fixture
def with_card(folder, tmp_path):  # noqa: F811
    """The words of a card whose job 7 is this try's and has ended with 3."""
    (folder / "begun").write_text("", encoding="utf-8")
    return card(tmp_path, {"ended": [{**JOB, "how": "ended", "exit": 3, "started": 1000, "ended": 1001}]})


def test_what_is_gathered_is_counted_and_added_up(capsys, folder):  # noqa: F811
    ended(folder)
    (folder / "output.log").write_text("said\n", encoding="utf-8")
    assert gather(capsys, folder, "out") == {**FOUND, "files": 2, "bytes": 2 + 3 + 5}


def test_an_output_that_card_does_not_give_is_never_told_as_whole(capsys, folder, tmp_path, with_card):  # noqa: F811
    program = Path(with_card[0])
    program.write_text(program.read_text(encoding="utf-8").replace('echo "of $2" >&2 ;;', "echo no room >&2; exit 120 ;;"), encoding="utf-8")
    seen = gather(capsys, folder, "*.log", card=with_card, number=7, **OURS)
    assert (seen["how"], seen["exit"], seen["not_whole"], seen["files"]) == ("ended", 3, "card log 7 ended with exit 120", 1)


def test_a_gathering_that_fails_keeps_what_is_known_of_the_end(capsys, folder, with_card):  # noqa: F811
    folder.chmod(0o500)
    try:
        assert gather(capsys, folder, card=with_card, number=7, **OURS) == {"how": "ended", "exit": 3, "number": 7, "not_gathered": f"{folder}/home: Permission denied"}
    finally:
        folder.chmod(0o755)


def test_a_file_that_may_not_have_a_second_name_is_copied(capsys, folder, monkeypatch):  # noqa: F811
    """Linux refuses one of another account's file that we may not write (fs.protected_hardlinks)."""
    def refused(*_args, **_more):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(there().os, "link", refused)
    ended(folder)
    seen = gather(capsys, folder, "out")
    assert (seen["files"], seen["not_kept"]) == (2, []) and (folder / "home" / "files" / "out" / "deep" / "b.png").read_text(encoding="utf-8") == "bb\n"


def test_a_file_that_cannot_be_kept_is_named_and_the_rest_comes(capsys, folder, monkeypatch):  # noqa: F811
    real = os.link

    def link(source, *args, **more):
        if source.endswith("a.png"):
            raise PermissionError(1, "Operation not permitted")
        real(source, *args, **more)
    monkeypatch.setattr(there().os, "link", link)
    ended(folder)
    (folder / "files" / "out" / "a.png").chmod(0)
    seen = gather(capsys, folder, "out")
    assert (seen["files"], seen["not_kept"], seen["bytes"]) == (1, ["out/a.png (Permission denied)"], 3)
    assert brought(folder) == ["files/out/deep/b.png"]


def test_a_folder_that_cannot_be_looked_into_is_named_for_every_pattern_that_could_reach_into_it(capsys, folder):  # noqa: F811
    """* stands for a / too: what is asked for with '*.log' may lie in it."""
    ended(folder)
    (folder / "files" / "out" / "deep").chmod(0)
    try:
        assert [gather(capsys, folder, pattern)["unseen"] for pattern in ("*.log", "out/deep/x.log", "[t]rial.log", "trial.log")] == [["out/deep"], ["out/deep"], ["out/deep"], []]
    finally:
        (folder / "files" / "out" / "deep").chmod(0o755)


def test_what_is_no_file_is_named_and_never_waited_at(capsys, folder):  # noqa: F811
    ended(folder)
    os.mkfifo(folder / "files" / "a.log")
    seen = gather(capsys, folder, "*.log")
    assert (seen["others"], seen["files"], seen["nothing_fits"]) == (["a.log"], 1, [])


def test_the_number_of_another_program_is_not_the_runners(capsys, folder, monkeypatch):  # noqa: F811
    """After a restart of the server the same number may be any program's."""
    monkeypatch.setattr(there(), "_identity", lambda _number: "boot 2, 77", raising=False)
    (folder / "runner").write_text(f"{os.getpid()}\nboot 2, 77\n", encoding="utf-8")
    assert gather(capsys, folder)["how"] == "goes on"
    (folder / "runner").write_text(f"{os.getpid()}\nboot 1, 77\n", encoding="utf-8")
    assert gather(capsys, folder)["how"] == "gone"


def test_who_a_process_is_is_said_by_the_boot_and_its_start(tmp_path):
    (tmp_path / "sys/kernel/random").mkdir(parents=True)
    (tmp_path / "sys/kernel/random/boot_id").write_text("b-1\n", encoding="utf-8")
    (tmp_path / "7").mkdir()
    (tmp_path / "7" / "stat").write_text("7 (a) name (x) S 1 7 7 0 -1 4194304 1 0 0 0 0 0 0 0 20 0 1 0 4711 9 9\n", encoding="utf-8")
    assert there()._identity(7, proc=str(tmp_path)) == "b-1 4711" and there()._identity(8, proc=str(tmp_path)) == ""


# The runner

def runs(folder, tmp_path, *command, **more):  # noqa: F811
    """The runner at work: its own process, asked for this command."""
    text = Path(there().__file__).read_text(encoding="utf-8")
    assert text.count("PATIENCE = 10 ") == 1
    (tmp_path / "there.py").write_text(text.replace("PATIENCE = 10 ", "PATIENCE = 1 "), encoding="utf-8")
    return subprocess.Popen([sys.executable, "-I", str(tmp_path / "there.py"), json.dumps({"do": "run", "marks": [], "folder": str(folder), "command": list(command), "limit": 60})], **more)


def test_the_last_lines_are_kept_though_nobody_reads_what_is_passed_on(folder, tmp_path):  # noqa: F811
    """ssh stands still, as where a terminal was stopped with Ctrl-S."""
    runner = runs(folder, tmp_path, sys.executable, "-c", "print('x' * 300000); print('the last line')", stdout=subprocess.PIPE)
    try:
        until = time.monotonic() + 20
        while not (folder / "end.json").exists() and time.monotonic() < until:
            time.sleep(0.05)
        assert json.loads((folder / "end.json").read_text(encoding="utf-8")) == {"how": "ended", "exit": 0, "not_whole": None}
        assert (folder / "output.log").read_text(encoding="utf-8").endswith("\nthe last line\n")
        assert runner.wait(10) == 0
    finally:
        runner.kill()
        runner.stdout.close()


def test_what_was_started_apart_and_still_writes_is_said(capsys, folder, tmp_path):  # noqa: F811
    script = "import subprocess; subprocess.Popen(['sleep', '6'], start_new_session=True); print('said', flush=True)"
    assert runs(folder, tmp_path, sys.executable, "-c", script, stdout=subprocess.PIPE).communicate(timeout=20)[0] == b"said\n"
    seen = gather(capsys, folder)
    assert (seen["how"], seen["exit"], seen["not_whole"]) == ("ended", 0, "something that the command started apart from itself goes on, and may still write")
