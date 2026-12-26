"""server-card install, sending only what changed (Request 23 from film-director-tools; PLAN.md, "server-card install: send
only the files that changed"): the pieces that need no ssh. The release now live on the server is read as a manifest of its
files (path, SHA-256, mode); the commit's archive is cut down to the files that are new or differ, with a list of the ones
left out, which the server makes hard links of from the release now live."""
import hashlib
import io
import json
import shlex
import tarfile

from servertools import rootsown

UNCHANGED_NAME = ".server-card-unchanged"

# A file that another account could change is never handed on by root: a hard link keeps its owner, who could change it in the new release too. So it is not told as there, and is sent; and what is linked is looked at once more, with each folder on the way to it.
ROOTS_ALONE = '''
def roots_alone(path):
    found = os.lstat(path)
    return os.getuid() != 0 or (found.st_uid == 0 and not found.st_mode & 0o022)
'''

MANIFEST_PROGRAM = '''
import os, sys, hashlib, json
''' + ROOTS_ALONE + '''
base = sys.argv[1]
current_link = os.path.join(base, "current")
try:
    target = os.readlink(current_link)
except OSError:
    target = None
if target and not os.path.isdir(os.path.join(base, target)):
    target = None
project = None
if target:
    inst_path = os.path.join(base, target, "INSTALLED")
    try:
        with open(inst_path, "r", encoding="utf-8") as f:
            line = f.readline()
            if line:
                parts = line.split(None, 1)
                if parts:
                    project = parts[0]
    except OSError:
        pass
files = {}
if target:
    root = os.path.join(base, target)
    for dirpath, dirnames, filenames in os.walk(root):
        if not roots_alone(dirpath):
            dirnames[:] = []
            continue
        rel_dir = os.path.relpath(dirpath, root)
        if rel_dir == ".":
            rel_dir = ""
        for name in filenames:
            full = os.path.join(dirpath, name)
            if os.path.islink(full):
                continue
            if not os.path.isfile(full) or not roots_alone(full):
                continue
            rel_name = os.path.join(rel_dir, name) if rel_dir else name
            if rel_name == "INSTALLED" and rel_dir == "":
                continue
            try:
                st = os.stat(full)
                h = hashlib.sha256()
                with open(full, "rb") as f:
                    while True:
                        chunk = f.read(65536)
                        if not chunk:
                            break
                        h.update(chunk)
                files[rel_name.replace(os.sep, "/")] = [h.hexdigest(), st.st_mode & 0o777]
            except OSError:
                pass
print(json.dumps({"current": target, "project": project, "files": files}))
'''

LINK_PROGRAM = '''
import os, sys, shutil
''' + ROOTS_ALONE + '''
partial = sys.argv[1]
target_rel = sys.argv[2]
list_file = os.path.join(partial, ".server-card-unchanged")
with open(list_file, "rb") as f:
    data = f.read()
names = data.decode("utf-8", errors="surrogateescape").split("\\0")[:-1]
for name in names:
    src = os.path.join(target_rel, name)
    dst = os.path.join(partial, name)
    if not os.path.exists(src):
        print(f"server-card: the release now live has no {name}", file=sys.stderr)
        sys.exit(1)
    parts = name.split("/")
    if not all(roots_alone(os.path.join(target_rel, *parts[:n])) for n in range(len(parts) + 1)):
        print(f"server-card: {name} of the release now live is not root's alone: run the install again", file=sys.stderr)
        sys.exit(1)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)
os.remove(list_file)
'''


def _parse_files(files_data):
    """Check the files object; return dict of tuples or None."""
    if not isinstance(files_data, dict):
        return None
    result = {}
    for path, val in files_data.items():
        if not isinstance(path, str):
            return None
        if not isinstance(val, list) or len(val) != 2:
            return None
        sha, mode = val
        if not isinstance(sha, str):
            return None
        if isinstance(mode, bool) or not isinstance(mode, int):
            return None
        result[path] = (sha, mode)
    return result


def parse_manifest(text):
    """Parse the manifest text; return a dict or None."""
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    for key in ("current", "project", "files"):
        if key not in data:
            return None
    if not (data["current"] is None or isinstance(data["current"], str)):
        return None
    if not (data["project"] is None or isinstance(data["project"], str)):
        return None
    files = _parse_files(data["files"])
    if files is None:
        return None
    return {"current": data["current"], "project": data["project"], "files": files}


def manifest_script(base):
    """Return the sh script that prints the manifest of base/current, or stops where root would install in a folder that another account could change (rootsown)."""
    return f"""{rootsown.guard(*rootsown.of_release(base))}python3 -I -c {shlex.quote(MANIFEST_PROGRAM)} {shlex.quote(base)}
"""


def _unchanged(member, content, files):
    """Test if regular file member matches its entry in files."""
    if member.name not in files:
        return False
    digest = hashlib.sha256(content).hexdigest()
    # The server runs chmod -R go-w on the release, so it holds 0o755/0o644.
    mode = member.mode & 0o755
    return files[member.name] == (digest, mode)


def _list_member(names):
    """Make the TarInfo and bytes for the unchanged list member."""
    content = "".join(name + "\0" for name in names).encode("utf-8", errors="surrogateescape")
    info = tarfile.TarInfo(UNCHANGED_NAME)
    info.type = tarfile.REGTYPE
    info.mode = 0o644
    info.size = len(content)
    return info, content


def _sort_members(source_tar, members, files):
    """Split members into kept (member, content) and unchanged names; return counts too."""
    kept = []
    unchanged_names = []
    counts = {"total_files": 0, "sent_files": 0, "total_bytes": 0, "sent_bytes": 0}
    for member in members:
        if not member.isfile():
            kept.append((member, None))
            continue
        counts["total_files"] += 1
        try:
            content = source_tar.extractfile(member).read()
        except Exception:  # noqa: BLE001 (any unreadable member means no delta)
            return None
        counts["total_bytes"] += len(content)
        if _unchanged(member, content, files):
            unchanged_names.append(member.name)
        else:
            kept.append((member, content))
            counts["sent_files"] += 1
            counts["sent_bytes"] += len(content)
    return kept, unchanged_names, counts


def _write_delta(kept, unchanged_names):
    """Write the PAX tar from kept members and the unchanged list; return bytes."""
    out_buffer = io.BytesIO()
    with tarfile.open(fileobj=out_buffer, mode="w", format=tarfile.PAX_FORMAT) as delta_tar:
        for member, content in kept:
            if content is None:
                delta_tar.addfile(member)
            else:
                delta_tar.addfile(member, io.BytesIO(content))
        info, content = _list_member(unchanged_names)
        delta_tar.addfile(info, io.BytesIO(content))
    return out_buffer.getvalue()


def plan_delta(archive, files):
    """Cut archive to changed files plus unchanged list; return dict or None."""
    try:
        source_tar = tarfile.open(fileobj=io.BytesIO(archive))  # noqa: SIM115 (closed in the finally below)
    except tarfile.TarError:
        return None
    try:
        members = source_tar.getmembers()
        if any(m.name == UNCHANGED_NAME for m in members):
            return None
        result = _sort_members(source_tar, members, files)
    finally:
        source_tar.close()
    if result is None:
        return None
    kept, unchanged_names, counts = result
    return {
        "tar": _write_delta(kept, unchanged_names),
        "unchanged": unchanged_names,
        **counts,
    }
