"""server-setup freeze: a record, read only, of what a server has (the system, the card and driver, every Debian
package, every Python environment, the model files), written on the Mac. PLAN.md, "server-setup: the offline kit".
"""
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

from servertools import servers

TIME_LIMIT = 600
SUMS_TIME_LIMIT = 6 * 3600

# Prints a Python environment's packages, NAME==VERSION a line, from its files alone: those in its own folder of packages, in the folders that a .pth file there names, and in its base's where it uses them. It is run by the system's own Python: nothing of the environment is.
PACKAGES = r"""
import glob, os, sys
from importlib import metadata

env = sys.argv[1]
found = sorted(glob.glob(os.path.join(glob.escape(env), "lib", "python*", "site-packages")))
if not found:
    sys.exit(1)
pythons = [os.path.basename(os.path.dirname(folder)) for folder in found]
for folder in list(found):
    for name in sorted(glob.glob(os.path.join(glob.escape(folder), "*.pth"))):
        with open(name, encoding="utf-8", errors="replace") as lines:
            named = [os.path.join(folder, line.strip()) for line in lines if line.strip() and not line.startswith(("#", "import ", "import\t"))]
        found += [path for path in named if os.path.isdir(path) and path not in found]
with open(os.path.join(env, "pyvenv.cfg"), encoding="utf-8") as lines:
    said = {key.strip().lower(): value.strip() for key, _, value in (line.partition("=") for line in lines)}
if said.get("include-system-site-packages", "").lower() == "true":
    base = os.path.dirname(said.get("home", ""))
    for python in pythons:
        found.append(f"{base}/lib/{python}/site-packages")
        if base == "/usr":          # as Debian and Ubuntu have it
            found += [f"/usr/local/lib/{python}/dist-packages", "/usr/lib/python3/dist-packages"]
for words in sorted([" ".join(str(word).split()) for word in (one.metadata.get("Name") or "?", one.version)] for one in metadata.distributions(path=found)):
    print("==".join(words))
"""

# Run as root, for the models' and the packages' folders that only root may read. The environments are often an account's: who could change one is the owner of the highest folder on the way to it that is not root's, and it is read as that account, since root would follow its links.
FREEZE = r"""projects=$1
sums=$2
shift 2
who_could_change() {
  path=$1 who=root
  while :; do
    theirs=$(stat -L -c %U "$path"); [ "$theirs" = root ] || who=$theirs
    case $path in "$projects"|/|.) break ;; esac
    path=$(dirname "$path")
  done
  echo "$who"
}
read_packages() { if [ "$1" = root ]; then /usr/bin/python3 -I - "$2"; else runuser -u "$1" -- /usr/bin/python3 -I - "$2"; fi; }
echo "@@system@@"
grep '^PRETTY_NAME=' /etc/os-release | cut -d= -f2- | tr -d '"'
uname -r
echo "@@card@@"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader 2>/dev/null || true
echo "@@debian@@"
dpkg-query -W -f '${Package}\t${Version}\n'
find "$projects" -maxdepth 6 -name pyvenv.cfg 2>/dev/null | sort | while read -r cfg; do
  env=$(dirname "$cfg")
  echo "@@env@@ $env"
  read_packages "$(who_could_change "$env")" "$env" <<'PY' 2>/dev/null || echo "@@unreadable@@"
""" + PACKAGES + r"""
PY
done
echo "@@models@@"
for top in "$@"; do
  if [ ! -e "$top" ]; then echo "@@missing@@ $top"; continue; fi
  find -L "$top" -type f 2>/dev/null | sort | while read -r file; do
    if [ "$sums" = yes ]; then
      printf '%s\t%s\t%s\t%s\n' "$(stat -L -c %s "$file")" "$(stat -L -c %Y "$file")" "$(sha256sum "$file" | cut -d' ' -f1)" "$file"
    else
      printf '%s\t%s\t-\t%s\n' "$(stat -L -c %s "$file")" "$(stat -L -c %Y "$file")" "$file"
    fi
  done
done
echo "@@end@@"
"""


def read_freeze(text):
    facts = {"system": [], "card": [], "debian": [], "envs": [], "models": [], "missing": []}
    part = None
    env = None
    for line in text.splitlines():
        if line in ("@@system@@", "@@card@@", "@@debian@@", "@@models@@"):
            part = line.strip("@")
            env = None
        elif line == "@@end@@":
            part = None
            env = None
        elif line.startswith("@@env@@ "):
            env = (line[8:], [], True)
            facts["envs"].append(env)
            part = "env"
        elif line.startswith("@@missing@@ "):
            facts["missing"].append(line[len("@@missing@@ "):])
        elif part == "env" and env:
            if line == "@@unreadable@@":
                facts["envs"][-1] = (env[0], env[1], False)
                env = facts["envs"][-1]
            else:
                env[1].append(line)
        elif part in ("system", "card", "debian"):
            facts[part].append(line)
        elif part == "models":
            fields = line.split("\t", 3)
            if len(fields) == 4:
                facts["models"].append(tuple(fields))
    return facts


def _run_read(settings, server, models, checksums):
    args = ["sh", "-s", str(server["projects"]), "yes" if checksums else "no"] + list(models)
    cmd = servers.remote(args)
    if server["user"] != "root":
        cmd = "sudo -n " + cmd
    limit = SUMS_TIME_LIMIT if checksums else TIME_LIMIT
    argv = servers.ssh_argv(settings, server, cmd)
    try:
        proc = subprocess.run(argv, input=FREEZE, capture_output=True, text=True, timeout=limit, check=False)
        return proc.returncode, proc.stdout, proc.stderr, limit
    except subprocess.TimeoutExpired:
        return -1, "", "", limit


