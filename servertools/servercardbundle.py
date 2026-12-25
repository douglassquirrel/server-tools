"""server-card bundle: a project's committed tree written as one checked release file, to be carried on a stick and installed with card install-release. On the Mac, no ssh. PLAN.md, "The design for the build" under the offline kit, and Settled 160."""
import hashlib
import os
import sys
import time
from pathlib import Path

from servertools import serverrelease

BUNDLE_USAGE = ("server-card: bundle takes only --out FOLDER, --dry-run, --commit REF and --who PROJECT --checkout FOLDER: "
                "server-card bundle --out FOLDER [--who PROJECT --checkout FOLDER] [--commit REF] [--dry-run]")
OWN_PATHS = ("card", "server-job", "server-boot", "server-setup", "leak-check", "cleanroom", "work-backup", "which-drive", "servertools")


def parse_bundle_args(tools, arguments):
    """Parse bundle arguments; return (dry_run, ref, who, out, checkout). Raise Refused on error."""
    dry_run = False
    values = {"--commit": None, "--who": None, "--checkout": None, "--out": None}
    i = 0
    while i < len(arguments):
        arg = arguments[i]
        if arg == "--dry-run":
            if dry_run:
                raise tools.Refused(BUNDLE_USAGE, 2)
            dry_run = True
            i += 1
        elif arg in values:
            if values[arg] is not None:
                raise tools.Refused(BUNDLE_USAGE, 2)
            if i + 1 >= len(arguments):
                raise tools.Refused(BUNDLE_USAGE, 2)
            val = arguments[i + 1]
            if not val or val.startswith("-"):
                raise tools.Refused(BUNDLE_USAGE, 2)
            values[arg] = val
            i += 2
        elif "=" in arg and arg.split("=", 1)[0] in values:
            raise tools.Refused(BUNDLE_USAGE, 2)
        else:
            raise tools.Refused(BUNDLE_USAGE, 2)
    if values["--out"] is None:
        raise tools.Refused(BUNDLE_USAGE, 2)
    who, checkout = values["--who"], values["--checkout"]
    if (who is None) != (checkout is None):
        raise tools.Refused(BUNDLE_USAGE, 2)
    return dry_run, values["--commit"], who, values["--out"], checkout


def resolve_project(tools, who, checkout_arg):
    """Resolve project name, checkout path and paths tuple based on --who."""
    if who is None:
        return "server-tools", tools.CHECKOUT, OWN_PATHS
    if who == "server-tools":
        msg = ("server-card: server-tools' own tools are bundled without --who: "
               "server-card bundle --out FOLDER; nothing was written")
        raise tools.Refused(msg, 144)
    if not tools.PROJECT_NAME.fullmatch(who):
        msg = (f"server-card: '{who}' is not a project's name: letters, digits, '.', '_' and '-', "
               "beginning with a letter or digit; nothing was written")
        raise tools.Refused(msg, 2)
    checkout = Path(checkout_arg).absolute()
    tools.check_checkout(checkout)
    return who, checkout, ()


def check_out_folder(tools, out):
    """Check that out is a directory, or raise Refused."""
    if not Path(out).is_dir():
        msg = f"server-card: {out} is not a folder: make it first; nothing was written"
        raise tools.Refused(msg, 144)


def get_commit_and_clean(tools, checkout, ref, paths, own):
    """Get commit hash and check clean if needed."""
    commit = tools.get_commit(checkout, ref, own=own)
    if ref is None:
        tools.check_clean(checkout, paths if own else None)
    return commit[:12], commit


def check_existing_file(tools, path):
    """Check that file does not exist, or raise Refused."""
    if path.exists() or path.is_symlink():
        msg = f"server-card: {path} is there already: bundle never writes over a file; nothing was written"
        raise tools.Refused(msg, 144)


def do_dry_run(path, project, id_):
    """Print dry run message."""
    print(f"server-card: would write {path}: {project} {id_}; nothing was written.")


def make_release_data(tools, checkout, commit, paths, project, id_):
    """Make archive and release data, verifying it reads back."""
    archive = tools.make_archive(checkout, commit, paths)
    made = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        data = serverrelease.make_release(project, id_, commit, made, archive)
        serverrelease.read_release(data)
    except serverrelease.ReleaseError as error:
        msg = f"server-card: git made an archive that is no release: {error}; nothing was written"
        raise tools.Refused(msg, 144) from None
    return data, made


def write_release_file(tools, path, data):
    """Write release data to path atomically."""
    partial = path.with_name(path.name + ".partial")
    if partial.exists():
        partial.unlink()
    try:
        with open(partial, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(partial, 0o644)
        os.rename(partial, path)
    except OSError as error:
        if partial.exists():
            partial.unlink()
        msg = f"server-card: {path} could not be written: {error.strerror}; nothing was written"
        raise tools.Refused(msg, 144) from None


def report_success(path, project, id_, made, data):
    """Print success message."""
    size = len(data)
    sha = hashlib.sha256(data).hexdigest()
    print(f"server-card: wrote {path}: {project} {id_} (made {made}), {size} bytes, SHA-256 {sha} of the file; "
          "install it on the box with card install-release.")


def run(arguments, tools):
    """Run server-card bundle."""
    try:
        dry_run, ref, who, out, checkout_arg = parse_bundle_args(tools, arguments)
        project, checkout, paths = resolve_project(tools, who, checkout_arg)
        check_out_folder(tools, out)
        own = who is None
        id_, commit = get_commit_and_clean(tools, checkout, ref, paths, own)
        path = Path(out) / f"{project}-{id_}.release"
        check_existing_file(tools, path)
        if own and ref is not None:
            paths = tools.paths_at(checkout, commit, paths)
        if dry_run:
            do_dry_run(path, project, id_)
            return 0
        data, made = make_release_data(tools, checkout, commit, paths, project, id_)
        write_release_file(tools, path, data)
        report_success(path, project, id_, made, data)
        return 0
    except tools.Refused as refused:
        msg = refused.message.replace("; nothing was installed", "; nothing was written")
        print(msg, file=sys.stderr)
        return refused.code
