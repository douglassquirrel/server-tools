"""server-setup: take a server from bare to a checked, held, offline-ready model box, in phases, from the Mac.

Phase 1 only reads: `inspect` (the machine's facts), `check` (the card answers, its name, the open kernel module, every
NVIDIA package held) and `baseline` (the fuller record, written on the Mac). Each is one ssh call whose command changes
nothing on the server. PLAN.md, "server-setup", says what it does.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

from servertools import (
    serverdriver,
    serverhold,
    serverlog,
    serverlogchange,
    serveroffline,
    servers,
    serverupdate,
)

TIME_LIMIT = 120
OWN_CODES = {120: 200, 121: 201, 122: 202}
EXIT_CODES = """exit codes: server-setup's own:
  0    done (for check, every check passed)
  2    bad arguments
  200  the settings file missing or wrong, or several servers and --server names none
  201  the server not in the settings file or not in known_hosts
  202  its key cannot be read
  203  the server does not answer over ssh or not within the time limit
  204  check: a check failed
  205  baseline: the record cannot be written
  206  hold status: the hold is not complete
  207  hold on or off: the change failed, or left the hold not as asked
  208  hold: nothing to hold, or the kernel booted next cannot be read
  209  driver install: the hold is on (hold off first)
  210  driver install: no driver to choose, or the one named is not offered or not open
  211  driver: ubuntu-drivers is not on the server
  212  driver install or update: the card is in use
  213  driver install or update: not approved in the dialog
  214  driver install: the install failed, or did not take
  215  update: the upgrade failed (the hold put back)
  216  update: the next kernel's NVIDIA module is not the driver's (not rebooted, the hold put back)
  217  update: the server did not come back within 10 minutes of the reboot
  218  update: back, but not as expected
  219  log status: the command log is not complete
  220  log: the read failed on the server (sudo refused, say)
  221  log on or off: the change failed, or left the log not as asked
  222  log on: a new ssh call did not come through our wrapper (our ssh setting goes again by itself)
  223  log on: not approved in the dialog
""" + serveroffline.EXIT_CODES

PACKAGES = "dpkg-query -W -f='${Package} ${db:Status-Abbrev}\\n' '*nvidia*' 2>/dev/null"
COMMANDS = {
    "inspect": ("echo '== system'; . /etc/os-release; echo \"$PRETTY_NAME\"; uname -r; "
                "echo '== drives'; lsblk -o NAME,SIZE,MODEL,TYPE,FSTYPE,MOUNTPOINT; "
                "echo '== card'; lspci -nn | grep -i nvidia || echo 'no NVIDIA device seen'; "
                "echo '== memory'; free -g; echo '== processor'; lscpu | grep -E 'Model name|^CPU\\(s\\)'; "
                "echo '== held'; apt-mark showhold; "
                "echo '== reboot'; cat /var/run/reboot-required.pkgs 2>/dev/null || echo none; "
                "echo '== space'; df -h / /data 2>/dev/null"),
    "check": ("echo \"@@smi@@ $(nvidia-smi --query-gpu=name,memory.total,driver_version,power.limit "
              "--format=csv,noheader >/dev/null 2>&1; echo $?)\"; "
              "nvidia-smi --query-gpu=name,memory.total,driver_version,power.limit --format=csv,noheader 2>&1; "
              "echo @@licence@@; modinfo -F license nvidia 2>/dev/null; "
              f"echo @@packages@@; {PACKAGES}; "
              "echo @@kernel@@; k=$(readlink /boot/vmlinuz | sed 's/^vmlinuz-//'); echo \"$k\"; "
              "echo \"$(modinfo -k \"$k\" -F version nvidia 2>/dev/null | head -1)\"; "
              "echo \"$(grep -o '[0-9]\\+\\.[0-9]\\+\\.[0-9]\\+' /proc/driver/nvidia/version 2>/dev/null | head -1)\"; "
              "echo @@reboot@@; cat /var/run/reboot-required.pkgs 2>/dev/null; true"),
    "baseline": ("echo '== system'; cat /etc/os-release; echo '== kernel'; uname -a; echo '== card'; nvidia-smi 2>&1; "
                 "echo '== card, details'; nvidia-smi -q 2>&1 | head -40; "
                 "echo '== driver'; cat /proc/driver/nvidia/version 2>/dev/null; echo '== processor'; lscpu; "
                 "echo '== memory'; free -g; echo '== drives'; lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT; "
                 "df -h / /data 2>/dev/null; echo '== power limit'; "
                 "nvidia-smi --query-gpu=name,power.limit,power.max_limit,clocks.max.sm --format=csv 2>&1; "
                 "echo '== python'; python3 --version 2>&1; "
                 "echo '== cloud instance'; t=$(curl -s -m 3 -X PUT http://169.254.169.254/latest/api/token "
                 "-H 'X-aws-ec2-metadata-token-ttl-seconds: 60' 2>/dev/null); if [ -n \"$t\" ]; then for k in "
                 "instance-type placement/availability-zone ami-id; do echo \"$k: $(curl -s -m 3 -H "
                 "\"X-aws-ec2-metadata-token: $t\" http://169.254.169.254/latest/meta-data/$k)\"; done; else "
                 "echo 'not on AWS'; fi"),
}


class Refused(Exception):
    """A failure of server-setup's own: its message and exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


