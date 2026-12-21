"""Tier 2: the card verb `log JOB` as card's main takes it (qiang's Request 24, round 1, finding F3; Squirrel: "3 verb for a log"): wired to cardstatus.command_log (Miao task 173).
Miao task 174; PLAN.md, open question 123."""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import card_main, write_state

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import card


def ended(number):
    return {"id": number, "who": "film", "command": ["make", "video"], "exit": 0, "how": "ended", "started": 100, "ended": 200}


def test_log_prints_the_output_of_a_job(folder, clock, capfd):
    write_state(folder, ended=[ended(1)], next_number=2)
    (folder / "output").mkdir(mode=0o700)
    (folder / "output" / "1.log").write_text("from the job\n", encoding="utf-8")
    assert card_main(clock, "--dir", str(folder), "log", "1") == 0
    assert capfd.readouterr() == ("from the job\n", "")


def test_log_of_a_job_that_is_not_there_is_refused_with_125(folder, clock, capfd):
    write_state(folder, ended=[ended(1)], next_number=2)
    assert card_main(clock, "--dir", str(folder), "log", "4") == 125
    assert capfd.readouterr() == ("", "card: there is no job 4: card status lists the jobs waiting, running and ended lately.\n")


@pytest.mark.parametrize("args", [(), ("one",), ("1", "2")])
def test_log_wants_one_job_number(folder, clock, args, capfd):
    assert card_main(clock, "--dir", str(folder), "log", *args) == 2


def test_log_is_one_of_the_verbs_the_help_lists(folder, clock, capsys):
    assert card_main(clock, "--help") == 0
    out = capsys.readouterr().out
    assert any(line.split()[:1] == ["log"] for line in out.splitlines()), out
    assert card.VERBS["log"] is not None


def test_log_needs_a_folder_as_the_other_verbs_do(clock, capfd, monkeypatch):
    monkeypatch.delenv("CARD_DIR", raising=False)
    assert card_main(clock, "log", "1") == 120
    err = capfd.readouterr().err
    assert err.startswith("card: no folder: give --dir DIR or set CARD_DIR")


def test_the_real_program_runs_it(folder, tmp_path):
    write_state(folder, ended=[ended(1)], next_number=2)
    (folder / "output").mkdir(mode=0o700)
    (folder / "output" / "1.log").write_text("hello from a file\n", encoding="utf-8")
    program = Path(card.__file__).resolve().parent.parent / "card"
    done = subprocess.run([sys.executable, "-B", str(program), "--dir", str(folder), "log", "1"], capture_output=True, text=True, check=False)
    assert (done.returncode, done.stdout, done.stderr) == (0, "hello from a file\n", "")
