"""card install-release's work: a release file put beside the others in PROJECTS/NAME/releases/ID and PROJECTS/NAME/current switched to it by one rename, and the way back to the release installed before. PLAN.md, "The design for the build" under the offline kit, and Settled 160."""
import os
import shutil
import tarfile
from io import BytesIO
from pathlib import Path

from servertools import rootsown, serverrelease, servers, typed
from servertools.cardbase import CardError

INSTALLED = "INSTALLED"
REFUSED = 132
FAILED = 133


def _read_current(projects, name):
    """Read the text of the current link."""
    link = Path(projects) / name / "current"
    if not link.is_symlink():
        return None
    try:
        return os.readlink(link)
    except OSError:
        return None


def _check_older(name, id_, made, before, projects, allow_older):
    """Check if the new release is older than the current one."""
    if not before or not before.startswith("releases/"):
        return
    cur_id = before.split("/")[-1]
    installed_path = Path(projects) / name / before / INSTALLED
    if not installed_path.exists():
        return
    _, *times = installed_path.read_text(encoding="utf-8").splitlines() or [""]
    if not times:
        return
    of = times[1] if len(times) > 1 else f"installed {times[0]}"          # a release that server-card install put there before 28 December 2026 has no made line
    of = of.replace("made: ", "made ")
    if made >= of.partition(" ")[2]:
        return
    msg = (f"card: install-release: {name} {id_} (made {made}) is older than the current release {cur_id} "
           f"({of}): to go back to the release installed before the current one use {typed.line('card', 'install-release', '--back', name)}; "
           "to install this one all the same, add --allow-older; nothing was changed")
    if not allow_older:
        raise CardError(msg, REFUSED)
    print(f"card: {name} {id_} (made {made}) is older than the current release {cur_id} ({of}): installing it all the same, as asked.")


def _print_dry_run(name, id_, made, base, before, exists):
    """Print what would happen in a dry run."""
    if not exists:
        ptr = f"current points to {before}" if before else "current points nowhere"
        print(f"card: would install {name} {id_} (made {made}) in {base}/releases/{id_} ({ptr}); nothing was changed.")
    else:
        print(f"card: would switch {base}/current to releases/{id_} ({name} {id_} is on the box already); nothing was changed.")


def _extract_member(tar, member, path):
    """Extract one tar member to path."""
    if member.isdir():
        os.makedirs(path, exist_ok=True)
    elif member.issym():
        parent = os.path.dirname(path)
        if parent and not os.path.exists(parent):
            os.makedirs(parent, exist_ok=True)
        os.symlink(member.linkname, path)
    elif member.isfile():
        with open(path, "wb") as handle:
            handle.write(tar.extractfile(member).read())
        os.chmod(path, member.mode & 0o755)


def _unpack_release(release, base, id_, when):
    """Unpack the release into releases/id_.partial and rename it."""
    partial = base / f"releases/{id_}.partial"
    target = base / f"releases/{id_}"
    if partial.exists():
        shutil.rmtree(partial, ignore_errors=True)
    before = os.umask(0o022)             # a release's rights are its own: --back refuses one that a group may write in, and one shut to others runs for nobody else
    try:
        os.makedirs(base / "releases", exist_ok=True)
        os.makedirs(partial, exist_ok=True)
        with tarfile.open(fileobj=BytesIO(release["tar"])) as tf:
            for member in tf.getmembers():
                dest = partial / member.name
                _extract_member(tf, member, str(dest))
        installed_content = f"{release['project']} {id_}\n{when}\nmade: {release['made']}\n"
        (partial / INSTALLED).write_text(installed_content, encoding="utf-8")
        os.sync()                    # before it gets its name: a name with no .partial means a whole release, whenever the power goes
        os.rename(partial, target)
    except OSError as error:
        shutil.rmtree(partial, ignore_errors=True)
        raise CardError(f"card: install-release: the release could not be put in {base}/releases/{id_}: {error.strerror}; current was not changed", FAILED)
    finally:
        os.umask(before)


def _check_roots_own(base):
    """A CardError where root would install in a folder that another account could change."""
    why = rootsown.why_not(rootsown.of_release(str(base)))
    if why:
        raise CardError(f"card: install-release: {why}; nothing was changed", REFUSED)


def _check_release_roots_own(base, id_, way_on=""):
    """A CardError where root would switch to a release that is there already and that another account could change, or leave it in use. way_on: what can be done once it is out of the way."""
    why = rootsown.why_not_release(str(base), id_)
    if why:
        raise CardError(f"card: install-release: {why}{way_on}; nothing was changed", REFUSED)