def add_verbs(subparsers):
    """Add the verbs' subparsers."""
    subparsers.add_parser("inspect", help="print the machine's facts", allow_abbrev=False)
    p_check = subparsers.add_parser("check", help="check the graphics card and driver", allow_abbrev=False)
    p_check.add_argument("--card", metavar="TEXT", help="the expected card name")
    p_base = subparsers.add_parser("baseline", help="record a baseline", allow_abbrev=False)
    p_base.add_argument("--out", metavar="FOLDER", required=True, help="where to write the record")
    p_hold = subparsers.add_parser("hold", help="hold the NVIDIA driver and its kernel, or let them go",
                                   allow_abbrev=False)
    p_hold.add_argument("action", choices=["status", "on", "off"])
    p_hold.add_argument("--dry-run", action="store_true", help="say what would change, and change nothing")
    p_driver = subparsers.add_parser("driver", help="list the NVIDIA drivers offered, or install one",
                                     allow_abbrev=False)
    p_driver.add_argument("action", choices=["list", "install"])
    p_driver.add_argument("--driver", metavar="NAME", help="the driver to install (default: see --help)")
    p_driver.add_argument("--dry-run", action="store_true", help="say what would be installed, and install nothing")
    p_update = subparsers.add_parser("update", help="update the server deliberately, and reboot it",
                                     allow_abbrev=False)
    p_update.add_argument("--dry-run", action="store_true", help="say what would change, and change nothing")
    p_log = subparsers.add_parser("log", help="keep a log on the server of what is run, or stop keeping it",
                                  allow_abbrev=False)
    p_log.add_argument("action", choices=["status", "on", "off"])
    p_log.add_argument("--dry-run", action="store_true", help="say what would change, and change nothing")

    serveroffline.add_verbs(subparsers)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="server-setup",
        usage="server-setup [--settings FILE] [--server NAME] inspect\n"
              "server-setup [--settings FILE] [--server NAME] check [--card TEXT]\n"
              "server-setup [--settings FILE] [--server NAME] baseline --out FOLDER\n"
              "server-setup [--settings FILE] [--server NAME] hold status\n"
              "server-setup [--settings FILE] [--server NAME] hold on|off [--dry-run]\n"
              "server-setup [--settings FILE] [--server NAME] driver list\n"
              "server-setup [--settings FILE] [--server NAME] driver install [--driver NAME] [--dry-run]\n"
              "server-setup [--settings FILE] [--server NAME] update [--dry-run]\n"
              "server-setup [--settings FILE] [--server NAME] log status|on|off [--dry-run]\n"
              + serveroffline.USAGE,
        description=("Set up a server from the Mac: inspect its facts, check its graphics card, record a baseline, "
                     "hold its driver and kernel, install the driver, update it all deliberately, keep a log there of "
                     "what is run, and, for offline tests, block its outgoing connections, watch the names it looks "
                     "up and record what it has."),
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("--settings", help="the settings file (default: SERVER_TOOLS_SETTINGS, "
                                           "else servers.conf here)")
    parser.add_argument("--server", metavar="NAME",
                        help="the server (default: the only one in the settings file)")
    subparsers = parser.add_subparsers(dest="verb", required=True)
    add_verbs(subparsers)
    return parser


