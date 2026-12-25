"""Tier 2: `install-release` is a verb of card itself (qiang's Request 14, Settled 160): it needs neither the folder of card's state nor
a card.conf (it is run by hand from a stick, on a machine whose card may not be set up), it takes its arguments as the verb's usage
says, and the help names it and its two exit codes. The work is cardrelease's and releaseinstall's, with their own tests."""
import io
import os
import tarfile

import pytest

from servertools import card, serverrelease

NAME = "film-director"
A = "a" * 12


def release_file(tmp_path):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as tar:
        info = tarfile.TarInfo("run")
        info.size = 4
        tar.addfile(info, io.BytesIO(b"echo"))
    path = tmp_path / "film.release"
    path.write_bytes(serverrelease.make_release(NAME, A, A + "0" * 28, "2026-12-19T08:00:00Z", out.getvalue()))
    return path


@pytest.fixture(autouse=True)
def no_card_folder(monkeypatch):
    monkeypatch.delenv("CARD_DIR", raising=False)


def test_a_release_is_installed_with_no_card_folder_and_no_card_conf(tmp_path, clock, capsys):
    projects = tmp_path / "work"
    projects.mkdir()
    assert card.main(["install-release", str(release_file(tmp_path)), "--projects", str(projects)], clock=clock) == 0
    assert os.readlink(projects / NAME / "current") == f"releases/{A}"
    assert capsys.readouterr().out.startswith(f"card: installed {NAME} {A} ")


def test_back_is_a_flag_of_the_verb(tmp_path, clock, capsys):
    projects = tmp_path / "work"
    (projects / NAME / "releases" / A).mkdir(parents=True)
    os.symlink(f"releases/{A}", projects / NAME / "current")
    (projects / NAME / "releases" / A / "INSTALLED").write_text(f"{NAME} {A}\n2026-12-19T09:00:00Z\n", encoding="utf-8")
    assert card.main(["install-release", "--back", NAME, "--projects", str(projects)], clock=clock) == 132
    heard = capsys.readouterr().err.splitlines()
    assert heard[0].startswith("card: install-release: whether work is going on here cannot be told (no card.conf in ")
    assert heard[1:] == [f"card: install-release: {NAME} has no release before the current one ({A}): nothing was changed"]


def test_the_exit_code_of_a_refusal_is_the_commands(tmp_path, clock, capsys):
    path = release_file(tmp_path)
    path.write_bytes(path.read_bytes()[:-30])
    assert card.main(["install-release", str(path), "--projects", str(tmp_path)], clock=clock) == 132
    assert capsys.readouterr().err.endswith("it is cut short or damaged; nothing was changed\n")


def test_no_file_and_no_back_is_bad_arguments(clock, capsys):
    assert card.main(["install-release"], clock=clock) == 2
    assert capsys.readouterr().err.startswith("card: install-release: give the release file or --back NAME, not both and not neither: ")


def test_the_help_names_the_verb_and_its_exit_codes(capsys):
    with pytest.raises(SystemExit):
        card.build_parser().parse_args(["--help"])
    text = capsys.readouterr().out
    lines = [line.strip() for line in text.splitlines()]
    assert any(line.startswith("install-release") for line in lines)
    assert ("132 install-release: the release file is refused or cannot be read, or it is older than the current one and "
            "--allow-older was not given (nothing was changed)") in " ".join(" ".join(lines).split())
    assert "133 install-release: the release could not be put in its folder, or current could not be switched" in " ".join(text.split())


def test_the_verbs_own_help_has_its_flags(capsys):
    with pytest.raises(SystemExit):
        card.build_parser().parse_args(["install-release", "--help"])
    text = capsys.readouterr().out
    for word in ("FILE", "--projects", "--allow-older", "--dry-run", "--back"):
        assert word in text
