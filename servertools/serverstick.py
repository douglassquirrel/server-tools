"""server-setup stick: our tools on a drive that is carried to a machine with no network, and a check of them there. PLAN.md, Settled 152."""
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import time
from io import BytesIO
from pathlib import Path

from servertools import serverexpect

CHECKOUT = Path(__file__).resolve().parent.parent


def stamp(now, form="%Y-%m-%dT%H%M%SZ"):
    """The time in UTC, without the colons that exFAT refuses in a name."""
    return time.strftime(form, time.gmtime(now))


def _read_commit_files(commit):
    """Read files from git archive for commit, excluding tests/ and links."""
    tar_bytes = _run_git(["archive", "--format=tar", commit])
    files = []
    try:
        with tarfile.open(fileobj=BytesIO(tar_bytes), mode="r") as tf:
            for member in tf.getmembers():
                name = member.name.removeprefix("./")
                if member.isdir() or name.startswith("tests/"):
                    continue
                if not member.isfile():
                    raise StickError(f"{name} is a link, which a drive may not hold")
                files.append((name, tf.extractfile(member).read(), bool(member.mode & 0o111)))
    except tarfile.TarError:
        raise StickError("git's archive cannot be read") from None
    return files


def _read_expect(expect):
    """Read expected values file; give bytes and name, or None and None."""
    if expect is None:
        return None, None
    p = Path(expect)
    try:
        raw = p.read_bytes()
        text = raw.decode("utf-8")
    except OSError as e:
        raise StickError(f"{p} cannot be read: {e.strerror}") from None
    except UnicodeDecodeError:
        raise StickError(f"{p} cannot be read: it is not text") from None
    try:
        serverexpect.read_expected(text)
    except serverexpect.ExpectError as e:
        raise StickError(f"{p}: {e}") from None
    return raw, p.name


def _read_packages(programs):
    """Read package paths; refuse if none found."""
    if programs is None:
        return []
    folder = Path(programs)
    names = []
    if folder.is_dir():
        for f in folder.iterdir():
            if f.is_file() and f.name.endswith(".deb") and not f.name.startswith("._"):
                names.append(f.name)
    names.sort()
    paths = [folder / n for n in names]
    if not paths:
        raise StickError(f"{programs} has no Ubuntu packages (.deb) in it")
    return paths


def _gather(to, expect, programs, commit):
    """Read and judge everything before writing; give commit, files, values, packages."""
    to_path = Path(to)
    if not to_path.is_dir():
        raise StickError(f"{to_path} is not a folder: is the drive plugged in?")

    ref = commit if commit is not None else "HEAD"
    out = _run_git(["rev-parse", "--verify", f"{ref}^{{commit}}"])
    commit_hash = out.decode("utf-8").strip()

    out = _run_git(["status", "--porcelain"])
    if out.strip():
        raise StickError(f"{CHECKOUT} has changes not committed: commit them first")

    files = _read_commit_files(commit_hash)
    exp_data, exp_name = _read_expect(expect)
    pkg_paths = _read_packages(programs)

    return commit_hash, files, exp_data, exp_name, pkg_paths


def _lines(commit_hash, n_files, exp_name, n_pkgs):
    """Give the three good lines for stdout."""
    l1 = f"server-tools {commit_hash[:12]}: {n_files} files"
    if exp_name:
        l2 = f"expected values: {exp_name}"
    else:
        l2 = ("to note: no expected values (--expect FILE): accept will only note "
              "most of what it finds")
    if n_pkgs > 0:
        l3 = f"{n_pkgs} Ubuntu packages"
    else:
        l3 = ("to note: no Ubuntu packages (--programs FOLDER): the burn-in will find "
              "only the programs the machine has")
    return [l1, l2, l3]


def _put(path, pieces, program):
    """Write pieces to path with exclusive create, fsync, and return SHA-256 hex."""
    hasher = hashlib.sha256()
    mode = 0o755 if program else 0o644
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        for piece in pieces:
            view = memoryview(piece)
            while view:
                written = os.write(fd, view)
                hasher.update(view[:written])
                view = view[written:]
        os.fsync(fd)
    finally:
        os.close(fd)
    return hasher.hexdigest()


