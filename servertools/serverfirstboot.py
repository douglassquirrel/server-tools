"""server-setup first-boot: a fresh Ubuntu server made ready for the rest of its set-up: upgraded, its automatic updates off, snapd
removed and kept out (unless a snap needs it), and the packages asked for installed. It reads first, asks an OK in a dialog, changes, and
reads again. PLAN.md, "server-setup first-boot" (Settled 147), says what it does.
"""
import ipaddress
import re
import subprocess
import sys

from servertools import (
    serverdriver,
    serverfromfolder,
    serverhold,
    serverplace,
    servers,
    serverunwhole,
    serverwork,
)

TIME_LIMIT = 120
CHANGE_TIME_LIMIT = 3600
FAILED = 232
PACKAGE = re.compile(r"[a-z0-9][a-z0-9+.-]*")
BASE_SNAP = re.compile(r"core\d*|snapd|bare")
UPDATES_FILE = "/etc/apt/apt.conf.d/99server-tools-no-updates"
SNAPD_FILE = "/etc/apt/preferences.d/server-tools-no-snapd"
# Ubuntu's timers that fetch something by themselves.
TIMERS = ("apt-daily.timer", "apt-daily-upgrade.timer", "fwupd-refresh.timer", "motd-news.timer",
          "update-notifier-download.timer")

# Its arguments are the packages asked for.
READ = f"""\
{serverplace.LAYER_READ}
. /etc/os-release; echo "@@release@@ $PRETTY_NAME"
if [ -e {serverhold.HOLD_FILE} ]; then echo '@@hold@@ yes'; else echo '@@hold@@ no'; fi
echo "@@snapd@@ $(dpkg-query -W -f='${{db:Status-Abbrev}}' snapd 2>/dev/null)"
snaps=
if command -v snap >/dev/null 2>&1; then
  if snaps=$(snap list 2>/dev/null); then echo '@@snaplist@@ read'; else echo '@@snaplist@@ failed'; fi
else echo '@@snaplist@@ read'; fi
echo @@snaps@@
printf '%s\\n' "$snaps" | awk 'NR > 1 {{print $1}}'
if [ -e {SNAPD_FILE} ]; then echo '@@keptout@@ yes'; else echo '@@keptout@@ no'; fi
if [ -e {UPDATES_FILE} ]; then echo '@@updatesfile@@ yes'; else echo '@@updatesfile@@ no'; fi
echo @@timers@@
for t in {' '.join(TIMERS)}; do
  if systemctl is-enabled --quiet "$t" 2>/dev/null; then echo "$t"; fi
done
echo @@wanted@@
for p in "$@"; do echo "$p $(dpkg-query -W -f='${{db:Status-Abbrev}}' "$p" 2>/dev/null)"; done
{serverunwhole.READ.rstrip("; ")}
sim=$(apt-get -s full-upgrade 2>&1) || {{ printf '%s\\n' "$sim" | tail -n 1 >&2; exit 1; }}
echo "@@upgrades@@ $(printf '%s\\n' "$sim" | grep -c '^Inst')"
if [ -e /var/run/reboot-required ]; then echo '@@reboot@@ yes'; else echo '@@reboot@@ no'; fi
echo "@@ufw@@ $(ufw status 2>/dev/null | head -1)"
echo "@@ufwpkg@@ $(dpkg-query -W -f='${{db:Status-Abbrev}}' ufw 2>/dev/null)"
dev=$(ip -4 route show default 2>/dev/null | awk '{{for (i = 1; i < NF; i++) if ($i == "dev") {{print $(i + 1); exit}}}}')
echo "@@homenet@@ $([ -n "$dev" ] && ip -4 -o route show dev "$dev" scope link 2>/dev/null | awk '{{print $1; exit}}')"
echo "@@sshfrom@@ ${{SSH_CLIENT%% *}}"
echo @@end@@
"""

