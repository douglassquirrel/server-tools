"""server-setup packages: a folder of Ubuntu packages made for a machine with no network, and its check (PLAN.md, "Packages from a drive";
Settled 219). The folder holds the .deb files, the index apt reads (Packages), MANIFEST (the release, the architecture, when it was made, the
names asked for) and SHA256SUMS over every file but itself. `check` reads it and writes nothing. `fetch` makes it, on an Ubuntu machine that
has a network: apt is asked, with files of its own in a work folder beside the folder and an empty record of what is installed, for the names
given and all they depend on, for one release and one architecture."""
import hashlib
import os
import pwd
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REFUSED = 186
FAILED = 187
NOT_LISTED = 188
KEYRING = "/usr/share/keyrings/ubuntu-archive-keyring.gpg"
MIRROR, SECURITY, PORTS = "http://archive.ubuntu.com/ubuntu", "http://security.ubuntu.com/ubuntu", "http://ports.ubuntu.com/ubuntu-ports"
PARTS = "main universe restricted multiverse"
NAME = re.compile(r"[a-z0-9][a-z0-9+.-]+(:[a-z0-9-]+)?")
RELEASE = re.compile(r"[a-z][a-z0-9-]*")
ARCH = re.compile(r"[a-z0-9][a-z0-9-]*")
URI_LINE = re.compile(r"'[^']*' (\S+) (\d+) \S+")
NOT_A_NAME = "is not a package's name (small letters, digits and + . - only, with :ARCHITECTURE after it if any)"
WORK_PARTS = ("state/lists/partial", "cache/archives/partial", "etc/preferences.d", "etc/apt.conf.d")
LIST = "SHA256SUMS"
INDEX = "Packages"
MANIFEST = "MANIFEST"
SAYS = ("release", "architecture", "made")


class PackagesError(Exception):
    """A folder that cannot be checked at all: the words to say."""


def _say(words):
    print(f"server-setup: packages: {words}", flush=True)      # at once: a log that both streams share stays in order, and shows a long step


def _fail(words, code=NOT_LISTED):
    print(f"server-setup: packages: {words}", file=sys.stderr)
    return code


def _is_sum(text):
    return len(text) == 64 and all(letter in "0123456789abcdef" for letter in text)


def _is_plain_name(name):
    """A file's own name: no folder in it, not the list itself."""
    return bool(name) and "/" not in name and "\0" not in name and name not in (".", "..", LIST)


def read_list(folder):
    """SHA256SUMS as a dict of each file's name to its sum; PackagesError when it cannot be read or a line is not ours."""
    sums = Path(folder) / LIST
    try:
        text = sums.read_text(encoding="utf-8")
    except OSError as error:
        raise PackagesError(f"{sums} cannot be read: {error.strerror}: this is not a folder made by server-setup packages fetch, "
                            "or its list is lost") from None
    except UnicodeDecodeError:
        raise PackagesError(f"{sums} cannot be read: it is not text: the list is damaged") from None
    listed = {}
    for number, line in enumerate(text.splitlines(), 1):
        digest, gap, name = line.partition("  ")
        if not (_is_sum(digest) and gap and _is_plain_name(name)) or name in listed:
            raise PackagesError(f"{sums}: line {number} is not a sum and a file's name: the list is damaged")
        listed[name] = digest
    return listed


def _sum_of(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for piece in iter(lambda: file.read(1 << 20), b""):
            digest.update(piece)
    return digest.hexdigest()


def _file_problem(folder, name, listed, there):
    """What is wrong with one name, in words; None if it is there as listed."""
    if name not in listed:
        return f"{name} is there and is not listed"
    if name not in there:
        return f"{name} is listed and is not there"
    try:
        digest = _sum_of(folder / name)
    except OSError as error:
        return f"{name} cannot be read: {error.strerror}"
    if digest != listed[name]:
        return f"{name} is not the file listed: its SHA-256 is different"
    return None


def _read_index(text):
    """The index's own account: each file's name (its Filename, less ./) to the SHA256 its stanza gives."""
    named = {}
    for stanza in text.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in stanza.splitlines() if ": " in line and not line.startswith(" "))
        if "Filename" in fields:
            named[fields["Filename"].removeprefix("./")] = fields.get("SHA256", "")
    return named


def _index_problems(folder, listed, there):
    """Where the index and the list disagree: a listed package the index does not name, a file it names that is nowhere, another sum."""
    try:
        named = _read_index((folder / INDEX).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return []                      # said already, as a file that cannot be read or is not the one listed
    found = [f"{name} is not in the index ({INDEX}): apt would not find it"
             for name in sorted(listed) if name.endswith(".deb") and name in there and name not in named]
    for name in sorted(named):
        if name not in listed and name not in there:
            found.append(f"the index ({INDEX}) names {name}, which is not in the folder")
        elif name in listed and named[name] != listed[name]:
            found.append(f"the index ({INDEX}) gives {name} another SHA-256 than the list")
    return found


def read_manifest(folder):
    """MANIFEST's first lines (`key: value`, to the first empty line) as a dict; empty when it cannot be read."""
    try:
        text = (Path(folder) / MANIFEST).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    head = text.split("\n\n", 1)[0]
    return dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)


