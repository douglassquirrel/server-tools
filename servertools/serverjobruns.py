"""Which runs of server-job go on a machine, for whatever would stop it: a run holds no card, so card knows of none. PLAN.md, Settled 347.

systemd keeps a control group for each unit while it goes, in its own part or in that of an account's own systemd manager, and every account may see their names: it needs no root, and waits for no systemd."""
import glob
import os

CGROUPS = "/sys/fs/cgroup"
PREFIX = "server-job-"          # of each run's unit
UNITS = (f"system.slice/{PREFIX}*.service", f"user.slice/user-*.slice/user@*.service/app.slice/{PREFIX}*.service")
ALWAYS_THERE = "system.slice"          # without it there are no control groups in the form that UNITS go by, and nothing is known


def question():
    """The command whose exit code and output `told` reads, for a server that is asked over ssh."""
    script = f'cd "$1/{ALWAYS_THERE}" && cd .. || exit 3; for unit in {" ".join(UNITS)}; do [ ! -d "$unit" ] || printf "%s\\n" "$unit"; done'
    return ["sh", "-c", script, "sh", CGROUPS]


def told(code, output):
    """The names of the runs that go, WHO-NAME each, or None if that is not known."""
    return _names(output.splitlines()) if code == 0 else None


def going():
    """The same of the machine that this runs on."""
    if not os.path.isdir(os.path.join(CGROUPS, ALWAYS_THERE)):
        return None
    return _names(unit for units in UNITS for unit in glob.glob(os.path.join(glob.escape(CGROUPS), units)) if os.path.isdir(unit))


def _names(units):
    return sorted(os.path.basename(unit)[len(PREFIX):-len(".service")] for unit in units)


def in_words(runs, where=""):
    """That these go, "" if none does; `where`, with a space before it, is the server."""
    if runs is None:
        return f"whether a run of server-job goes{where} cannot be told"
    if not runs:
        return ""
    return f"{'a run of server-job goes' if len(runs) == 1 else 'runs of server-job go'}{where}: {', '.join(runs)}"