def _switch_current(projects, name, id_, before):
    """Switch the current symlink to releases/id_, once all that was written is on the disk: at a power cut the switch would else outlive the files."""
    os.sync()
    base = Path(projects) / name
    temp_link = base / "current.new"
    if temp_link.exists() or temp_link.is_symlink():
        os.remove(temp_link)
    try:
        os.symlink(f"releases/{id_}", temp_link)
        os.replace(temp_link, base / "current")
    except OSError as error:
        if temp_link.exists() or temp_link.is_symlink():
            os.remove(temp_link)
        ptr = before if before else "nowhere"
        raise CardError(f"card: install-release: current could not be switched: {error.strerror}; it still points to {ptr}", FAILED)
    os.sync()


def install_release(data, projects, when, dry_run=False, allow_older=False):
    """Install a release file."""
    try:
        release = serverrelease.read_release(data)
    except serverrelease.ReleaseError as error:
        raise CardError(f"card: install-release: {error}; nothing was changed", REFUSED)

    proj_path = Path(projects)
    if not proj_path.is_dir():
        raise CardError(f"card: install-release: {proj_path} is not a folder: give --projects with the folder that holds the projects; nothing was changed", REFUSED)

    name = release["project"]
    id_ = release["id"]
    made = release["made"]
    base = proj_path / name
    _check_roots_own(base)
    before = _read_current(proj_path, name)

    if before == f"releases/{id_}":
        _check_release_roots_own(base, id_)
        print(f"card: nothing to do: {name} {id_} is the current release already.")
        return 0

    _check_older(name, id_, made, before, proj_path, allow_older)

    target_dir = base / f"releases/{id_}"
    exists = target_dir.exists()
    _check_release_roots_own(base, id_)

    if dry_run:
        _print_dry_run(name, id_, made, base, before, exists)
        return 0

    if not exists:
        _unpack_release(release, base, id_, when)

    _switch_current(proj_path, name, id_, before)

    if not exists:
        ptr = f"it pointed to {before}" if before else "it pointed nowhere"
        print(f"card: installed {name} {id_} (made {made}): {base}/current now points to releases/{id_} ({ptr}).")
    else:
        ptr = f"it pointed to {before}" if before else "it pointed nowhere"
        print(f"card: {name} {id_} was on the box already: {base}/current now points to releases/{id_} ({ptr}).")
    return 0


def _get_releases_info(base):
    """Get list of (id, installed_time) for valid releases."""
    releases_dir = base / "releases"
    if not releases_dir.exists():
        return []
    found = []
    for entry in releases_dir.iterdir():
        if entry.name.endswith(".partial"):
            continue
        inst_file = entry / INSTALLED
        if not inst_file.exists():
            continue
        lines = inst_file.read_text(encoding="utf-8").splitlines()
        if len(lines) < 2:
            continue
        found.append((entry.name, lines[1]))
    return found


def go_back(name, projects, dry_run=False):
    """Go back to the previous release."""
    if not servers.NAME.fullmatch(name):
        raise CardError(f"card: install-release: {name!r} is not a project's name: letters, digits, '.', '_' and '-', beginning with a letter or digit", 2)

    proj_path = Path(projects)
    base = proj_path / name
    _check_roots_own(base)
    current_link = base / "current"

    if not current_link.is_symlink():
        raise CardError(f"card: install-release: {name} has no current release: nothing to go back from; nothing was changed", REFUSED)

    before = os.readlink(current_link)
    if not before.startswith("releases/"):
         raise CardError(f"card: install-release: {name} has no current release: nothing to go back from; nothing was changed", REFUSED)

    cur_id = before.split("/")[-1]
    cur_inst_file = base / before / INSTALLED
    if not cur_inst_file.exists():
        raise CardError(f"card: install-release: {name} has no current release: nothing to go back from; nothing was changed", REFUSED)

    cur_lines = cur_inst_file.read_text(encoding="utf-8").splitlines()
    if len(cur_lines) < 2:
        raise CardError(f"card: install-release: {name} has no current release: nothing to go back from; nothing was changed", REFUSED)
    cur_time = cur_lines[1]

    releases = _get_releases_info(base)
    candidates = [(rid, t) for rid, t in releases if rid != cur_id and t < cur_time]

    if not candidates:
        raise CardError(f"card: install-release: {name} has no release before the current one ({cur_id}): nothing was changed", REFUSED)

    candidates.sort(key=lambda x: x[1], reverse=True)
    prev_id, prev_time = candidates[0]
    _check_release_roots_own(base, prev_id, f"; then install it anew from its release file: {typed.line('card', 'install-release', 'FILE', '--allow-older')}")

    if dry_run:
        print(f"card: would go back: {base}/current to releases/{prev_id} ({name} {prev_id}, installed {prev_time}; it points to releases/{cur_id}); nothing was changed.")
        return 0

    _switch_current(proj_path, name, prev_id, before)
    print(f"card: went back: {base}/current now points to releases/{prev_id} ({name} {prev_id}, installed {prev_time}; it pointed to releases/{cur_id}).")
    return 0
