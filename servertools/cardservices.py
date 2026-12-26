"""card's services: service files read and checked, `card services`, and the services a job names."""
import getopt
import json
import os
import re
import shlex
import shutil
import stat
import sys
from pathlib import Path

from servertools import cardroom, sandboxset
from servertools.cardbase import (
    CardError,
    format_name_list,
    not_a_duration,
    parse_duration,
    run_setting,
    unquote,
)

SERVICE_KEYS = ("START", "STOP", "HEALTH", "MAINTAINER", "NEEDS", "WAIT", "ENDPOINT", "MODEL", "CONTEXT", "SANDBOX",
                "ONLY_WHERE", "SHARE")


def service_error(name, message):
    """A CardError with exit code 129 and the standard prefix for service errors."""
    return CardError(f"card: service {name}: {message}", 129)


def parse_endpoint(value, number, name):
    """Validate ENDPOINT URL; raises CardError (code 129) if bad."""
    if not value.startswith(("http://", "https://")) or any(c.isspace() for c in value):
        msg = f"{name}.conf line {number}: ENDPOINT: '{value}' is not a URL: give one beginning http:// or https://"
        raise service_error(name, msg)
    return value


def parse_context(value, number, name):
    """Validate CONTEXT integer; raises CardError (code 129) if bad."""
    if not (value.isascii() and value.isdigit()) or int(value) == 0:
        msg = f"{name}.conf line {number}: CONTEXT: '{value}' is not a whole number of tokens: give one such as 131072"
        raise service_error(name, msg)
    return int(value)


def parse_sandbox(value, number, name):
    """Validate SANDBOX set name; raises CardError (code 129) if bad."""
    if not sandboxset.valid_name(value):
        msg = f"{name}.conf line {number}: SANDBOX: '{value}' is not a sandbox set name: give 1 to 40 of a-z, 0-9 and -, beginning with a letter or digit"
        raise service_error(name, msg)
    return value


def parse_only_where(value, number, name):
    """Validate ONLY_WHERE, a whole path taken as text; raises CardError (code 129) if it does not begin with /."""
    if not value.startswith("/"):
        raise service_error(name, f"{name}.conf line {number}: ONLY_WHERE: '{value}' is not a whole path: give one beginning /")
    return value


def parse_share(value, number, name):
    """Validate SHARE, how many jobs may use the service at once; raises CardError (code 129) if it is no whole number from 1."""
    if not (value.isascii() and value.isdigit()) or int(value) == 0:
        raise service_error(name, f"{name}.conf line {number}: SHARE: '{value}' is not a number of jobs: give how many may use it at once, such as 7")
    return int(value)


def not_offered_why(service):
    """Why a service whose file is right is not offered on this machine (nothing is at its ONLY_WHERE path now), or None when it
    is offered. Asked of the file system at each call: a link that leads nowhere is not there."""
    path = service.get("only_where")
    if path is None or os.path.exists(path):
        return None
    return f"{path} is not there"


def split_offered(usable):
    """(the services offered on this machine, [{"name", "why"}] for those whose ONLY_WHERE path is not there), each in the order given."""
    offered = []
    not_offered = []
    for service in usable:
        why = not_offered_why(service)
        if why:
            not_offered.append({"name": service["name"], "why": why})
        else:
            offered.append(service)
    return offered, not_offered


def apply_service_setting(data, key, value, number, name):
    """Apply one setting from a service file to the data dictionary."""
    if key in ("START", "STOP", "HEALTH"):
        data[key.lower()] = split_service_command(value, number, key, name)
    elif key == "MAINTAINER":
        data["maintainer"] = value
    elif key == "NEEDS":
        data["needs"] = value
    elif key == "WAIT":
        data["wait"] = parse_wait(value, number, name)
    elif key == "ENDPOINT":
        data["endpoint"] = parse_endpoint(value, number, name)
    elif key == "MODEL":
        data["model"] = value
    elif key == "CONTEXT":
        data["context"] = parse_context(value, number, name)
    elif key == "SANDBOX":
        data["sandbox"] = parse_sandbox(value, number, name)
    elif key == "ONLY_WHERE":
        data["only_where"] = parse_only_where(value, number, name)
    elif key == "SHARE":
        data["share"] = parse_share(value, number, name)


