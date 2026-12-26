"""Whether another account than root could change a folder in which root installs a release, or the release itself. Whoever owns such a folder, or may write in it, can put another release in the place of the one installed, or a link where root writes; and whoever owns a file of a
release can change it for good, through each name that it has. What root or another person runs from there would be theirs.
Only an install made by root is held to it: an account that installs in its own folder gives nobody anything. The same rules in Python, for this machine, and in sh, for the scripts that go to a server."""
import grp
import os
import pwd
import shlex
import stat
import subprocess

from servertools import whoseplace

NOT_ROOTS = 4                          # the exit of a script that stopped at such a folder or release
NOT_KNOWN = "whose it is cannot be read"
NO_FOLDER = "no folder"                # a link, or a file
NOT_WHOLE = "{folder} is no whole path (it does not begin at /), so whether another account than root could change it is not known"
WORDS = ("{folder} can be changed by another account than root ({says}), who could put another release in the place of the one installed. "
         "On that machine look at what lies in it, its releases too (sudo find {folder}/ ! -user root), then: sudo chown root:root {folder}; sudo chmod go-w {folder}")
RELEASE_WORDS = ("{release} is a release that is not root's alone ({first}): an account put it there, or could change it still, and what root or another person runs from it would be theirs. "
                 "Take it out of the way: sudo mv {release} {base}/{id}.not-roots")
# The same where current points to it: once it is moved away the project has no release at all, and with it no card or no server-job.
IN_USE_WORDS = ("{release} is the release in use, and it is not root's alone ({first}): an account put it there, or could change it still, and what root or another person runs from it would be theirs. "
                "Leave it where it is until another is in use, or nothing of this project runs any more: install another release first, "
                "then take this one out of the way: sudo mv {release} {base}/{id}.not-roots; after that it can be installed again")

# The rule, one for all: a file or a folder is root's alone if it is root's, and neither a group nor everybody may write in it. Root's own group neither: an access rule (setfacl) that lets another account write shows as just that right.
SAYS_ROOTS = '"root "*" "?????-??-?'          # in sh, what stat -c '%U %G %A' says then

# way PATH: the folders on the way to it, itself and each link among them, one a line, each link followed in its turn, so that the folder that holds the second link is among them too: whoseplace.on_the_way in sh.
WAY_SH = r"""way() (
  at= rest=$1 links=0
  while [ -n "$rest" ]; do
    name=${rest%%/*}
    case $rest in */*) rest=${rest#*/} ;; *) rest= ;; esac
    case $name in ""|.) continue ;; ..) at=${at%/*}; continue ;; esac
    printf '%s\n' "$at/$name"
    if [ ! -L "$at/$name" ]; then at=$at/$name; continue; fi
    links=$((links + 1)); [ "$links" -le 40 ] || exit 0
    to=$(readlink "$at/$name"); case $to in /*) at= ;; esac
    rest=$to/$rest
  done
)
"""

# only_roots FOLDER...: fails at the first of these that is there and is not root's alone, with the words. Where a link is on the way to one, all that way counts.
SH = f"""{WAY_SH}only_roots() {{
  [ "$(id -u)" = 0 ] || return 0
  for folder in "$@"; do
    case $folder in /*) ;; *) echo "{NOT_WHOLE.format(folder="$folder")}" >&2; return 1 ;; esac
    [ -e "$folder" ] || continue
    if [ "$(readlink -f "$folder")" = "$folder" ]; then places=$folder; else places=$(way "$folder"); fi
    while IFS= read -r place; do
      says=$(stat -L -c '%U %G %A' "$place" 2>/dev/null)
      case $says in {SAYS_ROOTS}) continue ;; esac
      echo "{WORDS.format(folder="$place", says="${says:-" + NOT_KNOWN + "}")}" >&2
      return 1
    done <<PLACES
$places
PLACES
  done
}}
"""

# only_roots_release BASE ID: fails, with the words, if BASE/releases/ID is there and anything in it is another account's, or may be written by others.
RELEASE_SH = f"""only_roots_release() {{
  [ "$(id -u)" = 0 ] && [ -e "$1/releases/$2" ] || return 0
  first=$(find "$1/releases/$2" \\( ! -user 0 -o ! -type l \\( -perm -020 -o -perm -002 \\) \\) -print) || first="{NOT_KNOWN}"
  [ -n "$first" ] || return 0
  first=$(echo "$first" | head -1)
  if [ "$(readlink "$1/current" 2>/dev/null)" = "releases/$2" ]; then
    echo "{IN_USE_WORDS.format(release="$1/releases/$2", base="$1", id="$2", first="$first")}" >&2
  else
    echo "{RELEASE_WORDS.format(release="$1/releases/$2", base="$1", id="$2", first="$first")}" >&2
  fi
  return 1
}}
"""


