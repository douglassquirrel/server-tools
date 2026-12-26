"""server-setup service-account: the service account (miao), the group that may read its logs, and the sudoers rule that lets one login run card as
that account, made at the machine itself, as root. PLAN.md, "The service account miao" (Request 22; Settled 191 and 192)."""
import os
import posixpath
import re
import stat
import subprocess
from pathlib import Path

from servertools import rootsown
from servertools.serverplace import Place, last_line
from servertools.whoseplace import on_the_way

ROOT = Path("/")
SUDOERS_FILE = "/etc/sudoers.d/server-tools-service-account"
TEMP_FILE = "/etc/sudoers.d/.server-tools-service-account.new"
NAME = re.compile(r"[a-z][a-z0-9_-]{0,30}")
CARD = re.compile(r"/[A-Za-z0-9_+-][A-Za-z0-9_.+/-]*")
NAME_WORDS = "small letters, digits, _ and -, starting with a letter"
HOME = "/nonexistent"
SHELL = "/usr/sbin/nologin"
NO_SIGN_IN = ("/nologin", "/false")
REFUSED, FAILED = 229, 230
JOURNAL_GROUP = "systemd-journal"
AS_GOOD_AS_ROOT = ("root", "sudo", "admin", "wheel", "docker", "lxd", "incus-admin", "libvirt", "disk", "shadow")          # who is in one of these can make itself root, or read every disk
TIME_LIMIT = 120
PLACE = Place("here")


def folder_facts(path):
    """None if ROOT / path.lstrip("/") is not a folder, else (uid, mode)."""
    full_path = ROOT / path.lstrip("/")
    try:
        st = os.stat(full_path)
    except OSError:
        return None
    if not stat.S_ISDIR(st.st_mode):
        return None
    return (st.st_uid, stat.S_IMODE(st.st_mode))


def _say(line):
    """Say a line with the service-account prefix."""
    PLACE.say(f"service-account: {line}")


def _fail(words, code):
    """Fail with the service-account prefix; the exit code."""
    return PLACE.fail(f"service-account: {words}", code)


def rule_text(user, login, card, any_command=False):
    """The sudoers file's whole text: the login may run card, or with any_command any command, as the account."""
    what, spec = ("any command", "ALL") if any_command else ("card", card)
    return (f"# server-tools' server-setup service-account: {login} may run {what} as {user} without a password. "
            f"Remove this file to take it away.\n{login} ALL=({user}) NOPASSWD: {spec}\n")


def _table(name):
    """The lines of a file of /etc (passwd, group or shadow), each split at its colons; nothing if it cannot be read."""
    try:
        text = (ROOT / "etc" / name).read_text(encoding="utf-8")
    except OSError:
        return []
    return [line.split(":") for line in text.splitlines() if line.strip()]


def _bad_names(user, group, login):
    """What is wrong with the three names, in words; None if nothing."""
    for kind, what, text in (("account", "system account", user), ("group", "group", group), ("login", "login", login)):
        if not NAME.fullmatch(text):
            return f"the {kind} name {text!r} is not a name for a {what} ({NAME_WORDS})"
    if user == "root" or login == "root":
        return "the account cannot be root" if user == "root" else "the login cannot be root"
    if login == user:
        return f"the account and the login are the same, {user}: the login is yours, the account is the service's"
    if group in (user, login):
        return f"the group name {group} is the {'account' if group == user else 'login'}'s own group: pick another"
    return None


def _bad_card(card):
    """What is wrong with the card path, in words; None if nothing."""
    if CARD.fullmatch(card) and "//" not in card and posixpath.normpath(card) == card:
        return None
    return (f"the card path {card!r} is not a whole path of plain characters (letters, digits, _ . + - and /), such as "
            "/data/work/server-tools/current/card")


def _bad_account(user, home=None):
    """Why an account that is there is not a service account, in words; None if it is one or is not there."""
    entry = next((row for row in _table("passwd") if row[0] == user), None)
    if entry is None or len(entry) < 7:
        return None
    if entry[2] == "0":
        return "it is root's own number, 0"
    if not entry[6].endswith(NO_SIGN_IN):
        return f"it has the shell {entry[6]}, which signs in"
    password = next((row[1] for row in _table("shadow") if row[0] == user), "!")
    if not password.startswith(("!", "*")):
        return "it has a password"
    for row in _table("group"):
        if len(row) > 3 and row[0] in AS_GOOD_AS_ROOT and (row[2] == entry[3] or user in row[3].split(",")):
            return f"it is in the group {row[0]}, which is as good as root"
    if home is not None:
        if entry[5] not in (HOME, home):
            return f"its home is {entry[5]}, not {home}"
    elif entry[5] != HOME:
        return f"its home is {entry[5]}, not {HOME}"
    return None