def problems(folder, listed):
    """Everything in the folder that is not as its list says, in words: the files by name, then what is missing of our own, the index, MANIFEST."""
    folder = Path(folder)
    try:
        there = {path.name for path in folder.iterdir() if path.name != LIST}
    except OSError as error:
        raise PackagesError(f"{folder} cannot be read: {error.strerror}") from None
    found = [problem for problem in (_file_problem(folder, name, listed, there) for name in sorted(there | set(listed))) if problem]
    missing = [name for name in (INDEX, MANIFEST) if name not in listed and name not in there]
    found += [f"{name} is not in the folder: it is not complete" for name in missing]
    if INDEX in there:
        found += _index_problems(folder, listed, there)
    if MANIFEST in there and not all(read_manifest(folder).get(key) for key in SAYS):
        found.append(f"{MANIFEST} does not say the release, the architecture and when it was made")
    return found


def check(folder):
    """Check the folder beside its SHA256SUMS, its index and its MANIFEST; 0 only when all is as listed. Reads; writes nothing."""
    try:
        listed = read_list(folder)
        found = problems(folder, listed)
    except PackagesError as error:
        return _fail(str(error))
    if found:
        for problem in found:
            _fail(problem)
        unit = "problem" if len(found) == 1 else "problems"
        return _fail(f"NOT as listed: {len(found)} {unit}: nothing from this folder is to be installed")
    says = read_manifest(folder)
    count = sum(1 for name in listed if name.endswith(".deb"))
    unit = "package" if count == 1 else "packages"
    _say(f"{count} {unit} as listed ({says['release']} {says['architecture']}, made {says['made']})")
    return 0


class _Stop(Exception):
    """A fetch that goes no further: the exit code and the words to say."""

    def __init__(self, code, words):
        super().__init__(words)
        self.code = code


def _counted(number, thing):
    return f"{number} {thing}" if number == 1 else f"{number} {thing}s"


def _names(packages, installed):
    """The names to ask apt for: those given, then the first word of each line of each file, each once; _Stop for one that is not a name."""
    names = []
    for name in packages:
        if not NAME.fullmatch(name):
            raise _Stop(REFUSED, f"{name!r} {NOT_A_NAME}")
        names.append(name)
    for file in installed:
        try:
            text = Path(file).read_text(encoding="utf-8")
        except OSError as error:
            raise _Stop(REFUSED, f"{file} cannot be read: {error.strerror}") from None
        except UnicodeDecodeError:
            raise _Stop(REFUSED, f"{file} cannot be read: it is not text") from None
        before = len(names)
        for number, line in enumerate(text.splitlines(), 1):
            words = line.split()
            if not words or words[0].startswith("#"):
                continue
            if not NAME.fullmatch(words[0]):
                raise _Stop(REFUSED, f"{file}: line {number}: {words[0]!r} {NOT_A_NAME}")
            names.append(words[0])
        if len(names) == before:
            raise _Stop(REFUSED, f"{file} names no package: one name a line is expected")
    return list(dict.fromkeys(names))


def _refuse_unless_ready(out, work, release, arch):
    """Everything that can be seen to be wrong before apt is asked anything."""
    if not RELEASE.fullmatch(release):
        raise _Stop(REFUSED, f"--release {release!r} is not a release's name: one word in small letters, as resolute")
    if not ARCH.fullmatch(arch):
        raise _Stop(REFUSED, f"--arch {arch!r} is not an architecture's name: one word, as amd64 or arm64")
    if out.is_symlink() or out.exists():
        if not out.is_dir():
            raise _Stop(REFUSED, f"{out} is a file, not a folder: name a folder that is not there yet, or an empty one")
        if any(out.iterdir()):
            raise _Stop(REFUSED, f"{out} is not empty: fetch fills a folder of its own: name one that is not there yet, or an empty one")
    elif not out.parent.is_dir():
        raise _Stop(REFUSED, f"{out} cannot be made: {out.parent} is not a folder: make it first")
    from servertools import (  # here alone: this file is sent as text to servers that have nothing of ours
        rootsown,
        whoseplace,
    )
    found = rootsown.first_of_these_not_ours(whoseplace.on_the_way(str(out.parent))) if os.geteuid() == 0 else None
    if found:
        path, says = rootsown.shown(found)
        raise _Stop(REFUSED, f"{path} can be changed by another account than root ({says}), who could have apt, whose settings lie beside {out}, run something as root: fetch needs no root: run it as yourself")
    if work.is_symlink() or work.exists():
        raise _Stop(REFUSED, f"{work} is there, left by a fetch that was stopped: look at it, remove it, and run this again")
    for program in ("apt-get", "dpkg-deb"):
        if not shutil.which(program):
            raise _Stop(REFUSED, f"{program} is not on this machine: packages fetch runs on an Ubuntu machine that has a network (a Lima machine "
                                 "on a Mac), never on the server the packages are for")
    if not os.path.isfile(KEYRING):
        raise _Stop(REFUSED, f"{KEYRING} is not there: apt could not check that what it downloads is Ubuntu's: this is not an Ubuntu machine, or "
                             "its package ubuntu-keyring is gone")


