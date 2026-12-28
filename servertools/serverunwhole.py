"""Packages that dpkg has not set up whole: what an upgrade or an install that failed or was cut off leaves, a new kernel without its boot image say. One question and one way on, for whatever installs on a server or says that nothing is to be installed. PLAN.md, Settled 347."""
from servertools import serverplace

NAMED = 5          # packages that a line names, before it counts them
NO_RECORD = "dpkg's record cannot be read"
# Each package that is neither installed nor taken away, or must be installed again. apt simulates with these packages there and may name no change.
READ = (f"echo @@unwhole@@; all=$(dpkg-query -W -f='${{db:Status-Abbrev}} ${{Package}}\\n' 2>/dev/null) || all=\"?? {NO_RECORD}\"; "
        "printf '%s\\n' \"$all\" | grep -v '^.[icn]  '; ")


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
    """That these packages are not set up whole, and what that comes from, in words."""
    more = f" and {len(names) - NAMED} more" if len(names) > NAMED else ""
    return f"{len(names)} {'package is' if len(names) == 1 else 'packages are'} not set up whole ({', '.join(names[:NAMED])}{more}): {after} before this one failed or was cut off"


def refused_by_apt(err, what="an update"):
    """How `words` begins where apt itself refuses. Its own advice is not given: it fetches from the network."""
    return f"apt cannot say what {what} would change ({serverplace.last_line(err)}), and"


def words(facts, begins="nothing to update, but", source="", again="run this update again", after="an upgrade"):
    """What is said where packages are not set up whole and no update can be made, with the way on. source: where a package that dpkg cannot set up is to be installed from, and how."""
    anew = f"first install {', '.join(facts['anew'])} anew{source or ' (sudo apt-get install --reinstall)'}, then " if facts["anew"] else ""
    return f"{begins} {not_whole(facts['unwhole'], after)}. Do not restart this machine: {anew}sudo dpkg --configure -a, then {again}".lstrip()


def words_for(verb, facts, begins=""):
    """The same for the other verbs that install, or say that a restart may come: they do not know what left the packages so."""
    return words(facts, begins, again=f"run {verb} again", after="an upgrade or an install")
