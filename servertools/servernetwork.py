"""What server-setup network reads and how it judges it: each link, radio and route of a machine, what is kept closed at its next start, and
the record of its set-up window. Reads only. PLAN.md, "server-setup network"."""
import re
import time

from servertools.serverreport import Check

MODULES_FILE = "/etc/modprobe.d/server-tools-no-radio.conf"
LINKS_FILE = "/etc/systemd/network/00-server-tools-off.network"
IMAGE_FILE = "/etc/dracut.conf.d/90-server-tools-off.conf"    # puts LINKS_FILE in the boot image, where dracut makes it
WINDOW_FILE = "/etc/server-tools/network-window"
IMAGE_MARK = "/etc/server-tools/boot-image"                    # what is in the boot image: IMAGE_CLOSED once it holds LINKS_FILE; IMAGE_IN_WORK from before it is touched; no mark once it is free of it again
IMAGE_CLOSED, IMAGE_IN_WORK = "closed", "being made"
# A test for sh: the boot image was being made anew, by off or by reopen, when that failed or was cut off, so it may be half written. $root: the folder that the machine's files are under; not set for the machine itself.
IF_IMAGE_IN_WORK = f"""[ -e "${{root:-}}{IMAGE_MARK}" ] && {{ [ ! -e "${{root:-}}{IMAGE_FILE}" ] || [ "$(cat "${{root:-}}{IMAGE_MARK}" 2>/dev/null)" != "{IMAGE_CLOSED}" ]; }}"""
# NetworkManager, where there is one, brings links up whatever LINKS_FILE says, which is systemd-networkd's. It keeps in MANAGER_STATE, for its next start, whether its networking is on; MANAGER_UNIT is there where it starts with the machine.
MANAGER_UNIT = "/etc/systemd/system/multi-user.target.wants/NetworkManager.service"
MANAGER_STATE = "/var/lib/NetworkManager/NetworkManager.state"
MANAGER_WILL_START = "enabled, not running"
# Kept from loading on any machine, besides the drivers found on this one.
RADIO_MODULES = ("bluetooth", "btusb", "cfg80211")

# Its argument is the folder the machine's files are under: empty for the machine itself.
READ = f"""\
root=$1
module() {{ m=$(readlink -f "$1/device/driver/module" 2>/dev/null); echo "${{m##*/}}"; }}
echo @@links@@
for l in "$root"/sys/class/net/*; do
  n=${{l##*/}}
  if [ "$n" = lo ] || [ ! -e "$l/flags" ]; then continue; fi
  if [ -e "$l/wireless" ] || [ -e "$l/phy80211" ]; then k=wifi; else k=wired; fi
  echo "$n $(cat "$l/flags") $k $(module "$l")"
done
echo @@radios@@
for r in "$root"/sys/class/rfkill/*; do
  if [ -e "$r/soft" ]; then echo "$(cat "$r/soft") $(cat "$r/hard") $(cat "$r/type") $(cat "$r/name")"; fi
done
echo @@bluetooth@@
for b in "$root"/sys/class/bluetooth/hci*; do if [ -e "$b/device/driver/module" ]; then module "$b"; fi; done
echo @@loaded@@
cut -d' ' -f1 "$root/proc/modules" 2>/dev/null
echo @@kept@@
sed -n 's/^install \\([^ ]*\\) .*/\\1/p' "$root{MODULES_FILE}" 2>/dev/null
echo @@keptdown@@
if [ -e "$root{LINKS_FILE}" ]; then echo yes; fi
mark=$(cat "$root{IMAGE_MARK}" 2>/dev/null)
if [ -d "$root/etc/dracut.conf.d" ] && {{ [ ! -e "$root{IMAGE_FILE}" ] || [ "$mark" != "{IMAGE_CLOSED}" ]; }}; then echo "@@bootimage@@"; echo open; fi
if {IF_IMAGE_IN_WORK}; then echo "@@imageinwork@@"; echo yes; fi
echo @@manager@@
if command -v nmcli >/dev/null 2>&1; then
  if said=$(nmcli networking 2>/dev/null); then echo "$said"
  elif [ -e "$root{MANAGER_UNIT}" ]; then
    if grep -qix 'NetworkingEnabled=false' "$root{MANAGER_STATE}" 2>/dev/null; then echo disabled; else echo "{MANAGER_WILL_START}"; fi
  fi
fi
echo @@addresses@@
ip -o addr show scope global || exit 1
echo @@routes@@
ip route show default || exit 1
ip -6 route show default || exit 1
echo @@end@@
"""


def _sections(text):
    found, lines = {}, []
    for line in text.splitlines():
        mark = re.fullmatch(r"@@([a-z]+)@@", line)
        if mark:
            lines = found.setdefault(mark[1], [])
        elif line.strip():
            lines.append(line.strip())
    return found