def _sources(release, arch):
    """Ubuntu's own sources for one release and one architecture, signed by Ubuntu's key: the release, its updates, its security fixes."""
    by = f"[arch={arch} signed-by={KEYRING}]"
    main, security = (MIRROR, SECURITY) if arch in ("amd64", "i386") else (PORTS, PORTS)
    return (f"deb {by} {main} {release} {PARTS}\ndeb {by} {main} {release}-updates {PARTS}\n"
            f"deb {by} {security} {release}-security {PARTS}\n")


def _user():
    """The name of the account we run as, which apt is told to fetch as."""
    try:
        return pwd.getpwuid(os.geteuid()).pw_name
    except KeyError:
        raise _Stop(REFUSED, f"this account (number {os.geteuid()}) has no name on this machine: apt cannot be run as it") from None


def _prepare(work, out, release, arch):
    """Make the work folder with what apt needs to find in it: its folders, an empty record of what is installed, the sources."""
    try:
        work.mkdir()
        for part in WORK_PARTS:
            (work / part).mkdir(parents=True)
        (work / "status").write_text("", encoding="utf-8")
        (work / "sources.list").write_text(_sources(release, arch), encoding="utf-8")
    except OSError as error:
        raise _Stop(REFUSED, f"{work} cannot be made: {error.strerror}: fetch keeps apt's own files there while it runs: nothing was "
                             f"downloaded and {out} is as it was") from None


def _apt(work, arch, user):
    """apt-get with files of its own in the work folder, one architecture, and nothing of this machine's: not its sources, not its settings, not
    its record of what is installed."""
    own = [f"Dir::State={work}/state", f"Dir::State::status={work}/status", f"Dir::Cache={work}/cache", f"Dir::Etc::sourcelist={work}/sources.list",
           "Dir::Etc::sourceparts=-", f"Dir::Etc::preferencesparts={work}/etc/preferences.d", f"Dir::Etc::main={work}/etc/none",
           f"Dir::Etc::parts={work}/etc/apt.conf.d", f"APT::Architecture={arch}", f"APT::Architectures={arch}", "Debug::NoLocking=1",
           f"APT::Sandbox::User={user}", "Acquire::Languages=none", "APT::Install-Recommends=false"]
    return ["apt-get", *(word for pair in own for word in ("-o", pair))]


def _run(argv):
    """Run a program with its words caught, in English, asking nothing at the keyboard."""
    return subprocess.run(argv, capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, check=False,
                          env=dict(os.environ, LC_ALL="C", DEBIAN_FRONTEND="noninteractive"))


def _pass_on(program, done):
    """The last ten lines the program said on stderr, each under its name."""
    for line in [line for line in done.stderr.splitlines() if line.strip()][-10:]:
        _fail(f"{program}: {line}")


def _to_come(text, untouched):
    """apt's list of what it would download (-qq --print-uris: 'URI' FILE SIZE SUM a line) as a dict of each file's name to its size."""
    files = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        found = URI_LINE.fullmatch(line)
        if not found or not _is_plain_name(found.group(1)) or not found.group(1).endswith(".deb"):
            raise _Stop(REFUSED, f"apt's list of what it would download has a line that is not a package's file and its size: {untouched}")
        files[found.group(1)] = int(found.group(2))
    if not files:
        raise _Stop(REFUSED, f"apt found nothing to download for these names: {untouched}")
    return files


def _describe(archives, names, none_made):
    """Each downloaded file as (name, what dpkg-deb -f says of it, its fields, its size, its sum); _Stop if one is not there or is not a package."""
    for name in names:
        if not (archives / name).is_file():
            raise _Stop(FAILED, f"apt did not leave {name}, which it said it would download: {none_made}: run this again")
    described = []
    for name in names:
        path = archives / name
        done = _run(["dpkg-deb", "-f", str(path)])
        if done.returncode:
            _pass_on("dpkg-deb", done)
            raise _Stop(FAILED, f"{name} cannot be read as a package (dpkg-deb, exit {done.returncode}): {none_made}: run this again")
        control = done.stdout.strip("\n")
        fields = dict(line.split(": ", 1) for line in control.splitlines() if ": " in line and not line.startswith(" "))
        if not all(fields.get(key) for key in ("Package", "Version", "Architecture")):
            raise _Stop(FAILED, f"{name} does not say its Package, Version and Architecture (dpkg-deb -f): {none_made}: run this again")
        described.append((name, control, fields, path.stat().st_size, _sum_of(path)))
    return described


