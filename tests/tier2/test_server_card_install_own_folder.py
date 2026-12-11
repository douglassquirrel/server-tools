"""Tier 2: server-card install takes server-tools' own folder on the server by the projects convention,
PROJECTS/server-tools, as for any project, and no longer from the server's install line (Miao task 43; Settled 77;
PLAN.md, "card's own install on the projects convention").

git and ssh are the stand-ins of test_server_card_install.py. The install fixture names the same folder both ways, as on
aws; these tests make the install line name another folder, or take a line out, to show which one is used."""
import os

import pytest
from conftest import FIRST, git_calls

from servertools import servercard


def server_card(*args):
    return servercard.main(list(args))


def install_line_elsewhere(site):
    """Make the settings' install line name another folder on the server; returns it."""
    elsewhere = site.server / "old install"
    lines = site.settings.read_text(encoding="utf-8").splitlines(keepends=True)
    site.settings.write_text("".join(f"install = {elsewhere}\n" if line.startswith("install = ") else line
                                     for line in lines), encoding="utf-8")
    return elsewhere


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 43)")
def test_the_own_install_goes_into_projects_server_tools_whatever_the_install_line_names(site, install, capfd):
    elsewhere = install_line_elsewhere(site)
    assert server_card("install") == 0
    assert os.readlink(install / "current") == f"releases/{FIRST[:12]}"
    assert not os.path.lexists(elsewhere)
    assert capfd.readouterr().out == (
        f"server-card: installed server-tools {FIRST[:12]} on gex: {install}/current now points to "
        f"releases/{FIRST[:12]} (it pointed nowhere).\n")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 43)")
def test_a_dry_run_names_the_projects_folder(site, install, capfd):
    install_line_elsewhere(site)
    assert server_card("install", "--dry-run") == 0
    assert capfd.readouterr().out == (
        f"server-card: would install server-tools {FIRST[:12]} on gex in {install}/releases/{FIRST[:12]} (current "
        "points nowhere); nothing was copied.\n")


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 43)")
def test_no_projects_line_is_refused_naming_the_projects_line(site, install, tmp_path, capfd):
    text = site.settings.read_text(encoding="utf-8")
    site.settings.write_text("".join(line for line in text.splitlines(keepends=True)
                                     if not line.startswith("projects = ")), encoding="utf-8")
    assert server_card("install") == 140
    assert capfd.readouterr().err == (
        "server-card: the settings name no projects folder for server gex: add a line projects = FOLDER (such as "
        "/data/work) under [server gex]; nothing was installed\n")
    assert site.ssh_calls() == []
    assert git_calls(tmp_path) == []


@pytest.mark.xfail(os.environ.get("LMT_MIAO_TESTS") != "1", strict=True, reason="waiting for the code (task 43)")
def test_who_server_tools_is_refused_whatever_the_install_line_names(site, install, tmp_path, capfd):
    install_line_elsewhere(site)
    assert server_card("install", "--who", "server-tools", "--checkout", str(tmp_path / "a checkout")) == 144
    assert capfd.readouterr().err == (
        f"server-card: {install} is server-tools' own install on gex: install server-tools with server-card install "
        "alone; nothing was installed\n")
    assert site.ssh_calls() == []
    assert git_calls(tmp_path) == []