def _pieces(path):
    """Yield 1 MiB pieces of path; refuse if it cannot be read."""
    try:
        fd = os.open(str(path), os.O_RDONLY)
    except OSError as e:
        raise StickError(f"{path} cannot be read: {e.strerror}") from None
    try:
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            yield chunk
    except OSError as e:
        raise StickError(f"{path} cannot be read: {e.strerror}") from None
    finally:
        os.close(fd)


def _write_all(folder, files, exp_data, pkg_paths, commit_hash, now):
    """Write every file into folder, and the list of their sums; return dict of relative paths to sums."""
    hashes = {}

    def put(rel_path, pieces, program=False):
        dest = folder / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        h = _put(dest, pieces, program)
        hashes[rel_path] = h

    for name, data, is_prog in files:
        put(f"tools/{name}", [data], is_prog)

    if exp_data is not None:
        put("expect.conf", [exp_data])

    for pkg in pkg_paths:
        put(f"debs/{pkg.name}", _pieces(pkg))

    filled_content = (f"server-tools {commit_hash[:12]}\n"
                      f"{stamp(now, '%Y-%m-%dT%H:%M:%SZ')}\n")
    put("FILLED", [filled_content.encode("utf-8")])

    sums_lines = []
    for rel in sorted(hashes.keys()):
        sums_lines.append(f"{hashes[rel]}  {rel}\n")
    _put(folder / "SHA256SUMS", ["".join(sums_lines).encode("utf-8")], False)

    return hashes


def _make_current(ours, new, stamp_text):
    """Rename old current to backup and new to current; return backup name or None."""
    current = ours / "current"
    backup_name = f"before-{stamp_text}"
    renamed_backup = False
    if current.exists():
        current.rename(ours / backup_name)
        renamed_backup = True
    try:
        new.rename(current)
    except OSError:
        if renamed_backup:
            (ours / backup_name).rename(current)
        raise
    return backup_name if renamed_backup else None


def _write(ours, files, exp_data, pkg_paths, commit_hash, now):
    """Make new folder, write all, compare, rename; cleanup on error."""
    stamp_text = stamp(now)
    new_folder = ours / f"filling-{stamp_text}"
    made_it = False
    try:
        ours.mkdir(parents=True, exist_ok=True)
        new_folder.mkdir()
        made_it = True
        hashes = _write_all(new_folder, files, exp_data, pkg_paths, commit_hash, now)
        problems = compare(new_folder)
        if problems:
            joined = "; ".join(problems)
            raise StickError(f"what was written does not read back as it should: {joined}")
        backup_name = _make_current(ours, new_folder, stamp_text)
        return len(hashes), backup_name
    except BaseException:
        if made_it and new_folder.exists():
            shutil.rmtree(new_folder, ignore_errors=True)
        raise


def _run_git(args):
    """Run git with args, returning stdout bytes; raise StickError on failure."""
    cmd = ["git", "-C", str(CHECKOUT)] + args
    res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    if res.returncode != 0:
        err = res.stderr.decode("utf-8", "replace").strip()
        verb = args[0]
        raise StickError(f"git {verb} failed (exit {res.returncode}): {err}")
    return res.stdout


class StickError(Exception):
    """A refusal to fill or write, holding its words."""


def _say(words):
    """Print one line of good news to stdout."""
    print(f"server-setup: stick: {words}", flush=True)


def _fail(words, code):
    """Print one line of bad news to stderr and return the exit code."""
    print(f"server-setup: stick: {words}", file=sys.stderr)
    return code