def _write(out, archives, described, head):
    """Fill the folder: the packages, the index, MANIFEST, and last of all SHA256SUMS, without which no check passes."""
    index = "\n".join(f"{control}\nFilename: ./{name}\nSize: {size}\nSHA256: {digest}\n" for name, control, _, size, digest in described)
    manifest = head + "\n" + "".join(f"{fields['Package']} {fields['Version']} {name}\n" for name, _, fields, _, _ in described)
    sums = {name: digest for name, _, _, _, digest in described}
    sums[INDEX] = hashlib.sha256(index.encode("utf-8")).hexdigest()
    sums[MANIFEST] = hashlib.sha256(manifest.encode("utf-8")).hexdigest()
    try:
        out.mkdir(exist_ok=True)
        for name, *_ in described:
            shutil.move(str(archives / name), str(out / name))
        (out / INDEX).write_text(index, encoding="utf-8")
        (out / MANIFEST).write_text(manifest, encoding="utf-8")
        (out / LIST).write_text("".join(f"{sums[name]}  {name}\n" for name in sorted(sums)), encoding="utf-8")
    except OSError as error:
        raise _Stop(FAILED, f"{out} cannot be written: {error.strerror}: it is not finished (it has no {LIST}): remove what is in it and run this "
                            "again") from None


def _fetch(out, work, apt, release, arch, names, dry_run, now):
    untouched = f"nothing was downloaded and {out} is as it was"
    none_made = f"no folder was made, {out} is as it was"
    depend = "it depends" if len(names) == 1 else "they depend"
    _say(f"asking apt for {_counted(len(names), 'name')} and all {depend} on, for {release} {arch}: the package lists first")
    done = _run([*apt, "-q", "-o", "APT::Update::Error-Mode=any", "update"])
    if done.returncode:
        _pass_on("apt-get", done)
        raise _Stop(REFUSED, f"the package lists could not be fetched (apt-get update, exit {done.returncode}): there is no network here, or no "
                             f"release {release!r} for {arch}: {untouched}")
    done = _run([*apt, "-qq", "--download-only", "-y", "--print-uris", "install", "--", *names])
    if done.returncode:
        _pass_on("apt-get", done)
        raise _Stop(REFUSED, f"apt cannot give what was asked (apt-get, exit {done.returncode}): a name it does not know, or one whose needs "
                             f"cannot be met for {release} {arch}: {untouched}")
    files = _to_come(done.stdout, untouched)
    _say(f"{_counted(len(files), 'package')} to download, {sum(files.values()) / 1e6:.1f} MB")
    if dry_run:
        _say(f"--dry-run: nothing was downloaded and {out} was not made")
        return 0
    _say("downloading")
    done = _run([*apt, "-q", "--download-only", "-y", "install", "--", *names])
    if done.returncode:
        _pass_on("apt-get", done)
        raise _Stop(FAILED, f"the download failed (apt-get, exit {done.returncode}): {none_made}: run this again")
    archives = work / "cache" / "archives"
    described = _describe(archives, sorted(files), none_made)
    made = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
    _write(out, archives, described, f"release: {release}\narchitecture: {arch}\nmade: {made}\nasked: {' '.join(names)}\n")
    if check(str(out)):
        raise _Stop(FAILED, f"{out} was written and is not as its own list says: do not use it: remove it and run this again")
    _say(f"{out} is made: on the machine with no network, give it as --packages FOLDER")
    return 0


def fetch(out, release, arch, packages, installed, dry_run, now):
    """Make the folder OUT of packages for RELEASE and ARCH: the names in PACKAGES and in each file of INSTALLED (a name a line), with all they
    depend on. 0 only when the folder is made and passes its own check; with dry_run, when apt has said what would come. The work folder beside
    OUT, where apt keeps its own files, is removed whatever happens."""
    out = Path(os.path.abspath(out))           # apt reads a path that does not begin at / as one under its own folder, not ours
    work = out.with_name(out.name + ".fetching")
    try:
        names = _names(packages, installed)
        _refuse_unless_ready(out, work, release, arch)
        apt = _apt(work, arch, _user())
    except _Stop as stop:
        return _fail(str(stop), stop.code)
    try:
        _prepare(work, out, release, arch)
        return _fetch(out, work, apt, release, arch, names, dry_run, now)
    except _Stop as stop:
        return _fail(str(stop), stop.code)
    finally:
        shutil.rmtree(work, ignore_errors=True)
