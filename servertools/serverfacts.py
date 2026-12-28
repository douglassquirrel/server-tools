"""server-setup's facts: the commands of its read-only phase (inspect, check, baseline), the reading of check's answer
and the judging of it, pure functions with no call to the server. serversetup.py sends the commands and says the
judgement. PLAN.md, "server-setup", "Phase 1, read only", says what they do.
"""
import calendar
import time

from servertools import serverunwhole

PACKAGES = "dpkg-query -W -f='${Package} ${db:Status-Abbrev}\\n' '*nvidia*' 2>/dev/null"
COMMANDS = {
    "inspect": ("echo '== system'; . /etc/os-release; echo \"$PRETTY_NAME\"; uname -r; "
                "echo '== drives'; lsblk -o NAME,SIZE,MODEL,TYPE,FSTYPE,MOUNTPOINT; "
                "echo '== card'; lspci -nn | grep -i nvidia || echo 'no NVIDIA device seen'; "
                "echo '== memory'; free -g; echo '== processor'; lscpu | grep -E 'Model name|^CPU\\(s\\)'; "
                "echo '== held'; apt-mark showhold; "
                "echo '== reboot'; cat /var/run/reboot-required.pkgs 2>/dev/null || echo none; "
                "echo '== space'; df -h / /data 2>/dev/null; echo @@end@@"),
    "check": ("echo \"@@smi@@ $(nvidia-smi --query-gpu=name,memory.total,driver_version,power.limit "
              "--format=csv,noheader >/dev/null 2>&1; echo $?)\"; "
              "nvidia-smi --query-gpu=name,memory.total,driver_version,power.limit --format=csv,noheader 2>&1; "
              "echo @@licence@@; modinfo -F license nvidia 2>/dev/null; "
              f"echo @@packages@@; {PACKAGES}; "
              "echo @@kernel@@; k=$(readlink /boot/vmlinuz | sed 's/^vmlinuz-//'); echo \"$k\"; "
              "echo \"$(modinfo -k \"$k\" -F version nvidia 2>/dev/null | head -1)\"; "
              "echo \"$(grep -o '[0-9]\\+\\.[0-9]\\+\\.[0-9]\\+' /proc/driver/nvidia/version 2>/dev/null | head -1)\"; "
              "echo @@reboot@@; cat /var/run/reboot-required.pkgs 2>/dev/null; "
              + serverunwhole.READ +
              "echo @@window@@; cat /etc/server-tools/network-window 2>/dev/null; echo @@end@@"),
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
                 "echo 'not on AWS'; fi; echo @@end@@"),
}


END = "@@end@@"                          # the last line of a whole answer
NEEDED = {                               # the parts of each answer that are never empty on a server that could be read, in the answer's order
    "inspect": ("system", "drives", "memory", "processor"),
    "check": ("kernel",),
    "baseline": ("system", "kernel", "processor", "memory", "drives"),
}


def _nothing_under(names):
    """The words for the parts with nothing under them; None when there is none."""
    if not names:
        return None
    if len(names) == 1:
        return f"it says nothing under {names[0]}"
    if len(names) == 2:
        return f"it says nothing under {names[0]} and {names[1]}"
    return f"it says nothing under {', '.join(names[:-1])} and {names[-1]}"


def whole_answer(verb, text):
    """What the server answered, unchanged up to its end mark, and why it is not whole; None when it is."""
    lines = text.splitlines()
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines or lines[-1].strip() != END:
        return "", "its answer is cut short"
    answer_lines = lines[:-1]
    answer = "".join(line + "\n" for line in answer_lines)
    prefix = "@@" if verb == "check" else "== "
    parts = {}
    current = None
    for line in answer_lines:
        if line.startswith(prefix):
            if verb == "check":
                name = line[2:].split("@@")[0]
            else:
                name = line[len("== "):].strip()
            current = name
            parts[current] = []
        elif current is not None:
            parts[current].append(line)
    empty = []
    for name in NEEDED[verb]:
        content = parts.get(name, [])
        if not any(item.strip() for item in content):
            empty.append(name)
    why = _nothing_under(empty)
    return answer, why


def split_answer_parts(text):
    """Split the answer into its parts by the marks."""
    parts = {"smi_code": "", "smi": [], "licence": [], "packages": [], "kernel": [], "reboot": [], "window": []}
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
        if line.startswith("@@window@@"):
            current = "window"
            continue
        if line.startswith("@@unwhole@@"):          # serverunwhole's
            current = None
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
    window_dict = {}
    for line in parts["window"]:
        s = line.strip()
        if "=" in s:
            k, v = s.split("=", 1)
            window_dict[k] = v
    return {
        "smi_code": code,
        "smi": "\n".join(parts["smi"]).strip(),
        "licence": "\n".join(parts["licence"]).strip(),
        "packages": pkgs,
        "kernel": kernel,
        "reboot": reboots,
        "window": window_dict
    }


def read_check(text):
    """Read the check command's answer into a dict of facts."""
    return {**build_facts(split_answer_parts(text)), **serverunwhole.read(text)}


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


def check_whole(facts):
    """A failure where packages are not set up whole; nothing where they are."""
    return ("FAIL", serverunwhole.words_for("check", facts)) if facts["unwhole"] else None


def check_reboot(reboot):
    """Check if a reboot is needed."""
    if reboot:
        return ("note", f"a reboot is wanted, for {', '.join(reboot)}")
    return None


def check_window(window, now):
    """The set-up window: a note while it is open, a failure past its limit; nothing if none is open."""
    if not window or "closed" in window:
        return None
    limit_str = window.get("limit")
    try:
        limit_time = calendar.timegm(time.strptime(limit_str, "%Y-%m-%dT%H:%M:%SZ"))
    except (ValueError, TypeError):
        return ("FAIL", "the set-up window's record has no limit that can be read")
    if limit_time < now:
        return ("FAIL", f"the set-up window passed its limit at {limit_str}: close the network with network off")
    opened = window.get("opened", "")
    return ("note", f"the set-up window is open since {opened}, to be closed by {limit_str}")


def judge(facts, card=None, now=None):
    """Judge the facts, returning a list of (kind, words)."""
    if now is None:
        now = time.time()
    res, name, ok = check_card_answers(facts)
    results = [res]
    for fn, args in [(check_card_name, (card, name, ok)), (check_licence, (facts["licence"],)),
                     (check_packages, (facts["packages"],)), (check_next_kernel, (facts["kernel"],)),
                     (check_whole, (facts,)), (check_reboot, (facts["reboot"],)), (check_window, (facts["window"], now))]:
        out = fn(*args)
        if out:
            results.append(out)
    return results