def parse_service(text, name):
    """Parse the text of a service file NAME.conf into its parts. Raises CardError (code 129) on problems."""
    data = {"name": name, "start": None, "stop": None, "health": None, "maintainer": None, "needs": None,
            "wait": 600, "endpoint": None, "model": None, "context": None}
    keys_seen = set()

    for number, line in enumerate(text.splitlines(), 1):
        line_stripped = line.strip()
        if not line_stripped or line_stripped.startswith("#"):
            continue
        key, raw_value = parse_service_line(line_stripped, number, name)
        value = unquote(raw_value)
        if not value:
            raise service_error(name, f"{name}.conf: {key} is empty")
        keys_seen.add(key)
        apply_service_setting(data, key, value, number, name)

    for required in ("START", "STOP", "HEALTH", "MAINTAINER"):
        if required not in keys_seen:
            raise service_error(name, f"{name}.conf has no {required}: a service file needs START, STOP, HEALTH and MAINTAINER")

    return data


def parse_wait(value, number, name):
    """Parse the WAIT value into seconds; raises CardError (code 129) if it is not a duration."""
    try:
        return parse_duration(value)
    except CardError:
        raise service_error(name, f"{name}.conf line {number}: WAIT: {not_a_duration(value)}") from None


def split_service_command(value, number, key, name):
    """Split a command string from a service file into words; raises CardError if it fails."""
    try:
        return shlex.split(value)
    except ValueError as error:
        raise service_error(
            name,
            f'{name}.conf line {number}: {key}: "{value}" cannot be split into words: {error}'
        ) from None


def parse_service_line(line, number, name):
    """Split one non-blank line of a service file into KEY and raw VALUE; raises CardError if bad."""
    if "=" not in line:
        raise service_error(name, f"{name}.conf line {number}: not KEY=value: '{line}'")
    key, _, raw_value = line.partition("=")
    key = key.strip()
    raw_value = raw_value.strip()
    if key not in SERVICE_KEYS:
        raise service_error(
            name,
            f"{name}.conf line {number}: unknown setting '{key}': a service file has START, STOP, HEALTH, MAINTAINER, NEEDS, WAIT, ENDPOINT, MODEL, CONTEXT, SANDBOX, ONLY_WHERE and SHARE"
        )
    return key, raw_value


def check_service_folder(folder_path):
    """Check that the services folder exists and is safe (owned by card's user or root, not writable by group/others). Returns path or raises CardError."""
    if not folder_path.exists():
        raise CardError(f"card: the SERVICES folder {folder_path} does not exist", 120)

    st = os.lstat(folder_path)
    if not stat.S_ISDIR(st.st_mode):
        raise CardError(f"card: the SERVICES folder {folder_path} does not exist", 120)

    uid = os.getuid()
    if st.st_uid != uid and st.st_uid != 0:
        raise CardError(f"card: the SERVICES folder {folder_path} can be written by others than card's user: no service in it is used", 129)

    mode = st.st_mode
    if mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise CardError(f"card: the SERVICES folder {folder_path} can be written by others than card's user: no service in it is used", 129)

    return folder_path


def check_service_file(file_path):
    """Check that the service file is safe (owned by card's user or root, not writable by group/others). Returns True if usable, False if unusable (logging reason)."""
    name = file_path.stem

    if not re.match(r'^[a-zA-Z0-9][a-zA-Z0-9._-]*$', name):
        return False, f"'{name}' is not a service name: letters, digits, '.', '_' and '-', starting with a letter or digit"

    try:
        st = os.lstat(file_path)
    except OSError:
        return False, f"{file_path.name} cannot be read"

    if not stat.S_ISREG(st.st_mode):
        return False, f"{file_path.name} is a link, not a plain file"

    uid = os.getuid()
    if st.st_uid != uid and st.st_uid != 0:
        return False, f"{file_path.name} can be written by others than card's user"

    mode = st.st_mode
    if mode & (stat.S_IWGRP | stat.S_IWOTH):
        return False, f"{file_path.name} can be written by others than card's user"

    return True, None


