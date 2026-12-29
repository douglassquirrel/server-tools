"""Packages that dpkg has not set up whole: what an upgrade or an install that failed or was cut off leaves, a new kernel without its boot image say. One question and one way on, for whatever installs on a server or says that nothing is to be installed (PLAN.md,
Settled 347); and whether a restart is safe, for whatever says "restart now" (Settled 363)."""
import re

from servertools import serverplace
from servertools.serverreport import Check

NAMED = 5          # packages that a line names, before it counts them
CAUSES = 4         # lines of dpkg's that a failure names
NO_RECORD = "dpkg's record cannot be read"
# Each package that is neither installed nor taken away, or must be installed again. apt simulates with these packages there and may name no change.
READ = (f"echo @@unwhole@@; all=$(dpkg-query -W -f='${{db:Status-Abbrev}} ${{Package}}\\n' 2>/dev/null) || all=\"?? {NO_RECORD}\"; "
        "printf '%s\\n' \"$all\" | grep -v '^.[icn]  '; ")
# The kernel booted next ($k), its NVIDIA module's version, and that of the driver installed.
NEXT_READ = ("k=$(readlink /boot/vmlinuz 2>/dev/null | sed 's|.*vmlinuz-||'); "
             "echo \"@@nextmodule@@ $(modinfo -k \"$k\" -F version nvidia 2>/dev/null | head -1)\"; "
             "echo \"@@driverversion@@ $(dpkg-query -W -f='${db:Status-Abbrev} ${Version}\\n' 'nvidia-headless-no-dkms-*' "
             "'nvidia-driver-*' 2>/dev/null | grep '^.i' | head -1 | sed 's/^[^ ]* *//; s/-.*//')\"; ")
RESTART_READ = READ + NEXT_READ + 'echo "@@nextkernel@@ $k"\n'
OF_BOTH = "an upgrade or an install"


def read(text):
    """What READ said among the rest of an answer: the packages ("unwhole"), and those of them that dpkg cannot set up as they are ("anew")."""
    found, ours = {"unwhole": [], "anew": []}, False
    for line in text.splitlines():
        if line.startswith("@@"):
            ours = line.startswith("@@unwhole@@")
        elif ours and " " in line:
            package = line.partition(" ")[2].strip()
            found["unwhole"].append(package)
            if line[1] == "H" or line[2] == "R":          # half installed, or marked to be installed again: dpkg --configure passes them over
                found["anew"].append(package)
    return found


def not_whole(names, after="an upgrade"):
    """That these packages are not set up whole, and what that comes from, in words. after: what was made before; "" where it was this one."""
    more = f" and {len(names) - NAMED} more" if len(names) > NAMED else ""
    why = f": {after} before this one failed or was cut off" if after else ""
    return f"{len(names)} {'package is' if len(names) == 1 else 'packages are'} not set up whole ({', '.join(names[:NAMED])}{more}){why}"


def refused_by_apt(err, what="an update"):
    """How `words` begins where apt itself refuses. Its own advice is not given: it fetches from the network."""
    return f"apt cannot say what {what} would change ({serverplace.last_line(err)}), and"


def cause(said):
    """Why an upgrade failed, from all that apt and dpkg said: a full disk, dpkg's own lines on the package, and the last line, which alone says only that dpkg failed."""
    lines = [line.strip() for line in said.splitlines() if line.strip()]
    found = []
    for number, line in enumerate(lines):
        if line.startswith("dpkg: error"):
            line = " ".join(lines[number:number + 2])
        elif "No space left on device" not in line:
            continue
        if line not in found:
            found.append(line)
    last = serverplace.last_line(said)
    return "; ".join([*found[:CAUSES], *([] if any(last in line for line in found[:CAUSES]) else [last])])


def way_on(facts, folder=None):
    """What is typed to have them set up whole. folder: where packages are to come from, on a machine that may have no network.
    dpkg refuses a package for ever while one that it needs is not there, as after an upgrade cut off while it unpacked. Where that one is nowhere to be had, apt's way out is to remove the package that needs it."""
    how = f" from {folder} (sudo dpkg -i its .deb there)" if folder else " (sudo apt-get install --reinstall)"
    anew = f"first install {', '.join(facts['anew'])} anew{how}, then " if facts["anew"] else ""
    missing = f"sudo dpkg -i its .deb from {folder}" if folder else "sudo apt-get -f install, and answer n if it would remove the NVIDIA driver or a kernel"
    return f"{anew}sudo dpkg --configure -a (if it says that a package is missing: {missing}, then the same again)"


def words(facts, begins="nothing to update, but", folder=None, again="run this update again", after="an upgrade"):
    """What is said where packages are not set up whole and no update can be made, with the way on."""
    return f"{begins} {not_whole(facts['unwhole'], after)}. Do not restart this machine: {way_on(facts, folder)}, then {again}".lstrip()


def words_for(verb, facts, begins="", folder=None):
    """The same for the other verbs that install, or say that a restart may come: they do not know what left the packages so."""
    return words(facts, begins, folder, f"run {verb} again", OF_BOTH)


# Whether a restart is safe

def read_restart(text):
    """RESTART_READ's answer as facts, from the rest of an answer too."""
    said = dict(re.findall(r"^@@(nextmodule|driverversion|nextkernel)@@ *(.*?) *$", text, re.MULTILINE))
    return {**read(text), "kernel": said.get("nextkernel", ""), "module": said.get("nextmodule", ""), "driver": said.get("driverversion", "")}


def unsafe(facts):
    """Why this machine is not to be restarted now, with the way on, in words; None if nothing speaks against it."""
    if facts["unwhole"]:
        return f"{not_whole(facts['unwhole'], OF_BOTH)}: {way_on(facts)}"
    if facts["driver"] and facts["module"] != facts["driver"]:
        return (f"the kernel booted next, {facts['kernel']}, has the NVIDIA module {facts['module'] or 'none'}, not {facts['driver']} as the driver, and the card would not work after it: "
                f"its package of modules, linux-modules-nvidia-...-{facts['kernel']}, is to be installed first")
    return None


def _ask(place):
    """(RESTART_READ's facts, None), or (None, why they could not be had)."""
    code, out, err = place.ask(RESTART_READ)
    if code != 0:
        why = "no answer" if code is None else serverplace.last_line(err)
        return None, f"whether the packages are set up whole could not be asked ({why}): look with sudo dpkg --audit, which says nothing where all is well"
    return read_restart(out), None


def why_not_restart(place):
    """Why the machine is not to be restarted now, asked of it; None if nothing speaks against it."""
    facts, unknown = _ask(place)
    return unknown or unsafe(facts)


def restart_line(place, line):
    """The line with which a verb says that the machine is to be restarted, or that it is not yet."""
    why = why_not_restart(place)
    return f"do NOT restart yet: {why}, then sudo reboot" if why else line


def restart_line_under_layer(place, line):
    """The same where the restart must come first: under the read-only layer what dpkg would write is in memory."""
    facts, unknown = _ask(place)
    if unknown or not facts["unwhole"]:
        return line
    return f"{line}; but {not_whole(facts['unwhole'], OF_BOTH)}: if the newest kernel does not start, choose the one before it in GRUB's menu; then {way_on(facts)}"


def restart_checks(facts):
    """accept's line."""
    module = f"the kernel booted next, {facts['kernel']}, has the NVIDIA module {facts['module']}, as the driver" if facts["driver"] else "no NVIDIA driver is installed"
    why = unsafe(facts)
    return [Check("a restart now", "packages set up whole, and the next kernel with the driver's module", why or f"packages whole; {module}", "not ok" if why else "ok")]