def choose_server(settings, name, path):
    """The server's name: the one given, or the only one in the settings file."""
    if name:
        return name
    names = sorted(settings["servers"])
    if len(names) == 1:
        return names[0]
    raise Refused("server-setup: the settings file has more than one server: name one with "
                  f"--server ({', '.join(names)})" if names else
                  f"server-setup: {path} names no server", 200)


def get_server(args):
    """The settings and the server, checked as after-job checks them (L1); no connection yet."""
    path = servers.settings_path(args.settings)
    try:
        settings = servers.read_settings(path, "server-setup")
        name = choose_server(settings, args.server, path)
        server = servers.check_server(settings, name, "server-setup")
    except servers.ServerError as error:
        raise Refused(error.message, OWN_CODES[error.code]) from None
    return settings, name, server


def run_ssh(settings, server, verb, name):
    """Ask the server over ssh. Returns stdout text, or raises Refused."""
    argv = servers.ssh_argv(settings, server, COMMANDS[verb])
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True,
                              timeout=TIME_LIMIT, text=True, check=False)
    except subprocess.TimeoutExpired:
        raise Refused(f"server-setup: {name} did not answer within {TIME_LIMIT:g} seconds: nothing was read.", 203)
    if done.returncode == 255:
        raise Refused(f"server-setup: {name} is not answering over ssh: it may be stopped, starting, or unreachable "
                      "from here; nothing was read.", 203)
    return done.stdout


def split_answer_parts(text):
    """Split the answer into its five parts by the marks."""
    parts = {"smi_code": "", "smi": [], "licence": [], "packages": [], "kernel": [], "reboot": []}
    current = None
    for line in text.splitlines():
        if line.startswith("@@smi@@"):
            current = "smi"
            parts["smi_code"] = line[len("@@smi@@"):].strip()
            continue
        if line.startswith("@@licence@@"):
            current = "licence"
            continue
        if line.startswith("@@packages@@"):
            current = "packages"
            continue
        if line.startswith("@@kernel@@"):
            current = "kernel"
            continue
        if line.startswith("@@reboot@@"):
            current = "reboot"
            continue
        if current:
            parts[current].append(line)
    return parts


def build_facts(parts):
    """Build the facts dict from the split parts."""
    try:
        code = int(parts["smi_code"])
    except ValueError:
        code = 0
    pkgs = []
    for line in parts["packages"]:
        words = line.split()
        if len(words) >= 2:
            pkgs.append((words[0], words[1]))
    reboots = []
    seen = set()
    for line in parts["reboot"]:
        s = line.strip()
        if s and s not in seen:
            reboots.append(s)
            seen.add(s)
    kernel_lines = [l.strip() for l in parts["kernel"]]
    while len(kernel_lines) < 3:
        kernel_lines.append("")
    kernel = {"next": kernel_lines[0], "module": kernel_lines[1], "running": kernel_lines[2]}
    return {
        "smi_code": code,
        "smi": "\n".join(parts["smi"]).strip(),
        "licence": "\n".join(parts["licence"]).strip(),
        "packages": pkgs,
        "kernel": kernel,
        "reboot": reboots
    }


def read_check(text):
    """Read the check command's answer into a dict of facts."""
    return build_facts(split_answer_parts(text))


