"""Tier 2: `block off` says "done" only once the block is seen to be gone, and no verb takes an nft that cannot be asked for "not on" (gardener's Request 108, 3). The scripts themselves run here, by the real sh, in a folder that stands for /run,
with the stand-ins for nft and systemctl (tests/stubs/block)."""
import subprocess

import pytest
from conftest import STUBS

from servertools import serverblock

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


UNKNOWN = "nft cannot be asked: whether the block is on is not known"


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A machine with the block on, begun by this release; run(script) gives (exit code, what it said, its last words on stderr)."""
    class Box:
        folder = tmp_path
        ended = tmp_path / "run" / "server-tools-block.ended"

        def run(self, script):
            done = subprocess.run(["sh", "-s"], input=script.replace("/run/", f"{tmp_path}/run/"), capture_output=True, text=True, check=False)
            return done.returncode, done.stdout.split("\n")[:-1], (done.stderr.splitlines() or [""])[-1]
    monkeypatch.setenv("BLOCK_TEST", str(tmp_path))
    monkeypatch.setenv("PATH", f"{STUBS / 'block'}:/usr/bin:/bin")
    (tmp_path / "run").mkdir()
    (tmp_path / "table").touch()
    way_back = serverblock.ON.split("<<'OFF'\n")[1].split("\nOFF\n")[0] + "\n"
    (tmp_path / "run" / "server-tools-block-off.sh").write_text(way_back.replace("/run/", f"{tmp_path}/run/"), encoding="utf-8")
    return Box()


def test_off_takes_the_table_away_and_notes_when(box):
    assert box.run(serverblock.OFF) == (0, ["@@was-on@@", "@@off@@"], "")
    assert not (box.folder / "table").exists() and box.ended.exists()
    assert "stop server-tools-block-off.timer" in (box.folder / "calls").read_text(encoding="utf-8")


@WAITING
def test_a_block_that_does_not_go_is_a_failure_and_keeps_its_timer(box):
    (box.folder / "stuck").touch()
    code, said, why = box.run(serverblock.OFF)
    assert (code, why) == (1, "the block is still on: nft did not take it away") and "@@off@@" not in said
    assert not box.ended.exists() and not (box.folder / "calls").exists()


@WAITING
def test_one_begun_by_an_older_release_whose_way_back_says_nothing_is_looked_at_too(box):
    (box.folder / "stuck").touch()
    (box.folder / "run" / "server-tools-block-off.sh").write_text("nft delete table inet server-tools-block 2>/dev/null || true\n", encoding="utf-8")
    assert box.run(serverblock.OFF)[0] == 1


@WAITING
def test_one_whose_way_back_is_lost_is_taken_away_all_the_same(box):
    (box.folder / "run" / "server-tools-block-off.sh").unlink()
    assert box.run(serverblock.OFF) == (0, ["@@was-on@@", "@@off@@"], "") and not (box.folder / "table").exists()


@WAITING
@pytest.mark.parametrize("script", [serverblock.OFF, serverblock.KEEP, serverblock.STATUS], ids=["off", "keep", "status"])
def test_an_nft_that_cannot_be_asked_is_no_word_on_the_block(box, script):
    (box.folder / "blind").touch()
    code, said, why = box.run(script)
    assert (code, why) == (1, UNKNOWN) and not any(line.startswith(("@@on@@", "@@not-on@@", "@@was-off@@", "@@kept@@", "@@off@@")) for line in said)


@pytest.mark.parametrize("there, words", [(True, "yes"), (False, "no")])
def test_status_says_which(box, there, words):
    if not there:
        (box.folder / "table").unlink()
    code, said, _ = box.run(serverblock.STATUS)
    assert code == 0 and said[0] == f"@@on@@ {words}"
