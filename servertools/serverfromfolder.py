"""--packages FOLDER: a step of server-setup that installs Ubuntu packages from a folder on the server (a drive plugged into it) and from nowhere
else, with no network (PLAN.md, "Packages from a drive"; Settled 219). The folder is one that `server-setup packages fetch` made.

Two things are here for the verbs that take the flag. `look` asks the server, before anything is changed: is the folder as its own list says (our
own check, serverpackages.py's code run by the server's python3), and could apt install each package wanted from that folder alone? And
`source_lines` are the lines a script begins with to make the folder apt's only source: a temporary folder holds a link to it (so the folder's
path, whatever is in it, is never written into apt's sources), the one-line sources file, and lists and a cache of its own, so the machine's own
sources and lists are neither read nor changed. The folder's path reaches a script as its first argument, never as text in it."""
from pathlib import Path

from servertools import rootsown, serverpackages

NOT_LISTED = serverpackages.NOT_LISTED
NOT_THERE = 189
NOTHING = "nothing was installed, nothing was changed"
ENDS = "SERVER_TOOLS_" + "CHECK_ENDS"         # ends the check's code in the script; put together here so that no line of this file is it
SOURCE = (
    # Asked here again, whatever a look said before: between the two lies a question to a person. From here on the real folder is used, and no link to it.
    f'{rootsown.TREE_SH}packages=$(only_roots_tree "$packages") || exit {rootsown.NOT_ROOTS}',
    "one=$(mktemp -d /tmp/server-tools-packages.XXXXXX)",
    "trap 'rm -rf \"$one\"' EXIT",
    'mkdir -p "$one/lists/partial" "$one/cache/archives/partial"',
    'ln -s "$packages" "$one/from"',
    'echo "deb [trusted=yes] file:$one/from ./" > "$one/only.list"',
    ('from="-o Dir::Etc::sourcelist=$one/only.list -o Dir::Etc::sourceparts=- -o Dir::State::lists=$one/lists -o Dir::Cache=$one/cache '
     '-o Acquire::Languages=none -o APT::Sandbox::User=root"'),
)
UPDATE = "apt-get $from -q -o APT::Update::Error-Mode=any update"
# For a program that starts apt itself (ubuntu-drivers): the same options in a file, which the variable APT_CONFIG names to apt, to python3-apt and
# to whatever they start. Checked on Ning, 23 December 2026 (Settled 222): `ubuntu-drivers list` then offers only what the one source holds.
CONFIG_ENDS = "SERVER_TOOLS_APT_ENDS"
CONFIG = (
    f'cat > "$one/apt.conf" <<{CONFIG_ENDS}',
    'Dir::Etc::sourcelist "$one/only.list";',
    'Dir::Etc::sourceparts "-";',
    'Dir::State::lists "$one/lists";',
    'Dir::Cache "$one/cache";',
    'Acquire::Languages "none";',
    'APT::Sandbox::User "root";',
    CONFIG_ENDS,
)
WITH = 'APT_CONFIG="$one/apt.conf"'
INDEX = "apt-get -q -o APT::Update::Error-Mode=any update"      # with APT_CONFIG: reads the folder's index into the lists of our own


def wrong_folder(folder):
    """What is wrong with the flag's value, in words; None if it can be a folder's whole path on the server."""
    return None if folder.startswith("/") else "--packages FOLDER is the folder's path on the server: it begins with /"


def source_lines():
    """The lines that make the folder (the script's first argument) apt's only source: after them, `apt-get $from ...` sees nothing else."""
    return ["packages=$1", *SOURCE, f"{UPDATE} >/dev/null"]


def config_lines():
    """The lines that make the folder (the script's first argument) the only source of every program then run with `APT_CONFIG="$one/apt.conf"`
    (WITH) in front, or after `export` of it: nothing is read from the folder until one of them is (INDEX first)."""
    return ["packages=$1", *SOURCE, *CONFIG]


