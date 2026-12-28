"""The script by which server-card install puts a release on the server: unpacked beside the others in PROJECTS/WHO/releases/ID, and PROJECTS/WHO/current switched to it by one rename. PLAN.md, "server-card install"."""
import shlex

from servertools import rootsown
from servertools.servercarddelta import LINK_PROGRAM

CURRENT_CHANGED = 3          # the script's exit when current was switched by another install meanwhile
NOT_ON_THE_DISK = 5          # and when the switch was made, but could not be written out to the disk

# Only where the send held the changed files alone: the release that they are changed from must be the one that is live still.
STILL_CURRENT = f"""now=$(readlink current 2>/dev/null || true)
if [ "$now" != "$cur" ]; then
  echo "server-card: current changed while the install was prepared" >&2
  exit {CURRENT_CHANGED}
fi
"""
LINK_THE_REST = f"""  python3 -I -c {shlex.quote(LINK_PROGRAM)} "releases/$id.partial" "$cur" || {{ rm -rf "releases/$id.partial"; exit 1; }}
"""


def install_script(base, id_, when, project, size, current=None):
    """The text of the script, which reads the release's tar, of size bytes, from its standard input and says where current pointed before. current: the release live now, where the tar holds only what differs from it.
    The tar is kept in a file first and counted: GNU tar takes one that was cut off between two files for a whole one. All is written out to the disk before the release gets its name, so that a name with no .partial means a whole one whenever the power goes, and again before the switch, which would else outlive the files."""
    return f"""set -e
{rootsown.guard(*rootsown.of_release(base))}base={shlex.quote(base)}; id={shlex.quote(id_)}; when={shlex.quote(when)}; proj={shlex.quote(project)}; cur={shlex.quote(current or "")}
mkdir -p "$base/releases"
cd "$base"
{STILL_CURRENT if current else ""}{rootsown.release_guard(base, id_)}if [ -d "releases/$id" ]; then cat > /dev/null; else
  sent="releases/$id.tar"; trap 'rm -f "$sent"' EXIT
  cat > "$sent"; came=$(($(wc -c < "$sent")))
  if [ "$came" != {size} ]; then echo "server-card: the release did not arrive whole: $came of {size} bytes" >&2; exit 1; fi
  rm -rf "releases/$id.partial"; mkdir "releases/$id.partial"; tar -x -C "releases/$id.partial" -f "$sent"
{LINK_THE_REST if current else ""}  printf '%s %s\\n%s\\nmade: %s\\n' "$proj" "$id" "$when" "$when" > "releases/$id.partial/INSTALLED"
  chmod -R go-w "releases/$id.partial"
  sync -f "releases/$id.partial"
  mv "releases/$id.partial" "releases/$id"
fi
before=$(readlink current 2>/dev/null || true)
sync -f .
rm -f current.new; ln -s "releases/$id" current.new
python3 -I -c 'import os, sys; os.replace(sys.argv[1], sys.argv[2])' current.new current
sync -f . || exit {NOT_ON_THE_DISK}
echo "$before"
"""
