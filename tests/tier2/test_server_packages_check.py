"""Tier 2: `server-setup packages check --packages FOLDER`, the look at a folder of Ubuntu packages carried on a drive to a machine with no network
(PLAN.md, "Packages from a drive"; Settled 219). The folder holds the .deb files, the index apt reads (`Packages`), `MANIFEST` (the release, the
architecture, when it was made, the names asked for) and `SHA256SUMS` over every file but itself. The check passes only when every file listed is
there with its sum, nothing is there besides, and the index names exactly the .deb files with the sums of the list. It reads, and writes nothing.

The packages are invented bytes, not real .deb files: the check never opens one. The folder's name has a space, an apostrophe and a $."""
import hashlib
import os

import pytest

from servertools import serverpackages, serversetup

DEBS = {"tlog_14-2.1_amd64.deb": b"tlog, invented\n", "auditd_1%3a4.1.2-1ubuntu0.1_amd64.deb": b"auditd, invented\n",
        "libexample1_2.0-1_all.deb": b"a library, invented\n"}
MANIFEST = ("release: resolute\narchitecture: amd64\nmade: 2027-01-15T08:00:00Z\nasked: tlog auditd\n\n"
            "tlog 14-2.1 tlog_14-2.1_amd64.deb\nauditd 1:4.1.2-1ubuntu0.1 auditd_1%3a4.1.2-1ubuntu0.1_amd64.deb\n"
            "libexample1 2.0-1 libexample1_2.0-1_all.deb\n")
NOT_LISTED = 188


def sha(data):
    return hashlib.sha256(data).hexdigest()


def index(debs):
    return "".join(f"Package: {name.split('_')[0]}\nVersion: 1\nArchitecture: amd64\nFilename: ./{name}\nSize: {len(data)}\nSHA256: {sha(data)}\n\n"
                   for name, data in debs.items())