# only_roots_tree PATH: prints the real path, which alone is to be used from then on: whoever owns a folder on the way to it could turn a link there once it was looked at. Fails, with the words, if it is not there (its owner could take it away for the look), or if another account than root could change what root is to take from a folder or a file: a folder above it (in one like /tmp nobody can move away what is root's), or itself and all in it. On a disk that is mounted read-only only the
# folders above its place count, unless the disk is a program of an account's own (FUSE). For another account than root it prints the path as it was given. In a shell of its own, so that no name of the script is changed.
TREE_WORDS = ("{found} can be changed by another account than root{says}, who could have root install or run something else from {folder}: mount its disk read-only, "
              "or, if you know what is in it, copy it to where only root can write: sudo cp -R {folder} /root/")
TREE_SH = f"""only_roots_tree() (
  [ "$(id -u)" = 0 ] || {{ printf '%s\\n' "$1"; exit 0; }}
  real=$(readlink -f "$1") && [ -e "$real" ] || {{ printf '%s is not there\\n' "$1" >&2; exit 1; }}
  no() {{ says=${{2:+ ($2)}}; printf '%s\\n' "{TREE_WORDS.format(found="$1", says="$says", folder="$folder")}" >&2; exit 1; }}
  look() {{ says=$(stat -L -c '%U %G %A' "$1" 2>/dev/null) || no "$1" "{NOT_KNOWN}"; case $says in {SAYS_ROOTS}|"root "*" "?????????[tT]) ;; *) no "$1" "$says" ;; esac; }}
  folder=$1 up=$real still=
  case ",$(findmnt -no OPTIONS -T "$real" 2>/dev/null)," in
    *,user_id=[1-9]*) ;;
    *,ro,*) still=yes; up=$(dirname "$(findmnt -no TARGET -T "$real")") ;;
  esac
  at=/ rest=${{up#/}}; look /
  while [ -n "$rest" ]; do
    at=${{at%/}}/${{rest%%/*}}
    case $rest in */*) rest=${{rest#*/}} ;; *) rest= ;; esac
    look "$at"
  done
  [ -z "$still" ] || {{ printf '%s\\n' "$real"; exit 0; }}
  first=$(find "$real" \\( ! -user 0 -o ! -type l \\( -perm -020 -o -perm -002 \\) \\) -print 2>/dev/null) || no "$real" "{NOT_KNOWN}"
  [ -z "$first" ] || no "$(printf '%s\\n' "$first" | head -1)"
  printf '%s\\n' "$real"
)
"""