START = """\
set -eu
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1
apt="-o DPkg::Lock::Timeout=300 -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold"
"""
UPDATES_OFF = f"""\
printf '%s\\n' "// server-tools' server-setup first-boot: no automatic updates; remove this file to have them again." \\
  'APT::Periodic::Update-Package-Lists "0";' 'APT::Periodic::Unattended-Upgrade "0";' > {UPDATES_FILE}
"""
FETCH = "apt-get update -o APT::Update::Error-Mode=any $apt >/dev/null\n"          # without it apt warns of a source that it could not reach, and ends with 0
SNAPD_OUT = f"""\
apt-get purge -y snapd $apt >/dev/null
printf '%s\\n' "# server-tools' server-setup first-boot: snapd is kept out; remove this file to allow it again." \\
  'Package: snapd' 'Pin: release *' 'Pin-Priority: -10' > {SNAPD_FILE}
"""
# With --packages FOLDER: the folder made apt's only source, in place of the fetch; from then on every apt-get of the change sees nothing else.
FROM_FOLDER = ("".join(f"{line}\n" for line in serverfromfolder.SOURCE) + f"{serverfromfolder.UPDATE} >/dev/null\n" + 'apt="$apt $from"\n')
FETCH_FROM_FOLDER = "reading the index of the folder of packages"
STEPS = {"updates": "turning automatic updates off", "fetch": "fetching the package lists", "snapd": "removing snapd",
         "upgrade": "the upgrade", "packages": "installing the packages", "ufw": "turning the firewall on"}


def read_facts(text):
    """The read's answer as facts; None if it was cut short."""
    facts = {"snaps": [], "timers": [], "wanted": []}
    left = serverunwhole.read(text)
    section = None
    for line in text.splitlines():
        mark = re.fullmatch(r"@@([a-z]+)@@ ?(.*)", line)
        if mark:
            section = mark[1]
            if section not in ("snaps", "timers", "wanted"):
                facts[section] = mark[2].strip()
        elif section in ("snaps", "timers") and line.strip():
            facts[section].append(line.strip())
        elif section == "wanted" and line.strip():
            name, _, state = line.partition(" ")
            facts["wanted"].append((name, state[1:2] == "i"))
    if "end" not in facts:
        return None
    facts["upgrades"] = int(facts["upgrades"]) if facts["upgrades"].isdigit() else 0
    return {**facts, **left}


def why_snapd_stays(facts):
    """Why snapd is left, in words; None when nothing needs it."""
    if facts["snaplist"] != "read":
        return "its snaps could not be listed"
    others = sorted(name for name in facts["snaps"] if not BASE_SNAP.fullmatch(name))
    if not others:
        return None
    if len(others) == 1:
        return f"the snap {others[0]} is installed (server-setup hold on holds its refreshes)"
    return f"the snaps {', '.join(others)} are installed (server-setup hold on holds its refreshes)"


def snapd_there(facts):
    """Whether snapd is installed (its state's second letter says so)."""
    return facts["snapd"][1:2] == "i"


def home_network(facts):
    """The network of the interface with the default route, as text; None if it cannot be read or is invalid."""
    net_text = facts.get("homenet")
    if not net_text:
        return None
    try:
        network = ipaddress.ip_network(net_text, strict=False)
    except ValueError:
        return None
    if network.prefixlen == 0:
        return None
    return str(network)


def why_ufw_stays(facts):
    """Why the firewall is left off, in words; None when it can be turned on safely."""
    if "ufw" not in facts:
        return None
    network_text = home_network(facts)
    if network_text is None:
        return "no home network could be read: the machine has no default route"
    ssh_from = facts.get("sshfrom")
    if ssh_from:
        try:
            address = ipaddress.ip_address(ssh_from)
            network = ipaddress.ip_network(network_text, strict=False)
            if address not in network:
                return f"this ssh session comes from {ssh_from}, outside {network_text}: turning it on would shut it out"
        except ValueError:
            return f"this ssh session comes from {ssh_from}, outside {network_text}: turning it on would shut it out"
    return None


def ufw_wanted(facts):
    """Whether the firewall step is wanted."""
    if "ufw" not in facts:
        return False
    if facts["ufw"] == "Status: active":
        return False
    return why_ufw_stays(facts) is None


def plan(facts):
    """What is left to do: the steps' names, in order."""
    steps = []
    if facts["updatesfile"] != "yes" or facts["timers"]:
        steps.append("updates")
    if not why_snapd_stays(facts) and (snapd_there(facts) or facts["keptout"] != "yes"):
        steps.append("snapd")
    if facts["upgrades"]:
        steps.append("upgrade")
    if missing(facts):
        steps.append("packages")
    if ufw_wanted(facts):
        steps.append("ufw")
    return steps