def write_sums(folder):
    lines = [f"{sha(path.read_bytes())}  {path.name}\n" for path in sorted(folder.iterdir()) if path.name != "SHA256SUMS"]
    (folder / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "drive it's $HOME"
    path.mkdir()
    for name, data in DEBS.items():
        (path / name).write_bytes(data)
    (path / "Packages").write_text(index(DEBS), encoding="utf-8")
    (path / "MANIFEST").write_text(MANIFEST, encoding="utf-8")
    write_sums(path)
    return path


def said(*lines):
    return "".join(f"server-setup: packages: {line}\n" for line in lines)


def not_listed(count):
    unit = "problem" if count == 1 else "problems"
    return f"NOT as listed: {count} {unit}: nothing from this folder is to be installed"


def test_a_folder_as_listed_passes_and_says_what_it_holds(folder, capfd):
    assert serverpackages.check(str(folder)) == 0
    out, err = capfd.readouterr()
    assert out == said("3 packages as listed (resolute amd64, made 2027-01-15T08:00:00Z)")
    assert err == ""


def test_the_check_writes_nothing_and_changes_nothing(folder):
    before = {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in folder.iterdir()}
    assert serverpackages.check(str(folder)) == 0
    assert {path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in folder.iterdir()} == before


def test_a_file_with_one_byte_changed_is_named(folder, capfd):
    (folder / "tlog_14-2.1_amd64.deb").write_bytes(b"tlog, inventeD\n")
    assert serverpackages.check(str(folder)) == NOT_LISTED
    out, err = capfd.readouterr()
    assert out == ""
    assert err == said("tlog_14-2.1_amd64.deb is not the file listed: its SHA-256 is different", not_listed(1))


def test_a_listed_file_that_is_not_there_is_named(folder, capfd):
    (folder / "libexample1_2.0-1_all.deb").unlink()
    assert serverpackages.check(str(folder)) == NOT_LISTED
    assert capfd.readouterr().err == said("libexample1_2.0-1_all.deb is listed and is not there", not_listed(1))


def test_a_file_that_is_there_and_not_listed_is_named(folder, capfd):
    (folder / "extra_1.0_amd64.deb").write_bytes(b"not asked for\n")
    assert serverpackages.check(str(folder)) == NOT_LISTED
    assert capfd.readouterr().err == said("extra_1.0_amd64.deb is there and is not listed", not_listed(1))


def test_every_problem_is_said_in_the_order_of_the_names(folder, capfd):
    (folder / "tlog_14-2.1_amd64.deb").write_bytes(b"changed\n")
    (folder / "libexample1_2.0-1_all.deb").unlink()
    (folder / "extra_1.0_amd64.deb").write_bytes(b"not asked for\n")
    assert serverpackages.check(str(folder)) == NOT_LISTED
    assert capfd.readouterr().err == said("extra_1.0_amd64.deb is there and is not listed", "libexample1_2.0-1_all.deb is listed and is not there",
                                          "tlog_14-2.1_amd64.deb is not the file listed: its SHA-256 is different", not_listed(3))


def test_a_folder_with_no_list_is_refused(folder, capfd):
    (folder / "SHA256SUMS").unlink()
    assert serverpackages.check(str(folder)) == NOT_LISTED
    assert capfd.readouterr().err == said(f"{folder}/SHA256SUMS cannot be read: No such file or directory: this is not a folder made by "
                                          "server-setup packages fetch, or its list is lost")


def test_a_folder_that_is_not_there_is_refused(tmp_path, capfd):
    gone = tmp_path / "no such folder"
    assert serverpackages.check(str(gone)) == NOT_LISTED
    assert capfd.readouterr().err.startswith(said(f"{gone}/SHA256SUMS cannot be read: No such file or directory")[:-1])


@pytest.mark.parametrize("line", ["not a sum  tlog_14-2.1_amd64.deb", "a" * 64 + " one-space.deb", "a" * 64 + "  ../outside.deb",
                                  "a" * 64 + "  sub/inside.deb", "A" * 64 + "  capitals.deb", ""])
def test_a_damaged_list_is_refused_with_its_line(folder, capfd, line):
    sums = folder / "SHA256SUMS"
    lines = sums.read_text(encoding="utf-8").splitlines()
    sums.write_text("\n".join([lines[0], line, *lines[1:]]) + "\n", encoding="utf-8")
    assert serverpackages.check(str(folder)) == NOT_LISTED
    assert capfd.readouterr().err == said(f"{sums}: line 2 is not a sum and a file's name: the list is damaged")


def test_a_package_the_index_does_not_name_is_said(folder, capfd):
    without = {name: data for name, data in DEBS.items() if not name.startswith("auditd")}
    (folder / "Packages").write_text(index(without), encoding="utf-8")
    write_sums(folder)
    assert serverpackages.check(str(folder)) == NOT_LISTED
    assert capfd.readouterr().err == said("auditd_1%3a4.1.2-1ubuntu0.1_amd64.deb is not in the index (Packages): apt would not find it", not_listed(1))


def test_an_index_that_names_a_file_not_in_the_folder_is_said(folder, capfd):
    more = dict(DEBS, **{"gone_1_amd64.deb": b"never downloaded\n"})
    (folder / "Packages").write_text(index(more), encoding="utf-8")
    write_sums(folder)
    assert serverpackages.check(str(folder)) == NOT_LISTED
    assert capfd.readouterr().err == said("the index (Packages) names gone_1_amd64.deb, which is not in the folder", not_listed(1))


def test_an_index_with_another_sum_than_the_list_is_said(folder, capfd):
    wrong = dict(DEBS, **{"tlog_14-2.1_amd64.deb": b"another tlog\n"})
    (folder / "Packages").write_text(index(wrong), encoding="utf-8")
    write_sums(folder)
    assert serverpackages.check(str(folder)) == NOT_LISTED
    assert capfd.readouterr().err == said("the index (Packages) gives tlog_14-2.1_amd64.deb another SHA-256 than the list", not_listed(1))


@pytest.mark.parametrize("missing", ["Packages", "MANIFEST"])
def test_a_folder_without_its_index_or_its_manifest_is_refused(folder, capfd, missing):
    (folder / missing).unlink()
    write_sums(folder)
    assert serverpackages.check(str(folder)) == NOT_LISTED
    assert capfd.readouterr().err == said(f"{missing} is not in the folder: it is not complete", not_listed(1))


def test_a_manifest_that_does_not_say_the_release_is_refused(folder, capfd):
    (folder / "MANIFEST").write_text(MANIFEST.replace("release: resolute\n", ""), encoding="utf-8")
    write_sums(folder)
    assert serverpackages.check(str(folder)) == NOT_LISTED
    assert capfd.readouterr().err == said("MANIFEST does not say the release, the architecture and when it was made", not_listed(1))


def test_a_file_that_cannot_be_read_is_said_not_a_traceback(folder, capfd):
    if os.geteuid() == 0:
        pytest.skip("root reads every file")
    target = folder / "tlog_14-2.1_amd64.deb"
    target.chmod(0)
    try:
        assert serverpackages.check(str(folder)) == NOT_LISTED
    finally:
        target.chmod(0o644)
    assert capfd.readouterr().err == said("tlog_14-2.1_amd64.deb cannot be read: Permission denied", not_listed(1))


def test_a_list_that_is_not_text_is_refused(folder, capfd):
    (folder / "SHA256SUMS").write_bytes(b"\xff\xfe not text\n")
    assert serverpackages.check(str(folder)) == NOT_LISTED
    assert capfd.readouterr().err == said(f"{folder}/SHA256SUMS cannot be read: it is not text: the list is damaged")


def test_an_index_that_cannot_be_read_is_said_once(folder, capfd):
    if os.geteuid() == 0:
        pytest.skip("root reads every file")
    (folder / "Packages").chmod(0)
    try:
        assert serverpackages.check(str(folder)) == NOT_LISTED
    finally:
        (folder / "Packages").chmod(0o644)
    assert capfd.readouterr().err == said("Packages cannot be read: Permission denied", not_listed(1))


def test_a_manifest_that_cannot_be_read_does_not_say_what_the_folder_holds(folder, capfd):
    if os.geteuid() == 0:
        pytest.skip("root reads every file")
    (folder / "MANIFEST").chmod(0)
    try:
        assert serverpackages.check(str(folder)) == NOT_LISTED
    finally:
        (folder / "MANIFEST").chmod(0o644)
    assert capfd.readouterr().err == said("MANIFEST cannot be read: Permission denied",
                                          "MANIFEST does not say the release, the architecture and when it was made", not_listed(2))


def test_a_folder_that_cannot_be_listed_is_refused(folder, capfd):
    if os.geteuid() == 0:
        pytest.skip("root lists every folder")
    folder.chmod(0o300)
    try:
        assert serverpackages.check(str(folder)) == NOT_LISTED
    finally:
        folder.chmod(0o755)
    assert capfd.readouterr().err == said(f"{folder} cannot be read: Permission denied")


# The command line: handed to serverpackages, with no settings file read.

@pytest.fixture
def calls(monkeypatch):
    found = []
    monkeypatch.setattr(serverpackages, "check", lambda *args: found.append(("check", *args)) or NOT_LISTED, raising=False)
    return found


def packages(*args):
    return serversetup.main(["packages", *args], now=lambda: 1_800_000_000.0)


def test_check_is_handed_over_and_its_exit_code_comes_back(calls):
    assert packages("check", "--packages", "/mnt/t7/packages") == NOT_LISTED
    assert calls == [("check", "/mnt/t7/packages")]


def test_check_without_a_folder_is_refused(calls, capfd):
    assert packages("check") == 2
    assert calls == []
    assert "--packages FOLDER" in capfd.readouterr().err


def test_a_shortened_flag_is_refused(calls):
    assert packages("check", "--pack", "/mnt/t7/packages") == 2
    assert calls == []


@pytest.mark.parametrize("flag, value", [("--server", "box"), ("--settings", "servers.conf")])
def test_check_takes_no_server_and_no_settings_file(calls, capfd, flag, value):
    assert serversetup.main([flag, value, "packages", "check", "--packages", "/mnt/t7/packages"], now=lambda: 1_800_000_000.0) == 2
    assert calls == []
    assert capfd.readouterr().err == "server-setup: packages check works on a folder at this machine: it takes no --server and no --settings\n"


def test_a_verb_of_packages_that_does_not_exist_is_refused(calls):
    assert packages("mend", "--packages", "/mnt/t7/packages") == 2
    assert calls == []