def read_facts(text):
    """READ's answer as facts; None if it is cut short."""
    parts = _sections(text)
    if "end" not in parts:
        return None
    links = []
    for line in parts["links"]:
        name, flags, kind, *driver = line.split()
        links.append({"name": name, "up": bool(int(flags, 16) & 1), "wifi": kind == "wifi", "driver": driver[0] if driver else "",
                      "addresses": [row.split()[3] for row in parts["addresses"] if row.split()[1] == name]})
    radios = []
    for line in parts["radios"]:
        soft, hard, kind, name = line.split(None, 3)
        radios.append({"name": name, "type": kind, "blocked": soft == "1" or hard == "1", "soft": soft == "1"})
    drivers = {link["driver"] for link in links if link["wifi"] and link["driver"]} | set(parts["bluetooth"])
    return {"links": links, "radios": radios, "routes": parts["routes"], "modules": sorted({*RADIO_MODULES, *drivers}),
            "loaded": set(parts["loaded"]), "kept": set(parts["kept"]), "kept_down": bool(parts["keptdown"]),
            "image_open": bool(parts.get("bootimage")), "image_in_work": bool(parts.get("imageinwork")),
            "manager": (parts.get("manager") or [""])[0]}          # NetworkManager's networking: "enabled", "disabled", MANAGER_WILL_START, or "" where there is none that runs or will


def closed_checks(facts):
    """One check a link, a radio, and what else could open the machine again."""
    checks = []
    for link in facts["links"]:
        well = not link["up"] and not link["addresses"]
        found = f"{'up' if link['up'] else 'down'}, {' '.join(link['addresses']) or 'no address'}"
        checks.append(_check(f"the link {link['name']}", "down, no address", found, well))
    for radio in facts["radios"]:
        checks.append(_check(f"the radio {radio['name']} ({radio['type']})", "blocked", "blocked" if radio["blocked"] else "on",
                             radio["blocked"]))
    checks.append(_check("the default route", "none", "; ".join(facts["routes"]) or "none", not facts["routes"]))
    open_modules = [name for name in facts["modules"] if name not in facts["kept"]]
    still = ", still loaded until a reboot" if facts["loaded"].intersection(facts["modules"]) else ""
    found = f"not kept from loading: {', '.join(open_modules)}" if open_modules else f"kept from loading{still}"
    checks.append(_check("the Wi-Fi and Bluetooth modules", "kept from loading", found, not open_modules))
    if facts["manager"]:
        checks.append(_check("NetworkManager's networking", "off", "off" if facts["manager"] == "disabled" else "on", facts["manager"] == "disabled"))
    well = facts["kept_down"] and not facts["image_open"]
    found = "kept down" if well else "not kept down in the boot image" if facts["kept_down"] else "not kept down"
    checks.append(_check("the links at the next start", "kept down", found, well))
    return checks


def _check(looked, expected, found, well):
    return Check(looked, expected, found, "ok" if well else "not ok")


def stamp(moment):
    """A moment as the window's record has it: 2027-01-15T08:00:00Z."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(moment))


def says_closed(text):
    """Whether the window's record says that the network was closed."""
    return any(line.startswith("closed=") for line in text.splitlines())


def close_window(text, now):
    """The window's record, with its closing written; text is the record so far, empty if there is none."""
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith(("closed=", "reopened="))]
    return "".join(f"{line}\n" for line in [*lines, f"closed={stamp(now)}"])


def reopen_window(text, now):
    """The window's record, with its closing taken out and the reopening written; text is the record so far, empty if there is none."""
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith(("closed=", "reopened="))]
    return "".join(f"{line}\n" for line in [*lines, f"reopened={stamp(now)}"])


def open_checks(facts):
    """One check a link, a radio, the route, and what else could keep the machine closed: for a network that was reopened and has been restarted."""
    checks = []
    for link in facts["links"]:
        found = f"{'up' if link['up'] else 'down'}, {' '.join(link['addresses']) or 'no address'}"
        checks.append(_check(f"the link {link['name']}", "up, with an address", found, link["up"] and bool(link["addresses"])))
    for radio in facts["radios"]:
        checks.append(_check(f"the radio {radio['name']} ({radio['type']})", "on", "blocked" if radio["blocked"] else "on", not radio["blocked"]))
    checks.append(_check("the default route", "one", "; ".join(facts["routes"]) or "none", bool(facts["routes"])))
    checks.append(_check("the Wi-Fi and Bluetooth modules", "free to load", _kept_words(facts, "free to load"), not facts["kept"]))
    kept = _links_words(facts)
    checks.append(_check("the links at the next start", FREE_LINKS, kept, kept == FREE_LINKS))
    return checks


def reopened_checks(facts, image_there):
    """What network reopen itself changes, judged before the restart: the radios, what keeps the modules and the links down at the next start."""
    checks = [_check(f"the radio {radio['name']} ({radio['type']})", "not blocked",
                     "blocked" if radio["soft"] else "not blocked, but off by its own switch or in the BIOS" if radio["blocked"] else "not blocked",
                     not radio["soft"]) for radio in facts["radios"]]
    free = "free to load at the next start"
    checks.append(_check("the Wi-Fi and Bluetooth modules", free, _kept_words(facts, free), not facts["kept"]))
    kept = "kept down in the boot image" if image_there and not facts["kept_down"] else _links_words(facts)
    checks.append(_check("the links at the next start", FREE_LINKS, kept, kept == FREE_LINKS))
    return checks


FREE_LINKS = "free to come up"


def _links_words(facts):
    if facts["kept_down"]:
        return "kept down"
    return "perhaps kept down in the boot image, which was being made when a run was cut off" if facts.get("image_in_work") else FREE_LINKS


def _kept_words(facts, free):
    return f"kept from loading: {', '.join(sorted(facts['kept']))}" if facts["kept"] else free