def missing(facts):
    """The packages asked for that are not installed."""
    return [name for name, there in facts["wanted"] if not there]


def counted(number, thing):
    return f"{number} {thing}" if number == 1 else f"{number} {thing}s"


def would_lines(facts, steps, folder=None):
    """The dry run's lines, one a step. With a folder of packages on the server, the upgrade and the packages come from it alone."""
    alone = f" (from {folder} on the server alone)"
    lines = []
    if "updates" in steps:
        timers = f", and {counted(len(facts['timers']), 'timer')}: {', '.join(facts['timers'])}" if facts["timers"] else ""
        lines.append(f"would turn automatic updates off: our file {UPDATES_FILE}{timers}")
    if "snapd" in steps:
        lines.append(f"would remove snapd and keep it out (our file {SNAPD_FILE}): no snap needs it")
    if "upgrade" in steps:
        lines.append(f"would upgrade {counted(facts['upgrades'], 'package')}"
                     + (alone if folder else " (by the package lists as last fetched; it fetches them first)"))
    if "packages" in steps:
        lines.append(f"would install {counted(len(missing(facts)), 'package')}: {', '.join(missing(facts))}{alone if folder else ''}")
    if "ufw" in steps:
        line = f"would turn the firewall on: ssh in from {home_network(facts)} only, all other connections in denied"
        if facts.get("ufwpkg", "")[1:2] != "i":
            line += " (ufw is installed first)"
        lines.append(line)
    return lines


def question(name, facts, steps):
    """The dialog's words."""
    parts = []
    if "updates" in steps:
        parts.append("turns automatic updates off")
    if "snapd" in steps:
        parts.append("removes snapd")
    if "upgrade" in steps:
        parts.append(f"upgrades {counted(facts['upgrades'], 'package')}")
    if "packages" in steps:
        parts.append(f"installs {', '.join(missing(facts))}")
    if "ufw" in steps:
        parts.append(f"turns the firewall on, ssh allowed from {home_network(facts)}")
    said = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
    return f"Set up {name} for use? It {said}. It does not reboot."


def change_script(facts, steps, from_folder=False):
    """The change, as one shell script; its arguments are the packages to install. Each step says when it is done. With from_folder its first
    argument is a folder of packages on the server, which is then apt's only source: the package lists are not fetched from the network."""
    parts = [START, "packages=$1; shift\n"] if from_folder else [START]
    if "updates" in steps:
        parts.append(UPDATES_OFF)
        if facts["timers"]:
            parts.append(f"systemctl disable --now {' '.join(facts['timers'])} >/dev/null 2>&1\n")
        parts.append("echo '@@did@@ updates'\n")
    if "upgrade" in steps or "packages" in steps or ("ufw" in steps and facts.get("ufwpkg", "")[1:2] != "i"):
        parts += [FROM_FOLDER if from_folder else FETCH, "echo '@@did@@ fetch'\n"]
    if "snapd" in steps:
        parts += [SNAPD_OUT, "echo '@@did@@ snapd'\n"]
    if "upgrade" in steps:
        parts += ["apt-get full-upgrade -y $apt >/dev/null\n", "echo '@@did@@ upgrade'\n"]
    if "packages" in steps:
        parts += ['apt-get install -y "$@" $apt >/dev/null\n', "echo '@@did@@ packages'\n"]
    if "ufw" in steps:
        if facts.get("ufwpkg", "")[1:2] != "i":
            parts.append("apt-get install -y ufw $apt >/dev/null\n")
        parts.append("ufw default deny incoming >/dev/null\n")
        parts.append("ufw default allow outgoing >/dev/null\n")
        parts.append(f"ufw allow from {home_network(facts)} to any port 22 proto tcp >/dev/null\n")
        parts.append("ufw --force enable >/dev/null\n")
        parts.append("echo '@@did@@ ufw'\n")
    return "".join(parts)


