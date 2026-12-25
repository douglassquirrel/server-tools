"""The script by which server-card install puts a release on the server: unpacked beside the others in PROJECTS/WHO/releases/ID, and PROJECTS/WHO/current switched to it by one rename. PLAN.md, "server-card install"."""
import shlex

from servertools.servercarddelta import LINK_PROGRAM

CURRENT_CHANGED = 3          # the script's exit when current was switched by another install meanwhile

# Only where the send held the changed files alone: the release that they are changed from must be the one that is live still.
STILL_CURRENT = f"""now=$(readlink current 2>/dev/null || true)
if [ "$now" != "$cur" ]; then
  echo "server-card: current changed while the install was prepared" >&2
  exit {CURRENT_CHANGED}
fi
"""
LINK_THE_REST = f"""  python3 -c {shlex.quote(LINK_PROGRAM)} "releases/$id.partial" "$cur" || {{ rm -rf "releases/$id.partial"; exit 1; }}
"""


def install_script(base, id_, when, project, current=None):
    """The text of the script, which reads the release's tar from its standard input and says where current pointed before. current: the release live now, where the tar holds only what differs from it."""
    return f"""set -e
base={shlex.quote(base)}; id={shlex.quote(id_)}; when={shlex.quote(when)}; proj={shlex.quote(project)}; cur={shlex.quote(current or "")}
mkdir -p "$base/releases"
cd "$base"
{STILL_CURRENT if current else ""}if [ -d "releases/$id" ]; then cat > /dev/null; else
  rm -rf "releases/$id.partial"; mkdir "releases/$id.partial"; tar -x -C "releases/$id.partial"
{LINK_THE_REST if current else ""}  printf '%s %s\\n%s\\n' "$proj" "$id" "$when" > "releases/$id.partial/INSTALLED"
  chmod -R go-w "releases/$id.partial"
  mv "releases/$id.partial" "releases/$id"
fi
before=$(readlink current 2>/dev/null || true)
rm -f current.new; ln -s "releases/$id" current.new
python3 -c 'import os, sys; os.replace(sys.argv[1], sys.argv[2])' current.new current
echo "$before"
"""