def _bad_owner(user, login, card):
    """Why the login should not run this card as the account, in words; None if only root could change it, or it is not there yet."""
    found = rootsown.first_of_these_not_ours(on_the_way(card, ROOT))
    if not found:
        return None
    path, says = rootsown.shown(found, ROOT)
    way = ("it lies in a login's home: install card where only root can write, and give that one as --card" if _in_a_home(path) else
           f"sudo chown root:root {path}; sudo chmod go-w {path}")
    return f"{path} can be changed by another account than root ({says}), who could put another program in the place of {card}, which {login} would run as {user}: {way}"


def _in_a_home(path):
    """Whether a path is the home of a login that signs in, but root's, or lies in one: nobody is told to take that from them."""
    homes = [row[5].rstrip("/") for row in _table("passwd") if len(row) > 6 and row[2] != "0" and not row[6].endswith(NO_SIGN_IN)]
    return any(home and (path == home or path.startswith(home + "/")) for home in homes)


def _refusal(user, group, login, card, read_journal=False, home=None, any_command=False):
    """The first reason to refuse, in words; None if there is none."""
    if os.geteuid() != 0:
        return "it needs root: run it with sudo in front"
    bad = _bad_names(user, group, login) or _bad_card(card)
    if bad:
        return bad
    if home is not None:
        bad = _bad_home(home) or _bad_home_parent(home) or _bad_home_folder(home)
        if bad:
            return bad
    if not any(row[0] == login for row in _table("passwd")):
        return f"the login {login} has no account on this machine: make it first, and run this again"
    if read_journal and not any(row[0] == JOURNAL_GROUP for row in _table("group")):
        return f"there is no group {JOURNAL_GROUP} on this machine"
    why = _bad_account(user, home)
    if why:
        return f"the account {user} is there, but {why}: it is not changed; mend it by hand or pick another name"
    return None if any_command else _bad_owner(user, login, card)


def _bad_home(home):
    """What is wrong with a home path, in words, or None."""
    if home == "/":
        return "the home cannot be /"
    if not CARD.fullmatch(home) or "//" in home or home.endswith("/") or posixpath.normpath(home) != home or home == HOME:
        return f"the home {home!r} is not a whole path of plain characters (letters, digits, _ . + - and /), such as /data/work/miao-home"
    return None


def _bad_home_parent(home):
    """What is wrong with the folder that holds the home, in words, or None."""
    parent = posixpath.dirname(home)
    facts = folder_facts(parent)
    if facts is None:
        return f"the folder {parent} that should hold the home is not there: make it first, or pick another home"
    uid, mode = facts
    if uid != 0:
        return f"the folder {parent} that holds the home belongs to user {uid}, not root: its owner could rename the home and put one of its own in its place; pick a home under a folder of root's"
    if mode & 0o022 and not mode & 0o1000:
        return f"the folder {parent} that holds the home can be written by others than root (mode {mode:o}): they could rename the home and put one of their own in its place; pick a home under a folder of root's that others cannot write"
    return None


def _bad_home_folder(home):
    """What is wrong with a home folder that is already there, in words, or None."""
    facts = folder_facts(home)
    if facts is None:
        return None
    uid, mode = facts
    if uid != 0:
        return f"the home folder {home} belongs to user {uid}, not root: it is not changed; mend it by hand"
    if mode & 0o022:
        return f"the home folder {home} can be written by others than root (mode {mode:o}): it is not changed; mend it by hand"
    return None


def _state(user, group, login, text):
    """What is there already: (account, group, member, rule), the rule as None, "same" or "other"."""
    members = next((row[3].split(",") for row in _table("group") if row[0] == group and len(row) > 3), None)
    try:
        rule = (ROOT / SUDOERS_FILE.lstrip("/")).read_text(encoding="utf-8")
    except OSError:
        rule = None
    return (any(row[0] == user for row in _table("passwd")), members is not None, members is not None and login in members,
            None if rule is None else ("same" if rule == text else "other"))


def _run(argv):
    """Run a program; None if it went well, or what went wrong, in words."""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=TIME_LIMIT, check=False)
    except subprocess.TimeoutExpired:
        return f"{argv[0]} did not end within {TIME_LIMIT} seconds"
    except OSError as error:
        return f"{argv[0]} could not be started: {error.strerror}"
    if done.returncode != 0:
        return last_line(done.stderr or done.stdout)
    return None


def _put_rule(text):
    """Write the rule where visudo can check it, check it, and put it in place; None if it went well, or what went wrong."""
    temp = ROOT / TEMP_FILE.lstrip("/")
    try:
        temp.write_text(text, encoding="utf-8")
        os.chmod(temp, 0o440)
        wrong = _run(["visudo", "-c", "-f", str(temp)])
        if wrong:
            temp.unlink()
            return f"visudo did not accept the rule ({wrong}): the rule in place is as it was; run it again"
        os.replace(temp, ROOT / SUDOERS_FILE.lstrip("/"))
    except OSError as error:
        return f"the rule could not be written ({error.strerror}): the rule in place is as it was; run it again"
    return None