def steps_in_script(steps, facts):
    """The steps as the change runs them, the fetch among them."""
    need_fetch = ("upgrade" in steps or "packages" in steps
                  or ("ufw" in steps and facts.get("ufwpkg", "")[1:2] != "i"))
    order = [step for step in ("updates", "fetch", "snapd", "upgrade", "packages", "ufw")
             if step in steps or (step == "fetch" and need_fetch)]
    return order


def wrong_after(facts):
    """What is not as asked after the change, in words."""
    wrong = []
    if facts["updatesfile"] != "yes":
        wrong.append(f"our file {UPDATES_FILE} is not there")
    wrong += [f"the timer {timer} is still on" for timer in facts["timers"]]
    if not why_snapd_stays(facts):
        if snapd_there(facts):
            wrong.append("snapd is still there")
        elif facts["keptout"] != "yes":
            wrong.append(f"our file {SNAPD_FILE} is not there")
    wrong += [f"{name} is not installed" for name in missing(facts)]
    if ufw_wanted(facts):
        wrong.append("the firewall is not on")
    return wrong


def summary(facts):
    parts = ["upgraded", "automatic updates off", "snapd left" if why_snapd_stays(facts) else "snapd kept out"]
    if facts["wanted"]:
        parts.append(f"{counted(len(facts['wanted']), 'package')} installed")
    if facts.get("ufw") == "Status: active":
        parts.append("firewall on")
    return ", ".join(parts)


class _Run(serverplace.Place):
    """One run against one server: its calls and its lines."""

    def __init__(self, settings, server, name, packages, folder=None):
        super().__init__(name, settings, server)
        self.packages, self.folder = packages, folder

    def read(self):
        """The facts and 0, or None and the exit code, said."""
        code, out, err = self.ask(READ, self.packages, TIME_LIMIT, keep_ssh_client=True)
        if code is None:
            print(f"server-setup: {self.name} did not answer within {TIME_LIMIT} seconds: nothing was read.", file=sys.stderr)
            return None, 203
        if code == 255:
            print(f"server-setup: {self.name} is not answering over ssh: it may be stopped, starting, or unreachable from here; nothing "
                  "was read.", file=sys.stderr)
            return None, 203
        if serverplace.refused_under_layer(self.name, "first-boot", out):
            return None, 244
        facts, left = read_facts(out), serverunwhole.read(out)
        if code != 0 and left["unwhole"]:
            return None, self.not_whole(left, serverunwhole.refused_by_apt(err, "first-boot"))
        if code != 0 or facts is None:
            return None, self.fail(f"first-boot: the read failed on the server (exit {code}): {serverplace.last_line(err)}; nothing was changed", FAILED)
        return facts, 0

    def not_whole(self, facts, begins=""):
        """Say that packages there are not set up whole, and the way on; the exit code. apt may name no change beside them: "nothing to do" would send the machine into a restart that it does not come back from."""
        return self.fail(f"first-boot: {serverunwhole.words_for('first-boot', facts, begins, self.folder)}", FAILED)

    def notes(self, facts):
        why = why_snapd_stays(facts)
        if why and snapd_there(facts):
            self.say(f"first-boot: note: snapd is left, since {why}")
        why_ufw = why_ufw_stays(facts)
        if why_ufw and facts.get("ufw") != "Status: active":
            self.say(f"first-boot: note: the firewall is left off, since {why_ufw}")
        if facts["reboot"] == "yes":
            self.say("first-boot: note: a reboot is wanted")

    def change(self, facts, steps):
        """Run the change; 0, or the exit code, said."""
        words = [self.folder, *self.packages] if self.folder else self.packages
        code, out, err = self.ask(change_script(facts, steps, bool(self.folder)), words, CHANGE_TIME_LIMIT)
        if code is None or code == 255:
            return self.fail("first-boot: the server stopped answering during the change: it may still be going on; run first-boot "
                             "--dry-run in a few minutes", 203)
        if code == 0:
            return 0
        did = re.findall(r"^@@did@@ ([a-z]+)$", out, re.MULTILINE)
        failed = next((step for step in steps_in_script(steps, facts) if step not in did), steps[-1])
        what = FETCH_FROM_FOLDER if failed == "fetch" and self.folder else STEPS[failed]
        return self.fail(f"first-boot: {what} failed on the server (exit {code}): {serverplace.last_line(err)}; done before it: "
                         f"{', '.join(did) or 'nothing'}; run first-boot again to go on", 232)


