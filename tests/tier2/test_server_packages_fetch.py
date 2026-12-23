"""Tier 2: `server-setup packages fetch`, which makes the folder of Ubuntu packages that a machine with no network installs from (PLAN.md, "Packages
from a drive"; Settled 219). It runs on an Ubuntu machine that has a network: apt is asked, with files of its own and an empty record of what is
installed, for the names given and all they depend on, for one release and one architecture; then the index, MANIFEST and SHA256SUMS are written.

apt-get and dpkg-deb are stand-ins (tests/stubs/packages), the only programs on PATH: no network is reached and nothing is installed. The packages
are invented bytes. apt's lines are as the Ubuntu 26.04 machine gave them on 23 December 2026 (apt 3.2.2). The sizes in apt's list are invented too,
and are not the sizes of the invented files. The folder's path has a space, an apostrophe and a $."""
import hashlib
import io
import os
import pwd
import sys

import pytest
from conftest import STUBS

from servertools import serverpackages, serversetup

waiting = pytest.mark.xfail(strict=True, reason="waiting for the code")

NOW = 1_800_000_000.0
MADE = "2027-01-15T08:00:00Z"
REFUSED, FAILED, NOT_LISTED = 186, 187, 188
USER = pwd.getpwuid(os.geteuid()).pw_name
# Each file: its bytes, what dpkg-deb -f says of it, and the size apt's list gives it.
DEBS = {
    "tlog_14-2.1_amd64.deb": (b"tlog, invented\n", ("Package: tlog\nVersion: 14-2.1\nArchitecture: amd64\nDepends: libexample1 (>= 2.0)\n"
                              "Description: terminal recording, invented\n It records.\n .\n And it plays back.\n"), 34514),
    "auditd_1%3a4.1.2-1ubuntu0.1_amd64.deb": (b"auditd, invented\n", ("Package: auditd\nVersion: 1:4.1.2-1ubuntu0.1\nArchitecture: amd64\n"
                                              "Description: audit, invented\n"), 221038),
    "libexample1_2.0-1_all.deb": (b"a library, invented\n", ("Package: libexample1\nVersion: 2.0-1\nArchitecture: all\n"
                                  "Description: a library, invented\n"), 1500000),
}
MANIFEST = (f"release: resolute\narchitecture: amd64\nmade: {MADE}\nasked: tlog auditd\n\n"
            "auditd 1:4.1.2-1ubuntu0.1 auditd_1%3a4.1.2-1ubuntu0.1_amd64.deb\nlibexample1 2.0-1 libexample1_2.0-1_all.deb\n"
            "tlog 14-2.1 tlog_14-2.1_amd64.deb\n")