def read_service_file(file_path):
    """The parts of a service file that check_service_file has let through. Raises CardError (code 129) if it cannot be read or has a problem."""
    name = file_path.stem
    try:
        text = file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise service_error(name, f"{file_path.name} cannot be read: it is not text") from None
    except OSError as error:
        raise service_error(name, f"{file_path.name} cannot be read ({error.strerror})") from None
    return parse_service(text, name)


def format_command(command):
    """Format a command list as a string suitable for display."""
    return " ".join(shlex.quote(part) for part in command)


def get_services_list(folder):
    """Get the list of usable services and unusable files from the configured folder. Usable is every service whose file is
    right, whether or not it is offered on this machine (ONLY_WHERE): what is loaded is asked of all of them. `split_offered`
    tells the two apart for whoever lists the services or starts one."""
    services_dir_str = folder.conf.get("SERVICES")
    if not services_dir_str:
        return [], [], None

    services_dir = resolve_services_folder(services_dir_str, folder.path)

    try:
        check_service_folder(services_dir)
    except CardError as e:
        return [], [], e

    usable = []
    unusable = []

    for entry in sorted(services_dir.iterdir()):
        if entry.suffix != ".conf":
            continue
        process_service_entry(entry, usable, unusable)

    return usable, unusable, None


def loaded_and_faulty(record, usable, unusable):
    """The services on card's record of what is loaded that card cannot stop, as their files have a fault or are gone: in words, a sentence each."""
    why = {entry["name"]: f"its service file cannot be used ({entry['why']})" for entry in unusable}
    known = {service["name"] for service in usable}
    return [f"card has {name} loaded, and cannot stop it: {why.get(name, f'there is no {name}.conf')}" for name in sorted(record) if name not in known]


def resolve_services_folder(services_dir_str, base_path):
    """Resolve the SERVICES path relative to card's folder if needed."""
    services_dir = Path(services_dir_str)
    if not services_dir.is_absolute():
        services_dir = base_path / services_dir_str
    return services_dir


def process_service_entry(entry, usable, unusable):
    """Check safety and parse one service file entry; add to usable or unusable lists."""
    ok, why = check_service_file(entry)
    if not ok:
        unusable.append({"name": entry.stem, "why": why})
        return

    try:
        service_data = read_service_file(entry)
    except CardError as e:
        msg = e.message.replace(f"card: service {entry.stem}: ", "", 1)
        unusable.append({"name": entry.stem, "why": msg})
        return

    if service_data.get("sandbox"):
        try:
            sandboxset.read_set(service_data["sandbox"])
        except sandboxset.SandboxSetError as error:
            unusable.append({"name": entry.stem, "why": error.message})
            return

    usable.append(service_data)


def print_service(service):
    """Print one usable service's details to stdout."""
    maintainer_part = f" ({service['maintainer']})"
    needs_part = f", needs {service['needs']}" if service['needs'] else ""
    print(f"{service['name']}{maintainer_part}{needs_part}")
    print(f"  start: {format_command(service['start'])}")
    print(f"  stop: {format_command(service['stop'])}")
    print(f"  health: {format_command(service['health'])}")
    if service.get("endpoint"):
        print(f"  endpoint: {service['endpoint']}")
    if service.get("model"):
        print(f"  model: {service['model']}")
    if service.get("context") is not None:
        print(f"  context: {service['context']} tokens")
    if service.get("sandbox"):
        print(f"  sandbox: {service['sandbox']}")
    if service.get("only_where"):
        print(f"  only where: {service['only_where']}")
    if service.get("share"):
        print(f"  shared by: at most {service['share']} job{'' if service['share'] == 1 else 's'} at once")


def card_total(conf):
    """The card's whole memory in MiB, as card.conf's MEMORY says it; None without MEMORY, or if it cannot be read."""
    if not conf.get("MEMORY"):
        return None
    try:
        code, lines = run_setting(conf["MEMORY"], "MEMORY")
    except CardError:
        return None
    match = re.fullmatch(r"([0-9]+) MiB, ([0-9]+) MiB", lines[0].strip()) if lines and not code else None
    return int(match.group(2)) if match else None