def check_card_answers(facts):
    """Check if the card answers; returns (result, name, ok)."""
    smi_code = facts["smi_code"]
    smi = facts["smi"]
    if smi_code == 0 and smi and "No devices were found" not in smi:
        first_line = smi.splitlines()[0] if smi else ""
        fields = [f.strip() for f in first_line.split(",")]
        if len(fields) >= 3:
            name, mem, drv = fields[0], fields[1], fields[2]
            return (("ok", f"the card answers: {name}, {mem}, driver {drv}"), name, True)
        return (("FAIL", f"the card does not answer: {first_line} (nvidia-smi exit {smi_code})"), "", False)
    first_line = smi.splitlines()[0] if smi else "nvidia-smi said nothing"
    return (("FAIL", f"the card does not answer: {first_line} (nvidia-smi exit {smi_code})"), "", False)


def check_card_name(card, card_name, card_ok):
    """Check the card name if given."""
    if not card:
        return None
    if card_ok:
        if card in card_name:
            return ("ok", f"the card's name has {card}")
        return ("FAIL", f"the card's name is {card_name}, without {card}")
    return ("FAIL", "the card's name cannot be read, as the card does not answer")


def check_licence(licence):
    """Check the kernel module licence."""
    if licence == "Dual MIT/GPL":
        return ("ok", "the open kernel module (Dual MIT/GPL)")
    if licence:
        return ("FAIL", f"not the open kernel module: its licence is {licence}")
    return ("FAIL", "not the open kernel module: its licence cannot be read")


def check_packages(packages):
    """Check NVIDIA packages hold state."""
    installed = [(n, s) for n, s in packages if len(s) > 1 and s[1] == 'i']
    if not installed:
        return ("FAIL", "no NVIDIA package is installed")
    unheld = [n for n, s in installed if s[0] != 'h']
    if unheld:
        count = len(unheld)
        word = "package" if count == 1 else "packages"
        verb = "is" if count == 1 else "are"
        return ("FAIL", f"{count} installed NVIDIA {word} {verb} not held: {', '.join(unheld)}")
    return ("ok", f"all {len(installed)} installed NVIDIA packages are held")


def check_next_kernel(kernel):
    next_k = kernel["next"]
    module = kernel["module"]
    running = kernel["running"]
    if not next_k:
        return ("FAIL", "the kernel the server boots next cannot be read")
    if not module:
        return ("FAIL", (f"the next kernel, {next_k}, has no NVIDIA module: a reboot would leave the card without its "
                        "driver"))
    if not running:
        return ("FAIL", (f"the next kernel, {next_k}, has the NVIDIA module {module}, but the running driver's version "
                        "cannot be read"))
    if module != running:
        return ("FAIL", (f"the next kernel, {next_k}, has the NVIDIA module {module}, not {running} as running: a "
                        "reboot would leave the card without its driver"))
    return ("ok", f"the next kernel, {next_k}, has the NVIDIA module {module}, as running")


def check_reboot(reboot):
    """Check if a reboot is needed."""
    if reboot:
        return ("note", f"a reboot is wanted, for {', '.join(reboot)}")
    return None


def judge(facts, card=None):
    """Judge the facts, returning a list of (kind, words)."""
    res, name, ok = check_card_answers(facts)
    results = [res]
    for fn, args in [(check_card_name, (card, name, ok)), (check_licence, (facts["licence"],)),
                     (check_packages, (facts["packages"],)), (check_next_kernel, (facts["kernel"],)),
                     (check_reboot, (facts["reboot"],))]:
        out = fn(*args)
        if out:
            results.append(out)
    return results


def do_inspect(settings, server, name):
    """Print the server's answer."""
    output = run_ssh(settings, server, "inspect", name)
    sys.stdout.write(output)
    return 0


def do_check(settings, server, name, card):
    """Check the server's state."""
    output = run_ssh(settings, server, "check", name)
    facts = read_check(output)
    judged = judge(facts, card)
    
    passed = 0
    total = 0
    for kind, words in judged:
        print(f"server-setup: {name}: {kind}: {words}")
        if kind != "note":
            total += 1
            if kind == "ok":
                passed += 1
                
    if passed == total:
        print(f"server-setup: {name}: check passed ({passed} of {total})")
        return 0
    else:
        print(f"server-setup: {name}: check failed ({passed} of {total} passed)")
        return 204