ASKING = "asking apt for 2 names and all they depend on, for resolute amd64: the package lists first"
TO_COME = "3 packages to download, 1.8 MB"
NO_NETWORK = ("E: Failed to fetch http://archive.ubuntu.com/ubuntu/dists/resolute/InRelease  Could not resolve 'archive.ubuntu.com'\n"
              "E: Some index files failed to download. They have been ignored, or old ones used instead.\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def index():
    return "\n".join(f"{control}Filename: ./{name}\nSize: {len(data)}\nSHA256: {sha(data)}\n" for name, (data, control, _) in sorted(DEBS.items()))


def sums(folder):
    return "".join(f"{sha(path.read_bytes())}  {path.name}\n" for path in sorted(folder.iterdir()) if path.name != "SHA256SUMS")


def said(*lines):
    return "".join(f"server-setup: packages: {line}\n" for line in lines)


def options(work, arch="amd64"):
    """What every call of apt-get begins with: its own files in the work folder, one architecture, nothing of the machine's."""
    pairs = [f"Dir::State={work}/state", f"Dir::State::status={work}/status", f"Dir::Cache={work}/cache", f"Dir::Etc::sourcelist={work}/sources.list",
             "Dir::Etc::sourceparts=-", f"Dir::Etc::preferencesparts={work}/etc/preferences.d", f"Dir::Etc::main={work}/etc/none",
             f"Dir::Etc::parts={work}/etc/apt.conf.d", f"APT::Architecture={arch}", f"APT::Architectures={arch}", "Debug::NoLocking=1",
             f"APT::Sandbox::User={USER}", "Acquire::Languages=none", "APT::Install-Recommends=false"]
    return [word for pair in pairs for word in ("-o", pair)]


class World:
    def __init__(self, tmp_path, monkeypatch):
        self.folder = tmp_path / "world"
        for part in ("pool", "control"):
            (self.folder / part).mkdir(parents=True)
        self.out = tmp_path / "drive it's $HOME" / "packages"
        self.out.parent.mkdir()
        self.work = self.out.parent / "packages.fetching"
        self.keyring = self.folder / "ubuntu-archive-keyring.gpg"
        self.keyring.write_bytes(b"not a keyring: no test reads it\n")
        monkeypatch.setattr(serverpackages, "KEYRING", str(self.keyring), raising=False)
        monkeypatch.setenv("PACKAGES_TEST_DIR", str(self.folder))
        monkeypatch.setenv("PATH", str(STUBS / "packages"))
        for name, (data, control, _) in DEBS.items():
            (self.folder / "pool" / name).write_bytes(data)
            (self.folder / "control" / name).write_text(control, encoding="utf-8")
        self.listed(*DEBS)

    def listed(self, *names):
        """apt's list of what it would download, as -qq --print-uris gives it."""
        lines = [f"'http://archive.ubuntu.com/ubuntu/pool/main/{name[0]}/{name}' {name} {DEBS[name][2]} MD5Sum:0123456789abcdef0123456789abcdef\n"
                 for name in names]
        (self.folder / "uris").write_text("".join(lines), encoding="utf-8")

    def fails(self, step, words, code=100):
        (self.folder / f"{step}.code").write_text(str(code), encoding="utf-8")
        (self.folder / f"{step}.err").write_text(words, encoding="utf-8")

    def seen(self, what):
        return (self.folder / f"{what}-seen").read_text(encoding="utf-8")

    def calls(self):
        path = self.folder / "calls"
        found = []
        for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
            if line.startswith("  "):
                found[-1][1].append(line[2:])
            else:
                found.append((line, []))
        return found

    def steps(self):
        """The calls in short: update, uris, download, dpkg-deb."""
        short = []
        for program, args in self.calls():
            short.append(program if program == "dpkg-deb" else "update" if "update" in args else "uris" if "--print-uris" in args else "download")
        return short

    def fetch(self, *names, release="resolute", arch="amd64", installed=(), dry_run=False):
        return serverpackages.fetch(str(self.out), release, arch, list(names or ("tlog", "auditd")), list(installed), dry_run, NOW)

    def nothing_made(self):
        return [path.name for path in self.out.parent.iterdir()] == []


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


# The folder it makes.

def test_fetch_makes_the_folder_with_its_index_its_manifest_and_its_list(world, capfd):
    assert world.fetch() == 0
    out, err = capfd.readouterr()
    assert sorted(path.name for path in world.out.iterdir()) == sorted([*DEBS, "MANIFEST", "Packages", "SHA256SUMS"])
    for name, (data, _, _) in DEBS.items():
        assert (world.out / name).read_bytes() == data
    assert (world.out / "Packages").read_text(encoding="utf-8") == index()
    assert (world.out / "MANIFEST").read_text(encoding="utf-8") == MANIFEST
    assert (world.out / "SHA256SUMS").read_text(encoding="utf-8") == sums(world.out)
    assert out == said(ASKING, TO_COME, "downloading", f"3 packages as listed (resolute amd64, made {MADE})",
                       f"{world.out} is made: on the machine with no network, give it as --packages FOLDER")
    assert err == ""


def test_the_folder_fetch_makes_passes_check(world, capfd):
    assert world.fetch() == 0
    capfd.readouterr()
    assert serverpackages.check(str(world.out)) == 0
    assert capfd.readouterr().out == said(f"3 packages as listed (resolute amd64, made {MADE})")


def test_the_work_folder_is_gone_after_a_fetch(world):
    assert world.fetch() == 0
    assert sorted(path.name for path in world.out.parent.iterdir()) == ["packages"]


def test_an_empty_folder_that_is_there_is_filled(world):
    world.out.mkdir()
    assert world.fetch() == 0
    assert (world.out / "SHA256SUMS").read_text(encoding="utf-8") == sums(world.out)


def test_a_file_apt_left_that_its_list_does_not_name_is_not_taken(world):
    world.listed("tlog_14-2.1_amd64.deb", "libexample1_2.0-1_all.deb")
    assert world.fetch("tlog") == 0
    assert sorted(path.name for path in world.out.iterdir() if path.name.endswith(".deb")) == ["libexample1_2.0-1_all.deb", "tlog_14-2.1_amd64.deb"]
    assert world.steps() == ["update", "uris", "download", "dpkg-deb", "dpkg-deb"]


# What apt is asked.

def test_apt_is_asked_with_files_of_its_own_and_the_names_after_two_dashes(world):
    assert world.fetch() == 0
    start = options(world.work)
    there = f"{world.work}/cache/archives"
    assert world.calls() == [
        ("apt-get", [*start, "-q", "-o", "APT::Update::Error-Mode=any", "update"]),
        ("apt-get", [*start, "-qq", "--download-only", "-y", "--print-uris", "install", "--", "tlog", "auditd"]),
        ("apt-get", [*start, "-q", "--download-only", "-y", "install", "--", "tlog", "auditd"]),
        ("dpkg-deb", ["-f", f"{there}/auditd_1%3a4.1.2-1ubuntu0.1_amd64.deb"]),
        ("dpkg-deb", ["-f", f"{there}/libexample1_2.0-1_all.deb"]),
        ("dpkg-deb", ["-f", f"{there}/tlog_14-2.1_amd64.deb"]),
    ]


def test_apt_reads_ubuntus_sources_only_an_empty_record_and_speaks_english(world):
    assert world.fetch() == 0
    by = f"[arch=amd64 signed-by={world.keyring}]"
    assert world.seen("sources") == (f"deb {by} http://archive.ubuntu.com/ubuntu resolute main universe restricted multiverse\n"
                                     f"deb {by} http://archive.ubuntu.com/ubuntu resolute-updates main universe restricted multiverse\n"
                                     f"deb {by} http://security.ubuntu.com/ubuntu resolute-security main universe restricted multiverse\n")
    assert world.seen("status") == "empty\n"
    assert world.seen("language") == "C\n"


def test_an_architecture_that_is_not_amd64_comes_from_the_ports_mirror(world, capfd):
    assert world.fetch(release="noble", arch="arm64") == 0
    by = f"[arch=arm64 signed-by={world.keyring}]"
    assert world.seen("sources") == (f"deb {by} http://ports.ubuntu.com/ubuntu-ports noble main universe restricted multiverse\n"
                                     f"deb {by} http://ports.ubuntu.com/ubuntu-ports noble-updates main universe restricted multiverse\n"
                                     f"deb {by} http://ports.ubuntu.com/ubuntu-ports noble-security main universe restricted multiverse\n")
    assert world.calls()[0] == ("apt-get", [*options(world.work, "arm64"), "-q", "-o", "APT::Update::Error-Mode=any", "update"])
    assert (world.out / "MANIFEST").read_text(encoding="utf-8").startswith(f"release: noble\narchitecture: arm64\nmade: {MADE}\n")
    assert capfd.readouterr().out.startswith(said("asking apt for 2 names and all they depend on, for noble arm64: the package lists first"))


def test_the_names_of_an_installed_file_are_asked_for_after_the_names_given(world, tmp_path, capfd):
    kept = tmp_path / "kept list.txt"
    kept.write_text("auditd\t1:4.1.2-1ubuntu0.1\n\n# a note, not a name\nlibexample1:amd64 2.0-1\ntlog\n  ufw  \n", encoding="utf-8")
    assert world.fetch("tlog", "g++-15", installed=[str(kept)]) == 0
    names = ["tlog", "g++-15", "auditd", "libexample1:amd64", "ufw"]
    assert world.calls()[2] == ("apt-get", [*options(world.work), "-q", "--download-only", "-y", "install", "--", *names])
    assert (world.out / "MANIFEST").read_text(encoding="utf-8").splitlines()[3] == "asked: tlog g++-15 auditd libexample1:amd64 ufw"
    assert capfd.readouterr().out.startswith(said("asking apt for 5 names and all they depend on, for resolute amd64: the package lists first"))


def test_one_name_is_one_name_and_one_package_one_package(world, capfd):
    world.listed("libexample1_2.0-1_all.deb")
    assert world.fetch("libexample1") == 0
    assert capfd.readouterr().out == said("asking apt for 1 name and all it depends on, for resolute amd64: the package lists first",
                                          "1 package to download, 1.5 MB", "downloading", f"1 package as listed (resolute amd64, made {MADE})",
                                          f"{world.out} is made: on the machine with no network, give it as --packages FOLDER")


@waiting
def test_a_folder_named_from_where_we_stand_reaches_apt_as_a_whole_path(world, capfd, monkeypatch):
    monkeypatch.chdir(world.out.parent)
    assert serverpackages.fetch("packages", "resolute", "amd64", ["tlog", "auditd"], [], False, NOW) == 0
    assert world.calls()[0] == ("apt-get", [*options(world.work), "-q", "-o", "APT::Update::Error-Mode=any", "update"])
    assert capfd.readouterr().out.endswith(said(f"{world.out} is made: on the machine with no network, give it as --packages FOLDER"))


def test_an_empty_line_in_apts_list_is_passed_over(world):
    uris = world.folder / "uris"
    uris.write_text(uris.read_text(encoding="utf-8").replace("\n", "\n\n"), encoding="utf-8")
    assert world.fetch() == 0
    assert sorted(path.name for path in world.out.iterdir() if path.name.endswith(".deb")) == sorted(DEBS)


class Shared(io.RawIOBase):
    """The bytes of two streams in the order they reach the file the streams share."""

    def __init__(self, log):
        super().__init__()
        self.log = log

    def writable(self):
        return True

    def write(self, data):
        self.log.append(bytes(data))
        return len(data)


@waiting
def test_each_line_is_said_as_it_happens_so_a_log_both_streams_share_is_in_order(world, monkeypatch):
    log = []
    held_back = io.TextIOWrapper(io.BufferedWriter(Shared(log), 65536), encoding="utf-8")                   # as stdout is when it is a file
    at_once = io.TextIOWrapper(io.BufferedWriter(Shared(log), 65536), encoding="utf-8", line_buffering=True)  # as stderr is
    monkeypatch.setattr(sys, "stdout", held_back)
    monkeypatch.setattr(sys, "stderr", at_once)
    world.fails("update", NO_NETWORK)
    assert world.fetch() == REFUSED
    held_back.flush()
    assert b"".join(log).decode("utf-8") == said(
        ASKING, "apt-get: E: Failed to fetch http://archive.ubuntu.com/ubuntu/dists/resolute/InRelease  Could not resolve 'archive.ubuntu.com'",
        "apt-get: E: Some index files failed to download. They have been ignored, or old ones used instead.",
        "the package lists could not be fetched (apt-get update, exit 100): there is no network here, or no release 'resolute' for amd64: "
        f"nothing was downloaded and {world.out} is as it was")


# --dry-run: everything up to the download.

def test_dry_run_asks_apt_what_would_come_and_downloads_nothing(world, capfd):
    assert world.fetch(dry_run=True) == 0
    out, err = capfd.readouterr()
    assert out == said(ASKING, TO_COME, f"--dry-run: nothing was downloaded and {world.out} was not made")
    assert err == ""
    assert world.steps() == ["update", "uris"]
    assert world.nothing_made()


def test_dry_run_passes_on_a_refusal_of_apts(world, capfd):
    world.fails("uris", "E: Unable to locate package no-such-package\n")
    assert world.fetch("no-such-package", dry_run=True) == REFUSED
    assert world.nothing_made()


# Refused before apt is asked anything: nothing is written and no program is run.

def refused(world, capfd, *lines):
    out, err = capfd.readouterr()
    assert (out, err) == ("", said(*lines))
    assert world.calls() == []
    assert not world.work.exists()
    return True


def test_a_folder_that_is_not_empty_is_refused_and_left_as_it_was(world, capfd):
    world.out.mkdir()
    (world.out / "old_1.0_amd64.deb").write_bytes(b"from before\n")
    assert world.fetch() == REFUSED
    assert refused(world, capfd, f"{world.out} is not empty: fetch fills a folder of its own: name one that is not there yet, or an empty one")
    assert [(path.name, path.read_bytes()) for path in world.out.iterdir()] == [("old_1.0_amd64.deb", b"from before\n")]


def test_a_file_in_the_folders_place_is_refused(world, capfd):
    world.out.write_text("a file\n", encoding="utf-8")
    assert world.fetch() == REFUSED
    assert refused(world, capfd, f"{world.out} is a file, not a folder: name a folder that is not there yet, or an empty one")
    assert world.out.read_text(encoding="utf-8") == "a file\n"


def test_a_folder_whose_own_folder_is_not_there_is_refused(world, capfd):
    world.out = world.out.parent / "not made" / "packages"
    assert world.fetch() == REFUSED
    assert refused(world, capfd, f"{world.out} cannot be made: {world.out.parent} is not a folder: make it first")
    assert not world.out.parent.exists()


def test_a_work_folder_left_by_a_stopped_fetch_is_refused_and_kept(world, capfd):
    world.work.mkdir()
    (world.work / "status").write_text("", encoding="utf-8")
    assert world.fetch() == REFUSED
    out, err = capfd.readouterr()
    assert (out, err) == ("", said(f"{world.work} is there, left by a fetch that was stopped: look at it, remove it, and run this again"))
    assert world.calls() == []
    assert [path.name for path in world.work.iterdir()] == ["status"]
    assert not world.out.exists()


@pytest.mark.parametrize("name", ["it's", "two words", "$HOME", "Tlog", "-oAPT::Get::Simulate=1", "tlog=14-2.1", "", "tlog\nauditd", "tlög", "t", "tlog:",
                                  "tlog;id", "../tlog"])
def test_a_name_that_is_not_a_packages_name_never_reaches_apt(world, capfd, name):
    assert world.fetch("tlog", name) == REFUSED
    assert refused(world, capfd, f"{name!r} is not a package's name (small letters, digits and + . - only, with :ARCHITECTURE after it if any)")
    assert world.nothing_made()


def test_a_line_of_an_installed_file_that_is_not_a_name_is_refused_with_its_line(world, tmp_path, capfd):
    kept = tmp_path / "kept.txt"
    kept.write_text("tlog\nauditd\n$(reboot) 1.0\nufw\n", encoding="utf-8")
    assert world.fetch("tlog", installed=[str(kept)]) == REFUSED
    assert refused(world, capfd, f"{kept}: line 3: '$(reboot)' is not a package's name (small letters, digits and + . - only, with :ARCHITECTURE "
                                 "after it if any)")


def test_an_installed_file_that_is_not_there_is_refused(world, tmp_path, capfd):
    gone = tmp_path / "no such list.txt"
    assert world.fetch("tlog", installed=[str(gone)]) == REFUSED
    assert refused(world, capfd, f"{gone} cannot be read: No such file or directory")


def test_an_installed_file_that_is_not_text_is_refused(world, tmp_path, capfd):
    kept = tmp_path / "kept.bin"
    kept.write_bytes(b"\xff\xfe\x00tlog\n")
    assert world.fetch("tlog", installed=[str(kept)]) == REFUSED
    assert refused(world, capfd, f"{kept} cannot be read: it is not text")


def test_an_installed_file_with_no_name_in_it_is_refused(world, tmp_path, capfd):
    kept = tmp_path / "kept.txt"
    kept.write_text("\n# nothing yet\n", encoding="utf-8")
    assert world.fetch("tlog", installed=[str(kept)]) == REFUSED
    assert refused(world, capfd, f"{kept} names no package: one name a line is expected")


@pytest.mark.parametrize("release", ["resolute main", "", "Resolute", "../resolute", "resolute\ndeb http://elsewhere.example/ubuntu resolute main", "26.04"])
def test_a_release_that_is_not_a_releases_name_never_reaches_the_sources(world, capfd, release):
    assert world.fetch(release=release) == REFUSED
    assert refused(world, capfd, f"--release {release!r} is not a release's name: one word in small letters, as resolute")


@pytest.mark.parametrize("arch", ["amd64 trusted=yes", "", "AMD64", "amd64]", "x86/64"])
def test_an_architecture_that_is_not_one_word_never_reaches_the_sources(world, capfd, arch):
    assert world.fetch(arch=arch) == REFUSED
    assert refused(world, capfd, f"--arch {arch!r} is not an architecture's name: one word, as amd64 or arm64")


@pytest.mark.parametrize("missing", ["apt-get", "dpkg-deb"])
def test_a_machine_without_apt_or_dpkg_is_refused(world, capfd, tmp_path, monkeypatch, missing):
    programs = tmp_path / "programs"
    programs.mkdir()
    for name in {"apt-get", "dpkg-deb"} - {missing}:
        (programs / name).symlink_to(STUBS / "packages" / "stand-in")
    monkeypatch.setenv("PATH", str(programs))
    assert world.fetch() == REFUSED
    assert refused(world, capfd, f"{missing} is not on this machine: packages fetch runs on an Ubuntu machine that has a network (a Lima machine on a "
                                 "Mac), never on the server the packages are for")
    assert world.nothing_made()


def test_a_machine_without_ubuntus_keyring_is_refused(world, capfd):
    world.keyring.unlink()
    assert world.fetch() == REFUSED
    assert refused(world, capfd, f"{world.keyring} is not there: apt could not check that what it downloads is Ubuntu's: this is not an Ubuntu "
                                 "machine, or its package ubuntu-keyring is gone")
    assert world.nothing_made()


@waiting
def test_a_place_where_the_work_folder_cannot_be_made_is_refused(world, capfd):
    if os.geteuid() == 0:
        pytest.skip("root writes in every folder")
    world.out.parent.chmod(0o555)
    try:
        assert world.fetch() == REFUSED
    finally:
        world.out.parent.chmod(0o755)
    assert refused(world, capfd, f"{world.work} cannot be made: Permission denied: fetch keeps apt's own files there while it runs: nothing was "
                                 f"downloaded and {world.out} is as it was")
    assert world.nothing_made()


@waiting
def test_an_account_with_no_name_is_refused(world, capfd, monkeypatch):
    def no_name(number):
        raise KeyError(f"getpwuid(): uid not found: {number}")
    monkeypatch.setattr(pwd, "getpwuid", no_name)
    assert world.fetch() == REFUSED
    assert refused(world, capfd, f"this account (number {os.geteuid()}) has no name on this machine: apt cannot be run as it")
    assert world.nothing_made()


# Refused by apt, before anything is downloaded: its own words are passed on, and no folder is left.

def test_with_no_network_it_refuses_with_apts_words_and_makes_nothing(world, capfd):
    world.fails("update", NO_NETWORK)
    assert world.fetch() == REFUSED
    out, err = capfd.readouterr()
    assert out == said(ASKING)
    assert err == said("apt-get: E: Failed to fetch http://archive.ubuntu.com/ubuntu/dists/resolute/InRelease  Could not resolve 'archive.ubuntu.com'",
                       "apt-get: E: Some index files failed to download. They have been ignored, or old ones used instead.",
                       "the package lists could not be fetched (apt-get update, exit 100): there is no network here, or no release 'resolute' for "
                       f"amd64: nothing was downloaded and {world.out} is as it was")
    assert world.steps() == ["update"]
    assert world.nothing_made()


def test_a_name_apt_does_not_know_is_refused_before_any_download(world, capfd):
    world.fails("uris", "E: Unable to locate package no-such-package\n")
    assert world.fetch("tlog", "no-such-package") == REFUSED
    out, err = capfd.readouterr()
    assert out == said(ASKING)
    assert err == said("apt-get: E: Unable to locate package no-such-package",
                       "apt cannot give what was asked (apt-get, exit 100): a name it does not know, or one whose needs cannot be met for resolute "
                       f"amd64: nothing was downloaded and {world.out} is as it was")
    assert world.steps() == ["update", "uris"]
    assert world.nothing_made()


def test_only_the_last_ten_lines_of_apts_words_are_passed_on(world, capfd):
    world.fails("uris", "".join(f"E: line {number}\n" for number in range(1, 13)))
    assert world.fetch() == REFUSED
    lines = capfd.readouterr().err.splitlines()
    assert lines[:-1] == [f"server-setup: packages: apt-get: E: line {number}" for number in range(3, 13)]


def test_a_list_from_apt_with_nothing_in_it_is_refused(world, capfd):
    world.listed()
    assert world.fetch() == REFUSED
    assert capfd.readouterr().err == said(f"apt found nothing to download for these names: nothing was downloaded and {world.out} is as it was")
    assert world.steps() == ["update", "uris"]
    assert world.nothing_made()


@pytest.mark.parametrize("line", ["Reading package lists...", "'http://archive.ubuntu.com/ubuntu/pool/main/t/tlog.deb' ../tlog.deb 10 MD5Sum:0",
                                  "'http://archive.ubuntu.com/ubuntu/pool/main/t/tlog.deb' tlog.deb many MD5Sum:0",
                                  "'http://archive.ubuntu.com/ubuntu/pool/main/t/tlog.txt' tlog.txt 10 MD5Sum:0"])
def test_a_line_of_apts_list_that_is_not_a_package_file_and_its_size_is_refused(world, capfd, line):
    (world.folder / "uris").write_text(f"{line}\n", encoding="utf-8")
    assert world.fetch() == REFUSED
    assert capfd.readouterr().err == said("apt's list of what it would download has a line that is not a package's file and its size: nothing was "
                                          f"downloaded and {world.out} is as it was")
    assert world.steps() == ["update", "uris"]
    assert world.nothing_made()


# Failed after the download began: no folder that looks finished is left.

def test_a_download_that_fails_leaves_no_folder(world, capfd):
    world.fails("download", "E: Failed to fetch http://archive.ubuntu.com/ubuntu/pool/main/t/tlog/tlog_14-2.1_amd64.deb  Connection timed out\n")
    assert world.fetch() == FAILED
    out, err = capfd.readouterr()
    assert out == said(ASKING, TO_COME, "downloading")
    assert err == said("apt-get: E: Failed to fetch http://archive.ubuntu.com/ubuntu/pool/main/t/tlog/tlog_14-2.1_amd64.deb  Connection timed out",
                       f"the download failed (apt-get, exit 100): no folder was made, {world.out} is as it was: run this again")
    assert world.steps() == ["update", "uris", "download"]
    assert world.nothing_made()


def test_a_file_apt_said_it_would_download_and_did_not_leave_fails(world, capfd):
    (world.folder / "pool" / "libexample1_2.0-1_all.deb").unlink()
    assert world.fetch() == FAILED
    assert capfd.readouterr().err == said("apt did not leave libexample1_2.0-1_all.deb, which it said it would download: no folder was made, "
                                          f"{world.out} is as it was: run this again")
    assert world.nothing_made()


def test_a_file_dpkg_cannot_read_as_a_package_fails(world, capfd):
    (world.folder / "control" / "libexample1_2.0-1_all.deb").unlink()
    assert world.fetch() == FAILED
    there = f"{world.work}/cache/archives/libexample1_2.0-1_all.deb"
    assert capfd.readouterr().err == said(f"dpkg-deb: dpkg-deb: error: '{there}' is not a Debian format archive",
                                          "libexample1_2.0-1_all.deb cannot be read as a package (dpkg-deb, exit 2): no folder was made, "
                                          f"{world.out} is as it was: run this again")
    assert world.nothing_made()


@pytest.mark.parametrize("gone", ["Package", "Version", "Architecture"])
def test_a_package_that_does_not_say_what_it_is_fails(world, capfd, gone):
    control = world.folder / "control" / "tlog_14-2.1_amd64.deb"
    control.write_text("".join(line for line in DEBS["tlog_14-2.1_amd64.deb"][1].splitlines(True) if not line.startswith(f"{gone}:")), encoding="utf-8")
    assert world.fetch() == FAILED
    assert capfd.readouterr().err == said("tlog_14-2.1_amd64.deb does not say its Package, Version and Architecture (dpkg-deb -f): no folder was made, "
                                          f"{world.out} is as it was: run this again")
    assert world.nothing_made()


def test_a_folder_that_cannot_be_written_fails_and_is_not_finished(world, capfd):
    if os.geteuid() == 0:
        pytest.skip("root writes in every folder")
    world.out.mkdir()
    world.out.chmod(0o555)
    try:
        assert world.fetch() == FAILED
    finally:
        world.out.chmod(0o755)
    assert capfd.readouterr().err == said(f"{world.out} cannot be written: Permission denied: it is not finished (it has no SHA256SUMS): remove what is "
                                          "in it and run this again")
    assert not (world.out / "SHA256SUMS").exists()
    assert not world.work.exists()


def test_a_folder_that_does_not_pass_its_own_check_fails(world, capfd, monkeypatch):
    monkeypatch.setattr(serverpackages, "check", lambda folder: NOT_LISTED)
    assert world.fetch() == FAILED
    assert capfd.readouterr().err == said(f"{world.out} was written and is not as its own list says: do not use it: remove it and run this again")
    assert not world.work.exists()


# The command line: handed to serverpackages, with no settings file read.

@pytest.fixture
def calls(monkeypatch):
    found = []
    monkeypatch.setattr(serverpackages, "check", lambda *args: found.append(("check", *args)) or NOT_LISTED, raising=False)
    monkeypatch.setattr(serverpackages, "fetch", lambda *args: found.append(("fetch", *args)) or FAILED, raising=False)
    return found


def packages(*args):
    return serversetup.main(["packages", *args], now=lambda: NOW)


def test_fetch_is_handed_over_with_every_flag_and_its_exit_code_comes_back(calls):
    assert packages("fetch", "--out", "/data/t7 packages", "--release", "resolute", "--arch", "arm64", "--package", "tlog", "--installed", "kept.txt",
                    "--package", "auditd", "--installed", "more.txt", "--dry-run") == FAILED
    assert calls == [("fetch", "/data/t7 packages", "resolute", "arm64", ["tlog", "auditd"], ["kept.txt", "more.txt"], True, NOW)]


def test_fetch_is_for_amd64_unless_told(calls):
    assert packages("fetch", "--out", "packages", "--release", "resolute", "--package", "tlog") == FAILED
    assert calls == [("fetch", "packages", "resolute", "amd64", ["tlog"], [], False, NOW)]


def test_fetch_needs_only_a_list_of_installed_packages_for_its_names(calls):
    assert packages("fetch", "--out", "packages", "--release", "resolute", "--installed", "kept.txt") == FAILED
    assert calls == [("fetch", "packages", "resolute", "amd64", [], ["kept.txt"], False, NOW)]


@pytest.mark.parametrize("args", [("--release", "resolute", "--package", "tlog"), ("--out", "packages", "--package", "tlog"),
                                  ("--out", "packages", "--release", "resolute")])
def test_fetch_without_its_folder_its_release_or_a_name_is_refused(calls, capfd, args):
    assert packages("fetch", *args) == 2
    assert calls == []
    assert capfd.readouterr().err == ("server-setup: packages fetch needs --out FOLDER, --release NAME and at least one --package NAME or "
                                      "--installed FILE\n")


def test_fetch_takes_no_folder_of_packages_to_read(calls, capfd):
    assert packages("fetch", "--out", "packages", "--release", "resolute", "--package", "tlog", "--packages", "/mnt/t7/packages") == 2
    assert calls == []
    assert capfd.readouterr().err == "server-setup: --packages is for packages check: fetch fills the folder --out names\n"


@pytest.mark.parametrize("flag, value", [("--out", "packages"), ("--release", "resolute"), ("--arch", "arm64"), ("--package", "tlog"),
                                         ("--installed", "kept.txt"), ("--dry-run", None)])
def test_check_takes_none_of_fetchs_flags(calls, capfd, flag, value):
    assert packages("check", "--packages", "/mnt/t7/packages", *([flag] if value is None else [flag, value])) == 2
    assert calls == []
    assert capfd.readouterr().err == f"server-setup: {flag} is for packages fetch\n"


def test_check_without_a_folder_says_what_it_needs(calls, capfd):
    assert packages("check") == 2
    assert calls == []
    assert capfd.readouterr().err == "server-setup: packages check needs --packages FOLDER\n"


@pytest.mark.parametrize("flag, value", [("--server", "box"), ("--settings", "servers.conf")])
def test_fetch_takes_no_server_and_no_settings_file(calls, capfd, flag, value):
    assert serversetup.main([flag, value, "packages", "fetch", "--out", "packages", "--release", "resolute", "--package", "tlog"], now=lambda: NOW) == 2
    assert calls == []
    assert capfd.readouterr().err == "server-setup: packages fetch works on a folder at this machine: it takes no --server and no --settings\n"


@pytest.mark.parametrize("short", ["--rel", "--pack", "--inst", "--dry", "--ou"])
def test_a_shortened_flag_of_fetch_is_refused(calls, short):
    args = ["--out", "packages", "--release", "resolute", "--package", "tlog", "--installed", "kept.txt", "--dry-run"]
    full = {"--rel": "--release", "--pack": "--package", "--inst": "--installed", "--dry": "--dry-run", "--ou": "--out"}[short]
    assert packages("fetch", *[short if word == full else word for word in args]) == 2
    assert calls == []


def test_the_help_names_fetch_and_its_two_exit_codes(capfd):
    assert serversetup.main(["--help"]) == 0
    out = capfd.readouterr().out
    assert ("server-setup packages fetch --out FOLDER --release NAME [--arch ARCH] (--package NAME | --installed FILE)... [--dry-run]\n") in out
    assert "  186  packages fetch: refused: nothing was downloaded, and the folder is as it was\n" in out
    assert "  187  packages fetch: the download or the writing failed: no finished folder was left\n" in out