def look_script():
    """The script of the look: arguments, the folder then the packages wanted. It changes nothing but its own temporary folder, which it removes."""
    code = Path(serverpackages.__file__).read_text(encoding="utf-8").rstrip("\n")
    lines = ["set -u", "packages=$1; shift", f'{rootsown.TREE_SH}said=$(only_roots_tree "$packages" 2>&1) || {{ printf \'@@whose@@ %s\\n\' "$said"; exit 0; }}', 'packages=$said', f"python3 -I - \"$packages\" <<'{ENDS}'", code, "sys.exit(check(sys.argv[1]))", ENDS, "checked=$?",
             'echo "@@check@@ $checked"', '[ "$checked" = 0 ] || exit 0', *SOURCE,
             f'if ! {UPDATE} >/dev/null 2>"$one/said"; then echo "@@index@@ $(tail -1 "$one/said")"; exit 0; fi',
             'for p in "$@"; do if apt-get $from -s install -- "$p" >/dev/null 2>&1; then echo "@@there@@ $p"; else echo "@@absent@@ $p"; fi; done',
             'echo "@@would@@ $(apt-get $from -s install -- "$@" 2>/dev/null | grep -c \'^Inst\')"',
             'echo "@@upgrades@@ $(apt-get $from -s full-upgrade 2>/dev/null | grep -c \'^Inst\')"']
    return "\n".join(lines) + "\n"


def counted(number, thing):
    return f"{number} {thing}" if number == 1 else f"{number} {thing}s"


def _read(out):
    """The look's answer: its marks, the names apt could install from the folder, those it could not, and the check's own line."""
    marks, there, absent, says = {}, [], [], "its packages are as listed"
    for line in out.splitlines():
        key, _, value = line.partition(" ")
        if key == "@@there@@":
            there.append(value)
        elif key == "@@absent@@":
            absent.append(value)
        elif key in ("@@whose@@", "@@check@@", "@@index@@", "@@would@@", "@@upgrades@@"):
            marks[key[2:-2]] = value
        elif line.startswith("server-setup: packages: ") and "as listed" in line:
            says = line[len("server-setup: packages: "):]
    return marks, there, absent, says


def look(place, verb, folder, names, read_failed):
    """Look at the folder on the server before VERB installs NAMES from it. (0, what was found: how many packages installing them would bring, and
    how many a full upgrade from the folder alone would change) when it is as listed and holds them all; else what
    is wrong is said and the code is the verb's own for a read that failed, 203, 188 (not as listed, or it cannot be checked) or 189 (a package
    is not in it)."""
    code, out, err = place.ask(look_script(), [folder, *names])
    if code != 0:
        return place.read_failed(verb, code, err, read_failed, after=f": the look at {folder}; {NOTHING}"), None
    marks, there, absent, says = _read(out)
    if "whose" in marks:
        return place.fail(f"{verb}: {marks['whose']}: {NOTHING}", NOT_LISTED), None
    checked = marks.get("check", "")
    if not checked.isdigit():
        return place.fail(f"{verb}: the look at {folder} on the server gave no answer that can be read: {NOTHING}", NOT_LISTED), None
    if checked == "127":
        return place.fail(f"{verb}: python3 is not on the server, so {folder} cannot be checked there: {NOTHING}", NOT_LISTED), None
    if checked != "0":
        for line in err.splitlines():
            if line.startswith("server-setup: packages: "):
                place.fail(f"{verb}: {line[len('server-setup: '):]}", NOT_LISTED)
        return place.fail(f"{verb}: {folder} on the server is not as listed: {NOTHING}", NOT_LISTED), None
    if "index" in marks:
        return place.fail(f"{verb}: apt cannot read the index of {folder} on the server ({marks['index']}): {NOTHING}", NOT_LISTED), None
    would, upgrades = marks.get("would", ""), marks.get("upgrades", "")
    if set(there) | set(absent) != set(names) or not would.isdigit() or not upgrades.isdigit():
        return place.fail(f"{verb}: the look at {folder} on the server gave no answer that can be read: {NOTHING}", NOT_LISTED), None
    if absent:
        missing = ", ".join(name for name in names if name in absent)
        return place.fail(f"{verb}: not in {folder} on the server, or something it needs is not: {missing}: {NOTHING}; make the folder again "
                          "with it (server-setup packages fetch)", NOT_THERE), None
    place.say(f"{verb}: {folder} on the server: {says}")
    return 0, {"would": int(would), "upgrades": int(upgrades)}