def do_baseline(settings, server, name, out_folder, now):
    """Write the baseline record."""
    folder = Path(out_folder)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise Refused(f"server-setup: {folder} cannot be made: {e.strerror}", 205)
        
    stamp = time.strftime("%Y-%m-%dT%H%MZ", time.gmtime(now()))
    filename = f"baseline-{name}-{stamp}.txt"
    path = folder / filename
    
    if path.exists():
        raise Refused(f"server-setup: {path} is there already: nothing was written over.", 205)
        
    output = run_ssh(settings, server, "baseline", name)
    
    try:
        with open(path, "x", encoding="utf-8") as f:
            f.write(output)
    except FileExistsError:
        raise Refused(f"server-setup: {path} is there already: nothing was written over.", 205)
    except OSError as e:
        raise Refused(f"server-setup: {path} cannot be written: {e.strerror}", 205)
        
    lines_count = len(output.splitlines())
    print(f"server-setup: {name}: baseline written to {path} ({lines_count} lines)")
    return 0


def do_hold(settings, server, name, action, dry_run):
    """Run hold on the server."""
    return serverhold.hold(settings, server, name, action, dry_run)


def do_driver(settings, server, name, action, driver_name, dry_run):
    """Run driver on the server."""
    return serverdriver.driver(settings, server, name, action, driver_name, dry_run)


def do_update(settings, server, name, dry_run):
    """Run update on the server."""
    return serverupdate.update(settings, server, name, dry_run)


def do_log(settings, server, name, action, dry_run):
    """Run log on the server."""
    if action == "status":
        return serverlog.status(settings, server, name)
    if action == "on":
        return serverlogchange.log_on(settings, server, name, dry_run)
    return serverlogchange.log_off(settings, server, name, dry_run)


def refuse_early(args):
    """Refuse bad arguments before checking the server. Returns 2 or None."""
    if args.verb == "hold" and args.action == "status" and args.dry_run:
        print("server-setup: --dry-run is for hold on and hold off", file=sys.stderr)
        return 2
    if args.verb == "driver" and args.action == "list" and (args.driver or args.dry_run):
        print("server-setup: --driver and --dry-run are for driver install", file=sys.stderr)
        return 2
    if args.verb == "log" and args.action == "status" and args.dry_run:
        print("server-setup: --dry-run is for log on and log off", file=sys.stderr)
        return 2
    return serveroffline.refuse_early(args)


def _run_other_verbs(args, settings, server, name, now):
    """Run the verbs other than the offline kit's."""
    if args.verb == "inspect":
        return do_inspect(settings, server, name)
    if args.verb == "check":
        return do_check(settings, server, name, args.card)
    if args.verb == "baseline":
        return do_baseline(settings, server, name, args.out, now)
    if args.verb == "hold":
        return do_hold(settings, server, name, args.action, args.dry_run)
    if args.verb == "driver":
        return do_driver(settings, server, name, args.action, args.driver, args.dry_run)
    if args.verb == "update":
        return do_update(settings, server, name, args.dry_run)
    if args.verb == "log":
        return do_log(settings, server, name, args.action, args.dry_run)


def run_command(args, now):
    """Run the chosen verb; returns the exit code."""
    early = refuse_early(args)
    if early is not None:
        return early
    try:
        settings, name, server = get_server(args)
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code
    try:
        if args.verb in serveroffline.VERBS:
            return serveroffline.run(args, settings, server, name)
        return _run_other_verbs(args, settings, server, name, now)
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code


def main(argv, now=None):
    """Run server-setup with these arguments; returns the exit code."""
    if now is None:
        now = time.time
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop:
        return 0 if stop.code == 0 else 2
    return run_command(args, now)
