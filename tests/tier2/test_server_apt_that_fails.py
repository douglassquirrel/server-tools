"""Tier 2: an apt that could not fetch, or could not say what an upgrade would change, is not "upgraded" and not "nothing to update" (gardener's Request 108, 1). The scripts themselves run here, by the real sh, with the stand-in for apt-get
(tests/stubs/packages): the answers that other tests invent never showed it."""
import subprocess

import pytest
from conftest import STUBS

from servertools import serverfirstboot, serverupdate

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


INST = "Inst libc6 [2.43-2] (2.43-3 stand-in [amd64])\n"
FIRST_BOOT = serverfirstboot.READ.replace(". /etc/os-release; ", "")          # a Mac has none


@pytest.fixture
def ran(tmp_path, monkeypatch):
    world = tmp_path / "world"
    world.mkdir()
    (world / "upgrades").write_text(INST, encoding="utf-8")
    monkeypatch.setenv("PACKAGES_TEST_DIR", str(world))
    monkeypatch.setenv("PATH", f"{STUBS / 'packages'}:/usr/bin:/bin")

    def run(script, fails=None):
        if fails:
            (world / f"{fails}.code").write_text("100", encoding="ascii")
            (world / f"{fails}.err").write_text("Reading package lists...\nE: Unmet dependencies.\n", encoding="utf-8")
        return subprocess.run(["sh", "-s"], input=script, capture_output=True, text=True, check=False), world
    return run


@pytest.mark.parametrize("script, mark", [(serverupdate.READ, "@@sim@@\n" + INST), (FIRST_BOOT, "@@upgrades@@ 1\n")], ids=["update", "first-boot"])
def test_what_an_upgrade_would_change_is_read(ran, script, mark):
    done, _ = ran(script)
    assert done.returncode == 0 and mark in done.stdout


@WAITING
@pytest.mark.parametrize("script", [serverupdate.READ, FIRST_BOOT], ids=["update", "first-boot"])
def test_an_apt_that_cannot_say_what_would_change_ends_the_read_with_its_words(ran, script):
    done, _ = ran(script, fails="simulated-upgrade")
    assert done.returncode == 1 and done.stderr.splitlines()[-1] == "E: Unmet dependencies."


@WAITING
@pytest.mark.parametrize("script", [serverupdate.UPGRADE, serverfirstboot.START + serverfirstboot.FETCH], ids=["update", "first-boot"])
def test_lists_that_could_not_be_fetched_are_a_failure(ran, script):
    """apt-get update warns and ends with 0 where no source can be reached, unless it is told that any failure counts."""
    done, world = ran(script)
    asked = (world / "calls").read_text(encoding="utf-8").split("apt-get\n")[1].splitlines()
    assert "  update" in asked and "  APT::Update::Error-Mode=any" in asked and done.returncode == 0