def ask_ok(words):
    """Ask the OK in a dialog on the Mac: (approved, why not)."""
    argv = ["osascript"]
    for line in serverdriver.DIALOG:
        argv += ["-e", line]
    try:
        done = subprocess.run([*argv, "--", words, "Set up"], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    except OSError as error:
        return False, f"the dialog could not be shown ({error})"
    if done.returncode == 0 and done.stdout.strip() == "button returned:Set up, gave up:false":
        return True, ""
    if done.returncode == 0 and "gave up:true" in done.stdout:
        return False, "nobody answered the dialog in 5 minutes"
    if "(-128)" in done.stderr:
        return False, "the dialog was cancelled"
    return False, f"the dialog could not be shown ({serverplace.last_line(done.stderr)})"


def _look_at_folder(run, facts):
    """Look at the folder of packages on the server for what would be installed; 0, the facts then holding the folder's count of upgrades."""
    names = missing(facts) + (["ufw"] if ufw_wanted(facts) and facts.get("ufwpkg", "")[1:2] != "i" else [])
    code, found = serverfromfolder.look(run, "first-boot", run.folder, names, 232)
    if code == 0:
        facts["upgrades"] = found["upgrades"]
    return code


def first_boot(settings, server, name, packages=(), dry_run=False, folder=None):
    """Make the fresh server ready; the exit code. With folder (a folder of packages on the server), the upgrade, the packages and ufw come
    from it alone."""
    for package in packages:
        if not PACKAGE.fullmatch(package):
            print(f"server-setup: --package: '{package}' is not a package name", file=sys.stderr)
            return 2
    if folder is not None and serverfromfolder.wrong_folder(folder):
        print(f"server-setup: {serverfromfolder.wrong_folder(folder)}", file=sys.stderr)
        return 2
    run = _Run(settings, server, name, list(packages), folder)
    facts, code = run.read()
    if facts is None:
        return code
    if facts["hold"] == "yes":
        return run.fail("first-boot: the hold is on, so this is no longer a first boot: use server-setup update; nothing was changed", 231)
    if facts["unwhole"]:
        return run.not_whole(facts)
    run.say(f"first-boot: {facts['release']}")
    if folder:
        code = _look_at_folder(run, facts)
        if code != 0:
            return code
    steps = plan(facts)
    run.notes(facts)
    if not steps:
        run.say(f"first-boot: nothing to do: {summary(facts)}")
        return 0
    stop, unknown = serverwork.stop_coming(settings, server)
    if stop:
        return run.fail(f"first-boot: {stop}; nothing was changed", serverwork.GOES_DOWN)
    if unknown:
        run.say(f"first-boot: note: {serverwork.NOT_TOLD.format('the server', unknown)}")
    if dry_run:
        for line in would_lines(facts, steps, folder):
            run.say(f"first-boot: {line}")
        run.say("--dry-run: nothing was changed")
        return 0
    approved, why = ask_ok(question(name, facts, steps))
    if not approved:
        return run.fail(f"first-boot: not approved ({why}): nothing was changed", 233)
    return run.change(facts, steps) or _look_again(run)


def _look_again(run):
    """Read the server after the change and say how it is left; the exit code."""
    try:
        facts, code = run.read()
    except servers.SshNotStarted as failed:
        return run.fail(f"first-boot: the change was made, but {failed}, so it could not be read again; run first-boot --dry-run to see how the "
                        "server is left", 203)
    if facts is None:
        return code
    if facts["unwhole"]:
        return run.not_whole(facts, "the change was made, but")
    wrong = wrong_after(facts)
    if wrong:
        return run.fail(f"first-boot: not as asked afterwards: {'; '.join(wrong)}", 232)
    run.notes(facts)
    if facts["upgrades"] and not run.folder:          # with a folder, the server's own lists were not fetched: they say nothing of now
        run.say(f"first-boot: note: {counted(facts['upgrades'], 'upgrade')} are still offered: run first-boot again, or leave them")
    run.say(f"first-boot: done: {summary(facts)}")
    return 0
