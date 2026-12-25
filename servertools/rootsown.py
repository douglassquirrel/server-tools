"""Whether another account than root could change a folder in which root installs a release. Whoever owns such a folder, or may write in it, can put another release in the place of the one installed, or a link where root writes: what root or another person runs from there would be theirs.
Only an install made by root is held to it: an account that installs in its own folder gives nobody anything. The same rule in Python, for this machine, and in sh, for the scripts that go to a server."""
import grp
import os
import pwd
import shlex
import stat

NOT_ROOTS = 4                          # the exit of a script that stopped at such a folder
NOT_KNOWN = "whose it is cannot be read"
WORDS = ("{folder} can be changed by another account than root ({says}), who could put another release in the place of the one installed. "
         "On that machine look at what lies in it, then: sudo chown root:root {folder}; sudo chmod go-w {folder}")

# only_roots FOLDER...: fails at the first of these that is there and is not root's alone, with the words. The patterns: root's own group may write, no other group and nobody else.
SH = f"""only_roots() {{
  [ "$(id -u)" = 0 ] || return 0
  for folder in "$@"; do
    [ -e "$folder" ] || continue
    says=$(stat -L -c '%U %G %A' "$folder" 2>/dev/null)
    case $says in "root root "????????-?|"root "*" "?????-??-?) continue ;; esac
    echo "{WORDS.format(folder="$folder", says="${says:-" + NOT_KNOWN + "}")}" >&2
    return 1
  done
}}
"""


def guard(*folders):
    """The lines for the beginning of a script: it ends there, with NOT_ROOTS, if one of these folders is not root's alone."""
    return f"{SH}only_roots {' '.join(map(shlex.quote, folders))} || exit {NOT_ROOTS}\n"


def of_release(base):
    """The folders that must be root's alone for a project's release, base being the project's: the one that holds it, itself and its releases'."""
    return os.path.dirname(base), base, f"{base}/releases"


def why_not(folders):
    """The words for the first of these folders that is not root's alone, "" if there is none, or if we are not root."""
    if os.geteuid() != 0:
        return ""
    for folder in folders:
        try:
            found = os.stat(folder)
        except FileNotFoundError:
            continue
        others = stat.S_IWOTH if found.st_gid == 0 else stat.S_IWOTH | stat.S_IWGRP
        if found.st_uid != 0 or found.st_mode & others:
            return WORDS.format(folder=folder, says=f"{_name(pwd.getpwuid, found.st_uid)} {_name(grp.getgrgid, found.st_gid)} {stat.filemode(found.st_mode)}")
    return ""


def _name(look, number):
    """An account's or a group's name, or its number where it has none."""
    try:
        return look(number)[0]
    except KeyError:
        return str(number)