def _check_errors(code, stdout, stderr, name, limit):
    if code == -1:
        print(f"server-setup: {name} did not answer within {limit:g} seconds: nothing was read.", file=sys.stderr)
        return 203
    if code == 255:
        print(f"server-setup: {name} is not answering over ssh: it may be stopped, starting, or unreachable from here;"
              " nothing was read.", file=sys.stderr)
        return 203
    if code != 0:
        lines = [line.strip() for line in stderr.splitlines() if line.strip()]
        last = lines[-1] if lines else "it said nothing"
        print(f"server-setup: {name}: freeze: the read failed on the server (exit {code}): {last}", file=sys.stderr)
        return 229
    if "@@end@@" not in stdout:
        print(f"server-setup: {name}: freeze: the read on the server ended before its end: nothing was written",
              file=sys.stderr)
        return 229
    return 0


def _new_paths(out_dir, stamp):
    suffix = ""
    count = 2
    while True:
        f_cand = os.path.join(out_dir, f"freeze-{stamp}{suffix}.txt")
        m_cand = os.path.join(out_dir, f"models-{stamp}{suffix}.tsv")
        if not os.path.exists(f_cand) and not os.path.exists(m_cand):
            return f_cand, m_cand
        suffix = f"-{count}"
        count += 1


def _write_freeze_file(path, facts, name, now):
    when = datetime.fromtimestamp(now, tz=timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    lines = [f"== recorded {when} from {name}"]
    lines.append("== system")
    lines.extend(facts["system"])
    lines.append("== card and driver")
    if facts["card"]:
        lines.extend(facts["card"])
    else:
        lines.append("none")
    lines.append(f"== Debian packages (name, version): {len(facts['debian'])}")
    lines.extend(facts["debian"])
    for env_path, pkgs, readable in facts["envs"]:
        if readable:
            n = len(pkgs)
            unit = "package" if n == 1 else "packages"
            lines.append(f"== Python environment {env_path}: {n} {unit}")
            lines.extend(pkgs)
        else:
            lines.append(f"== Python environment {env_path}: its packages could not be read")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def _write_models_file(path, models, checksums):
    lines = ["size_bytes\tmodified_utc\tsha256\tpath"]
    for size, mtime, sha, fpath in models:
        if mtime.isascii() and mtime.isdigit():
            dt = datetime.fromtimestamp(int(mtime), tz=timezone.utc)
            mod = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            mod = mtime
        lines.append(f"{size}\t{mod}\t{sha}\t{fpath}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def _say_written(freeze_path, models_path, facts, name, models_given, checksums):
    sys_lines = facts["system"]
    s_sys = ", kernel ".join(sys_lines[:2]) if len(sys_lines) >= 2 else (sys_lines[0] if sys_lines else "")
    card = facts["card"][0] if facts["card"] else "no NVIDIA card"
    n_deb = len(facts["debian"])
    deb_u = "package" if n_deb == 1 else "packages"
    read_envs = [e for e in facts["envs"] if e[2]]
    unrd_envs = [e for e in facts["envs"] if not e[2]]
    n_envs = len(facts["envs"])
    if n_envs == 0:
        env_p = "no Python environment"
    else:
        pkgs = sum(len(e[1]) for e in read_envs)
        p_u = "package" if pkgs == 1 else "packages"
        e_u = "environment" if n_envs == 1 else "environments"
        inner = f"{pkgs} {p_u}"
        if unrd_envs:
            inner += f"; {len(unrd_envs)} could not be read"
        env_p = f"{n_envs} Python {e_u} ({inner})"
    print(f"server-setup: {name}: freeze: written {freeze_path}: {s_sys}, {card}; {n_deb} Debian {deb_u}; {env_p}")
    if not models_given:
        print(f"server-setup: {name}: freeze: written {models_path}: 0 model files (no --models given)")
    else:
        total = sum(int(m[0]) for m in facts["models"] if m[0].isascii() and m[0].isdigit())
        gb = total / 1_000_000_000
        n_m = len(facts["models"])
        m_u = "model file" if n_m == 1 else "model files"
        c_s = "with checksums" if checksums else "without checksums"
        print(f"server-setup: {name}: freeze: written {models_path}: {n_m} {m_u}, {gb:.1f} GB, {c_s}")


def freeze(settings, server, name, out, models=(), checksums=False, now=time.time):
    for p in models:
        if not p.startswith("/"):
            print(f"server-setup: {name}: freeze: --models {p} is not an absolute server path: give it from /",
                  file=sys.stderr)
            return 2
    if os.path.exists(out) and not os.path.isdir(out):
        print(f"server-setup: {name}: freeze: {out} is not a folder", file=sys.stderr)
        return 2
    code, stdout, stderr, limit = _run_read(settings, server, models, checksums)
    err_code = _check_errors(code, stdout, stderr, name, limit)
    if err_code != 0:
        return err_code
    facts = read_freeze(stdout)
    stamp = datetime.fromtimestamp(now(), tz=timezone.utc).strftime("%Y-%m-%dT%H%MZ")
    os.makedirs(out, exist_ok=True)
    f_path, m_path = _new_paths(out, stamp)
    _write_freeze_file(f_path, facts, name, now())
    _write_models_file(m_path, facts["models"], checksums)
    _say_written(f_path, m_path, facts, name, bool(models), checksums)
    for p in facts["missing"]:
        print(f"server-setup: {name}: freeze: {p} is not on {name}: nothing was recorded for it", file=sys.stderr)
    return 230 if facts["missing"] else 0