def check(to):
    """Check the drive at 'to' against its SHA256SUMS list."""
    to_path = Path(to)
    current = to_path / "server-tools" / "current"

    try:
        listed = _read_list(current)
    except StickError as e:
        return _fail(str(e), 243)

    problems = compare(current)

    if problems:
        for p in problems:
            _fail(p, 243)
        count = len(problems)
        unit = "file" if count == 1 else "files"
        return _fail(f"NOT as listed: {count} {unit}", 243)

    filled_lines = (current / "FILLED").read_text(encoding="utf-8").splitlines()
    n_files = len(listed)
    detail = ", filled ".join(filled_lines)
    _say(f"{n_files} files as listed ({detail})")
    return 0


def fill(to, expect, programs, commit, dry_run, now):
    """Fill the drive at 'to' with tools, values, and packages."""
    try:
        commit_hash, files, exp_data, exp_name, pkg_paths = _gather(to, expect, programs, commit)
    except StickError as e:
        return _fail(f"{e}; nothing was written", 242)

    lines = _lines(commit_hash, len(files), exp_name, len(pkg_paths))
    target = Path(to) / "server-tools" / "current"

    if dry_run:
        for line in lines:
            _say(line)
        _say(f"--dry-run: would fill {target}; nothing was written")
        return 0

    ours = Path(to) / "server-tools"
    try:
        n_files, backup_name = _write(ours, files, exp_data, pkg_paths, commit_hash, now)
    except StickError as e:
        return _fail(f"{e}; current is as it was", 242)
    except OSError as e:
        return _fail(f"{ours} cannot be written: {e.strerror}; current is as it was", 242)

    for line in lines:
        _say(line)
    _say(f"filled {target}: {n_files} files, read back as written")
    if backup_name:
        _say(f"the copy that was there is kept as {backup_name}")
    return 0


def _walk_files(folder):
    """Walk folder and yield relative paths of files, skipping ignored ones."""
    folder = Path(folder)
    for root, dirs, files in os.walk(folder):
        for f in files:
            full = Path(root) / f
            rel = str(full.relative_to(folder))
            if rel == "SHA256SUMS":
                continue
            if f == ".DS_Store" or f.startswith("._"):
                continue
            yield rel


def _hash_file(path):
    """Hash file at path, reading in chunks."""
    hasher = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _read_list(folder):
    """Read SHA256SUMS list; give dict of path to sum, or raise StickError."""
    folder = Path(folder)
    sums_path = folder / "SHA256SUMS"
    try:
        text = sums_path.read_text(encoding="utf-8")
    except OSError as e:
        raise StickError(f"{sums_path} cannot be read: {e.strerror}") from None
    except UnicodeDecodeError:
        raise StickError(f"{sums_path} cannot be read: it is not text") from None

    listed = {}
    for i, line in enumerate(text.splitlines(), 1):
        parts = line.split("  ", 1)
        if len(parts) != 2:
            raise StickError(f"{sums_path}: line {i} is not a sum and a path of ours: the list is damaged")
        digest, rel_path = parts
        if len(digest) != 64 or not all(c in "0123456789abcdef" for c in digest):
            raise StickError(f"{sums_path}: line {i} is not a sum and a path of ours: the list is damaged")
        p = Path(rel_path)
        if p.is_absolute() or ".." in p.parts:
            raise StickError(f"{sums_path}: line {i} is not a sum and a path of ours: the list is damaged")
        listed[rel_path] = digest
    return listed


def compare(folder):
    """Check files in folder against SHA256SUMS list; return list of error strings."""
    folder = Path(folder)
    try:
        listed = _read_list(folder)
    except StickError as e:
        return [str(e)]

    found = set(_walk_files(folder))
    errors = []
    all_paths = sorted(set(listed.keys()) | found)

    for rel in all_paths:
        if rel not in listed:
            errors.append(f"not in the list: {rel}")
            continue

        full = folder / rel
        if not full.exists():
            errors.append(f"missing: {rel}")
            continue

        try:
            actual_digest = _hash_file(full)
        except OSError as e:
            errors.append(f"cannot be read: {rel}: {e.strerror}")
            continue

        if actual_digest != listed[rel]:
            errors.append(f"changed: {rel}")

    return errors
