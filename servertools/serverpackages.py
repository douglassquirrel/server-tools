"""server-setup packages: a folder of Ubuntu packages made for a machine with no network, and its check (PLAN.md, "Packages from a drive";
Settled 219). The folder holds the .deb files, the index apt reads (Packages), MANIFEST (the release, the architecture, when it was made, the
names asked for) and SHA256SUMS over every file but itself. So far: the check, which reads and writes nothing."""
import hashlib
import sys
from pathlib import Path

NOT_LISTED = 188
LIST = "SHA256SUMS"
INDEX = "Packages"
MANIFEST = "MANIFEST"
SAYS = ("release", "architecture", "made")


class PackagesError(Exception):
    """A folder that cannot be checked at all: the words to say."""


def _say(words):
    print(f"server-setup: packages: {words}")


def _fail(words):
    print(f"server-setup: packages: {words}", file=sys.stderr)
    return NOT_LISTED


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