def _rule_words(user, login, card, rule, dry_run, any_command=False):
    """The line that says the rule's making."""
    how = "would be written" if dry_run else "written"
    other = ", in place of one that said something else" if rule == "other" else ""
    what = "any command" if any_command else card
    return f"{SUDOERS_FILE}: {how}{other} ({login} may run {what} as {user}, with no password, and nothing else as root)"


def service_account(user, group, login, card, dry_run, read_journal=False, any_command=False, home=None):
    """Make the account, the group, the membership and the rule that are not there; the exit code."""
    why = _refusal(user, group, login, card, read_journal, home, any_command)
    if why:
        return _fail(f"{why}; nothing was changed", REFUSED)
    text = rule_text(user, login, card, any_command)
    account, there_group, member, rule = _state(user, group, login, text)
    made = there = 0
    in_journal = any(row[0] == JOURNAL_GROUP and len(row) > 3 and login in row[3].split(",") for row in _table("group"))

    skip_account_step = False
    if home is not None:
        step_made, step_there, fail_code = _home_step(home, user, dry_run)
        if fail_code:
            return _fail(fail_code, FAILED)
        made += step_made
        there += step_there

        entry = next((row for row in _table("passwd") if row[0] == user), None)
        current_home = entry[5] if entry and len(entry) >= 7 else HOME

        if account and current_home != home and current_home == HOME:
            step_made, step_there, fail_code = _account_home_change_step(user, home, dry_run)
            if fail_code:
                return _fail(fail_code, FAILED)
            made += step_made
            there += step_there
            skip_account_step = True

    steps = (
        (account, f"user {user}", f"made (a system account: no password, no sign-in, the shell {SHELL}, the home {home or HOME})", "there already",
         ["useradd", "--system", "--user-group", "--no-create-home", "--home-dir", home or HOME, "--shell", SHELL, user],
         f"the account {user} could not be made ({{}}): nothing else was done; run it again"),
        (there_group, f"group {group}", "made", "there already", ["groupadd", "--system", group],
         f"the group {group} could not be made ({{}}): what was made before is kept; run it again"),
        (member, login, f"put in the group {group}", f"in the group {group} already", ["usermod", "--append", "--groups", group, login],
         f"{login} could not be put in the group {group} ({{}}): what was made before is kept, the rule is not written; run it again"),
    )
    if read_journal:
        steps += ((in_journal, login, f"put in the group {JOURNAL_GROUP}, so that it reads the journal", f"in the group {JOURNAL_GROUP} already",
                   ["usermod", "--append", "--groups", JOURNAL_GROUP, login],
                   f"{login} could not be put in the group {JOURNAL_GROUP} ({{}}): what was made before is kept, the rule is not written; run it again"),)

    if skip_account_step:
        steps = steps[1:]

    for done, label, made_words, there_words, argv, failure in steps:
        if done:
            there += 1
            _say(f"{label}: {there_words}")
            continue
        if dry_run:
            _say(f"{label}: would be {made_words}")
            made += 1
            continue
        wrong = _run(argv)
        if wrong:
            return _fail(failure.format(wrong), FAILED)
        _say(f"{label}: {made_words}")
        made += 1

    if rule == "same":
        there += 1
        _say(f"{SUDOERS_FILE}: there already")
    else:
        if not dry_run:
            wrong = _put_rule(text)
            if wrong:
                return _fail(wrong, FAILED)
        _say(_rule_words(user, login, card, rule, dry_run, any_command))
        made += 1
    return _closing(made, there, dry_run)


def _home_step(home, user, dry_run):
    """Handle the home folder creation; returns (made_count, there_count, error_message)."""
    facts = folder_facts(home)
    if facts is not None:
        _say(f"home {home}: there already")
        return 0, 1, None
    if dry_run:
        _say(f"home {home}: would be made (root's, mode 755: {user} cannot write in it)")
        return 1, 0, None
    wrong = _run(["install", "-d", "-o", "root", "-g", "root", "-m", "755", home])
    if wrong:
        return 0, 0, f"the home folder {home} could not be made ({wrong}): nothing else was done; run it again"
    _say(f"home {home}: made (root's, mode 755: {user} cannot write in it)")
    return 1, 0, None


def _account_home_change_step(user, home, dry_run):
    """Handle changing an existing account's home; returns (made_count, there_count, error_message)."""
    if dry_run:
        _say(f"user {user}: home would be changed from {HOME} to {home}")
        return 1, 0, None
    wrong = _run(["usermod", "--home", home, user])
    if wrong:
        return 0, 0, f"the home of {user} could not be changed ({wrong}): what was made before is kept; run it again"
    _say(f"user {user}: home changed from {HOME} to {home}")
    return 1, 0, None


def _closing(made, there, dry_run):
    """Say the last line; 0."""
    if made == 0:
        _say("nothing to do: the account, the group, the membership and the rule are all there")
    elif dry_run:
        _say("--dry-run: nothing was changed")
    else:
        _say(f"{made} made, {there} there already" if there else f"{made} made")
    return 0