def loaded_room(folder, usable):
    """(the usable services on card's record of those loaded, as (name, NEEDS), in name order; the card's whole MiB),
    or None when the card's memory cannot be known. Asks no HEALTH."""
    total = card_total(folder.conf)
    if total is None:
        return None
    record = folder.load().get("loaded", {})
    loaded = [(s["name"], s.get("needs")) for s in sorted(usable, key=lambda s: s["name"]) if s["name"] in record]
    return loaded, total


def command_services(folder, args, clock):
    """card services: list services or check one."""
    if args.check:
        return do_check_service(folder, args.check)

    usable, unusable, err = get_services_list(folder)

    if err:
        print(err.message, file=sys.stderr)
        return err.code

    if not folder.conf.get("SERVICES"):
        print("No services: card.conf names no SERVICES folder.")
        return 0

    room = loaded_room(folder, usable)
    offered, not_offered = split_offered(usable)
    if args.json:
        loaded = cardroom.loaded_json(*room) if room else None
        print(json.dumps({"services": offered, "unusable": unusable, "not_offered": not_offered, "loaded": loaded}))
    else:
        print_services(offered, unusable, not_offered, room)
    return 129 if unusable else 0


def print_services(offered, unusable, not_offered, room):
    """Print what `card services` says: the services offered, the files that cannot be used, the services not offered on this
    machine, and the Loaded line when the card's memory is known."""
    for service in offered:
        print_service(service)
    for bad in unusable:
        print(f"{bad['name']}: cannot be used: {bad['why']}")
    for absent in not_offered:
        print(f"{absent['name']}: not offered on this machine: {absent['why']}")
    if room:
        print(cardroom.loaded_line(*room))


def do_check_service(folder, name):
    """Check a specific service."""
    file_path = find_service_file(folder, name)
    ok, why = check_service_file(file_path)
    if not ok:
        raise service_error(name, why)

    service_data = read_service_file(file_path)

    if service_data.get("sandbox"):
        try:
            sandboxset.read_set(service_data["sandbox"])
        except sandboxset.SandboxSetError as error:
            raise service_error(name, error.message) from None

    why = not_offered_why(service_data)
    if why:
        raise CardError(f"card: service {name}: not offered on this machine: {why}", 136)

    programs = []
    for key in ("start", "stop", "health"):
        cmd = service_data[key]
        program = cmd[0]
        programs.append(program)
        check_program_exists(name, key.upper(), program)

    progs_str = ", ".join(programs)
    print(f"card: service {name}: the file is right, and its programs are there ({progs_str}).")
    _note_a_shared_tmux(name, service_data["start"])
    return 0


def _note_a_shared_tmux(name, start):
    """Say it where a service's START begins a tmux that others of the account share."""
    if _shares_a_tmux(start):
        print(f"card: service {name}: its START begins a tmux with no socket of its own (-S FILE or -L NAME): what else is started in that tmux counts as the service's, and may be ended with it")


def _shares_a_tmux(start):
    """Whether a START's words begin a tmux in the server that every program of the account shares; the words of an sh -c among them."""
    words = [word for part in start for word in part.split()]
    return any(not _names_a_socket(words[number + 1:]) for number, word in enumerate(words) if word.rpartition("/")[2] == "tmux")


def _names_a_socket(words):
    """Whether tmux's own options, which end where its command begins, name a socket; an option that tmux's manual does not have counts as none named."""
    try:
        options, _command = getopt.getopt(words, "2CDhlNquVvc:f:L:S:T:")
    except getopt.GetoptError:
        return False
    return any(option in ("-S", "-L") for option, _value in options)