def roots_tree(path):
    """The real path of this folder or file of the machine, which alone is to be used from then on, and why root should take nothing from it, in words: "" if only root could change it. Where we are not root, the path as it was given, and ""."""
    if os.geteuid() != 0:
        return path, ""
    done = subprocess.run(["sh", "-c", f'{TREE_SH}only_roots_tree "$1"', "sh", path], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        return path, done.stderr.strip() or f"{path}: {NOT_KNOWN}"
    return done.stdout[:-1], ""          # but for the end of its line


def guard(*folders):
    """The lines for the beginning of a script: it ends there, with NOT_ROOTS, if one of these folders is not root's alone."""
    return f"{SH}only_roots {' '.join(map(shlex.quote, folders))} || exit {NOT_ROOTS}\n"


def release_guard(base, id_):
    """The lines by which a script ends, with NOT_ROOTS, if this release is there already and is not root's alone."""
    return f"{RELEASE_SH}only_roots_release {shlex.quote(base)} {shlex.quote(id_)} || exit {NOT_ROOTS}\n"


def of_release(base):
    """The folders that must be root's alone for a project's release, base being the project's: the one that holds it, itself and its releases', and those above them, whose owner could put another in their place."""
    projects = os.path.dirname(base)
    return projects, base, f"{base}/releases", *down_to(os.path.dirname(projects))


def down_to(path):
    """The folders from / down to this one, which is a whole path."""
    parts = path.strip("/").split("/")
    return ["/", *("/" + "/".join(parts[:count]) for count in range(1, len(parts) + 1) if parts[0])]


def _first_not_roots(folders):
    """The first of these paths that is not root's alone, and whose it is in words; None if there is none, or if we are not root."""
    if os.geteuid() != 0:
        return None
    for folder in folders:
        try:
            found = os.stat(folder)
        except FileNotFoundError:
            continue
        if not is_roots_alone(found):
            return folder, in_words(found)
    return None


def is_roots_alone(found):
    """Whether nobody but root could change a file, a folder or a link, from its facts."""
    return found.st_uid == 0 and not _others_may_write(found)


def _others_may_write(found):
    """Whether a group or everybody may write in a file or a folder; a link has no rights of its own."""
    return not stat.S_ISLNK(found.st_mode) and bool(found.st_mode & (stat.S_IWGRP | stat.S_IWOTH))


def _way(folder):
    """The folder; and where a link is on the way to it, all that way, as in sh."""
    return [folder] if os.path.realpath(folder) == folder else [str(place) for place in whoseplace.on_the_way(folder)]


def why_not(folders):
    """The words for the first of these folders that is not root's alone, or that is given by no whole path, "" if there is none, or if we are not root."""
    partly = [folder for folder in folders if not os.path.isabs(folder)]
    if partly and os.geteuid() == 0:
        return NOT_WHOLE.format(folder=partly[0])
    first = _first_not_roots([place for folder in folders for place in _way(folder)])
    return WORDS.format(folder=first[0], says=first[1]) if first else ""


def not_roots(paths):
    """The first of these files and folders that is not root's alone, with whose it is: PATH: USER GROUP MODE; None if there is none, or if we are not root."""
    first = _first_not_roots(paths)
    return f"{first[0]}: {first[1]}" if first else None


def why_not_release(base, id_):
    """The words for a release that is there already and is not root's alone; "" if it is, or is not there, or if we are not root."""
    release = f"{base}/releases/{id_}"
    if os.geteuid() != 0 or not os.path.lexists(release):
        return ""
    try:
        first = next(filter(_could_be_changed, all_in(release)), None)
    except OSError:
        first = NOT_KNOWN
    if not first:
        return ""
    words = IN_USE_WORDS if _current(base) == f"releases/{id_}" else RELEASE_WORDS
    return words.format(release=release, base=base, id=id_, first=first)


def _current(base):
    """Where a project's current points to, None if there is none."""
    try:
        return os.readlink(f"{base}/current")
    except OSError:
        return None


def all_in(folder):
    """The folder and every path in it; an OSError if a part of it cannot be read."""
    def fail(error):
        raise error
    yield folder
    for top, names, files in os.walk(folder, onerror=fail):
        for name in (*names, *files):
            yield os.path.join(top, name)


def _could_be_changed(path):
    """Whether another account than root could change a file or a folder itself."""
    return not is_roots_alone(os.lstat(path))


def ours():
    """The number of the account that we run as: root."""
    return os.getuid()


def first_not_ours(top, inside=False):
    """The first path, of a folder and (inside) all that is in it, that another account than root could change, and whose it is: PATH: USER GROUP MODE; None if there is none. A link in the folder is judged by its owner alone; the folder
    itself must be one."""
    try:
        if not stat.S_ISDIR(os.lstat(top).st_mode):
            return f"{top}: {NO_FOLDER}"
        for path in all_in(top) if inside else [top]:
            held = os.lstat(path)
            if _is_not_ours(held):
                return f"{path}: {in_words(held)}"
    except OSError as error:
        return f"{top}: {NOT_KNOWN} ({error.strerror})"
    return None


def first_of_these_not_ours(paths):
    """The same for these files and folders themselves, links followed: each is judged alone. What is not there is passed over."""
    for path in paths:
        try:
            held = os.stat(path)
        except FileNotFoundError:
            continue
        except OSError as error:
            return f"{path}: {NOT_KNOWN} ({error.strerror})"
        if _is_not_ours(held):
            return f"{path}: {in_words(held)}"
    return None


def shown(found, top="/"):
    """What first_of_these_not_ours found, as the path that the machine itself says, and whose it is."""
    path, _, says = found.partition(": ")
    for one in (os.path.realpath(top), str(top)):
        path = path.removeprefix(one.rstrip("/"))
    return path, says


def _is_not_ours(held):
    """Whether another account than ours could change a file, a folder or a link, from its facts."""
    return held.st_uid not in (0, ours()) or _others_may_write(held)


def in_words(found):
    """Whose a file or a folder is, from its facts: USER GROUP MODE."""
    return f"{_name(pwd.getpwuid, found.st_uid)} {_name(grp.getgrgid, found.st_gid)} {stat.filemode(found.st_mode)}"


def _name(look, number):
    """An account's or a group's name, or its number where it has none."""
    try:
        return look(number)[0]
    except KeyError:
        return str(number)