def find_service_file(folder, name):
    """Find the path to a service file, checking name validity and folder safety. Raises CardError if not found."""
    if not re.match(r'^[a-zA-Z0-9][a-zA-Z0-9._-]*$', name):
        raise service_error(
            name,
            f"'{name}' is not a service name: letters, digits, '.', '_' and '-', starting with a letter or digit"
        )

    services_dir_str = folder.conf.get("SERVICES")
    if not services_dir_str:
        raise CardError(f"card: there is no service '{name}': card.conf names no SERVICES folder", 121)

    services_dir = resolve_services_folder(services_dir_str, folder.path)
    check_service_folder(services_dir)

    file_path = services_dir / f"{name}.conf"
    if not file_path.exists():
        all_names = [p.stem for p in services_dir.glob("*.conf") if check_service_file(p)[0]]
        all_names.sort()
        if not all_names:
            raise CardError(f"card: there is no service '{name}': the SERVICES folder {services_dir} holds none", 121)

        list_str = format_name_list(all_names)
        raise CardError(f"card: there is no service '{name}': the services are {list_str}", 121)

    return file_path


def check_program_exists(name, key, program):
    """Check if a program exists; raise CardError if not."""
    if "/" in program:
        if not os.path.isfile(program) or not os.access(program, os.X_OK):
            raise CardError(f"card: service {name}: {key}'s program {program} is not there", 129)
    else:
        if not shutil.which(program):
            raise CardError(f"card: service {name}: {key}'s program {program} is not there", 129)


def check_services(folder, uses, keeps, use_flag="uses"):
    """Check that the named services are usable; raise CardError on the first problem. use_flag: the flag that named those used, for the words."""
    if not uses and not keeps:
        return
    overlap = set(uses) & set(keeps)
    if overlap:
        name = next(n for n in uses if n in overlap)
        raise CardError(f"card: {name} is named by both --{use_flag} and --keeps: a job uses a service or keeps it, not both", 2)
    if not folder.conf.get("SERVICES"):
        raise CardError(f"card: --{use_flag} {uses[0]}: card.conf names no SERVICES folder" if uses else
                        f"card: --keeps {keeps[0]}: card.conf names no SERVICES folder", 121)
    usable, unusable, err = get_services_list(folder)
    if err:
        raise err
    offered, not_offered = split_offered(usable)
    usable_names = {service["name"] for service in offered}
    services_dir = resolve_services_folder(folder.conf.get("SERVICES"), folder.path)
    for kind, names in ((use_flag, uses), ("keeps", keeps)):
        for name in names:
            if name not in usable_names:
                raise named_service_refusal(kind, name, unusable, not_offered, sorted(usable_names), services_dir)


def share_most(folder, name):
    """How many jobs may share a service that check_services has passed; a CardError when it may not be shared."""
    service = next(service for service in get_services_list(folder)[0] if service["name"] == name)
    if "share" not in service:
        raise CardError(f"card: --shares {name}: service {name} may not be shared: its file has no SHARE= (how many jobs may share it at once)", 121)
    if not folder.conf.get("SCOPE") and "sandbox" not in service:
        raise CardError(f"card: --shares {name}: card.conf has no SCOPE, so a service ends with the job that started it, under the jobs that share it: add SCOPE=user", 121)
    return service["share"]


def named_service_refusal(kind, name, unusable, not_offered, offered_names, services_dir):
    """The CardError for a service a job names (--uses or --keeps) that is not among those offered: its file cannot be used (121),
    it is not offered on this machine (136), or there is no such service (121)."""
    bad = next((item for item in unusable if item["name"] == name), None)
    if bad:
        return CardError(f"card: --{kind} {name}: service {name} cannot be used: {bad['why']}", 121)
    absent = next((item for item in not_offered if item["name"] == name), None)
    if absent:
        return CardError(f"card: --{kind} {name}: service {name} is not offered on this machine: {absent['why']}", 136)
    if not offered_names:
        return CardError(f"card: --{kind} {name}: there is no service '{name}': the SERVICES folder {services_dir} holds none", 121)
    return CardError(f"card: --{kind} {name}: there is no service '{name}': the services are {format_name_list(offered_names)}", 121)


def services_part(job):
    """The '; uses ... ; keeps ...' part of a job line, or '' if neither."""
    parts = []
    uses = job.get("uses", [])
    keeps = job.get("keeps", [])
    if job.get("shares"):
        parts.append(f"shares {job['shares']} (at most {job['share_most']} at once)")
    elif uses:
        parts.append(f"uses {format_name_list(uses)}")
    if keeps:
        parts.append(f"keeps {format_name_list(keeps)}")
    return "; ".join(parts)


